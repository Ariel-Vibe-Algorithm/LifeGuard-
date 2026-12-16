"""Build docs/index.html from selection.json and test_results.json:  python model/build_page.py"""
import json
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
sel = json.loads((HERE / "selection.json").read_text(encoding="utf-8"))
res = json.loads((HERE / "test_results.json").read_text(encoding="utf-8"))
assert (sel["chosen"], sel["best_model"]) == ("rule_either_year", "gradient_boosting"), "choice changed: rewrite the text"
T, CV, S = res["table"], sel["train_cv"], res["sample_scores"]
R, G, B = T["rule_either_year"], T["gradient_boosting"], T["always_no"]
SG = res["sample_scores_model"]
assert (R["FN"], R["FP"], G["FN"], G["FP"], S["FN"], S["FP"], SG["FN"], SG["FP"], T["random_forest"]["FN"], T["random_forest"]["FP"]) == (0, 5, 1, 8, 0, 3, 0, 3, 1, 4), "results changed: rewrite the text"
NAMES = {"always_no": "Baseline: תמיד „לא מסוכן”", "rule_2024": "כלל: יחס 2 ומעלה ב־2024",
         "rule_either_year": "הכלל שלנו: יחס 2 ומעלה ב־2023 או ב־2024", "logistic": "מודל 1: רגרסיה לוגיסטית",
         "random_forest": "מודל 2: יער אקראי", "gradient_boosting": "מודל 3: Gradient boosting"}


def pct(v):
    return "–" if v is None else f"{v:.1%}"


def squares(s):
    return (f'<span class="sq" role="img" aria-label="נתפסו {s["TP"]}, פוספסו {s["FN"]}, התראות שווא {s["FP"]}">'
            + "<i class=hit></i>" * s["TP"] + "<i class=miss></i>" * s["FN"] + "<b></b>" + "<i class=false></i>" * s["FP"] + "</span>")


picture = "".join(f'<div class="row"><strong>{n}</strong>{squares(s)}<span>{t}</span></div>' for n, s, t in [
    ("תמיד „לא מסוכן”", B, f"צודק ב־{pct(B['accuracy'])} מהאזורים, ולא מוצא אף אזור מסוכן"),
    ("Gradient boosting", G, f"נתפסו {G['TP']} מתוך 18, ו־{G['FP']} התראות שווא"),
    ("הכלל שלנו", R, f"נתפסו {R['TP']} מתוך 18, ו־{R['FP']} התראות שווא")])
table = "".join(
    f'<tr{" class=pick" if k == sel["chosen"] else ""}><th scope=row>{NAMES[k]}</th><td>{s["FN"]}</td><td>{s["FP"]}</td>'
    f'<td>{pct(s["recall"])}</td><td>{pct(s["precision"])}</td><td>{pct(s["accuracy"])}</td><td>{CV[k]["f2"]:.3f}</td></tr>'
    for k, s in T.items())


def word(v):
    return "<b class=d>מסוכן</b>" if v else "לא מסוכן"


def verdict(r):
    return "נכון" if r["pred"] == r["high_risk_2025"] else "<b class=f>התראת שווא</b>" if r["pred"] else "<b class=f>פספוס</b>"


rows = "".join(
    f'<tr{" class=bad" if r["pred"] != r["high_risk_2025"] else ""}><td>{i}</td><td>{escape(r["city"])}</td><td>{escape(r["area_name"])}</td>'
    f'<td>{r["ratio_2023"]:.2f}</td><td>{r["ratio_2024"]:.2f}</td><td>{r["ratio_2025"]:.2f}</td><td>{word(r["high_risk_2025"])}</td>'
    f'<td>{word(r["pred"])}</td><td>{word(r["pred_model"])}</td><td>{verdict(r)}</td></tr>' for i, r in enumerate(res["sample"], 1))

page = f"""<!DOCTYPE html>
<html lang="he" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LifeGuard: בחירת מודל</title>
<link href="https://fonts.googleapis.com/css2?family=Heebo:wght@400;500;700&display=swap" rel="stylesheet">
<style>
:root{{color-scheme:light;--ink:#10223a;--sky:#8fd0f2;--hit:#10223a;--or:#b84300;--line:#c9d5df;--soft:#e8f4fb}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:#fff;color:var(--ink);font:17px/1.6 Heebo,Arial,sans-serif}}
header,section{{padding:clamp(28px,4vw,56px) max(5vw,16px)}}header{{background:var(--sky)}}
header>*,section>*{{max-width:1120px;margin-inline:auto}}
h1{{font-size:clamp(32px,5vw,50px);line-height:1.1;margin-block:0 16px;text-wrap:balance}}h2{{font-size:28px;line-height:1.2;margin-block:0 14px}}
li{{max-width:75ch}}header>p,section>p,section>ul{{margin-inline:auto;max-width:1120px}}section+section{{border-top:1px solid var(--line)}}
.pic{{background:#fff;padding:20px;margin-top:28px}}.row{{display:grid;grid-template-columns:150px 1fr 270px;gap:16px;align-items:center;padding-block:14px}}
.row+.row{{border-top:1px solid var(--line)}}.sq{{display:flex;flex-wrap:wrap;gap:3px}}.sq i,.key i{{width:17px;height:17px;display:inline-block;border:2px solid var(--hit)}}
.sq b{{width:8px}}#sample td:nth-last-child(-n+4),#sample td:nth-child(2){{white-space:nowrap}}i.hit{{background:var(--hit)}}.sq i.false,.key i.false{{background:#ff7a1a;border-color:#ff7a1a}}.key{{font-size:14px;margin:12px 0 0}}.key i{{vertical-align:-4px;margin-inline:14px 5px}}.key i:first-child{{margin-inline-start:0}}
.wrap{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:15px;font-variant-numeric:tabular-nums}}
th,td{{text-align:start;padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:top}}thead th{{border-bottom:2px solid var(--ink)}}tbody th{{font-weight:500}}
.pick{{background:var(--sky)}}.pick th,.pick td{{font-weight:700}}.bad{{background:#fff0e6}}.f{{color:var(--or)}}.soft{{background:var(--soft)}}.note{{font-size:15px}}
@media(max-width:800px){{.row{{grid-template-columns:1fr;gap:6px}}#models table{{min-width:640px}}#sample table{{min-width:860px}}}}
</style></head><body>
<header><h1>הכלל הפשוט ניצח את שלושת המודלים</h1>
<p>השאלה: אילו אזורים יהיו מסוכנים ב־2025, לפי נתוני 2023–2024 בלבד? „מסוכן” = שיעור התיקים לתושב הוא לפחות פי 2 מהחציון של אותה עיר. בדקנו על {res['n']} אזורים שהמודלים לא ראו באימון, ו־{res['positives']} מהם היו מסוכנים.</p>
<div class="pic">{picture}<p class="key"><i class="hit"></i>אזור מסוכן שנתפס <i></i>אזור מסוכן שפוספס <i class="false"></i>התראת שווא</p></div></header>

<section id="models"><h2>1. שלושה מודלים מול ה־baseline והכלל</h2>
<p>שתי הטעויות: <strong>פספוס</strong> הוא אזור מסוכן שסומן כלא מסוכן. <strong>התראת שווא</strong> היא אזור לא מסוכן שסומן כמסוכן.</p>
<div class="wrap" tabindex="0"><table><thead><tr><th>שיטה</th><th>פספוסים</th><th>התראות שווא</th><th>Recall</th><th>Precision</th><th>Accuracy</th><th>F2 באימון</th></tr></thead><tbody>{table}</tbody></table></div>
<p class="note">כל העמודות מחושבות על ה־test, חוץ מהאחרונה: F2 חושב על {416} אזורי האימון, ולפיו בחרנו.</p></section>

<section class="soft"><h2>2. מה בחרנו, ולמה</h2>
<p><strong>בחרנו בכלל: אזור מסומן כמסוכן אם היחס שלו היה 2 ומעלה ב־2023 או ב־2024.</strong></p>
<ul><li><strong>לא בחרנו לפי accuracy.</strong> מי שאומר תמיד „לא מסוכן” מקבל {pct(B['accuracy'])} ולא עוזר לאף אחד. בחרנו לפי F2, שנותן ל־recall משקל גדול יותר אבל עדיין מעניש על התראות שווא.</li>
<li><strong>הבחירה נעשתה על האימון בלבד,</strong> לפני שהרצנו את המודלים על ה־test. הכלל קיבל {CV['rule_either_year']['f2']:.3f}, והמודל הטוב ביותר, gradient boosting, קיבל {CV['gradient_boosting']['f2']:.3f}. הפער קטן, אבל הכלל גם פשוט יותר להסבר.</li>
<li><strong>למה המודלים לא ניצחו?</strong> היחס בשנים הקודמות כבר מכיל כמעט את כל המידע. ב־test, ‏gradient boosting הוסיף חמש התראות שווא שאין לכלל, כולן באזורים עם יחס של 1.7 עד 2 ב־2024, ממש מתחת לסף.</li></ul></section>

<section id="sample"><h2>3. 30 שורות אקראיות מה־test</h2>
<p>ההגרלה אקראית לגמרי, עם seed קבוע ({0}). המספרים הם היחס לחציון העיר. התוצאה בעמודה האחרונה היא של הכלל שבחרנו.</p>
<div class="wrap" tabindex="0"><table><thead><tr><th>#</th><th>עיר</th><th>אזור</th><th>2023</th><th>2024</th><th>2025</th><th>מה היה</th><th>הכלל אמר</th><th>Gradient boosting אמר</th><th>תוצאה</th></tr></thead><tbody>{rows}</tbody></table></div></section>

<section class="soft"><h2>4. ה־30 מול כל ה־test</h2>
<p><strong>ב־30 השורות הכלל צדק ב־{pct(S['accuracy'])}, ובכל ה־test ב־{pct(R['accuracy'])}.</strong> הכלל לא השתנה, רק המדגם.</p>
<ul><li>בכל ה־test יש {R['FP']} התראות שווא, ו־{S['FP']} מהן נפלו במקרה בתוך ה־30. במדגם כזה היינו מצפים לאחת או שתיים.</li>
<li>ב־30 שורות, כל טעות אחת שווה 3.3 נקודות. בכל ה־test היא שווה 0.9. לכן המספר על כל ה־test אמין יותר.</li>
<li>ב־30 השורות היו {S['TP'] + S['FN']} אזורים מסוכנים, והכלל תפס את כולם. גם gradient boosting תפס את כולם עם {SG['FP']} התראות שווא, כך שמ־30 שורות לבדן אי אפשר היה לדעת מי עדיף.</li></ul></section>

<section><h2>מה המספרים לא מוכיחים</h2>
<ul><li><strong>recall של 100% לא אומר שהכלל מושלם.</strong> יש ב־test רק 18 אזורים מסוכנים. 18 מתוך 18 מתאים גם לכלל שתופס בפועל כ־82% (רווח סמך של 95%).</li>
<li><strong>ההפרש קטן.</strong> מול היער האקראי, הכלל תפס אזור מסוכן אחד יותר ונתן התראת שווא אחת יותר. על test בגודל כזה, הפרש של אזור אחד יכול להיות מקרי.</li>
<li><strong>לכלל יש יתרון קטן לא הוגן.</strong> ניסחנו אותו ב־2.12 אחרי שראינו את תוצאות 2025 של כל 530 האזורים, כולל אזורי ה־test. לכן המספרים שלו קצת אופטימיים. המבחן הנקי יהיה נתוני 2026.</li>
<li><strong>הנתונים הם תיקי משטרה ביחס למספר התושבים.</strong> באזורי מסחר ותעשייה יש הרבה מבקרים ומעט תושבים, ולכן היחס שם גבוה. זה לא מדד לסיכון אישי של מי שעובר ברחוב.</li></ul>
<p class="note">הקוד: <code>model/compare_models.py</code>. הנתונים: <code>dashboard/data/cleaned.csv</code>.</p></section>
</body></html>
"""
out = HERE.parent / "docs" / "index.html"
out.parent.mkdir(exist_ok=True)
out.write_text(page, encoding="utf-8", newline="\n")
print("written:", out)
