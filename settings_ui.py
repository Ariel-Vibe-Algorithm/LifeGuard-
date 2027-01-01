# -*- coding: utf-8 -*-
"""
settings_ui.py
מסך הגדרות - טלפון, סיסמה, שלוש פקודות קוליות וביטוי כפייה אופציונלי.
(אנשי קשר לחירום מנוהלים בשרת, בלשונית "מעגל הביטחון".)

נפתח רק כש-engine.state == IDLE (לא באמצע אירוע) - ראה main.py.
דורש אימות סיסמה חוזר בכניסה למסך (re-auth) - שכבת הגנה נוספת נגד עריכת הגדרות קריטיות
(אנשי קשר לחירום, קודים) אם המחשב נשאר פתוח/לא מנוטר.
"""

import threading
import tkinter as tk
import ui_theme as T

import config
import auth_module
import incident_store
import voice_trigger_module

# The benefits of listening for danger sounds only while walking (shown under the switch). Numbers: m3/clap_export.json
# and the CLAP model's out-of-fold check (research_data/, 4.7 h of street / bus / station background).
WALK_ONLY_BENEFITS = ("למה רק בדרך? ברחוב ובתחבורה ציבורית הזיהוי כמעט לא טועה (אפס התראות שווא ב-4.7 שעות של רעשי "
                      "רחוב, אוטובוס ותחנה), אבל בבית ובאירועים צחוק, ספורט וילדים מקפיצים בטעות כ-19 חלונות בשעה. "
                      "כך החלון קופץ רק כשאת/ה באמת בדרך, ולא מתרגלים להתעלם ממנו. "
                      "בכל מצב ההקלטות לא נשמרות ולא יוצאות מהמחשב, והערכת הסיכון אחרי SOS ממשיכה לשמוע תמיד.")
# The false-alarm memory (false_alarm_memory.py), shown with the number of remembered sounds.
MEMORY_NOTE = ("זכורים כרגע {n} קטעי צליל. נשמרת רק \"טביעת קול\" מספרית, לא הקלטה, מוצפנת ורק במחשב הזה. "
               "צליל חזק וברור במיוחד יתריע תמיד, גם אם דומה למה שסימנת. "
               "בבדיקה: פי 2 פחות התראות חוזרות על אותו צליל, ובממוצע פחות מ-1 מכל 1,000 סכנות אמיתיות הוסתרה.")


def memory_text(username):
    try:
        import false_alarm_memory as FAM
        n = FAM.count(username)
    except Exception:  # noqa: BLE001
        n = 0
    return MEMORY_NOTE.format(n=n)


def clear_sound_memory(win):
    """The "forget all" button: empties this user's false-alarm memory and updates the count."""
    import false_alarm_memory as FAM
    try:
        FAM.clear(win.username)
        win.hz_memory_label.configure(text=memory_text(win.username))
    except Exception as exc:  # noqa: BLE001
        win.hz_status.configure(text=f"❌ המחיקה נכשלה: {exc}", fg=T.RED)


def _try(fn):
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001 - מוצג למשתמש
        return getattr(exc, "message", str(exc))



class SettingsWindow(tk.Toplevel):
    def __init__(self, master, engine, username, on_close=None):
        super().__init__(master)
        self.engine = engine
        self.username = username
        self.on_close = on_close
        self.title("הגדרות")
        T.place_window(self, 600, 780)
        self.configure(bg=T.BG)
        self.attributes("-topmost", True)
        self.protocol("WM_DELETE_WINDOW", self._close)

        T.prepare_window(self, self._close, focus=False)        # Escape סוגר, והפוקוס חוזר לשורה שממנה נפתח
        self._authenticated = False

        self._build_auth_gate()

    # ---------------- שער אימות (חובה לפני עריכה) ----------------
    def _build_auth_gate(self):
        self.gate_frame = tk.Frame(self, bg=T.BG)
        self.gate_frame.pack(fill="both", expand=True)

        c, b = T.card(self.gate_frame, padding=20)
        c.pack(fill="x", padx=20, pady=24)
        T.label(b, "⚙️ הגדרות", 18, T.TEXT, bold=True, anchor="e").pack(fill="x")
        T.label(b, "לצורך שינוי הגדרות רגישות, הזן/י שוב את הסיסמה שלך:", 11, T.TEXT_SECONDARY, anchor="e",
                wraplength=480).pack(fill="x", pady=(4, 10))
        self.gate_password_var = tk.StringVar()
        entry = tk.Entry(b, textvariable=self.gate_password_var, font=T.F(14), show="•", justify="center", width=20)
        entry.pack(fill="x")
        entry.bind("<Return>", lambda e: self._try_unlock())
        entry.focus_set()
        self.gate_error_label = T.label(b, "", 11, T.RED, anchor="e")
        self.gate_error_label.pack(fill="x", pady=(6, 0))
        T.primary_button(b, "פתח הגדרות", self._try_unlock, size=12).pack(fill="x", pady=(10, 0))

    def _try_unlock(self):
        password = self.gate_password_var.get()
        if auth_module.verify_password(self.username, password):
            self._authenticated = True
            self._current_password = password      # בזיכרון בלבד, לצורך החלפת הסיסמה גם בשרת
            self.gate_frame.destroy()
            self._build_settings_ui()
        else:
            self.gate_error_label.configure(text="❌ סיסמה שגויה")
            self.gate_password_var.set("")

    # ---------------- מסך ההגדרות בפועל (אחרי אימות) ----------------
    def _build_settings_ui(self):
        T.label(self, "⚙️ הגדרות פרופיל", 18, T.TEXT, bold=True, anchor="e").pack(fill="x", padx=28, pady=(16, 6))
        outer, f = T.scrollable(self, bg=T.BG)
        outer.pack(fill="both", expand=True, padx=(8, 16))
        outer.bind_all_keys(self)

        # ===== אנשי קשר: מנוהלים בשרת (מעגל הביטחון) =====
        # בעבר אנשי הקשר נערכו כאן ונשמרו רק במחשב הזה - הם לא הגיעו לשרת ולא קיבלו SOS עד הכניסה
        # הבאה. עכשיו כל קשר נוצר בשרת בהזמנה + אישור, ומסונכרן לכל המכשירים.
        b = T.form_card(f, "👨‍👩‍👧 אנשי קשר לחירום",
                        "הזמנה, אישור, שליחה מחדש וניתוק של אנשי קשר - בלשונית 'מעגל הביטחון' "
                        "שבתחתית המסך הראשי. הרשימה נשמרת בשרת ומסונכרנת בין המכשירים.")
        self.phone_var = tk.StringVar(value=auth_module.get_phone(self.username))
        phone = T.field(b, "מספר הטלפון שלי (אופציונלי) - כדי שהזמנות שנשלחו למספר שלך יגיעו אליך:", self.phone_var)
        phone.after(80, lambda: phone.winfo_exists() and phone.focus_set())
        self.contacts_status_label = T.label(b, "", 11, T.TEXT_SECONDARY, anchor="e", wraplength=480)
        self.contacts_status_label.pack(fill="x", pady=(4, 0))
        T.primary_button(b, "💾 שמור טלפון", self._save_phone, size=11, pady=6).pack(anchor="e", pady=(6, 4))
        # אימות SMS + גיבוי SMS - רק אם לשרת יש ספק SMS (אחרת מוסבר שזה לא זמין)
        import features_ui
        gw = getattr(self.engine, "gateway", None) if self.engine is not None else None
        features_ui.PhoneVerifyRow(b, getattr(gw, "client", None), T.CARD_BG)

        # ===== התראות סכנה מ-AI (hazard_alerts.py) =====
        self._build_hazard_section(f)

        # ===== מקום תפילה כמפלט אחרון (worship_pref.py) - מקומי בלבד =====
        import worship_pref
        b = T.form_card(f, "🏥 מקום מפלט נוסף בחירום (לא חובה)",
                        "לא חובה. אם בזמן סכנה אין תחנת משטרה, בית חולים, תחנת כיבוי או מקום ציבורי פתוח קרוב - לאיזה "
                        "מקום תפילה להפנות אותך? נשמר רק במחשב הזה (מוצפן), לא נשלח לשרת ולא לאנשי הקשר.")
        self.worship_var = tk.StringVar(value=worship_pref.OPTIONS[worship_pref.get(self.username)])
        T.choice(b, self.worship_var, worship_pref.OPTIONS.values()).pack(anchor="e", pady=(6, 0))
        self.worship_status = T.label(b, "", 11, T.TEXT_SECONDARY, anchor="e")
        self.worship_status.pack(fill="x", pady=(4, 0))
        T.primary_button(b, "💾 שמור", self._save_worship, size=11, pady=6).pack(anchor="e", pady=(6, 0))

        # ===== סיסמה אחת לחשבון ולביטול =====
        b = T.form_card(f, "🔑 סיסמת החשבון - משמשת גם לביטול אזעקה")
        self.new_password_var = tk.StringVar()
        self.confirm_password_var = tk.StringVar()
        T.field(b, "סיסמה חדשה (8 תווים ומעלה)", self.new_password_var, secret=True)
        T.field(b, "אימות סיסמה חדשה", self.confirm_password_var, secret=True)
        self.password_status = T.label(b, "", 11, T.TEXT_SECONDARY, anchor="e", wraplength=480)
        self.password_status.pack(fill="x", pady=(4, 0))
        T.primary_button(b, "עדכן סיסמה", self._save_password, size=11, pady=6).pack(anchor="e", pady=(6, 0))
        T.separator(b, pady=12)
        T.label(b, "החלפת סיסמה מנתקת מיד את כל המכשירים האחרים שמחוברים לחשבון.", 10, T.TEXT_MUTED, anchor="e",
                wraplength=480).pack(fill="x", pady=(0, 6))
        T.big_button(b, "🔒 נתק את כל המכשירים האחרים", self._sign_out_others, size=11, pady=6).pack(anchor="e")
        self.sessions_status = T.label(b, "", 11, T.TEXT_SECONDARY, anchor="e", wraplength=480)
        self.sessions_status.pack(fill="x", pady=(4, 0))

        # ===== פקודות קוליות =====
        b = T.form_card(f, "🎙️ מילות קוד קוליות")
        self.voice_word_var, self.voice_word_status = self._phrase_row(
            b, "מילת קוד להפעלת אזעקה רועשת", auth_module.get_voice_secret_word(self.username),
            self._save_voice_word, test_key="voice_word"
        )
        T.separator(b)
        self.silent_phrase_var, self.silent_phrase_status = self._phrase_row(
            b, "מילת קוד להפעלת מצוקה שקטה", auth_module.get_silent_alarm_phrase(self.username),
            self._save_silent_phrase, test_key="silent_phrase"
        )
        T.separator(b)
        self.cancel_secret_var, self.cancel_secret_status = self._phrase_row(
            b, "מילת קוד לביטול קולי של שתי האזעקות", auth_module.get_secret_cancel_phrase(self.username),
            self._save_cancel_secret, test_key="cancel_secret"
        )
        T.separator(b)
        self.duress_phrase_var, self.duress_phrase_status = self._phrase_row(
            b, "מילת קוד כפייה - נראית כמו ביטול אך משאירה מעקב שקט",
            auth_module.get_duress_phrase(self.username),
            self._save_duress_phrase, test_key="duress_phrase"
        )
        T.big_button(f, "סגור", self._close, size=12).pack(fill="x", padx=2, pady=(0, 16))

    # ---------------- רכיבי עזר ----------------
    def _phrase_row(self, parent, label_text, current_value, save_callback, test_key):
        required_text = "(אופציונלי)" if test_key == "duress_phrase" else "(חובה להשאיר מוגדר)"
        T.label(parent, label_text, 12, T.TEXT, bold=True, anchor="e", wraplength=480).pack(fill="x", pady=(8, 0))
        var = tk.StringVar(value=current_value)
        T.label(parent, required_text, 10, T.TEXT_MUTED, anchor="e").pack(fill="x")
        tk.Entry(parent, textvariable=var, font=T.F(12), justify="right").pack(fill="x", pady=(4, 6))
        btn_row = T.FlowRow(parent)
        btn_row.pack(fill="x")
        btn_row.add(T.primary_button(btn_row, "💾 שמור", lambda: save_callback(var, status), size=11, pady=6))
        btn_row.add(T.big_button(btn_row, "🎙️ בדוק בקול", lambda: self._test_phrase(var, status, test_key), size=11,
                                 pady=6))
        status = T.label(parent, "", 11, T.TEXT_SECONDARY, anchor="e", wraplength=480)
        status.pack(fill="x", pady=(4, 0))
        return var, status

    # ---------------- שמירה ----------------
    def _build_hazard_section(self, f):
        import hazard_alerts as HA
        prefs = HA.load_prefs(self.username)
        listener = getattr(self.engine, "_voice_listener", None) if self.engine is not None else None
        b = T.form_card(f, "🔔 התראות סכנה מ-AI",
                        "כשה-AI מזהה צליל שעשוי להעיד על סכנה (ירי, פיצוץ, שבירה, צרחה...) מופיע חלון עם אפשרויות: "
                        "SOS, מקום בטוח, התראה לאנשי הקשר, חיוג לחירום, התראת שווא. "
                        + ("הזיהוי ברקע פעיל (מקומי, בלי שמירת אודיו)." if listener is not None else
                           "כרגע הזיהוי ברקע לא פעיל: הוא עובד רק כשההאזנה הקולית למילות הקוד פועלת."))

        def note(parent, text):
            T.label(parent, text, 10, T.TEXT_MUTED, anchor="e", wraplength=470).pack(fill="x", pady=(0, 6))
        self.hz_popups = tk.BooleanVar(value=prefs["popups"])
        self.hz_sound = tk.BooleanVar(value=prefs["sound"])
        T.check(b, "חלונות קופצים על סכנה שזוהתה", self.hz_popups)
        T.check(b, "צליל התראה", self.hz_sound)
        self.hz_auto_sos = tk.BooleanVar(value=prefs.get("auto_sos", True))
        T.check(b, "SOS אוטומטי: אם לא עניתי להתראה במשך דקה", self.hz_auto_sos)
        note(b, "על ירי, פיצוץ, צרחה, קול מצוקה ושיח אלים. נשלח לאנשי הקשר; מתנדבים רק אחרי שתאשר/י שזה אמיתי. "
                "תינוק בוכה, זיקוקים או סרט עלולים להפעיל את זה כשאין אף אחד ליד המחשב.")
        self.hz_gunshot_listen = tk.BooleanVar(value=prefs.get("gunshot_listen", False))
        T.check(b, "ניסיוני: חלון על ירי גם בהאזנה ברקע (זיקוקים ותופים מזוהים לפעמים כירי)", self.hz_gunshot_listen)
        self.hz_danger_listen = tk.BooleanVar(value=prefs.get("danger_sound_listen", False))
        T.check(b, "ניסיוני: חלון על צרחה / מכה גם בהאזנה ברקע (עלול להתריע על צחוק, קהל וספורט)", self.hz_danger_listen)
        sub = tk.Frame(b, bg=T.CARD_BG)                         # תלויות בשורה שמעליהן - מוזחות
        sub.pack(fill="x", padx=(0, 26))
        self.hz_danger_walk = tk.BooleanVar(value=prefs.get("danger_sound_walk_only", True))
        T.check(sub, "רק בזמן \"ליווי הביתה\" (מומלץ)", self.hz_danger_walk)
        note(sub, WALK_ONLY_BENEFITS)
        self.hz_danger_memory = tk.BooleanVar(value=prefs.get("danger_sound_memory", True))
        T.check(sub, "ללמוד מהתראות שווא: צליל שסימנתי \"התראת שווא\" לא יקפיץ שוב", self.hz_danger_memory)
        self.hz_memory_label = T.label(sub, memory_text(self.username), 10, T.TEXT_MUTED, anchor="e", wraplength=440)
        self.hz_memory_label.pack(fill="x")
        T.big_button(sub, "🗑 לשכוח הכל", lambda: clear_sound_memory(self), size=11, pady=5).pack(anchor="e", pady=(4, 6))
        T.label(b, "רטט: לא נתמך במחשב - קיים רק בטלפונים", 10, T.TEXT_MUTED, anchor="e").pack(fill="x", pady=(0, 4))
        import area_risk
        self.hz_area = tk.BooleanVar(value=area_risk.enabled(self.username))
        T.check(b, "רגישות לפי אזור: זיהוי רגיש יותר באזורים מסוכנים יותר", self.hz_area)
        note(b, "משתמש במיקום במחשב בלבד, בלי לשמור או לשלוח אותו. באזור מסוכן יותר יהיו גם יותר התראות שווא. "
                "יש נתונים ל-10 ערים; בכל מקום אחר הרגישות רגילה, וזה לא אומר שהמקום בטוח.")
        self.hz_sev = tk.StringVar(value=HA.MIN_SEVERITY_OPTIONS[prefs["min_severity"]])
        self.hz_lang = tk.StringVar(value={"he": "עברית", "en": "English"}[prefs["language"]])
        for text, var, values in (("להציג מ:", self.hz_sev, HA.MIN_SEVERITY_OPTIONS.values()),
                                  ("שפת החלון:", self.hz_lang, ("עברית", "English"))):
            row = tk.Frame(b, bg=T.CARD_BG)
            row.pack(fill="x", pady=3)
            T.label(row, text, 11, T.TEXT_SECONDARY).pack(side="right", padx=(8, 0))
            T.choice(row, var, values).pack(side="right")
        note(b, "כשהחלונות כבויים: הזיהוי ממשיך לרוץ ונרשם (בלי חלון). נשארות פעילות תמיד: ספירה לאחור של SOS, "
                "\"הכל בסדר?\" אחרי נפילה, קריאות מאנשי הקשר והתראות מהשרת.")
        self.hz_status = T.label(b, "", 11, T.TEXT_SECONDARY, anchor="e")
        self.hz_status.pack(fill="x")
        T.primary_button(b, "💾 שמור", self._save_hazard_prefs, size=11, pady=6).pack(anchor="e", pady=(4, 0))

    def _save_hazard_prefs(self):
        import hazard_alerts as HA
        sev = next(k for k, v in HA.MIN_SEVERITY_OPTIONS.items() if v == self.hz_sev.get())
        lang = {"עברית": "he", "English": "en"}[self.hz_lang.get()]
        try:
            HA.save_prefs(self.username, {"popups": bool(self.hz_popups.get()), "sound": bool(self.hz_sound.get()),
                                          "min_severity": sev, "language": lang,
                                          "danger_sound_listen": bool(self.hz_danger_listen.get()),
                                          "danger_sound_walk_only": bool(self.hz_danger_walk.get()),
                                          "danger_sound_memory": bool(self.hz_danger_memory.get()),
                                          "gunshot_listen": bool(self.hz_gunshot_listen.get()),
                                          "auto_sos": bool(self.hz_auto_sos.get())})
            import area_risk
            area_risk.set_enabled(self.username, bool(self.hz_area.get()))
            self.hz_status.configure(text="✅ נשמר", fg=T.GREEN)
        except Exception as exc:  # noqa: BLE001
            self.hz_status.configure(text=f"❌ השמירה נכשלה: {exc}", fg=T.RED)

    def _save_worship(self):
        import worship_pref
        key = next(k for k, v in worship_pref.OPTIONS.items() if v == self.worship_var.get())
        try:
            worship_pref.save(self.username, key)
            self.worship_status.configure(text="✅ נשמר (במחשב הזה בלבד)", fg=T.GREEN)
        except Exception as exc:  # noqa: BLE001
            self.worship_status.configure(text=f"❌ השמירה נכשלה: {exc}", fg=T.RED)

    def _save_phone(self):
        """נשמר מקומית ונשלח לשרת מיד (אם מחובר). השרת שומר רק hash + 4 ספרות אחרונות."""
        phone = self.phone_var.get().strip()
        ok, msg = auth_module.set_phone(self.username, phone)
        if not ok:
            self.contacts_status_label.configure(text=msg, fg=T.RED)
            return
        gw = getattr(self.engine, "gateway", None) if self.engine is not None else None
        client = getattr(gw, "client", None)
        if client is None or not client.token:
            self.contacts_status_label.configure(text="נשמר במחשב. יישלח לשרת בחיבור הבא (כרגע לא מחובר).",
                                                 fg=T.YELLOW)
            return
        result = []

        def work():
            try:
                client.set_phone(phone)
                result.append(("✅ נשמר בשרת (המספר אינו מאומת ב-SMS)", T.GREEN))
            except Exception as exc:  # noqa: BLE001 - מוצג למשתמש
                result.append((f"❌ השרת לא קיבל את המספר: {getattr(exc, 'message', exc)}", T.RED))

        def poll():  # עדכון הממשק רק מה-thread של Tk
            if not self.winfo_exists():
                return
            if result:
                self.contacts_status_label.configure(text=result[0][0], fg=result[0][1])
            else:
                self.after(150, poll)
        self.contacts_status_label.configure(text="שומר...", fg=T.TEXT_SECONDARY)
        threading.Thread(target=work, daemon=True).start()
        self.after(150, poll)

    def _save_password(self):
        new_password = self.new_password_var.get()
        confirm = self.confirm_password_var.get()
        if new_password != confirm:
            self.password_status.configure(text="אימות הסיסמה אינו תואם", fg=T.RED)
            return
        if not new_password:
            self.password_status.configure(text="לא הוזנה סיסמה חדשה", fg=T.TEXT_SECONDARY)
            return
        ok, msg = auth_module.validate_new_password(self.username, new_password)
        if not ok:
            self.password_status.configure(text=msg, fg=T.RED)
            return
        client = getattr(getattr(self.engine, "gateway", None), "client", None) if self.engine is not None else None
        if client is None or not getattr(client, "token", None):
            if incident_store.get_setting(self.username, "server_account", "0") == "1":
                # הסיסמה משותפת לשרת: החלפה רק מקומית הייתה מנתקת את החשבון בשרת בכניסה הבאה
                self.password_status.configure(text="יש להתחבר לשרת LifeGuard כדי להחליף סיסמה "
                                                    "(הסיסמה משמשת גם בשרת)", fg=T.RED)
                return
            self._apply_local_password(new_password, None)
            return
        self.password_status.configure(text="מחליף סיסמה בשרת...", fg=T.TEXT_SECONDARY)
        result = []

        def work():
            try:
                res = client.change_password(self._current_password, new_password)
            except Exception as exc:  # noqa: BLE001 - מוצג למשתמש
                result.append(("err", getattr(exc, "message", str(exc))))
                return
            # סוכן הרקע מחזיק התחברות נפרדת - היא נותקה יחד עם השאר; מחברים אותו מחדש בסיסמה החדשה
            try:
                import agent_bridge
                if incident_store.get_setting(self.username, "background_agent", "1") == "1":
                    agent_bridge.provision(config.SERVER_URL, self.username, new_password)
            except Exception:  # noqa: BLE001 - לא מונע את החלפת הסיסמה
                pass
            result.append(("ok", res))

        def poll():
            if not self.winfo_exists():
                return
            if not result:
                self.after(150, poll)
                return
            kind, val = result[0]
            if kind == "err":
                self.password_status.configure(text=f"ההחלפה בשרת נכשלה: {val}", fg=T.RED)
            else:
                self._apply_local_password(new_password, val.get("other_sessions_revoked", 0))
        threading.Thread(target=work, daemon=True).start()
        self.after(150, poll)

    def _apply_local_password(self, new_password, revoked):
        ok, msg = auth_module.update_password(self.username, new_password)
        if ok and revoked is not None:
            msg += f" · נותקו {revoked} מכשירים אחרים מהחשבון"
        self.password_status.configure(text=msg, fg=T.GREEN if ok else T.RED)
        if ok:
            self._current_password = new_password
            self.new_password_var.set("")
            self.confirm_password_var.set("")
            if self.engine is not None:
                self.engine.log("⚙️ סיסמת החשבון עודכנה")

    def _sign_out_others(self):
        """'נתק את כל המכשירים האחרים' - למשל אם מישהו אחר ידע את הסיסמה או נכנס מהמכשיר שלו."""
        client = getattr(getattr(self.engine, "gateway", None), "client", None) if self.engine is not None else None
        if client is None or not getattr(client, "token", None):
            self.sessions_status.configure(text="אין חיבור לשרת", fg=T.RED)
            return
        result = []
        threading.Thread(target=lambda: result.append(_try(lambda: client.revoke_sessions())), daemon=True).start()

        def poll():
            if not self.winfo_exists():
                return
            if not result:
                self.after(150, poll)
                return
            r = result[0]
            self.sessions_status.configure(
                text=(f"נותקו {r['revoked']} מכשירים. אם מישהו ידע את הסיסמה - החליפי/החלף אותה עכשיו."
                      if isinstance(r, dict) else f"נכשל: {r}"), fg=T.GREEN if isinstance(r, dict) else T.RED)
        self.after(150, poll)

    def _save_voice_word(self, var, status_label):
        ok, msg = auth_module.update_voice_secret_word(self.username, var.get().strip())
        self._after_phrase_save(ok, msg, status_label, "מילת הקוד לאזעקה רועשת")

    def _save_silent_phrase(self, var, status_label):
        ok, msg = auth_module.update_silent_alarm_phrase(self.username, var.get().strip())
        self._after_phrase_save(ok, msg, status_label, "מילת הקוד למצוקה שקטה")

    def _save_cancel_secret(self, var, status_label):
        ok, msg = auth_module.update_secret_cancel_phrase(self.username, var.get().strip())
        self._after_phrase_save(ok, msg, status_label, "מילת הקוד לביטול קולי")

    def _save_duress_phrase(self, var, status_label):
        ok, msg = auth_module.update_duress_phrase(self.username, var.get().strip())
        self._after_phrase_save(ok, msg, status_label, "מילת קוד כפייה")

    def _after_phrase_save(self, ok, msg, status_label, field_label):
        status_label.configure(text=msg, fg=T.GREEN if ok else T.RED)
        if ok and self.engine is not None:
            self.engine.log(f"⚙️ {field_label} עודכן דרך מסך ההגדרות")
            # מפעילים מחדש את ההאזנה הקולית כדי שהשינוי ייכנס לתוקף מיידית, בלי להזדקק
            # להפעלה מחדש של כל התוכנה.
            self.engine.stop_voice_trigger()
            self.engine.start_voice_trigger()

    def _test_phrase(self, var, status_label, test_key):
        phrase = var.get().strip()
        if not phrase:
            status_label.configure(text="הזן קודם ביטוי בשדה למעלה", fg=T.YELLOW)
            return
        if not voice_trigger_module.HAS_SR:
            status_label.configure(text="⚠️ speech_recognition לא מותקן - לא ניתן לבדוק", fg=T.TEXT_SECONDARY)
            return
        status_label.configure(text="🎙️ מקליט... אמור/אמרי את הביטוי עכשיו", fg=T.BLUE)
        threading.Thread(target=self._run_voice_test, args=(phrase, status_label), daemon=True).start()

    def _run_voice_test(self, expected_phrase, status_label):
        matched, recognized, error = voice_trigger_module.test_phrase_recognition(expected_phrase)
        self.after(0, self._on_voice_test_result, matched, recognized, error, status_label)

    def _on_voice_test_result(self, matched, recognized, error, status_label):
        if error:
            status_label.configure(text=f"⚠️ שגיאה: {error}", fg=T.RED)
        elif matched:
            status_label.configure(text=f'✅ זוהה בהצלחה: "{recognized}"', fg=T.GREEN)
        else:
            shown = recognized if recognized else "(לא זוהה דיבור בכלל)"
            status_label.configure(text=f'❌ לא זוהתה התאמה. נשמע: "{shown}"', fg=T.RED)

    def _close(self):
        self.destroy()
        if self.on_close:
            self.on_close()
