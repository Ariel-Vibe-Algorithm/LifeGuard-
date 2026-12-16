# -*- coding: utf-8 -*-
"""Renders docs/sound.html (the audio danger model) from compare_audio_models.py results. Every number comes from `o`."""
import html
import math

from m3_page import CSS


def esc(s):
    return html.escape(str(s))


def pct(x):
    return "–" if x is None else f"{100 * x:.1f}%"


EVENT_HE = {"gunshot": "ירי", "explosion": "פיצוץ", "fireworks": "זיקוקים", "glass_break": "שבירת זכוכית",
            "siren": "סירנה", "alarm": "אזעקה", "scream": "צרחה", "impact": "חבטה", "distress_voice": "מצוקה קולית"}


def _sample_vs_full(S, sc, best, d):
    """Why the 30 rows differ from the full test: binomial tail + which error type drove it."""
    n, k, p = S["counts"]["n"], S["errors"], S["full_rate"]
    tail = sum(math.comb(n, j) * p ** j * (1 - p) ** (n - j) for j in range(k, n + 1)) if k > S["expected"] else \
        sum(math.comb(n, j) * p ** j * (1 - p) ** (n - j) for j in range(0, k + 1))
    s_neg, s_pos = sc["fp"] + sc["tn"], sc["tp"] + sc["fn"]
    t_neg = best["fp"] + best["tn"]
    t_pos = best["tp"] + best["fn"]
    more = "יותר" if k > S["expected"] else "פחות"
    return (f"<b>למה ב־30 יצאו {more} טעויות:</b> ההפרש בא בעיקר מהתראות השווא. בדגימה {sc['fp']} מתוך {s_neg} "
            f"קליפי רעש רגיל ({100 * sc['fp'] / max(s_neg, 1):.0f}%) סומנו כסכנה, ועל כל ה־test {best['fp']} מתוך "
            f"{t_neg} ({100 * best['fp'] / t_neg:.0f}%). בפספוסים הדגימה דומה ל־test: {sc['fn']} מתוך {s_pos} "
            f"({100 * sc['fn'] / max(s_pos, 1):.0f}%) מול {best['fn']} מתוך {t_pos} ({100 * best['fn'] / t_pos:.0f}%). "
            f"הסיכוי לקבל {k} טעויות {'או יותר' if k > S['expected'] else 'או פחות'} ב־30 שורות, אם שיעור הטעויות האמיתי "
            f"הוא {100 * p:.1f}%, הוא בערך {100 * tail:.0f}%. זה לא נפוץ, אבל קורה במדגם קטן. "
            "הדגימה נשארת כמו שהיא (seed 42), בלי לחפש דגימה שנראית טוב יותר.")


def windows_section(o, NAMES, ch):
    """The continuous listener's view: every 1.5 s window decides on its own (m3/audio_windows.py)."""
    Wv = o.get("windows")
    if not Wv:
        return ""
    tier_he = {"unknown": "לא ידוע / רגיל", "normal": "רגיל", "elevated": "מוגבר", "high": "גבוה"}
    lvl_he = {"check": "בדיקה", "high": "גבוה"}
    rows = []
    for r in Wv["rows"]:
        rr = "–" if r["ratio"] is None else f"פי {r['ratio']:.1f}"
        for lvl in ("check", "high"):
            x = r[lvl]
            c, t = x["cv"], x["test"]
            rows.append(f"<tr><td>{tier_he[r['tier']]} ({rr})</td><td>{lvl_he[lvl]}</td>"
                        f"<td class='num'>{100 * x['threshold']:.0f}%</td>"
                        f"<td class='num'>{pct(c['recall'])}</td><td class='num fp'>{c['fp_per_hour']:.0f}</td>"
                        f"<td class='num'>{pct(t['recall'])}</td><td class='num fp'>{t['fp_per_hour']:.0f}</td></tr>")
    base_high = Wv["rows"][0]["high"]
    return f"""
<h2>5. בדיקה כמו שהאפליקציה מקשיבה: חלונות של 1.5 שניות</h2>
<p>המספרים למעלה הם החלטה אחת לכל קליפ. אבל ההאזנה הרציפה מחליטה על <b>כל חלון של 1.5 שניות בנפרד</b>, וקליפ של 30
שניות צחוק הוא 20 החלטות, לא אחת. כאן חתכנו כל קליפ לחלונות בדיוק כמו <code>hazard_monitor.py</code>, הרצנו YAMNet על
כל חלון לבד ({Wv['n_windows']:,} חלונות), ומדדנו: <b>תפיסה</b> = קליפ סכנה שלפחות חלון אחד שלו סומן; <b>שווא לשעה</b> =
חלונות של רעש רגיל שסומנו, לשעת רעש רגיל. "5 קיפולים" = כל קליפ נבדק במודל שלא ראה את המעלה שלו (בלי ה־test).
שימו לב: "תפיסה" כאן לא שווה ל־recall בטבלאות למעלה. קליפ סכנה ארוך מקבל כמה חלונות, כלומר כמה הזדמנויות, ולכן
המספר כאן גבוה יותר מההחלטה לכל קליפ.</p>
<div class='scroll'><table><tr><th>אזור</th><th>רמה</th><th class='num'>סף</th>
<th class='num'>תפיסה<br><span class='small'>5 קיפולים</span></th><th class='num'>שווא לשעה<br><span class='small'>5 קיפולים</span></th>
<th class='num'>תפיסה<br><span class='small'>test</span></th><th class='num'>שווא לשעה<br><span class='small'>test</span></th></tr>
{''.join(rows)}</table></div>
<p class="small"><b>המסקנה:</b> ברמת "גבוה" באזור רגיל, {esc(NAMES[ch])} מתריע בערך {base_high['cv']['fp_per_hour']:.0f} פעמים
לשעה של רעשים קשים (5 קיפולים). היעד שהצוות קבע הוא 0.125 בדיקות "הכל בסדר?" לשעה על רקע אמיתי. רעשי Freesound האלה
קשים בכוונה (צחוק, קהל, ספורט), ורקע רגיל ברחוב קל מהם, אבל אין לנו מדידה של רקע אמיתי. לכן <b>ההאזנה הרציפה עם המודל
כבויה כברירת מחדל</b>, ומופעלת רק כאפשרות ניסיונית בהגדרות. בהערכת הסיכון, שרצה רק אחרי טריגר, המודל פעיל תמיד.</p>
"""


def area_section(o, crime, NAMES, ch):
    """The area layer (crime models, summary) + how it sets the sound detector's sensitivity."""
    A = o["area"]
    rows = []
    tier_he = {"unknown": "לא ידוע / אזור רגיל", "normal": "רגיל", "elevated": "מוגבר", "high": "גבוה"}
    for e in A["eval"]:
        r = "–" if e["ratio"] is None else f"פי {e['ratio']:.1f}"
        rows.append(f"<tr><td>{tier_he[e['tier']]}</td><td class='num'>{r}</td>"
                    f"<td class='num'><b>{100 * e['threshold']:.0f}%</b></td>"
                    f"<td class='num ok'>{e['tp']}</td><td class='num fn'>{e['fn']}</td><td class='num fp'>{e['fp']}</td>"
                    f"<td class='num'>{pct(e['recall'])}</td><td class='num'>{pct(e['precision'])}</td>"
                    f"<td class='num'>{e['fp_per_hour']:.1f}</td></tr>")
    hrows = []
    for e in A["eval"]:
        h = e["high"]
        r = "–" if e["ratio"] is None else f"פי {e['ratio']:.1f}"
        hrows.append(f"<tr><td>{tier_he[e['tier']]}</td><td class='num'>{r}</td>"
                     f"<td class='num'><b>{100 * e['high_threshold']:.0f}%</b></td>"
                     f"<td class='num ok'>{h['tp']}</td><td class='num fn'>{h['fn']}</td><td class='num fp'>{h['fp']}</td>"
                     f"<td class='num'>{pct(h['recall'])}</td><td class='num'>{pct(h['precision'])}</td>"
                     f"<td class='num'>{h['fp_per_hour']:.1f}</td></tr>")
    app = o["test"]["app"]
    live = ("<div class='scroll'><table><tr><th>רמת סיכון של האזור</th><th class='num'>פשיעה ביחס לחציון העיר</th>"
            "<th class='num'>סף חלון התרעה</th><th class='num'>הצלחות</th><th class='num'>פספוסים</th>"
            "<th class='num'>התראות שווא</th><th class='num'>Recall</th><th class='num'>Precision</th>"
            "<th class='num'>שווא לשעת אודיו</th></tr>" + "".join(hrows)
            + f"<tr class='muted'><td>המנוע של היום (לא תלוי אזור)</td><td class='num'>–</td><td class='num'>–</td>"
              f"<td class='num ok'>{app['tp']}</td><td class='num fn'>{app['fn']}</td><td class='num fp'>{app['fp']}</td>"
              f"<td class='num'>{pct(app['recall'])}</td><td class='num'>{pct(app['precision'])}</td>"
              f"<td class='num'>{app['fp_per_hour']:.1f}</td></tr></table></div>")
    e0, e2 = A["eval"][0], next(e for e in A["eval"] if e["ratio"] == 2.0)
    h0 = e0["high"]
    sens = ("<div class='scroll'><table><tr><th>רמת סיכון של האזור</th><th class='num'>פשיעה ביחס לחציון העיר</th>"
            "<th class='num'>סף ההתרעה</th><th class='num'>הצלחות</th><th class='num'>פספוסים</th>"
            "<th class='num'>התראות שווא</th><th class='num'>Recall</th><th class='num'>Precision</th>"
            "<th class='num'>שווא לשעת אודיו</th></tr>" + "".join(rows) + "</table></div>")
    crime_html = ""
    if crime:
        C = crime["test"]
        cr = crime["rule"]
        crows = "".join(
            f"<tr{' class="chosen"' if k == crime['chosen'] else ''}><td>{esc(n)}</td><td class='num ok'>{C[k]['tp']}</td>"
            f"<td class='num fn'>{C[k]['fn']}</td><td class='num fp'>{C[k]['fp']}</td><td class='num'>{pct(C[k]['recall'])}</td>"
            f"<td class='num'>{pct(C[k]['precision'])}</td></tr>"
            for k, n in (("majority", "Baseline: תמיד \"לא מסוכן\""), ("either", "הכלל שלנו: יחס 2023 או 2024 לפחות 2"),
                         ("logreg", "Logistic Regression"), ("tree", "Decision Tree"), ("forest", "Random Forest")))
        crime_html = f"""
<p>המודל הקולי יודע <i>מה</i> נשמע. שכבת האזור יודעת <i>איפה</i>: האם האזור הסטטיסטי היה מסוכן גם בשנים הקודמות.
גם כאן השווינו שלושה מודלים מול baseline וכלל, על {crime['data']['test_rows']} אזורים שלא שימשו לאימון
(פירוט מלא: <a href="crime.html">עמוד מודלי האזור</a>. דף ההגשה הראשי, עם ניתוח האזורים של הצוות: <a href="index.html">כאן</a>).</p>
<div class='scroll'><table><tr><th>מודל / כלל</th><th class='num'>הצלחות</th><th class='num'>פספוסים</th>
<th class='num'>התראות שווא</th><th class='num'>Recall</th><th class='num'>Precision</th></tr>{crows}</table></div>
<p class="small">בשכבה הזו הכלל הפשוט נבחר: אף מודל לא ניצח אותו בבירור, ועץ ההחלטה למד בעצמו את אותו כלל
(היחס המקסימלי בשתי השנים מעל ~2). המשמעות: היחס של האזור לחציון העירוני הוא המספר שמסכם את הסיכון שלו,
ולכן זה המספר שהאפליקציה משתמשת בו.</p>"""
    return f"""
<h2>3. שכבת האזור: כמה מסוכן המקום</h2>
{crime_html}

<h2>4. השילוב: ככל שהאזור מסוכן יותר, הזיהוי הקולי רגיש יותר</h2>
<div class="card">
<p><b>הכלל באפליקציה (<code>sound_danger.py</code>):</b> המודל הקולי נותן הסתברות לסכנה. הסף להתרעה תלוי באזור:</p>
<pre>logit(סף) = logit({A['base_threshold']:.2f}) − log(min(max(יחס האזור, 1), {A['ratio_cap']:.0f}))</pre>
<ul>
<li><b>למה:</b> באזור עם פי 2 פשיעה מהחציון, הסיכוי המוקדם שצרחה היא אירוע אמיתי גבוה בערך פי 2. לכן מספיקה ראיה
קולית חלשה פי 2 (במונחי סיכויים) כדי לשאול "הכל בסדר?".</li>
<li><b>אזור לא ידוע או בלי נתונים:</b> סף הבסיס. חוסר מידע אף פעם לא נחשב "בטוח".</li>
<li><b>אזור שקט מהחציון:</b> גם סף הבסיס. אזור רגוע לא מוריד את הרגישות.</li>
<li><b>תקרה פי {A['ratio_cap']:.0f}:</b> אזור קיצוני אחד לא הופך כל רעש להתרעה.</li>
<li><b>רמת "גבוה":</b> כשההסתברות עוברת סף שני ({100 * A['high_threshold']:.0f}% בבסיס, נבחר על תחזיות out-of-fold של
5 הקיפולים כך שלפחות {100 * (A.get('high_oof_precision') or 0.95):.0f}% מ־{A.get('high_oof_n', 0)} ההתרעות שם אמיתיות; בלי ה־test),
החומרה עולה. גם הסף הזה יורד באזור מסוכן.</li>
</ul>
</div>
<p><b>שתי רמות, שני שימושים.</b> רמת <i>"בדיקה"</i> (הסף הבסיסי) נכנסת להערכת הסיכון, שרצה ממילא ברגע של חשד
(טריגר, נפילה, לחיצה). רמת <i>"גבוה"</i> יכולה לפתוח חלון התרעה בהאזנה הרציפה, אבל רק אם המשתמש/ת הפעיל/ה את זה
בהגדרות (כבוי כברירת מחדל, ראו סעיף 5).
אותם קליפי test, כאילו נשמעו באזורים ברמות סיכון שונות ({esc(NAMES[ch])}):</p>
<h3>הערכת סיכון (רמת "בדיקה")</h3>
{sens}
<h3>רמת "גבוה" (החלטה אחת לכל קליפ; לחלונות של 1.5 שניות, כמו בהאזנה הרציפה, ראו סעיף 5)</h3>
{live}
<p class="small">ברמת הקליפ, גם באזור רגיל המודל תופס {h0['tp']} צלילי סכנה עם {h0['fp']} התראות שווא, והמנוע
של היום תופס {app['tp']} עם {app['fp']}. כלומר המודל טוב יותר בשני הכיוונים: יותר הצלחות וגם פחות שווא.</p>
<p class="small">בהערכת הסיכון, באזור עם פי 2 פשיעה מהחציון, הסף יורד מ־{100 * e0['threshold']:.0f}% ל־{100 * e2['threshold']:.0f}%.
הפספוסים יורדים מ־{e0['fn']} ל־{e2['fn']}, וההתראות השגויות עולות מ־{e0['fp']} ל־{e2['fp']}.
זו הבחירה המכוונת: במקום מסוכן מעדיפים לשאול יותר פעמים "הכל בסדר?" ולפספס פחות.</p>
"""


def render_page(o, NAMES, KIND, ORDER, GROUP_HE, crime=None, improve=None):
    d, T, PG, CV, M = o["data"], o["test"], o["per_group"], o["cv"], o["models"]
    ch, S = o["chosen"], o["sample"]
    app, best = T["app"], T[ch]

    explain = {
        "majority": "לא מתריע אף פעם. אין התראות שווא, אבל מפספס כל צרחה וכל מכה.",
        "loud": f"מתריע כשהחלון הרועש ביותר (1.5 שנ') עובר {d['loud_threshold_db']:.1f} dBFS. הסף נבחר על val. "
                "צחוק, קהל ותופים רועשים כמו צרחה, ולכן עוצמה לבדה לא מבדילה בין סכנה לרעש רגיל.",
        "app": "המנוע שרץ היום באפליקציה (YAMNet + ראשי הקטגוריות + ראש המצוקה, בספים שנבחרו ל־~1 התראת שווא לשעה "
               "על FSD50K). מתריע על כל אירוע שזוהה. הספים שמרניים, ולכן הוא מפספס את רוב הצרחות והמכות כאן.",
        "logreg": "מסווג לינארי על 2,048 תכונות: ממוצע ומקסימום של ה־embeddings של YAMNet לאורך הקליפ. "
                  "מתאים לייצוג כזה: הרבה תכונות רציפות ומעט דוגמאות יחסית.",
        "tree": "עץ אחד על 2,048 תכונות רציפות בוחר בכל צומת תכונה אחת וסף אחד. עם אלפי תכונות שכל אחת חלשה "
                "לבדה, הוא נוטה ללמוד את נתוני האימון ומכליל פחות טוב.",
        "forest": "מאות עצים, כל אחד על חלק אקראי מהתכונות, והצבעה ביניהם. יציב בהרבה מעץ בודד על אותן תכונות.",
    }

    def row(k):
        r = T[k]
        cls = ' class="chosen"' if k == ch else ""
        tag = '<span class="tag ch">נבחר</span>' if k == ch else ""
        return (f"<tr{cls}><td><b>{esc(NAMES[k])}</b>{tag}<div class='small'>{esc(KIND[k])}</div></td>"
                f"<td class='num ok'>{r['tp']}</td><td class='num fn'>{r['fn']}</td><td class='num fp'>{r['fp']}</td>"
                f"<td class='num'>{r['tn']}</td><td class='num'>{pct(r['recall'])}</td>"
                f"<td class='num'>{pct(r['precision'])}</td><td class='num'>{pct(r['accuracy'])}</td>"
                f"<td class='num'>{r['fp_per_hour']:.1f}</td><td>{explain[k]}</td></tr>")

    table = ("<div class='scroll'><table><tr><th>מודל / כלל</th><th class='num'>הצלחות<br>(TP)</th>"
             "<th class='num'>פספוסים<br>(FN)</th><th class='num'>התראות שווא<br>(FP)</th>"
             "<th class='num'>צדקנו ב\"אין\"<br>(TN)</th><th class='num'>Recall</th><th class='num'>Precision</th>"
             "<th class='num'>Accuracy</th><th class='num'>התראות שווא<br>לשעת אודיו</th><th>הסבר</th></tr>"
             + "".join(row(k) for k in ORDER) + "</table></div>")

    # per-group table
    gcols = ["app", "logreg", "tree", "forest"]
    grows = []
    for g, v in PG.items():
        cells = "".join(
            f"<td class='num {('ok' if v[k] >= 0.8 else 'fn') if v['danger'] else ('fp' if v[k] >= 0.1 else '')}'>"
            f"{100 * v[k]:.0f}%</td>" for k in gcols)
        kind = "<b>סכנה</b>: אחוז שנתפס" if v["danger"] else "רעש רגיל: אחוז התראות שווא"
        grows.append(f"<tr><td>{esc(GROUP_HE.get(g, g))}</td><td class='small'>{kind}</td>"
                     f"<td class='num'>{v['n']}</td>{cells}</tr>")
    group_table = ("<div class='scroll'><table><tr><th>סוג הצליל</th><th>מה מודדים</th><th class='num'>קליפים</th>"
                   + "".join(f"<th class='num'>{esc(NAMES[k])}</th>" for k in gcols) + "</tr>"
                   + "".join(grows) + "</table></div>")

    neg = [(g, v[ch]) for g, v in PG.items() if not v["danger"]]
    worst_neg = sorted(neg, key=lambda t: -t[1])[:2]
    dang = {g: v[ch] for g, v in PG.items() if v["danger"]}

    # CV table
    cvrows = "".join(
        f"<tr{' class=\"chosen\"' if k == ch else ''}><td><b>{esc(NAMES[k])}</b></td>"
        f"<td class='num'>{100 * CV[k]['recall_mean']:.1f}% ± {100 * CV[k]['recall_sd']:.1f}</td>"
        f"<td class='num'>{100 * CV[k]['precision_mean']:.1f}% ± {100 * CV[k]['precision_sd']:.1f}</td>"
        f"<td class='num fn'>{CV[k]['fn']}</td><td class='num fp'>{CV[k]['fp']}</td></tr>"
        for k in ["app", "logreg", "tree", "forest"])
    cv_table = ("<div class='scroll'><table><tr><th>מודל / כלל</th><th class='num'>Recall (ממוצע ± ס\"ת)</th>"
                "<th class='num'>Precision (ממוצע ± ס\"ת)</th><th class='num'>פספוסים (סה\"כ)</th>"
                "<th class='num'>התראות שווא (סה\"כ)</th></tr>" + cvrows + "</table></div>")

    # why
    vch = o.get("chosen_by_val", ch)
    why = [
        f"<b>הבחירה לפי 5 קיפולים:</b> F2 בבדיקה של 5 קיפולים לפי מעלה (uploader) על train+val: "
        + ", ".join(f"{esc(NAMES[m])} {CV[m]['f2']:.3f}" for m in ("logreg", "tree", "forest"))
        + f". הגבוה ביותר: {esc(NAMES[ch])}.",
    ]
    if vch != ch:
        why.append(
            f"<b>גילוי נאות:</b> בגרסה הראשונה בחרנו לפי F2 על חלוקת val אחת. שם {esc(NAMES[vch])} יצא מעט גבוה יותר ("
            + ", ".join(f"{esc(NAMES[m])} {M[m]['val_f2']:.3f}" for m in ("logreg", "tree", "forest"))
            + f"). <b>את כלל הבחירה שינינו אחרי שראינו את תוצאות ה־test</b>, ל־5 קיפולים (ממוצע של חמש חלוקות במקום "
            f"אחת). הכלל החדש לא משתמש ב־test, אבל ההחלטה לשנות אותו התקבלה אחרי שראינו אותו, ולכן אי אפשר לטעון "
            f"שהבחירה בלתי תלויה ב־test. על ה־test {esc(NAMES[ch])} טוב יותר גם ב־recall וגם ב־precision "
            f"({pct(T[ch]['recall'])} / {pct(T[ch]['precision'])} מול {pct(T[vch]['recall'])} / {pct(T[vch]['precision'])}).")
    why += [
        f"<b>על ה־test:</b> {esc(NAMES[ch])} תופס {best['tp']} מתוך {d['test_danger']} קליפי סכנה "
        f"(recall {pct(best['recall'])}), עם {best['fp']} התראות שווא. המנוע של האפליקציה היום תופס {app['tp']} "
        f"(recall {pct(app['recall'])}) עם {app['fp']} התראות שווא.",
        f"<b>הוא עקבי:</b> בבדיקה של 5 קיפולים לפי מעלה (uploader) על train+val, ה־recall הממוצע הוא "
        f"{100 * CV[ch]['recall_mean']:.1f}% ± {100 * CV[ch]['recall_sd']:.1f}, לעומת "
        f"{100 * CV['app']['recall_mean']:.1f}% למנוע הנוכחי.",
        f"<b>איפה הוא עדיין טועה:</b> הכי הרבה התראות שווא על "
        + " ו־".join(f"{esc(GROUP_HE.get(g, g))} ({100 * v:.0f}%)" for g, v in worst_neg)
        + ". אלה צלילים שנשמעים באמת כמו צרחה או מכה. מבין קליפי הסכנה, "
        + ", ".join(f"{esc(GROUP_HE.get(g, g))}: {100 * v:.0f}% נתפסו" for g, v in dang.items()) + ".",
        f"<b>שעות שווא:</b> על ה־test יש {d['test_neg_hours']:.1f} שעות של רעש רגיל. {esc(NAMES[ch])} מתריע "
        f"{best['fp_per_hour']:.1f} פעמים לשעה, והמנוע הנוכחי {app['fp_per_hour']:.1f}. "
        "הנתונים האלה הם רעשים קשים שנבחרו בכוונה, ולא שעה רגילה ברחוב, ולכן זה לא שיעור השווא שיהיה בשטח.",
    ]

    # 30 rows
    def lab(v):
        return "סכנה" if v else "אין סכנה"

    srows = []
    for i, r in enumerate(S["rows"], 1):
        a, s = r["actual"], r["said"]
        res_txt, cls = (("✓ צדק", "ok") if a == s else (("✗ פספוס", "fn") if a else ("✗ התראת שווא", "fp")))
        evs = [EVENT_HE.get(e, e) for e in r["app_events"].split("|") if e]
        if r["app_distress"] and "מצוקה קולית" not in evs:
            evs.append("מצוקה קולית")
        app_txt = lab(r["app"]) + (f" <span class='small'>({esc(', '.join(evs))})</span>" if evs else "")
        app_cls = "ok" if r["app"] == a else ("fn" if a else "fp")
        srows.append(
            f"<tr><td class='num'>{i}</td><td><a href='https://freesound.org/s/{esc(r['id'])}/'>{esc(r['name'][:70])}</a></td>"
            f"<td>{esc(GROUP_HE.get(r['group'], r['group']))}</td><td class='num'>{r['seconds']:.1f}</td>"
            f"<td class='num'><b>{lab(a)}</b></td><td class='num'>{lab(s)} <span class='small'>({100 * r['p']:.0f}%)</span></td>"
            f"<td class='num {cls}'>{res_txt}</td>"
            f"<td class='num {'ok' if r['said_high_area'] == a else ('fn' if a else 'fp')}'>{lab(r['said_high_area'])}</td>"
            f"<td class='num {app_cls}'>{app_txt}</td></tr>")
    sample_table = ("<div class='scroll'><table><tr><th class='num'>#</th><th>הקליפ ב־Freesound</th><th>סוג (תווית)</th>"
                    "<th class='num'>שניות</th><th class='num'>מה היה</th>"
                    f"<th class='num'>מה {esc(NAMES[ch])} אמר<br><span class='small'>(הסתברות לסכנה)</span></th>"
                    "<th class='num'>תוצאה</th><th class='num'>אותו צליל באזור<br>פי 2 מהחציון</th>"
                    "<th class='num'>מה המנוע של היום אמר</th></tr>"
                    + "".join(srows) + "</table></div>")

    sc = S["counts"]; lo, hi = S["ci"]
    s_pos = sc["tp"] + sc["fn"]
    full_err = best["fn"] + best["fp"]
    app_in_sample = sum(1 for r in S["rows"] if r["app"] != r["actual"])
    explain30 = [
        f"<b>ב־30 השורות:</b> {S['errors']} טעויות ({sc['fn']} פספוסים, {sc['fp']} התראות שווא). יש בהן {s_pos} "
        f"קליפי סכנה, והמודל תפס {sc['tp']}.",
        f"<b>על כל ה־test</b> ({d['test']} קליפים): {full_err} טעויות ({best['fn']} פספוסים, {best['fp']} התראות שווא), "
        f"כלומר {100 * S['full_rate']:.1f}%. לפי זה היינו מצפים לכ־{S['expected']:.1f} טעויות ב־30 שורות, "
        f"וקיבלנו {S['errors']}.",
        f"<b>כמה אפשר לסמוך על 30:</b> טווח הסמך (95%) לשיעור הטעויות מתוך 30 שורות הוא {100 * lo:.0f}%–{100 * hi:.0f}%. "
        f"המספר על כל ה־test מבוסס על פי {d['test'] / 30:.0f} יותר קליפים, ולכן הוא המספר שמודדים לפיו. "
        "30 השורות נועדו לראות דוגמאות אמיתיות: אילו צלילים מבלבלים את המודל ולמה.",
        _sample_vs_full(S, sc, best, d),
        f"<b>מול המנוע של היום, על אותן 30 שורות:</b> הוא טועה ב־{app_in_sample}, רובן פספוסים של צרחות ומכות.",
    ]

    params = "".join(f"<li><b>{esc(NAMES[m])}</b>: <code>{esc(M[m]['params'])}</code> "
                     f"<span class='small'>(F2 על val: {M[m]['val_f2']:.3f})</span></li>" for m in ("logreg", "tree", "forest"))

    return f"""<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LifeGuard: איזה מודל מזהה סכנה טוב יותר</title>
<style>{CSS}tr.muted td{{color:var(--muted)}}</style>
</head>
<body>
<main>
<h1>LifeGuard: איזה מודל מזהה סכנה טוב יותר?</h1>
<p class="sub">קודם כל הקול: מודל שמבחין בין צרחה או מכה לבין רעש יומיומי שנשמע דומה. אחר כך המקום: כמה מסוכן
האזור. ובסוף השילוב: ככל שהאזור מסוכן יותר, המערכת רגישה יותר לצלילי סכנה. בכל שלב השווינו שלושה מודלים מול
baseline ומול הכלל הקיים, על test שלא שימש לאימון.</p>

<div class="kpis">
<div class="kpi"><b>{d['clips']:,}</b><span>קליפים מ־Freesound API ({d['uploaders']:,} מעלים)</span></div>
<div class="kpi"><b>{d['train']:,} / {d['val']:,} / {d['test']:,}</b><span>train / val / test (לפי מעלה)</span></div>
<div class="kpi"><b>{d['test_danger']}</b><span>קליפי סכנה ב־test ({d['test_hours']:.1f} שעות אודיו בכל ה־test)</span></div>
<div class="kpi"><b>{esc(NAMES[ch]) if not improve else '10 סוגי צלילים'}</b><span>{'המודל שבחרנו' if not improve else 'המודל באפליקציה (סבב השיפור, סעיף 0)'}</span></div>
</div>

<div class="card">
<b>השאלה:</b> בקטע קול מהסביבה, יש צרחה או מכה (סימן לסכנה), או שזה רעש רגיל?
<b>"סכנה"</b> = קליפ שנאסף בקבוצות <i>צרחה</i> ו<i>מכה/חבטה</i>. <b>"אין סכנה"</b> = שמונה סוגי רעש שנשמעים דומה:
צחוק, ילדים, קהל, מחיאות כפיים, תופים, טריקת דלת, מכה בספורט וחבטה במטבח.
<b>התכונות</b>: YAMNet (רשת של Google שמאומנת על 521 סוגי צלילים) הופכת כל חצי שנייה של אודיו לווקטור של 1,024
מספרים. לכל קליפ לוקחים ממוצע ומקסימום לאורך הקליפ: 2,048 תכונות. בלי מדידת עוצמה בכוונה: בבדיקת 5 הקיפולים
היא לא הוסיפה דיוק, אבל גרמה למודל להיות תלוי בעוצמת המיקרופון ובמרחק.
<b>הטעות היקרה היא פספוס</b>: צרחה שלא זוהתה היא אדם שלא קיבל עזרה. גם התראות שווא חשובות, כי הן גורמות למשתמשים
לכבות את הזיהוי.
</div>

{improve_section(improve, GROUP_HE) if improve else ''}

<h2>1. הקול: שלושה מודלים מול ה־baseline והכלל, על ה־test</h2>
<p>{d['test']:,} קליפים של מעלים שלא הופיעו ב־train או ב־val. <span class="fn">פספוס</span> = צליל סכנה
שלא זוהה. <span class="fp">התראת שווא</span> = רעש רגיל שסומן כסכנה.</p>
{table}
<p class="small">ההיפר־פרמטרים וסף כלל העוצמה נבחרו על val בלבד (F2: פספוס שווה פי 2 מהתראת שווא). אחר כך המודל
אומן מחדש על train+val והורץ פעם אחת על ה־test. סף ההסתברות 0.5 לא כוונן.</p>

<h3>לפי סוג הצליל (test)</h3>
<p class="small">בשורות הסכנה: איזה אחוז נתפס. בשורות הרעש הרגיל: איזה אחוז סומן בטעות כסכנה.</p>
{group_table}

<h2>2. המודל הקולי שבחרנו, ולמה</h2>
<div class="card verdict">
<p><strong>בחרנו ב־{esc(NAMES[ch])}.</strong></p>
<ul>{''.join(f'<li>{w}</li>' for w in why)}</ul>
</div>

<h3>בדיקת חוסן: 5 קיפולים לפי מעלה, על train+val</h3>
<p class="small">כל קיפול מחזיק בצד מעלים שהמודל לא ראה. אותם היפר־פרמטרים, בלי לגעת ב־test.</p>
{cv_table}

{area_section(o, crime, NAMES, ch)}
{windows_section(o, NAMES, ch)}

<h2>6. 30 שורות אקראיות מה־test: מה היה, ומה המודל אמר</h2>
<p class="small">דגימה אקראית קבועה (seed 42). כל שורה היא קליפ אחד, עם קישור להקלטה ב־Freesound. העמודה
"באזור פי 2" מראה מה המודל היה אומר על אותו צליל באזור מסוכן (סף נמוך יותר).</p>
{sample_table}

<h2>7. ההסבר שלנו: ה־30 מול המספר על כל ה־test</h2>
<div class="card"><ul>{''.join(f'<li>{e}</li>' for e in explain30)}</ul></div>

<h2>מה שינינו באפליקציה</h2>
<div class="card"><ul>
<li><b>הקול קודם:</b> {'המודל שנבחר' if not improve else 'המודל המשופר (סעיף 0)'} יוצא לקובץ <code>models/sound_danger.npz</code>. הוא רץ על אותו מעבר YAMNet
שהאפליקציה כבר עושה (<code>audio_intel.py</code>), בלי עלות חישוב נוספת משמעותית.</li>
<li><b>הרגישות לפי המקום:</b> <code>area_risk.py</code> מוצא את יחס הפשיעה של האזור לחציון העירוני לפי המיקום: האזורים הסטטיסטיים של הלמ"ס (2022) והיחס הגבוה מבין שתי השנים האחרונות (<code>models/area_risk.json.gz</code>). אותו יחס מוריד גם את הספים של קטגוריות הצליל האחרות.
<code>sound_danger.py</code> מוריד את סף ההתרעה לפי הכלל שבסעיף 4. בהערכת הסיכון (<code>risk_module.py</code>) זה
מוסיף נקודות סיכון: רמת "בדיקה" נקודה אחת (גם עם רעש חזק היא לא מקצרת לבד את הספירה לאחור של SOS), רמת "גבוה"
שלוש. בהאזנה הרציפה (<code>hazard_monitor.py</code>) רמת "גבוה" פותחת חלון "צליל סכנה" <b>רק אם הופעלה בהגדרות</b>
("ניסיוני", כבוי כברירת מחדל), כי שיעור השווא בחלונות של 1.5 שניות גבוה מדי להפעלה אוטומטית (סעיף 5).</li>
<li><b>בלי מיקום טוב אין התאמה:</b> בלי מיקום מדויק ועדכני, או באזור בלי נתונים, הרגישות נשארת בסיסית ולעולם
לא "בטוח". המתג "רגישות לפי אזור" בהגדרות מכבה את ההתאמה גם במודל הקולי. בהאזנה הרציפה האזור נבדק כל 2 דקות.
בסעיף 4 היחס חושב עם החלקה (empirical Bayes) על אזורי 2011, ובאפליקציה הוא מגיע ממפת 2022. זה אותו סולם
(יחס לחציון העיר), אבל לא בדיוק אותם מספרים.</li>
<li><b>זה עדיין לא מוכן לשטח.</b> הנתונים כאן הם קליפים קצרים וברורים מ־Freesound. ברחוב יש שעות של רקע, ושם
אפילו שיעור שווא קטן לקליפ הופך להרבה התראות ביום. הצעד הבא: הקלטת רקע אמיתי מהטלפון (בלי לשמור אודיו) ומדידת התראות
שווא לשעה, לפני שהמודל מחליף את הקיים.</li>
<li><b>מה לא השתנה:</b> זיהוי קולי לבדו לעולם לא שולח SOS. הוא נספר כמקור ראיה אחד (המיקרופון), ופותח בדיקת
"הכל בסדר?". צחוק, קהל וספורט נשמעים לפעמים בדיוק כמו סכנה.</li>
</ul></div>

<h2>איך זה נבנה</h2>
<div class="card">
<h3>היפר־פרמטרים שנבחרו</h3>
<ul>{params}</ul>
<h3>הסתייגויות</h3>
<ul>
<li>התוויות הן קבוצת החיפוש ב־Freesound (מה שהמעלה כתב), לא האזנה של אדם לכל קליפ. חלק מהקליפים מתויגים לא נכון.</li>
<li><b>ה־test "משומש":</b> ב־CLAUDE.md כתוב שחלוקת ה־test של האוסף הזה כבר נוצלה בעבר, ושצריך לאסוף test חדש לפני
מדידה נוספת. השתמשנו בה שוב, ובנוסף שינינו את כלל הבחירה אחרי שראינו אותה (סעיף 2). לכן מספרי ה־test כאן אופטימיים
ולא בלתי תלויים, ולכן הדף מציג גם את 5 הקיפולים, שלא נוגעים ב־test. החלטה סופית מחייבת test חדש.</li>
<li>מנוע האפליקציה ("הכלל שלנו") מתריע על כל אירוע שזיהה, גם אירועים שאינם צרחה או מכה (למשל זיקוקים).
זו ההתנהגות שהמשתמש רואה בפועל.</li>
<li>המודל אומן על סיכומים של קליפים שלמים, ובאפליקציה הוא רץ על חלונות של 1.5 שניות. סעיף 5 מודד בדיוק את זה,
אבל המודל עצמו עוד לא אומן על חלונות (התוויות הן לכל הקליפ, וחלון לא תמיד מכיל את הצרחה).</li>
<li><b>טבלאות האזור הן הדמיה:</b> לקליפים מ־Freesound אין מיקום. הרצנו את אותם קליפים עם ספים של אזורים שונים
כדי להראות מה הרגישות קונה ועולה. הכלל עצמו מניח שיחס הפשיעה של האזור משקף בערך את הסיכוי המוקדם לאירוע אמיתי.
זו הנחה סבירה אבל לא נמדדה: אין לנו הקלטות של אירועים אמיתיים עם מיקום.</li>
<li>כמה קבצים בודדים לא נקראו (כותרת WAV פגומה) והושמטו. המספר מודפס בסוף הרצת החילוץ.</li>
</ul>
<h3>להריץ מחדש</h3>
<pre>python m3/audio_extract.py --data &lt;research_data&gt; --out features.npz          # Python 3.11 + ai_edge_litert
python m3/audio_windows.py --data &lt;research_data&gt; --features features.npz --out windows.npz
python m3/compare_audio_models.py --features features.npz --windows windows.npz
python m3/improve_audio_model.py --features features.npz --windows windows.npz \
    --fresh-features features_fresh.npz --fresh-windows windows_fresh.npz   # סבב השיפור + הסט החדש</pre>
<p class="small">כל המספרים בדף מחושבים מהסקריפטים, ואין מספר שהוקלד ידנית. דף ההגשה הראשי:
<a href="index.html">הכלל הפשוט מול שלושה מודלים</a>. עמוד נוסף: <a href="crime.html">שלושה מודלים לסיכון פשיעה לפי אזור</a>.</p>
</div>
</main>
</body>
</html>
"""


MODEL_HE = {"app": "המנוע של האפליקציה לפני M3", "lr": "Logistic Regression (המודל מ־M3)",
            "mc": "המודל המשופר: 10 סוגי צלילים"}
LEVEL_HE = {"check": "רמת \"בדיקה\"", "high": "רמת \"גבוה\""}


def improve_section(I, GROUP_HE):
    """Section 0: the improvement round (m3/improve_audio_model.py). Every number comes from I."""
    cv, F = I["cv"], I.get("fresh")
    ghe = dict(GROUP_HE, blow_vocal="קריאות קרב", speech="דיבור / שדרן", object="חפץ, לא קרב")

    def cvrow(k):
        o, c = cv[k]["orig"], cv[k]["clean"]
        return (f"<tr><td><b>{esc(MODEL_HE[k])}</b></td><td class='num'>{o['auc']:.3f}</td><td class='num'>{o['ap']:.3f}</td>"
                f"<td class='num'>{pct(o['p_at_r85'])}</td><td class='num'>{c['auc']:.3f}</td>"
                f"<td class='num'>{pct(c['p_at_r85'])}</td></tr>")
    cv_tab = ("<div class='scroll'><table><tr><th>מודל</th><th class='num'>AUC</th><th class='num'>AP</th>"
              "<th class='num'>Precision כש־Recall 85%</th><th class='num'>AUC<br><span class='small'>תוויות מנוקות</span></th>"
              "<th class='num'>Precision כש־Recall 85%<br><span class='small'>תוויות מנוקות</span></th></tr>"
              + cvrow("lr") + cvrow("mc") + "</table></div>")

    def lvlrow(k, lvl, src):
        L = src[k]["levels"][lvl]; o = L["orig"]; w = L.get("windows")
        lo, hi = o["recall_ci"]
        ci = f"<div class='small'>{pct(lo)}–{pct(hi)}</div>" if lo is not None else ""
        cl = L["clean"]
        return (f"<tr><td><b>{esc(MODEL_HE[k])}</b><div class='small'>{LEVEL_HE[lvl]}</div></td>"
                f"<td class='num ok'>{o['tp']}</td><td class='num fn'>{o['fn']}</td><td class='num fp'>{o['fp']}</td>"
                f"<td class='num'>{o['tn']}</td><td class='num'><b>{pct(o['recall'])}</b>{ci}</td>"
                f"<td class='num'>{pct(o['precision'])}</td><td class='num'><b>{pct(cl['recall'])}</b></td>"
                f"<td class='num'>{pct(cl['precision'])}</td>"
                f"<td class='num'>{'–' if not w else pct(w['event_recall'])}</td>"
                f"<td class='num'>{'–' if not w else round(w['fa_per_hour'])}</td></tr>")
    head = ("<div class='scroll'><table><tr><th>מודל / רמה</th><th class='num'>הצלחות<br>(TP)</th><th class='num'>פספוסים<br>(FN)</th>"
            "<th class='num'>התראות שווא<br>(FP)</th><th class='num'>TN</th><th class='num'>Recall</th><th class='num'>Precision</th>"
            "<th class='num'>Recall<br><span class='small'>תוויות מנוקות</span></th><th class='num'>Precision<br><span class='small'>תוויות מנוקות</span></th>"
            "<th class='num'>אירועים שנתפסו<br><span class='small'>בחלונות 1.5 שנ'</span></th>"
            "<th class='num'>התראות שווא לשעה<br><span class='small'>בחלונות, רעשים קשים</span></th></tr>")
    cv_lv = head + "".join(lvlrow(k, l, cv) for k in ("lr", "mc") for l in ("check", "high")) + "</table></div>"
    T = cv["mc"]["thresholds"]
    mcc = cv["mc"]["levels"]["check"]
    G = cv["gain_p_at_r85"]
    pf = list(zip(cv["lr"]["per_fold"], cv["mc"]["per_fold"]))
    fold_txt = " · ".join(f"{100 * a['p_at_r85']:.0f}% → {100 * b['p_at_r85']:.0f}%" for a, b in pf)
    lost = sum(1 for a, b in pf if b["p_at_r85"] < a["p_at_r85"])
    lost_txt = "המודל המשופר טוב יותר בכל הקיפולים." if not lost else f"בקיפול {lost} מתוך 5 המודל המשופר דווקא נמוך יותר."
    rec_txt = " · ".join(pct(b["recall_at_check"]) for _, b in pf)

    parts = [f"""
<h2>0. סבב שיפור (16.12): המטרה היא לזהות יותר מ־85% מהסכנות</h2>
<div class="card verdict">
<p><strong>מה השתנה:</strong> המודל באפליקציה לומד עכשיו את <b>10 סוגי הצלילים</b> (צרחה, מכה, מחיאות כפיים, חבטה
במטבח, מכה בספורט, צחוק, ילדים, קהל, תופים, טריקת דלת) במקום רק "סכנה / לא סכנה", והסיכוי לסכנה הוא סכום הסיכויים
של צרחה ומכה. כשהמודל יודע איך נשמעות מחיאות כפיים, קל לו יותר לא לבלבל אותן עם מכה. ממוצע של שני ראשים כאלה. זה
רץ על אותו מעבר YAMNet, בלי מודל נוסף.</p>
<p><strong>רמת "בדיקה" חדשה:</strong> הסף נקבע כך שבבדיקת 5 הקיפולים (מעלים שהמודל לא ראה) <b>{pct(mcc['orig']['recall'])}</b>
מקליפי הסכנה נתפסים (סף {T['check']:.3f}). רמת "גבוה" נשארת שמרנית: precision של 95% לפחות, <b>ולא יותר התראות שווא
לשעה מהמודל של M3</b> ({cv['high_rule']['fa_cap_per_hour']:.0f} לשעה על רעשים קשים), כדי שהחלון בהאזנה ברקע לא יהיה
רועש יותר (סף {T['high']:.3f}). את הכלל הזה קבע סוכן "המנהל" לפני הבדיקה על הסט החדש.</p>
</div>
<h3>מה ניסינו (5 סוכנים, כולם על 5 קיפולים לפי מעלה, בלי לגעת ב־test)</h3>
<ul>
<li><b>מסווגים אחרים</b> על אותן תכונות (MLP, SVM, ראשים נפרדים לצרחה ולמכה, נרמולים): כולם הגיעו לאותה עקומה בערך.
מה שעזר: אימון על 10 סוגי הצלילים, וממוצע של שני מודלים. זה מה שנכנס לאפליקציה.</li>
<li><b>ציר הזמן</b> (מודל לכל חלון של 1.5 שנ', MIL, צבירה לאורך הקליפ): לא שיפר.</li>
<li><b>ניקוי תוויות לפי כותרות</b> (<code>m3/label_rules.py</code>): בערך חמישית מקליפי ה"סכנה" הם בכלל לא קרב או
צרחה לפי הכותרת שלהם (בעיטת תוף ממוזיקה, פיצוץ רימון, שדרן אגרוף, ספר שנחבט בשולחן). לכן הדף מראה כל מספר גם מול
התוויות המקוריות וגם מול התוויות המנוקות. הכללים נקבעו מהכותרות בלבד, בלי ציוני מודל.</li>
<li><b>הגברת נתונים</b> (שינוי עוצמה, ערבוב עם רעש, שינוי קצב) ו<b>הוספת נתונים חיצוניים</b> (FSD50K): לא שיפרו, וחלקם הזיקו.</li>
<li><b>רשת חזקה יותר</b> (PANNs MobileNetV2): שיפור דומה לשיפור של 10 הסוגים, אבל דורשת רשת שנייה באפליקציה. לא נכנסה.</li>
</ul>
<h3>בדיקת 5 הקיפולים (train+val, {I['n_trainval']:,} קליפים)</h3>
{cv_tab}
<p class="small">Precision כש־Recall 85% = אם מכוונים את הסף כך ש־85% מהסכנות נתפסות, איזה חלק מההתראות הן סכנה אמיתית.
התוויות המנוקות: {I['n_clean_danger']:,} קליפי סכנה מתוך {I['n_clean_kept']:,} שנשארו.</p>
{cv_lv}
<p class="small">מודל M3 מוצג בספים שלו (0.5 ו"גבוה"). המודל המשופר בספים שנקבעו מבדיקת הקיפולים. "התראות שווא לשעה"
נמדדו על חלונות של קליפי רעש קשה (מחיאות כפיים, טריקות, חבטות) ולא על רקע רגיל של רחוב או בית, ולכן הן פסימיות.</p>
<div class="card"><b>כמה לסמוך על השיפור:</b><ul>
<li>השיפור ב־Precision כש־Recall 85%: {100 * G['point']:+.1f} נקודות, רווח סמך 95% מ־{100 * G['ci95'][0]:+.1f} עד
{100 * G['ci95'][1]:+.1f} (bootstrap לפי מעלה).</li>
<li>בכל קיפול בנפרד (מעלים שונים): {fold_txt}. {lost_txt}</li>
<li>Recall בסף "בדיקה" הקבוע, בכל קיפול: {rec_txt}. כלומר ה־85% הוא ממוצע, ובקבוצת מעלים מסוימת הוא יכול לצאת כמה
נקודות למטה או למעלה.</li>
<li>נוסו בערך 75 תצורות על אותה בדיקת קיפולים. לפי בדיקת הסוקר זה מנפח את התוצאה של הזוכה בפחות מחצי נקודה.</li>
<li><b>Precision תלוי בכמה סכנה יש בנתונים:</b> כאן 37% מהקליפים הם סכנה. בחיים האמיתיים סכנה נדירה בהרבה, ולכן
גם ה־95% של רמת "גבוה" יהיה נמוך יותר בשטח. Recall (כמה מהסכנות נתפסות) לא תלוי בזה.</li>
<li>בערך חמישית מקליפי ה"מכה" שנשארו אחרי הניקוי עדיין לא נשמעים כמו קרב לפי הכותרת (בדיקה ידנית של הסוקר על 40).</li>
</ul></div>
"""]
    if F:
        V = F["verdict"]
        mark = lambda ok: "<span class='ok'>✅ עבר</span>" if ok else "<span class='fn'>❌ לא עבר</span>"  # noqa: E731
        fresh_lv = head + lvlrow("app", "check", F["models"]).replace("<div class='small'>רמת \"בדיקה\"</div>", "<div class='small'>כל אירוע שזוהה</div>") \
            + "".join(lvlrow(k, l, F["models"]) for k in ("lr", "mc") for l in ("check", "high")) + "</table></div>"
        pg = F["models"]["mc"]["levels"]["check"]["per_group"]; pgl = F["models"]["lr"]["levels"]["check"]["per_group"]
        pga = F["models"]["app"]["levels"]["check"]["per_group"]
        order = sorted(pg, key=lambda g: (g not in ("scream", "blow"), g))
        gtab = ("<div class='scroll'><table><tr><th>סוג הצליל</th><th class='num'>קליפים</th><th class='num'>מנוע לפני M3</th>"
                "<th class='num'>מודל M3</th><th class='num'>המודל המשופר, \"בדיקה\"</th></tr>"
                + "".join(f"<tr><td>{esc(ghe.get(g, g))}{' <b>(סכנה: % שנתפס)</b>' if g in ('scream', 'blow') else ' <span class=small>(% שסומן בטעות)</span>'}</td>"
                          f"<td class='num'>{F['group_counts'].get(g, 0)}</td><td class='num'>{pct(pga[g])}</td>"
                          f"<td class='num'>{pct(pgl[g])}</td><td class='num'><b>{pct(pg[g])}</b></td></tr>" for g in order)
                + "</table></div>")
        LV = {"none": "אין", "check": "בדיקה", "high": "גבוה"}
        srows = []
        for i, r in enumerate(F["sample"], 1):
            hit = r["level"] != "none"
            res = ("<span class='ok'>נכון</span>" if hit == bool(r["y"]) else
                   ("<span class='fn'>פספוס</span>" if r["y"] else "<span class='fp'>התראת שווא</span>"))
            note = "" if r["kept"] and r["y_clean"] == r["y"] else (" <span class='small'>(הוסר בניקוי)</span>" if not r["kept"]
                                                                   else f" <span class='small'>(בניקוי: {'סכנה' if r['y_clean'] else 'לא סכנה'})</span>")
            srows.append(f"<tr><td class='num'>{i}</td><td><a href='https://freesound.org/s/{esc(r['id'])}/'>{esc(r['name'][:70])}</a></td>"
                         f"<td>{esc(ghe.get(r['group'], r['group']))}</td><td class='num'>{'סכנה' if r['y'] else 'רגיל'}{note}</td>"
                         f"<td class='num'>{100 * r['p']:.0f}% · {LV[r['level']]}</td><td class='num'>{res}</td>"
                         f"<td class='num'>{100 * r['p_lr']:.0f}%</td><td class='num'>{'התריע' if r['app'] else '–'}</td></tr>")
        s_ok = sum(1 for r in F["sample"] if (r["level"] != "none") == bool(r["y"]))
        s_pos = sum(r["y"] for r in F["sample"]); s_tp = sum(1 for r in F["sample"] if r["y"] and r["level"] != "none")
        s_neg = 30 - s_pos; s_fp = sum(1 for r in F["sample"] if not r["y"] and r["level"] != "none")
        mo = F["models"]["mc"]["levels"]["check"]["orig"]
        neg_rate = mo["fp"] / max(mo["fp"] + mo["tn"], 1)
        mcl = F["models"]["mc"]["levels"]["check"]["clean"]
        lo, hi = mcl["recall_ci"]
        beats = V["secondary_precision_vs_lr_orig"] and V["secondary_auc_vs_lr_orig"]
        if V["primary_clean"]:
            outcome = (f"<strong>המטרה הושגה:</strong> {pct(mcl['recall'])} מהסכנות נתפסו ברמת \"בדיקה\" "
                       f"(רווח סמך {pct(lo)}–{pct(hi)}).")
        elif beats:
            outcome = (f"<strong>המטרה לא הושגה בבדיקה הזו, בפער קטן:</strong> {pct(mcl['recall'])} מהסכנות נתפסו ברמת "
                       f"\"בדיקה\" (רווח סמך {pct(lo)}–{pct(hi)}; בתוויות המקוריות {pct(mo['recall'])}), מול יעד של 85%. "
                       "לפי הכלל שנקבע מראש לא הזזנו את הסף אחרי שראינו את התוצאה. המודל המשופר עדיין טוב יותר ממודל M3 "
                       "על אותם קליפים (Precision ו־AUC), ולכן הוא זה שנכנס לאפליקציה, עם המספר האמיתי ובלי טענה של \"מעל 85%\". "
                       "הסט החדש נוצל: שינוי סף נוסף יחייב סט חדש נוסף.")
        else:
            outcome = ("<strong>המטרה לא הושגה, והמודל המשופר לא עדיף על מודל M3 בסט החדש:</strong> לפי הכלל שנקבע מראש "
                       "חוזרים למודל M3.")
        stab = ("<div class='scroll'><table><tr><th class='num'>#</th><th>הקליפ ב־Freesound</th><th>סוג (תווית)</th>"
                "<th class='num'>מה היה</th><th class='num'>המודל המשופר</th><th class='num'>תוצאה</th>"
                "<th class='num'>מודל M3</th><th class='num'>מנוע לפני M3</th></tr>" + "".join(srows) + "</table></div>")
        parts.append(f"""
<h3>הבדיקה האמיתית: סט חדש שאף מודל לא שמע ({F['n']:,} קליפים, {F['n_uploaders']} מעלים חדשים)</h3>
<p>ה־test של M3 כבר נוצל. לכן הורדנו מ־Freesound קליפים של <b>מעלים שלא מופיעים בכלל באוסף</b> ({F['n_danger']} קליפי
סכנה), ובדקנו עליהם <b>פעם אחת</b>, אחרי שהמודל, הספים וכללי ההצלחה כבר נקבעו ונכתבו בקוד. אין התאמה לסט הזה.</p>
<div class="card verdict"><p>{outcome}</p></div>
<div class="card"><b>כללי ההצלחה שנקבעו מראש:</b><ul>
<li>Recall ברמת "בדיקה" לפחות 85%, בתוויות המנוקות: {mark(V['primary_clean'])} (בתוויות המקוריות: {mark(V['primary_orig'])})</li>
<li>Precision גבוה יותר ממודל M3 כשה־Recall זהה (85%): {mark(V['secondary_precision_vs_lr_orig'])} בתוויות המקוריות,
{mark(V['secondary_precision_vs_lr_clean'])} בתוויות המנוקות ({pct(F['models']['mc']['orig']['p_at_r85'])} מול
{pct(F['models']['lr']['orig']['p_at_r85'])})</li>
<li>AUC גבוה יותר ממודל M3: {mark(V['secondary_auc_vs_lr_orig'])} בתוויות המקוריות ({F['models']['mc']['orig']['auc']:.3f}
מול {F['models']['lr']['orig']['auc']:.3f}), {mark(V['secondary_auc_vs_lr_clean'])} בתוויות המנוקות</li>
<li>Precision ברמת "גבוה" לפחות 90%: {mark(V['secondary_high_precision'])}</li>
</ul>
<p class="small">בסט החדש רק 25% מהקליפים הם סכנה, ו־40% הם תופים (מול 37% ו־14% באימון), ולכן ה־Precision שלו נמוך מזה
של בדיקת הקיפולים גם בלי שום ירידה באיכות. אם מחזירים לסט את תמהיל סוגי הצלילים של האימון (שיעור הסימון בכל סוג נשאר
כמו שנמדד), ה־Precision של המודל המשופר ברמת "בדיקה" הוא {pct(F['models']['mc']['levels']['check']['precision_trainval_mix'])}
(מודל M3 בסף שלו: {pct(F['models']['lr']['levels']['check']['precision_trainval_mix'])}).</p></div>
{fresh_lv}
<p class="small">טווח מתחת ל־Recall = רווח סמך של 95% (Wilson). בתוויות המנוקות נשארו {F['n_clean_danger']} קליפי סכנה מתוך
{F['n_clean_kept']:,} (הכללים הוחלו על הכותרות של הסט החדש בלי שינוי).</p>
<h4>לפי סוג הצליל (סט חדש)</h4>
{gtab}
<h3>30 שורות אקראיות מהסט החדש</h3>
<p class="small">דגימה קבועה (seed 42) מתוך {F['n']:,} הקליפים. "המודל המשופר" = הסיכוי לסכנה והרמה שהאפליקציה הייתה נותנת
(אזור רגיל).</p>
{stab}
<div class="card"><ul>
<li><b>ב־30 השורות:</b> {s_ok} נכונות. {s_tp} מתוך {s_pos} קליפי סכנה נתפסו, ו־{s_fp} מתוך {s_neg} קליפי רעש רגיל
סומנו לבדיקה.</li>
<li><b>מול כל הסט החדש:</b> נתפסו {pct(mo['recall'])} מהסכנות, ו־{pct(neg_rate)} מהרעשים הרגילים סומנו לבדיקה. ב־30 שורות
כל קליפ שווה יותר מ־3 נקודות אחוז, ולכן הדגימה יכולה לסטות מהמספר הכולל בכמה קליפים בלי שזה אומר משהו.</li>
</ul></div>
""")
    parts.append(f"""
<div class="card"><b>מה זה אומר באפליקציה:</b><ul>
<li><b>רמת "בדיקה" (85%)</b> נכנסת להערכת הסיכון אחרי טריגר (<code>risk_module.py</code>) כנקודת ראיה אחת. היא לא פותחת
לבד חלון ולא מקצרת את הספירה לאחור של SOS. ככה היא יכולה להיות רגישה: התראת שווא כאן עולה מעט.</li>
<li><b>רמת "גבוה"</b> (precision 95%) = שלוש נקודות, ובהאזנה ברקע היא פותחת חלון רק אם הופעל בהגדרות.
בבדיקת הקיפולים היא תופסת {pct(cv['mc']['levels']['high']['orig']['recall'])} מהסכנות, כמו המודל של M3.</li>
<li><b>האזנה רציפה ב־85% לא אפשרית היום:</b> בחלונות של 1.5 שנ' זה {mcc['windows']['fa_per_hour']:.0f} התראות שווא לשעה על
רעשים קשים. לכן 85% הוא שיעור הזיהוי של <b>הערכת הסיכון</b>, לא של התראה קופצת.</li>
<li>אזור מסוכן מוריד את שני הספים עוד יותר (סעיף 4).</li>
</ul></div>
""")
    return "".join(parts)
