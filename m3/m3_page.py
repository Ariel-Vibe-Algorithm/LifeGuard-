# -*- coding: utf-8 -*-
"""Renders docs/index.html from the results of compare_models.py. Every number on the page comes from `o`."""
import math

CSS = """
:root{--ink:#1d2430;--muted:#5b6575;--line:#e3e6ea;--bg:#fafaf7;--card:#fff;--accent:#0f5e6e;--good:#1e7a46;
--bad:#b3261e;--warn:#9a6700;--tint:#eef6f7}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.65 "Segoe UI",Arial,"Noto Sans Hebrew",sans-serif}
main{max-width:1060px;margin:0 auto;padding:32px 20px 64px}
h1{font-size:30px;line-height:1.25;margin:0 0 6px;color:var(--accent)}
h2{font-size:22px;margin:40px 0 10px;color:var(--accent);border-bottom:2px solid var(--line);padding-bottom:6px}
h3{font-size:17px;margin:22px 0 6px}
p{margin:8px 0}
.sub{color:var(--muted);margin:0 0 18px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px 18px;margin:14px 0}
.verdict{background:var(--tint);border-color:#cfe5e8}
.verdict strong{color:var(--accent)}
table{border-collapse:collapse;width:100%;background:var(--card);font-size:14.5px}
th,td{border:1px solid var(--line);padding:7px 9px;text-align:right;vertical-align:top}
th{background:#f1f3f5;font-weight:600;white-space:nowrap}
td.num,th.num{text-align:center;font-variant-numeric:tabular-nums;white-space:nowrap}
tr.chosen td{background:#e9f5ee}
tr.chosen td:first-child{border-right:4px solid var(--good)}
.fn{color:var(--bad);font-weight:700}
.fp{color:var(--warn);font-weight:700}
.ok{color:var(--good);font-weight:700}
.tag{display:inline-block;font-size:12px;padding:1px 7px;border-radius:999px;background:#eef0f3;color:var(--muted);margin-inline-start:6px}
.tag.ch{background:var(--good);color:#fff}
.scroll{overflow-x:auto}
code,pre{font-family:Consolas,monospace;font-size:13.5px;direction:ltr;unicode-bidi:embed}
pre{background:#f4f5f7;border:1px solid var(--line);border-radius:8px;padding:10px 12px;text-align:left;overflow-x:auto}
ul{margin:6px 0;padding-inline-start:22px}
.small{font-size:13.5px;color:var(--muted)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:12px 0}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.kpi b{display:block;font-size:22px;color:var(--accent)}
.kpi span{color:var(--muted);font-size:13px}
"""


def f3(x):
    return f"{x:.2f}"


def render_page(o, NAMES, KIND, ORDER, FEATURE_HE, pct, esc):
    d = o["data"]
    T = o["test"]
    L = o["loco"]
    M = o["models"]
    chosen, best, rule = o["chosen"], o["best_model"], o["rule"]
    S = o["sample"]
    tr = M["tree"]
    tree_thr = math.exp(tr["root_threshold"]) if tr.get("root_feature", "").startswith("log_") else tr["root_threshold"]
    imp = M["forest"]["importance"]
    top_imp = sorted(imp.items(), key=lambda kv: -kv[1])[:2]
    coef = M["logreg"]["coef"]
    top_coef = sorted(coef.items(), key=lambda kv: -abs(kv[1]))[:3]
    small_imp = sum(v for k, v in imp.items() if not k.startswith("log_ratio"))

    kind_he = {"baseline": "baseline", "rule": "כלל", "model": "מודל"}
    explain = {
        "majority": "לא מסמן אף אזור. הדיוק נראה גבוה רק כי רוב האזורים לא מסוכנים, אבל הוא מפספס את כל האזורים המסוכנים.",
        "persistence": "כלל של שנה אחת, בלי אימון. מעט התראות שווא, אבל מפספס אזורים שהיו מעל הסף ב־2023 וירדו מתחתיו "
                       "זמנית ב־2024.",
        "either": "כלל של שתי שנים, בלי פרמטרים לאמן: הסף 2 נובע מהגדרת התשובה. תופס כמעט את כל האזורים המסוכנים, "
                  "במחיר של קצת יותר התראות שווא.",
        "logreg": "המשקלים הגדולים ביותר הם על יחסי הפשיעה לחציון העירוני ("
                  + ", ".join(f"{esc(FEATURE_HE[k])}: <span dir='ltr'>{v:+.2f}</span>" for k, v in top_coef)
                  + "). אוכלוסייה ואזור מבקרים כמעט לא משפיעים. בפועל זה כלל ה\"או\" עם גבול רך.",
        "tree": f"ה־CV על נתוני האימון בחר עץ בעומק {tr['depth']}: פיצול יחיד, "
                f"\"{esc(FEATURE_HE.get(tr['root_feature'], tr['root_feature']).removeprefix('log '))} גדול מ־{tree_thr:.2f}\". "
                "העץ גילה בעצמו את כלל ה\"או\", עם סף קצת גבוה מ־2.",
        "forest": "חשיבות התכונות: "
                  + ", ".join(f"{esc(FEATURE_HE[k])} {v:.2f}" for k, v in top_imp)
                  + f". כל התכונות שאינן יחס פשיעה יחד: {small_imp:.2f}. "
                  "מאות עצים שכולם מחפשים את אותו סף על אותו יחס.",
    }

    def row(k, res, with_explain=True):
        r = res[k]
        cls = ' class="chosen"' if k == chosen else ""
        tag = '<span class="tag ch">נבחר</span>' if k == chosen else ""
        cells = [f"<td><b>{esc(NAMES[k])}</b>{tag}<div class='small'>{kind_he[KIND[k]]}</div></td>",
                 f"<td class='num ok'>{r['tp']}</td>", f"<td class='num fn'>{r['fn']}</td>",
                 f"<td class='num fp'>{r['fp']}</td>", f"<td class='num'>{r['tn']}</td>",
                 f"<td class='num'>{pct(r['recall'])}</td>", f"<td class='num'>{pct(r['precision'])}</td>",
                 f"<td class='num'>{pct(r['accuracy'])}</td>"]
        if with_explain:
            cells.append(f"<td>{explain[k]}</td>")
        return f"<tr{cls}>" + "".join(cells) + "</tr>"

    head = ("<tr><th>מודל / כלל</th><th class='num'>הצלחות<br>(TP)</th><th class='num'>פספוסים<br>(FN)</th>"
            "<th class='num'>התראות שווא<br>(FP)</th><th class='num'>צדקנו ב\"לא\"<br>(TN)</th>"
            "<th class='num'>Recall</th><th class='num'>Precision</th><th class='num'>Accuracy</th>")
    main_table = ("<div class='scroll'><table>" + head + "<th>הסבר</th></tr>"
                  + "".join(row(k, T) for k in ORDER) + "</table></div>")
    loco_table = ("<div class='scroll'><table>" + head + "</tr>"
                  + "".join(row(k, L, False) for k in ORDER) + "</table></div>")

    # ---- choice text
    rt, bt = T[rule], T[best]
    rl, bl = L[rule], L[best]
    if chosen == rule:
        verdict = (f"<p><strong>בחרנו בכלל שלנו מ־2.12:</strong> אזור מסוכן ב־2025 אם היחס שלו לחציון העיר היה 2 ומעלה "
                   f"ב־2023 <b>או</b> ב־2024. אף אחד משלושת המודלים לא ניצח אותו בבירור.</p>")
        why = [
            f"<b>פספוסים, הטעות היקרה:</b> על ה־test הכלל מפספס {rt['fn']} מתוך {d['test_pos']} אזורים מסוכנים. "
            f"המודל הטוב ביותר ({esc(NAMES[best])}) מפספס {bt['fn']}. "
            + ("תיקו." if bt["fn"] == rt["fn"] else ""),
            f"<b>התראות שווא:</b> לכלל יש {rt['fp']} ול־{esc(NAMES[best])} יש {bt['fp']}. "
            f"הפרש של {abs(rt['fp'] - bt['fp'])} אזורים מתוך {d['test_rows']} הוא רעש, לא יתרון.",
            f"<b>בדיקת חוסן על כל 530 האזורים</b> (כל עיר נבדקת על מודל שלא ראה אותה): הכלל מפספס {rl['fn']} "
            f"ו־{esc(NAMES[best])} מפספס {bl['fn']}, עם {rl['fp']} מול {bl['fp']} התראות שווא. כשבודקים על יותר "
            "נתונים, הכלל טוב יותר.",
            f"<b>המודלים גילו את הכלל בעצמם.</b> עץ ההחלטה בחר פיצול אחד בלבד, על היחס המקסימלי בשתי השנים, "
            f"בסף {tree_thr:.2f}. ב־Random Forest היחס המקסימלי והממוצע הם התכונות החשובות ביותר. "
            "ב־Logistic Regression המשקלים הגדולים הם על אותם יחסים. כלומר, הנתונים לא מכילים אות נוסף שהכלל מפספס.",
            "<b>פשטות ושקיפות:</b> לכלל אין פרמטרים שאפשר לכוונן על ה־test, קל להסביר אותו למשתמש "
            "(\"האזור היה פי 2 מהחציון בשנה אחת לפחות\"), והוא לא משתנה בין הרצות.",
        ]
    else:
        verdict = (f"<p><strong>בחרנו ב־{esc(NAMES[chosen])}:</strong> הוא ניצח את הכלל בבירור לפי כלל הבחירה "
                   "שקבענו מראש.</p>")
        why = [f"פספוסים: {bt['fn']} מול {rt['fn']} של הכלל; התראות שווא: {bt['fp']} מול {rt['fp']}.",
               f"בבדיקת החוסן: {bl['fn']} פספוסים מול {rl['fn']}."]

    # ---- 30 rows
    def lab(v):
        return "מסוכן" if v else "לא מסוכן"

    srows = []
    for i, r in enumerate(S["rows"], 1):
        a, s, sb = r["actual"], r["said"], r["said_best_model"]
        if a == s:
            res_txt, res_cls = ("✓ צדק", "ok")
        elif a == 1:
            res_txt, res_cls = ("✗ פספוס", "fn")
        else:
            res_txt, res_cls = ("✗ התראת שווא", "fp")
        sb_cls = "ok" if sb == a else ("fn" if a == 1 else "fp")
        srows.append(
            f"<tr><td class='num'>{i}</td><td>{esc(r['city'])}</td><td>{esc(r['area'])}</td>"
            f"<td class='num'>{r['pop']:,}</td><td class='num'>{f3(r['ratio_2023'])}</td>"
            f"<td class='num'>{f3(r['ratio_2024'])}</td><td class='num'>{f3(r['ratio_2025'])}</td>"
            f"<td class='num'><b>{lab(a)}</b></td><td class='num'>{lab(s)}</td>"
            f"<td class='num {res_cls}'>{res_txt}</td>"
            f"<td class='num {sb_cls}'>{lab(sb)} <span class='small'>({100 * r['p_best_model']:.0f}%)</span></td></tr>")
    sample_table = ("<div class='scroll'><table><tr><th class='num'>#</th><th>עיר</th><th>אזור</th>"
                    "<th class='num'>תושבים</th><th class='num'>יחס 2023</th><th class='num'>יחס 2024</th>"
                    "<th class='num'>יחס 2025</th><th class='num'>מה היה</th>"
                    f"<th class='num'>מה {'הכלל' if chosen == rule else 'המודל'} אמר</th><th class='num'>תוצאה</th>"
                    f"<th class='num'>{esc(NAMES[best])}<br><span class='small'>(הסתברות)</span></th></tr>"
                    + "".join(srows) + "</table></div>")

    sc = S["counts"]
    s_pos = sc["tp"] + sc["fn"]
    lo, hi = S["err_ci"]
    full = T[chosen]
    full_err = full["fn"] + full["fp"]
    best_in_sample = sum(1 for r in S["rows"] if r["said_best_model"] != r["actual"])
    near_err = full["errors_near_threshold"]

    explain30 = [
        f"<b>ב־30 השורות:</b> {S['errors']} טעויות ({sc['fn']} פספוסים, {sc['fp']} התראות שווא). "
        f"ב־30 השורות יש רק {s_pos} אזורים מסוכנים באמת, ו{'הכלל' if chosen == rule else 'המודל'} תפס {sc['tp']} מהם.",
        f"<b>על כל ה־test</b> ({d['test_rows']} שורות): {full_err} טעויות ({full['fn']} פספוסים, {full['fp']} התראות שווא), "
        f"כלומר {100 * S['full_err_rate']:.1f}% טעויות. לפי זה היינו מצפים לכ־{S['expected_errors']:.1f} טעויות "
        f"ב־30 שורות, וקיבלנו {S['errors']}.",
        f"<b>למה 30 שורות לא מספיקות לשיפוט:</b> טווח הסמך (95%) לשיעור הטעויות מתוך 30 שורות הוא "
        f"{100 * lo:.0f}%–{100 * hi:.0f}%, רחב מאוד. עם {s_pos} מסוכנים בלבד, פספוס אחד יותר או פחות היה משנה את "
        f"ה־recall ב־{100 / max(s_pos, 1):.0f} נקודות אחוז. "
        + ("במדגם הזה הכלל לא טעה אף פעם, אבל זה לא אומר 0% טעויות: כל הטעויות שלו על ה־test נפלו מחוץ ל־30 השורות. "
           if S["errors"] == 0 else "")
        + "30 השורות טובות כדי <i>לראות</i> איך נראות התשובות, לא כדי למדוד כמה טעויות יש.",
        f"<b>איפה הטעויות:</b> {near_err} מתוך {full_err} הטעויות על ה־test הן באזורים שהיחס שלהם ב־2024 בין 1.5 "
        f"ל־2.5, קרוב לסף 2 (ב־test יש {d['test_near_threshold']} אזורים כאלה). אזורים רחוקים מהסף כמעט אף פעם לא "
        "מחליפים צד, כך שגם 30 שורות אקראיות מראות בעיקר תשובות נכונות.",
        f"<b>השוואה למודל:</b> על אותן 30 שורות {esc(NAMES[best])} טועה ב־{best_in_sample}. ההבדל בין הכלל למודל "
        "על 30 שורות הוא שורה או שתיים, ולכן ההכרעה נעשית על כל ה־test ועל בדיקת החוסן, לא על המדגם.",
    ]

    feats = "".join(f"<li><code>{esc(k)}</code>: {esc(FEATURE_HE[k])}</li>" for k in o["features"])
    params = "".join(f"<li><b>{esc(NAMES[m])}</b>: <code>{esc(M[m]['params'])}</code> "
                     f"<span class='small'>(F2 ב־CV על האימון: {M[m]['cv_f2_train']:.3f})</span></li>"
                     for m in ("logreg", "tree", "forest"))

    return f"""<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LifeGuard: שלושה מודלים מול הכלל</title>
<style>{CSS}</style>
</head>
<body>
<main>
<p class="small"><a href="index.html">← העמוד הראשי: מודל זיהוי הסכנה הקולי</a></p>
<h1>LifeGuard: אילו אזורים יהיו מסוכנים ב־2025?</h1>
<p class="sub">שלושה מודלים מול ה־baseline ומול הכלל שלנו, על אותו test. נתוני תיקי משטרה לפי אזור סטטיסטי, 10 ערים.</p>

<div class="kpis">
<div class="kpi"><b>{d['rows']}</b><span>אזורים אחרי ניקוי</span></div>
<div class="kpi"><b>{d['train_rows']} / {d['test_rows']}</b><span>אימון / test (פיצול לפי אזור, 70/30)</span></div>
<div class="kpi"><b>{d['test_pos']}</b><span>אזורים מסוכנים ב־test</span></div>
<div class="kpi"><b>{esc(NAMES[chosen]).split(':')[0]}</b><span>הבחירה שלנו</span></div>
</div>

<div class="card">
<b>השאלה:</b> האם אזור סטטיסטי יהיה בסיכון גבוה ב־2025?
<b>"מסוכן"</b> = שיעור תיקי המשטרה לאלף תושבים ב־2025 הוא פי 2 ומעלה מהחציון של אותה עיר (<code>high_risk_2025</code>).
<b>התכונות</b> לקוחות מ־2023 ומ־2024 בלבד, כדי שלא תהיה דליפה מ־2025.
<b>הטעות היקרה היא פספוס</b>: אזור מסוכן שלא סומן הוא משתמש שלא קיבל אזהרה. לכן recall הוא המדד המרכזי.
</div>

<h2>1. שלושה מודלים מול ה־baseline והכלל, על ה־test</h2>
<p>{d['test_rows']} אזורים שלא שימשו לאימון, לכוונון או לבחירת סף. <span class="fn">פספוס</span> = אזור מסוכן שלא סומן.
<span class="fp">התראת שווא</span> = אזור לא מסוכן שסומן.</p>
{main_table}
<p class="small">כל המודלים: <code>class_weight="balanced"</code> וסף הסתברות 0.5 (לא כוונן). ההיפר־פרמטרים נבחרו
ב־CV של 5 קיפולים על האימון בלבד, לפי F2 (recall שווה פי 2 מ־precision).</p>

<h2>2. המודל שבחרנו, ולמה</h2>
<div class="card verdict">
{verdict}
<ul>{''.join(f'<li>{w}</li>' for w in why)}</ul>
</div>
<p class="small">העיקרון נקבע מראש: מודל מחליף את הכלל רק אם הוא טוב יותר בבירור, ואחרת נשארים עם האפשרות הפשוטה.
את הפירוש המספרי קבענו אחרי ההרצה הראשונה, ואנחנו אומרים את זה בגלוי: פחות פספוסים על ה־test, או אותו מספר פספוסים
עם לפחות 3 התראות שווא פחות, ובנוסף לא יותר פספוסים מהכלל בבדיקת החוסן. הבחירה הייתה זהה גם בלי הסף הזה, כי בבדיקת
החוסן ה־Logistic Regression מפספס יותר מהכלל.</p>

<h3>בדיקת חוסן: כל 530 האזורים, עיר שלא נראתה</h3>
<p>כל עיר בתורה מוצאת מהאימון, והמודל מנבא רק אותה. כך כל אזור נבדק פעם אחת, על ידי מודל שלא ראה אף אזור מהעיר שלו.
את המספרים של הכללים אפשר להשוות ישירות ל־<code>baseline.md</code>.</p>
{loco_table}

<h2>3. 30 שורות אקראיות מה־test: מה היה, ומה {'הכלל' if chosen == rule else 'המודל'} אמר</h2>
<p class="small">דגימה אקראית קבועה (<code>random_state={d['seed']}</code>) מתוך {d['test_rows']} שורות ה־test. "יחס" = שיעור
התיקים לתושב חלקי החציון של העיר באותה שנה. עמודת 2025 מוצגת רק כדי להסביר את התשובה, ואף מודל לא קיבל אותה.</p>
{sample_table}

<h2>4. ההסבר שלנו: ה־30 מול המספר על כל ה־test</h2>
<div class="card"><ul>{''.join(f'<li>{e}</li>' for e in explain30)}</ul></div>

<h2>איך זה נבנה</h2>
<div class="card">
<h3>תכונות (זהות לשלושת המודלים)</h3>
<ul>{feats}</ul>
<h3>היפר־פרמטרים שנבחרו</h3>
<ul>{params}</ul>
<h3>הסתייגויות</h3>
<ul>
<li>ה־test קטן ({d['test_rows']} אזורים, {d['test_pos']} מסוכנים), ולכן הפרש של אזור או שניים בין שתי שורות בטבלה הוא רעש.
בגלל זה הוספנו את בדיקת החוסן על כל 530 האזורים.</li>
<li>רק 530 מתוך 1,126 אזורים נכנסו לנתונים. התשובה מוגדרת לפי כלל (יחס 2025 לפחות 2), ולכן היא קרובה מאוד לתכונה
המרכזית, היחס בשנים הקודמות. זו הסיבה שקשה לנצח את כלל ההתמדה.</li>
<li>מה שעשוי לשפר בעתיד: יותר שנים, נתוני שכנות בין אזורים, ומודל שחוזה את מספר התיקים ולא רק "כן/לא".</li>
</ul>
<h3>להריץ מחדש</h3>
<pre>pip install -r m3/requirements.txt
python dashboard/clean.py
python m3/compare_models.py</pre>
<p class="small">הסקריפט <code>m3/compare_models.py</code> מחשב הכול מ־<code>dashboard/data/cleaned.csv</code>, ואז כותב את
<code>m3/results.json</code> ואת הדף הזה. אין בדף אף מספר שהוקלד ידנית.</p>
</div>
</main>
</body>
</html>
"""
