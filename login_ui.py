# -*- coding: utf-8 -*-
"""
login_ui.py
מסך התחברות/הרשמה - נפתח לפני החלון הראשי של האפליקציה.
בהרשמה: שם משתמש, סיסמת חשבון אחת, שלוש פקודות קוליות ואנשי קשר לחירום.
"""

import tkinter as tk
import ui_theme as T
import re
import threading

import config
import auth_module
import voice_trigger_module


class LoginWindow:
    """
    מנהל את כל מסך ההתחברות/הרשמה בתוך ה-root שכבר קיים.
    בסיום מוצלח קורא ל-on_success(username) ומנקה את עצמו מהמסך.
    """

    def __init__(self, root, on_success):
        self.root = root
        self.on_success = on_success
        self.contact_rows = []  # רשימת dict של StringVar לכל איש קשר בטופס ההרשמה

        self.container = tk.Frame(root, bg=T.BG)
        self.container.pack(fill="both", expand=True)

        self._build_ui()

    def _build_ui(self):
        head = tk.Frame(self.container, bg=T.NAVY)
        head.pack(fill="x")
        brand = tk.Frame(head, bg=T.NAVY)
        brand.pack(pady=16)
        logo = tk.Label(brand, bg=T.NAVY, bd=0)
        if T.HAS_PIL:
            s = T.px(40)
            T.set_image(logo, ("shield", s, T.LOGO, T.NAVY), lambda: T.shield_pil(s, T.LOGO, T.NAVY, T.NAVY))
            logo.pack(side="right", padx=(12, 0))
        words = tk.Frame(brand, bg=T.NAVY)
        words.pack(side="right")
        tk.Label(words, text="LifeGuard", font=T.F(22, "bold"), fg=T.ON_NAVY, bg=T.NAVY).pack(anchor="e")
        tk.Label(words, text="התחבר או הירשם כדי להמשיך", font=T.F(11), fg=T.ON_NAVY_MUTED, bg=T.NAVY).pack(anchor="e")

        self.tabs = T.TabView(self.container, [("login", "התחברות"), ("register", "הרשמה")], size=12)
        self.tabs.pack(fill="both", expand=True, padx=20, pady=(16, 10))
        self._build_login_tab(self.tabs.pages["login"])
        self._build_register_tab(self.tabs.pages["register"])
        self.login_entry.after(100, self._focus_first)

    def _focus_first(self):
        try:
            self.login_entry.focus_set()
        except tk.TclError:
            pass

    # ---------------- טאב התחברות ----------------
    def _build_login_tab(self, parent):
        c, b = T.card(parent, padding=20)
        c.pack(fill="x", pady=(4, 0))
        self.login_username_var = tk.StringVar()
        self.login_password_var = tk.StringVar()
        self.login_entry = T.field(b, "שם משתמש", self.login_username_var, size=13)
        pwd_entry = T.field(b, "סיסמה", self.login_password_var, secret=True, size=13)
        for e in (self.login_entry, pwd_entry):
            e.bind("<Return>", lambda _e: self._do_login())
        T.label(b, "אותה סיסמה משמשת להתחברות וגם לביטול אזעקה כשאת/ה בטוח/ה", 10, T.TEXT_MUTED, anchor="e",
                wraplength=440).pack(fill="x", pady=(6, 0))
        self.login_error_label = T.label(b, "", 11, T.RED, anchor="e", wraplength=440)
        self.login_error_label.pack(fill="x", pady=(8, 0))
        T.primary_button(b, "התחבר", self._do_login, size=13).pack(fill="x", pady=(10, 0))

    def _do_login(self):
        username = self.login_username_var.get().strip()
        password = self.login_password_var.get()
        if not username or not password:
            self.login_error_label.configure(text="❗ נא למלא שם משתמש וסיסמה")
            return
        success, message = auth_module.verify_login(username, password)
        if success:
            self.container.destroy()
            self.on_success(username, password)
        else:
            self.login_error_label.configure(text=f"❌ {message}")

    # ---------------- טאב הרשמה ----------------
    def _build_register_tab(self, parent):
        """טופס הרשמה קצר: חשבון אחד, אנשי קשר ושלוש פקודות קוליות. כרטיס לכל נושא."""
        outer, f = T.scrollable(parent, bg=T.BG)
        outer.pack(fill="both", expand=True)
        outer.bind_all_keys(self.root)

        b = T.form_card(f, "פתיחת חשבון")
        self.reg_username_var, self.reg_password_var = tk.StringVar(), tk.StringVar()
        self.reg_password_confirm_var = tk.StringVar()
        T.field(b, "שם משתמש", self.reg_username_var)
        T.field(b, "סיסמה אחת להתחברות ולביטול אזעקה (8 תווים ומעלה)", self.reg_password_var, secret=True)
        T.field(b, "אימות סיסמה", self.reg_password_confirm_var, secret=True)
        T.label(b, "🔑 חשוב: כשתהיה/י בטוח/ה, הזנת הסיסמה הזו במסך האירוע תבטל את האזעקה. "
                   "אין צורך לזכור קוד ביטול נוסף.", 11, T.TEXT, anchor="e", wraplength=440).pack(fill="x", pady=(10, 0))

        # מקום תפילה כמפלט אחרון בחירום (worship_pref.py) - לא חובה, נשמר רק במחשב
        import worship_pref
        b = T.form_card(f, "מקום מפלט נוסף בחירום (לא חובה)",
                        "לא חובה. אם בזמן סכנה אין תחנת משטרה, בית חולים, תחנת כיבוי או מקום ציבורי פתוח קרוב - לאיזה "
                        "מקום תפילה להפנות אותך? נשמר רק במחשב הזה (מוצפן), לא נשלח לשרת ולא לאנשי הקשר.")
        self.reg_worship_var = tk.StringVar(value=worship_pref.OPTIONS[worship_pref.DEFAULT])
        T.choice(b, self.reg_worship_var, worship_pref.OPTIONS.values()).pack(anchor="e", pady=(6, 0))

        b = T.form_card(f, "פקודות קוליות לחירום",
                        "בחר/י שלושה צירופי מילים ייחודיים שלא נאמרים בשיחה רגילה. "
                        "הזיהוי הקולי דורש מיקרופון, אינטרנט וספריות SpeechRecognition + PyAudio.")
        self.reg_silent_phrase_var, self.silent_phrase_result_label = self._phrase(
            b, "🤫 מילת קוד להפעלת מצוקה שקטה", self._test_silent_phrase)
        self.reg_voice_word_var, self.voice_word_result_label = self._phrase(
            b, "🚨 מילת קוד להפעלת אזעקה רועשת", self._test_voice_word)
        self.reg_cancel_secret_var, self.cancel_secret_result_label = self._phrase(
            b, "🛑 מילת קוד לביטול קולי של אזעקה שקטה או רועשת", self._test_cancel_secret)
        self.reg_duress_phrase_var = tk.StringVar()
        T.label(b, "🕶️ מילת קוד כפייה (אופציונלית)", 12, T.TEXT, bold=True, anchor="e").pack(fill="x", pady=(14, 0))
        T.label(b, "אם מכריחים אותך לבטל אירוע: הזן/י או אמור/י ביטוי זה. הוא ייראה כמו ביטול, אך ימשיך התראת מצוקה "
                   "שקטה לאנשי הקשר.", 10, T.TEXT_MUTED, anchor="e", wraplength=440).pack(fill="x", pady=(2, 4))
        tk.Entry(b, textvariable=self.reg_duress_phrase_var, font=T.F(12), justify="right").pack(fill="x", pady=(0, 10))
        self._make_expandable(
            b, "מה קורה כשאומרים את מילות הקוד?",
            "מצוקה שקטה: מתחיל מעקב ומדווח למעגל המשפחה ולמוקד המתנדבים באפליקציה. "
            "אזעקה רועשת: מפעילה SOS מלא, סירנה ורישום אירוע במרכז הקהילה. "
            "ביטול קולי: מפסיק את שתי הפעולות ומעדכן את מעגלי הקשר באפליקציה. "
            "קוד כפייה אופציונלי: נראה כמו ביטול, אך מפעיל דיווח שקט. אינדיקטורי הפרטיות של מערכת ההפעלה אינם מוסתרים. "
            "הפקודות הקוליות מתומללות באמצעות שירות Google ולכן דורשות חיבור אינטרנט; "
            "אין להסתמך עליהן כתחליף לחיוג ישיר למוקדי החירום."
        )
        if not voice_trigger_module.HAS_SR:
            T.label(b, "⚠️ זיהוי קולי לא יהיה פעיל עד להתקנת SpeechRecognition ו-PyAudio. "
                       "אפשר עדיין להפעיל SOS מהכפתור באפליקציה.", 10, T.YELLOW, anchor="e",
                    wraplength=440).pack(fill="x", pady=(8, 0))

        b = T.form_card(f, "מעגל הביטחון - אופציונלי, אפשר לדלג",
                        "אפשר להירשם בלי אנשי קשר ולהוסיף אותם אחר כך (מעגל הביטחון). גם בלי אנשי קשר, "
                        "SOS נשלח למתנדבים זמינים בקרבתך. איש קשר יקבל התראות רק אחרי שאישר את ההזמנה.")
        self.reg_phone_var, self.reg_invite_code_var = tk.StringVar(), tk.StringVar()
        T.field(b, "מספר הטלפון שלך (אופציונלי) - כדי שהזמנות שנשלחו למספר שלך יגיעו אליך", self.reg_phone_var)
        T.field(b, "קיבלת קוד הזמנה? (אופציונלי, למשל ABCD-EFGH-JKMN)", self.reg_invite_code_var)
        T.label(b, "הזמנת בני משפחה לפי שם המשתמש שלהם ב-LifeGuard (אופציונלי):", 11, T.TEXT_SECONDARY, anchor="e",
                wraplength=440).pack(fill="x", pady=(12, 2))
        self.contacts_container = tk.Frame(b, bg=T.CARD_BG)
        self.contacts_container.pack(fill="x")
        self._add_contact_row()
        T.big_button(b, "➕ הוסף בן משפחה / חבר", self._add_contact_row, size=11, pady=6).pack(anchor="e", pady=(6, 0))

        b = T.form_card(f, "תנאי שימוש")
        tos_text_widget = tk.Text(b, height=8, font=T.F(10), bg=T.CARD_BG_ALT, fg=T.TEXT_SECONDARY, wrap="word",
                                  highlightthickness=0, padx=8, pady=6)
        # שבירת השורות של קובץ המקור מתאחדת לפסקאות (המילים לא משתנות): הרוחב כאן אחר
        T.rtl_text(tos_text_widget)(re.sub(r"(?<!\n)\n *(?!\n|\d+\.| )", " ", config.TERMS_OF_SERVICE_TEXT.strip()))
        tos_text_widget.configure(state="disabled")
        tos_text_widget.pack(fill="x", pady=(6, 4))
        self.tos_accepted_var = tk.BooleanVar(value=False)
        T.check(b, "קראתי ואני מסכים/ה לתנאי השימוש", self.tos_accepted_var, size=12)

        self.register_error_label = T.label(f, "", 11, T.RED, anchor="e", wraplength=460)
        self.register_error_label.pack(fill="x", padx=8, pady=(0, 6))
        T.primary_button(f, "הירשם", self._do_register, size=13).pack(fill="x", padx=2, pady=(0, 14))

    def _phrase(self, parent, title, test):
        """מילת קוד אחת: כותרת, שדה, "בדוק בקול" ותוצאת הבדיקה. -> (משתנה, תווית תוצאה)"""
        T.label(parent, title, 12, T.TEXT, bold=True, anchor="e", wraplength=440).pack(fill="x", pady=(14, 4))
        var = tk.StringVar()
        tk.Entry(parent, textvariable=var, font=T.F(12), justify="right").pack(fill="x")
        row = tk.Frame(parent, bg=T.CARD_BG)
        row.pack(fill="x", pady=(4, 0))
        T.big_button(row, "🎙️ בדוק בקול", test, size=11, pady=5).pack(side="right")
        res = T.label(row, "בדיקת מיקרופון (לא חובה)", 10, T.TEXT_MUTED, anchor="e", wraplength=300)
        res.pack(side="right", fill="x", expand=True, padx=(0, 8))
        return var, res

    def _make_expandable(self, parent, short_text, full_text):
        """תווית מצומצמת + כפתור 'קרא עוד' שמרחיב לטקסט המלא. שומר על הטופס קצר וסרוק,
        בלי לאבד מידע למי שכן רוצה להעמיק."""
        frame = tk.Frame(parent, bg=T.CARD_BG)
        frame.pack(fill="x")
        head = tk.Frame(frame, bg=T.CARD_BG)
        head.pack(fill="x")
        T.label(head, short_text, 11, T.TEXT_SECONDARY, anchor="e", wraplength=300).pack(side="right")
        full_label = T.label(frame, full_text, 10, T.TEXT_SECONDARY, anchor="e", wraplength=440)
        state = {"expanded": False}

        def _toggle():
            state["expanded"] = not state["expanded"]
            if state["expanded"]:
                full_label.pack(fill="x", pady=(4, 0))
            else:
                full_label.pack_forget()
            toggle_btn.configure(text="הסתר" if state["expanded"] else "קרא עוד")
        toggle_btn = T.plain_button(head, "קרא עוד", _toggle, size=11, bold=True)
        toggle_btn.pack(side="right", padx=4)
        return frame

    def _test_voice_word(self):
        word = self.reg_voice_word_var.get().strip()
        if not word:
            self.voice_word_result_label.configure(text="הזן קודם ביטוי בשדה למעלה", fg=T.YELLOW)
            return
        if not voice_trigger_module.HAS_SR:
            self.voice_word_result_label.configure(
                text="⚠️ speech_recognition לא מותקן - לא ניתן לבדוק", fg=T.TEXT_SECONDARY
            )
            return
        self.voice_word_result_label.configure(text="🎙️ מקליט... אמור/אמרי את הביטוי עכשיו", fg=T.LINK)
        threading.Thread(target=self._run_voice_test, args=(word, "voice_word"), daemon=True).start()

    def _test_silent_phrase(self):
        phrase = self.reg_silent_phrase_var.get().strip()
        if not phrase:
            self.silent_phrase_result_label.configure(text="הזן קודם ביטוי בשדה למעלה", fg=T.YELLOW)
            return
        if not voice_trigger_module.HAS_SR:
            self.silent_phrase_result_label.configure(
                text="⚠️ speech_recognition לא מותקן - לא ניתן לבדוק", fg=T.TEXT_SECONDARY
            )
            return
        self.silent_phrase_result_label.configure(text="🎙️ מקליט... אמור/אמרי את הביטוי עכשיו", fg=T.LINK)
        threading.Thread(target=self._run_voice_test, args=(phrase, "silent_phrase"), daemon=True).start()

    def _test_cancel_secret(self):
        phrase = self.reg_cancel_secret_var.get().strip()
        if not phrase:
            self.cancel_secret_result_label.configure(text="הזן קודם ביטוי בשדה למעלה", fg=T.YELLOW)
            return
        if not voice_trigger_module.HAS_SR:
            self.cancel_secret_result_label.configure(
                text="⚠️ speech_recognition לא מותקן - לא ניתן לבדוק", fg=T.TEXT_SECONDARY
            )
            return
        self.cancel_secret_result_label.configure(text="🎙️ מקליט... אמור/אמרי את הביטוי עכשיו", fg=T.LINK)
        threading.Thread(target=self._run_voice_test, args=(phrase, "cancel_secret"), daemon=True).start()

    def _run_voice_test(self, expected_phrase, which):
        matched, recognized, error = voice_trigger_module.test_phrase_recognition(expected_phrase)
        self.root.after(0, self._on_voice_test_result, which, matched, recognized, error)

    def _on_voice_test_result(self, which, matched, recognized, error):
        labels = {
            "voice_word": self.voice_word_result_label,
            "silent_phrase": self.silent_phrase_result_label,
            "cancel_secret": self.cancel_secret_result_label,
        }
        label = labels[which]
        if error:
            label.configure(text=f"⚠️ שגיאה בגישה למיקרופון: {error}", fg=T.RED)
            return
        if matched:
            label.configure(text=f'✅ זוהה בהצלחה: "{recognized}"', fg=T.GREEN)
            if which == "voice_word":
                self._voice_word_confirmed = True
            elif which == "silent_phrase":
                self._silent_phrase_confirmed = True
            else:
                self._cancel_secret_confirmed = True
        else:
            shown = recognized if recognized else "(לא זוהה דיבור בכלל)"
            label.configure(text=f'❌ לא זוהתה התאמה. נשמע: "{shown}" - אפשר לנסות שוב; הבדיקה אינה תנאי להרשמה', fg=T.RED)

    def _add_contact_row(self):
        if len(self.contact_rows) >= config.MAX_CONTACTS_PER_USER:
            return
        row_frame = tk.Frame(self.contacts_container, bg=T.CARD_BG_ALT, padx=12, pady=8)
        row_frame.pack(fill="x", pady=4)
        name_var = tk.StringVar()
        account_var = tk.StringVar()
        role_var = tk.StringVar(value="family")
        T.field(row_frame, "שם:", name_var)
        T.field(row_frame, "שם משתמש LifeGuard:", account_var, justify="left")
        T.label(row_frame, "סוג קשר:", 11, T.TEXT_SECONDARY, anchor="e").pack(fill="x", pady=(8, 3))
        T.Segmented(row_frame, [("family", "משפחה / חבר"), ("volunteer", "מתנדב/ת")], role_var).pack(fill="x")
        self.contact_rows.append({"frame": row_frame, "name": name_var, "account": account_var, "role": role_var})

    def _do_register(self):
        username = self.reg_username_var.get().strip()
        password = self.reg_password_var.get()
        password_confirm = self.reg_password_confirm_var.get()
        if password != password_confirm:
            self.register_error_label.configure(text="❗ אימות הסיסמה אינו תואם")
            return

        contacts = []
        for row in self.contact_rows:
            name = row["name"].get().strip()
            account = row["account"].get().strip()
            if not name or not account:
                continue
            contacts.append({"name": name, "account": account, "role": row["role"].get()})

        voice_word = self.reg_voice_word_var.get().strip()
        silent_phrase = self.reg_silent_phrase_var.get().strip()
        cancel_secret = self.reg_cancel_secret_var.get().strip()
        duress_phrase = self.reg_duress_phrase_var.get().strip()

        if not self.tos_accepted_var.get():
            self.register_error_label.configure(text="❗ יש לאשר את תנאי השימוש לפני ההרשמה")
            return

        phone = self.reg_phone_var.get().strip()
        if phone and len(re.sub(r"\D", "", phone)) < 8:
            self.register_error_label.configure(text="❗ מספר הטלפון לא תקין (אפשר להשאיר ריק)")
            return
        invite_code = re.sub(r"[^A-Za-z0-9]", "", self.reg_invite_code_var.get()).upper()
        if invite_code and len(invite_code) != 12:
            self.register_error_label.configure(text="❗ קוד ההזמנה צריך להכיל 12 תווים (אפשר להשאיר ריק)")
            return

        success, message = auth_module.register_user(
            username, password, contacts,
            voice_secret_word=voice_word,
            silent_alarm_phrase=silent_phrase,
            secret_cancel_phrase=cancel_secret,
            terms_accepted=self.tos_accepted_var.get(),
            duress_phrase=duress_phrase,
            phone=phone,
        )

        if success:
            try:
                import worship_pref
                choice = next(k for k, v in worship_pref.OPTIONS.items() if v == self.reg_worship_var.get())
                worship_pref.save(username.strip().lower(), choice)
            except Exception:  # noqa: BLE001 - העדפה אופציונלית; כשל לא מבטל הרשמה
                pass
            if invite_code:
                # ימומש מול השרת מיד אחרי החיבור הראשון (מעגל הביטחון -> אישור). לא נחשב "מחובר" עד אז.
                try:
                    import incident_store
                    incident_store.set_setting(username.strip().lower(), "pending_invite_code", invite_code)
                except Exception:
                    pass
            self.register_error_label.configure(text="")
            self.container.destroy()
            self._onboarding = OnboardingWindow(
                self.root, username, has_silent_alarm=True,
                on_done=lambda: self.on_success(username, password)
            )
        else:
            self.register_error_label.configure(text=f"❌ {message}")


class OnboardingWindow:
    """
    מסך הסבר חד-פעמי שמוצג מיד אחרי הרשמה מוצלחת - עובר על כל פונקציה באפליקציה
    ומסביר מה היא עושה, לפני שהמשתמש נכנס למסך הראשי בפעם הראשונה.
    """

    _SECTIONS = [
        ("🚨 כפתור SOS", "מתחיל הערכת סיכון קצרה (רעש+מילים), ולפי התוצאה - ספירה לאחור עם "
         "אפשרות ביטול (סיכון נמוך), או הפעלה מיידית ללא ביטול (סיכון בינוני/גבוה)."),
        ("🆘 כפתור PANIC", "מדלג לגמרי על הערכת הסיכון והספירה - הפעלת SOS מיידית. השתמש/י "
         "בו כשאת/ה בטוח/ה שזה מצב אמיתי ורוצה תגובה הכי מהירה."),
        ("🔑 סיסמת החשבון", "אותה סיסמה משמשת להתחברות וגם לביטול אזעקה או מעקב שקט. אין קוד ביטול נוסף."),
        ("🤫 מילת קוד למצוקה שקטה", "אמירתה מפעילה מעקב ודיווח לאנשי הקשר בלי סירנה ובלי סימן גלוי על המסך."),
        ("🛑 מילת קוד לביטול קולי", "אמירתה מפסיקה מצוקה שקטה או אזעקה רועשת ומעדכנת את אנשי הקשר."),
        ("🕶️ מילת קוד כפייה", "ביטוי אופציונלי שנראה כמו ביטול, אך ממשיך דיווח שקט. יש להגדיר ולבדוק אותו מראש."),
        ("🚨 מילת קוד לאזעקה רועשת", "אמירתה מפעילה מיד SOS מלא, סירנה ודיווח לאנשי הקשר."),
        
        ("📢 מצב הרתעה קולית", "משמיע אזהרה חוזרת בעברית/אנגלית/ערבית שמזהירה שהמצב מתועד - "
         "בלי להפעיל סירנה/הקלטה/דיווח. יש גם הפעלה עצמאית מהמסך הראשי."),
        ("🎚️ מד כיול חי", "מציג רעש סביבתי אמיתי מהמיקרופון בזמן אמת - כלי לכייל את הרגישות "
         "לפני שסומכים על המערכת בשטח."),
        ("🗺️ מפה וניווט", "בזמן אירוע, מוצא תחנת משטרה/בי\"ח קרובה ומחשב מסלול הליכה אליה."),
        ("📷 צילום אוטומטי", "בזמן אירוע, מצלם כשמזוהות פנים ברורות או כשנראית סביבה - לא "
         "מצלם בחושך/כשהמצלמה מכוסה (למשל טלפון בכיס)."),
        ("🧪 בדוק שליחה לאנשי קשר", "שולח הודעת בדיקה אמיתית (לא אירוע!) לכל אנשי הקשר, "
         "בכל הערוצים המוגדרים - כדי לוודא שהשידור באמת עובד לפני חירום אמיתי."),
    ]

    def __init__(self, root, username, has_silent_alarm, on_done):
        self.root = root
        self.on_done = on_done
        self.container = tk.Frame(root, bg=T.BG)
        self.container.pack(fill="both", expand=True)

        head = tk.Frame(self.container, bg=T.NAVY)
        head.pack(fill="x")
        tk.Label(head, text="🛡️ ברוך/ה הבא/ה!", font=T.F(20, "bold"), fg=T.ON_NAVY, bg=T.NAVY).pack(pady=(18, 2))
        tk.Label(head, text="לפני שממשיכים - אלה פקודות החירום והדרך לבטל אותן:", font=T.F(11),
                 fg=T.ON_NAVY_MUTED, bg=T.NAVY, wraplength=520).pack(fill="x", padx=16, pady=(0, 16))

        # הכפתור תמיד גלוי מתחת לרשימה, גם בטקסט גדול
        done = T.primary_button(self.container, "✅ הבנתי, המשך לאפליקציה", self._finish, size=13)
        done.pack(side="bottom", fill="x", padx=20, pady=14)
        outer, scroll_frame = T.scrollable(self.container, bg=T.BG)
        outer.pack(fill="both", expand=True, padx=(8, 18), pady=(12, 0))
        outer.bind_all_keys(root)
        done.after(100, lambda: done.winfo_exists() and done.focus_set())

        sections = list(self._SECTIONS)
        if not has_silent_alarm:
            sections = [s for s in sections if "מצוקה שקט" not in s[0]]

        for title, desc in sections:
            c, row = T.card(scroll_frame, padding=12)
            c.pack(fill="x", pady=(0, 4))
            T.label(row, title, 12, T.TEXT, bold=True, anchor="e").pack(fill="x")
            T.label(row, desc, 11, T.TEXT_SECONDARY, anchor="e", wraplength=460).pack(fill="x", pady=(3, 0))

    def _finish(self):
        self.container.destroy()
        self.on_done()
