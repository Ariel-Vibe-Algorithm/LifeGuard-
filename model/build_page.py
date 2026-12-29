"""Build docs/index.html from selection.json and test_results.json:  python model/build_page.py"""
import csv
import gzip
import json
import re
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
sel = json.loads((HERE / "selection.json").read_text(encoding="utf-8"))
res = json.loads((HERE / "test_results.json").read_text(encoding="utf-8"))
assert (sel["chosen"], sel["best_model"]) == ("rule_either_year", "gradient_boosting"), "choice changed: rewrite the text"
AREA = json.loads((HERE.parent / "models" / "area_sensitivity.json").read_text(encoding="utf-8"))["categories"]
with open(HERE / "violence_v2" / "dataset" / "boundary_overlap.csv", encoding="utf-8") as fh:
    OVERLAP = [r["overlap"] for r in csv.DictReader(fh)]
N_ALL, N_OUT = len(OVERLAP), sum(1 for v in OVERLAP if v and float(v) < 0.5)      # areas whose 2011/2022 borders don't match
with gzip.open(HERE.parent / "models" / "area_risk.json.gz", "rt", encoding="utf-8") as fh:
    N_APP = len(json.load(fh)["areas"])
assert N_APP == N_ALL - N_OUT, "the app's areas changed: rewrite the text"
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


SHORT = {"always_no": "תמיד „לא מסוכן”", "rule_2024": "כלל של 2024 בלבד", "rule_either_year": "הכלל שלנו",
         "logistic": "רגרסיה לוגיסטית", "random_forest": "יער אקראי", "gradient_boosting": "Gradient boosting"}
ORDER = ["rule_either_year", "random_forest", "logistic", "gradient_boosting", "rule_2024", "always_no"]
assert [T[k]["FN"] for k in ORDER] == sorted(s["FN"] for s in T.values()), "order changed"


def misses(n):
    return "אין פספוסים" if n == 0 else "פספוס אחד" if n == 1 else f"{n} פספוסים"


picture = "".join(f'<div class="row{" win" if k == sel["chosen"] else ""}"><strong>{SHORT[k]}</strong>{squares(T[k])}'
                  f'<span>{misses(T[k]["FN"])}, {T[k]["FP"] or "אין"} התראות שווא</span></div>' for k in ORDER)
table = "".join(
    f'<tr{" class=pick" if k == sel["chosen"] else ""}><th scope=row>{NAMES[k]}</th><td>{s["FN"]}</td><td>{s["FP"]}</td>'
    f'<td>{pct(s["recall"])}</td><td>{pct(s["precision"])}</td><td>{pct(s["accuracy"])}</td><td>{CV[k]["f2"]:.3f}</td></tr>'
    for k, s in T.items())


# One sample row the chosen rule got wrong, explained in class (23.12): the first wrong row in the 30.
WRONG_I, W = next((i, r) for i, r in enumerate(res["sample"], 1) if r["pred"] != r["high_risk_2025"])
assert (WRONG_I, W["area_name"], W["pred"], W["pred_model"]) == (1, "הדר עליון (מערב)", 1, 1), "wrong row changed: rewrite the text"


def word(v):
    return "<b class=d>מסוכן</b>" if v else "לא מסוכן"


def verdict(r):
    return "נכון" if r["pred"] == r["high_risk_2025"] else "<b class=f>התראת שווא</b>" if r["pred"] else "<b class=f>פספוס</b>"


rows = "".join(
    f'<tr{" class=bad" if r["pred"] != r["high_risk_2025"] else ""}><td>{i}</td><td>{escape(r["city"])}</td><td>{escape(r["area_name"])}</td>'
    f'<td>{r["ratio_2023"]:.2f}</td><td>{r["ratio_2024"]:.2f}</td><td>{r["ratio_2025"]:.2f}</td><td>{word(r["high_risk_2025"])}</td>'
    f'<td>{word(r["pred"])}</td><td>{word(r["pred_model"])}</td><td>{verdict(r)}</td></tr>' for i, r in enumerate(res["sample"], 1))

# ---- The sound model (central model): M3 comparison on the uploader-disjoint test, m3/compare_audio_models.py
SND = json.loads((HERE.parent / "m3" / "audio_results.json").read_text(encoding="utf-8"))
ST, SS = SND["test"], SND["sample"]["counts"]
assert SND["chosen"] == "logreg" and (SS["tp"], SS["fn"], SS["fp"], SS["tn"]) == (8, 3, 9, 10), "sound results changed: rewrite the text"
SOUND_NAMES = {"majority": "Baseline: תמיד „אין סכנה”", "loud": "כלל עוצמה: חלון רועש מעל סף",
               "app": "הכלל שלנו: מנוע האפליקציה לפני M3", "logreg": "מודל 1: Logistic Regression",
               "tree": "מודל 2: עץ החלטה", "forest": "מודל 3: Random Forest"}
GROUP_HE = {"scream": "צרחה / צעקת מצוקה", "blow": "מכה / חבטה (אלימות)", "children": "ילדים משחקים",
            "clap": "מחיאות כפיים", "crowd_cheer": "קהל מריע", "door_slam": "טריקת דלת",
            "drums_music": "תופים / מוזיקה", "kitchen_thud": "חבטה במטבח", "laughter": "צחוק", "sports_hit": "מכה בספורט"}
sound_table = "".join(
    f'<tr{" class=pick" if k == SND["chosen"] else ""}><th scope=row>{SOUND_NAMES[k]}</th><td>{v["fn"]}</td><td>{v["fp"]}</td>'
    f'<td>{pct(v["recall"])}</td><td>{pct(v["precision"] if v["tp"] + v["fp"] else None)}</td><td>{pct(v["accuracy"])}</td>'
    f'<td>{v["fp_per_hour"]:.0f}</td></tr>' for k, v in ST.items())


def sword(v):
    return "<b class=d>סכנה</b>" if v else "רגיל"


def sverdict(actual, said):
    return "נכון" if actual == said else "<b class=f>התראת שווא</b>" if said else "<b class=f>פספוס</b>"


sound_rows = "".join(
    f'<tr{" class=bad" if r["said"] != r["actual"] else ""}><td>{i}</td>'
    f'<td><a href="https://freesound.org/s/{escape(r["id"])}/">{escape(r["name"])}</a></td><td>{GROUP_HE[r["group"]]}</td>'
    f'<td>{sword(r["actual"])}</td><td>{sword(r["said"])} ({r["p"]:.0%})</td><td>{sverdict(r["actual"], r["said"])}</td>'
    f'<td>{sword(r["app"])}</td></tr>' for i, r in enumerate(SND["sample"]["rows"], 1))
# One sound row the chosen model got wrong: a miss (the costly error), row 29 of the sample.
SW_I, SW = 29, SND["sample"]["rows"][28]
assert (SW["name"], SW["actual"], SW["said"], SW["app"]) == ("wuergen.wav", 1, 0, 0), "sound sample changed: rewrite the text"
SCV = SND["cv"]
# The improved sound model (CLAP + SVM): one preregistered run on new recordings, m3/clap_final/
CL = json.loads((HERE.parent / "m3" / "clap_final" / "RESULT.json").read_text(encoding="utf-8"))
V26 = json.loads((HERE / "violence_v2" / "test2026.json").read_text(encoding="utf-8"))
VM, VR, TM, TR = V26["violence"]["model"], V26["violence"]["either_year"], V26["total"]["model"], V26["total"]["either_year"]
assert VM["F2"] > VR["F2"] and TM["F2"] <= TR["F2"], "2026 result changed: rewrite the text"
v2_table = "".join(
    f'<tr{" class=pick" if pick else ""}><th scope=row>{name}</th><td>{m["FN"]}</td><td>{m["FP"]}</td><td>{pct(m["recall"])}</td><td>{pct(m["precision"])}</td><td>{m["F2"]:.3f}</td></tr>'
    for name, m, pick in (("אלימות ואיומים: הכלל „אחת משתי השנים”", VR, False), ("אלימות ואיומים: המודל החדש", VM, True),
                          ("כל התיקים: הכלל „אחת משתי השנים”", TR, False), ("כל התיקים: המודל החדש", TM, False)))
CLS, CLP = CL["shipped"], CL["fresh2_danger_flag_rate_by_part"]
assert CL["success"] and (CL["caught"], CL["n_pos"], len(CL["missed_fresh2"]) + len(CL["missed_fresh2_danger"])) == (146, 153, 7), "clap result changed: rewrite the text"
clap_table = (
    f'<tr><th scope=row>המודל הקודם (10 סוגי צלילים)</th><td>{pct(CLS["recall_fresh2"])}</td><td>{pct(CLS["fpr_fresh2"])}</td>'
    f'<td>{CLS["auc_fresh2"]:.3f}</td><td>{pct(CLS["p37_fresh2"])}</td></tr>'
    f'<tr class=pick><th scope=row>המודל המשופר (CLAP + SVM)</th><td>{pct(CL["recall_fresh2"])}</td><td>{pct(CL["fpr_fresh2"])}</td>'
    f'<td>{CL["auc_fresh2"]:.3f}</td><td>{pct(CL["p37_fresh2_only"])}</td></tr>')
APP_TP = sum(1 for r in SND["sample"]["rows"] if r["actual"] and r["app"])

# Audio engine: numbers come from the gate table of the research report (test uploaders unseen in training).
AUDIO = []
for line in (HERE.parent / "research" / "hazard_v3_freesound.md").read_text(encoding="utf-8").splitlines():
    c = [x.strip() for x in line.split("|")[1:-1]]
    if len(c) == 11 and "%" in c[2]:
        old, new = re.findall(r"[\d.]+%", c[2])
        f_old, f_new = re.match(r"(\d+) → (\d+)", c[6]).groups()
        AUDIO.append((c[0], c[1].split()[0], old, new, f_old, f_new, "✅" in c[10]))
assert len(AUDIO) == 6 and [a[0] for a in AUDIO if a[6]] == ["קול מצוקה (צרחה / צעקה / בכי)"], "audio report changed: rewrite the text"
audio = "".join(
    f'<tr{" class=pick" if ok else ""}><th scope=row>{escape(n)}</th><td>{ev}</td><td>{old}</td><td>{new}</td><td>{fo} ← {fn}</td>'
    f'<td>{"כן" if ok else "לא"}</td></tr>' for n, ev, old, new, fo, fn, ok in AUDIO)

STEPS = [("0.0", "אזור רגיל או לא ידוע"), ("0.5", "אזור מסוכן (יחס 2)"), ("1.0", "אזור מסוכן מאוד (יחס 3 ומעלה)")]
CAT = {"distress_voice": "קול מצוקה", "scream": "צרחה", "alarm": "אזעקה"}
sens = "".join(
    f'<tr><th scope=row>{CAT[c]}</th>' + "".join(
        f'<td><span class="bar"><i style="width:{v["val"][s]["recall"] * 200:.0f}%"></i></span><b>{v["val"][s]["recall"]:.1%}</b>'
        f'<small>{v["val"][s]["fa_per_h"]:.1f} אזעקות שווא בשעה</small></td>' for s, _ in STEPS) + "</tr>" for c, v in AREA.items())
DV = AREA["distress_voice"]["val"]
demo = json.dumps({"hi": AREA["scream"]["normal_threshold"], "lo": AREA["scream"]["max_sensitivity_threshold"]})

page = f"""<!DOCTYPE html>
<html lang="he" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LifeGuard: מודל הקול ומודל הסביבה</title>
<link href="https://fonts.googleapis.com/css2?family=Heebo:wght@400;500;700&display=swap" rel="stylesheet">
<style>
:root{{color-scheme:light;--ink:#13262a;--sky:#cdeae5;--hit:#14383f;--or:#a13b00;--line:#c8dad6;--soft:#e8f3f1;--link:#196a64}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:#fff;color:var(--ink);font:17px/1.6 Heebo,Arial,sans-serif}}a{{color:var(--link)}}a:hover{{color:var(--hit)}}
header,section{{padding:clamp(28px,4vw,56px) max(5vw,16px)}}header{{background:var(--sky)}}
header>*,section>*{{max-width:1120px;margin-inline:auto}}
h1{{font-size:clamp(32px,5vw,50px);line-height:1.1;margin-block:0 16px;text-wrap:balance}}h2{{font-size:28px;line-height:1.2;margin-block:0 14px}}
li{{max-width:75ch}}header>p,section>p,section>ul{{margin-inline:auto;max-width:1120px}}section+section{{border-top:1px solid var(--line)}}
.pic{{background:#fff;padding:20px;margin-top:28px}}.row{{display:grid;grid-template-columns:150px 1fr 270px;gap:16px;align-items:center;padding-block:14px}}
.row+.row{{border-top:1px solid var(--line)}}.sq{{display:flex;flex-wrap:wrap;gap:3px}}.sq i,.key i{{width:17px;height:17px;display:inline-block;border:2px solid var(--hit)}}
.sq b{{width:8px}}#sample td:nth-last-child(-n+4),#sample td:nth-child(2){{white-space:nowrap}}i.hit{{background:var(--hit)}}.sq i.false,.key i.false{{background:#ff7a1a;border-color:#ff7a1a}}.key{{font-size:14px;margin:12px 0 0}}.key i{{vertical-align:-4px;margin-inline:14px 5px}}.key i:first-child{{margin-inline-start:0}}
.wrap{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:15px;font-variant-numeric:tabular-nums}}
th,td{{text-align:start;padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:top}}thead th{{border-bottom:2px solid var(--ink)}}tbody th{{font-weight:500}}
.pick{{background:var(--sky)}}.pick th,.pick td{{font-weight:700}}.bad{{background:#fff0e6}}.f{{color:var(--or)}}h3{{font-size:21px;margin:32px auto 10px}}.steps{{list-style:none;padding:0;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:24px;margin-block:24px}}.steps li{{border-top:4px solid var(--ink);padding-top:10px}}.steps strong{{display:block;font-size:21px}}
.soft{{background:var(--soft)}}.lead{{font-size:21px;line-height:1.5}}.cap{{margin:0 0 6px;font-size:15px}}.win{{background:var(--soft);margin-inline:-20px;padding-inline:20px}}.win strong{{font-size:19px}}
.three{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px;margin-block:20px}}.three div{{background:#fff;padding:18px 20px}}.big{{display:block;font-size:46px;line-height:1.1}}
.demo{{background:var(--soft);padding:22px;margin-block:24px}}.demo label{{font-weight:700;font-size:19px}}.demo input{{width:100%;height:44px;margin:4px 0 0;accent-color:var(--ink)}}.demo input:focus-visible{{outline:3px solid var(--ink)}}.ends{{display:flex;justify-content:space-between;font-size:14px}}
.meter{{position:relative;height:40px;background:#fff;border:2px solid var(--ink);margin:18px 0 12px}}.meter i{{position:absolute;inset-block:0;inset-inline-start:0;background:#7f9a96}}.meter i.on{{background:#ff7a1a}}.meter u{{position:absolute;top:-9px;bottom:-9px;width:4px;background:var(--ink)}}#say{{font-size:19px;font-weight:700;margin-block:0 6px;min-height:3.2em}}
.sens td{{width:27%}}.sens small{{display:block;font-size:13px}}.bar{{display:block;height:12px;background:#d7e6e3;margin-block:5px 4px}}.bar i{{display:block;height:100%;background:var(--ink)}}.note{{font-size:15px}}
@media(max-width:800px){{.row{{grid-template-columns:1fr;gap:6px}}.steps{{grid-template-columns:1fr 1fr}}.sq b{{flex-basis:100%;height:0}}.three{{grid-template-columns:1fr}}.demo{{padding:16px}}#models table,#audio table,#sound table{{min-width:640px}}#clap table{{min-width:560px}}#sample table{{min-width:860px}}}}
</style></head><body>
<header><h1>LifeGuard: שומעים סכנה, ומכוונים לפי המקום</h1>
<p class="lead">באפליקציה שני מודלים. <strong>המרכזי הוא מודל הקול:</strong> הוא מנסה לזהות סכנה ברגע הזה, צרחה או מכה, ולהבדיל אותה מרעש יומיומי. <strong>השני הוא מודל הסביבה:</strong> הוא אומר אילו אזורים לא בטוחים, לפי הפשיעה בשנים הקודמות. בסוף מחברים ביניהם: באזור לא בטוח האפליקציה מקשיבה ברגישות גבוהה יותר.</p>
<p><a href="#sound">א. מודל הקול</a> · <a href="#area">ב. הסביבה הלא בטוחה</a> · <a href="#audio">ג. השילוב</a></p></header>

<section id="sound"><h2>א. המודל המרכזי: זיהוי סכנה בקול</h2>
<p>השאלה: בקטע קול מהסביבה, יש צרחה או מכה (סכנה), או רעש רגיל שנשמע דומה, כמו צחוק, מחיאות כפיים, תופים או טריקת דלת? הקלטות אמיתיות מ־Freesound: {SND["data"]["clips"]:,} קליפים מ־{SND["data"]["uploaders"]:,} מעלים. ה־test הוא {SND["data"]["test"]:,} קליפים של מעלים שלא הופיעו באימון, ו־{SND["data"]["test_danger"]} מהם סכנה.</p>
<h3>א1. שלושה מודלים מול ה־baseline והכלל, על ה־test</h3>
<div class="wrap" tabindex="0"><table><thead><tr><th>שיטה</th><th>פספוסים</th><th>התראות שווא</th><th>Recall</th><th>Precision</th><th>Accuracy</th><th>התראות שווא לשעה</th></tr></thead><tbody>{sound_table}</tbody></table></div>
<p class="note">„התראות שווא לשעה” נמדדו על רעשים קשים שנבחרו בכוונה, לא על שעה רגילה ברחוב.</p>
<h3>א2. מה בחרנו, ולמה</h3>
<ul><li><strong>בחרנו ב־Logistic Regression.</strong> הוא תופס {ST["logreg"]["tp"]} מתוך {SND["data"]["test_danger"]} הסכנות ({pct(ST["logreg"]["recall"])}), והמנוע שהיה באפליקציה תפס רק {ST["app"]["tp"]} ({pct(ST["app"]["recall"])}). פספוס הוא הטעות היקרה: צרחה שלא זוהתה היא אדם שלא קיבל עזרה.</li>
<li><strong>הבחירה נעשתה בלי ה־test:</strong> F2 בחמישה קיפולים לפי מעלה על האימון. Logistic Regression {SCV["logreg"]["f2"]:.3f}, עץ החלטה {SCV["tree"]["f2"]:.3f}, Random Forest {SCV["forest"]["f2"]:.3f}. גילוי נאות: את כלל הבחירה (5 קיפולים במקום חלוקה אחת) שינינו אחרי שראינו את ה־test. הפירוט בעמוד המודל הקולי.</li>
<li><strong>למה לא כלל העוצמה, אף שהוא תופס הכול?</strong> הוא מסמן {ST["loud"]["fp"]} מתוך {ST["loud"]["fp"] + ST["loud"]["tn"]} הרעשים הרגילים, כמעט „תמיד סכנה”. צחוק, קהל ותופים רועשים כמו צרחה, ולכן עוצמה לבדה לא מבדילה ביניהם.</li>
<li><strong>Random Forest מדויק יותר כשהוא מתריע</strong> ({pct(ST["forest"]["precision"])}), אבל מפספס {ST["forest"]["fn"]} סכנות לעומת {ST["logreg"]["fn"]}. באפליקציית חירום זה מחיר גבוה מדי.</li>
<li><strong>מה קרה אחרי M3:</strong> שיפרנו את המודל (10 סוגי צלילים במקום „סכנה / לא”), והוא נכנס לאפליקציה. בבדיקה חד־פעמית על הקלטות חדשות הוא תפס 84.8% מהסכנות. אחר כך בנינו מודל חזק יותר, שהגיע ל־95% (סעיף א6), והוא המודל הראשי באפליקציה היום.</li></ul>
<h3>א3. 30 שורות אקראיות מה־test</h3>
<p>דגימה קבועה מראש. כל שורה היא קליפ אחד, עם קישור להקלטה. בסוגריים: הסיכוי לסכנה שהמודל נתן (סף 50%).</p>
<div class="wrap" tabindex="0" id="sound-sample"><table><thead><tr><th>#</th><th>הקליפ</th><th>סוג (תווית)</th><th>מה היה</th><th>Logistic Regression אמר</th><th>תוצאה</th><th>המנוע הקודם אמר</th></tr></thead><tbody>{sound_rows}</tbody></table></div>
<h3>א4. ה־30 מול כל ה־test</h3>
<ul><li><strong>ב־30 השורות המודל צדק ב־{pct(SS["accuracy"])}, ובכל ה־test ב־{pct(ST["logreg"]["accuracy"])}.</strong> ב־30 היו {SS["fn"] + SS["fp"]} טעויות, כשלפי כל ה־test היינו מצפים לכ־{SND["sample"]["expected"]:.1f}. המדגם יצא קשה מהממוצע, בעיקר בגלל {SS["fp"]} התראות שווא על צחוק, ילדים וקהל.</li>
<li>ב־30 שורות כל קליפ שווה 3.3 נקודות אחוז, ולכן המספר על כל ה־test, {SND["data"]["test"]:,} קליפים, אמין הרבה יותר. את הדגימה לא החלפנו בדגימה שנראית טוב יותר.</li>
<li>מה שה־30 כן מראות היטב: מתוך {SS["tp"] + SS["fn"]} הסכנות בהן, המנוע הקודם תפס {APP_TP} בלבד, והמודל שבחרנו תפס {SS["tp"]}.</li></ul>
<h3>א5. שורה אחת שהמודל טעה בה</h3>
<p><strong>שורה {SW_I}: <a href="https://freesound.org/s/{SW["id"]}/">{escape(SW["name"])}</a>.</strong> התווית: {GROUP_HE[SW["group"]]}. המודל נתן סיכוי של {SW["p"]:.0%} בלבד, מתחת לסף 50%, ופספס. גם המנוע הקודם פספס.</p>
<ul><li><strong>מה זה:</strong> בגרמנית „würgen” פירושו להיחנק או להשתנק. זה קול מצוקה, אבל לא צרחה: הוא שקט ונמוך, בלי הצליל החד שהמודל למד לזהות ברוב קליפי הצרחה.</li>
<li><strong>למה זה חשוב:</strong> זה בדיוק סוג הסכנה שהכי קשה לשמוע. מי שנחנק או שחונקים אותו לא צורח. מודל שלמד „סכנה = קול חזק וחד” יפספס אותו.</li>
<li><strong>מה עושים עם זה:</strong> שקט של המודל לא אומר שהכול בסדר. לכן יש באפליקציה גם כפתור SOS, מילת קוד ושאלת „הכול בסדר?” אחרי נפילה. ובשביל המודל הבא צריך יותר דוגמאות של מצוקה שקטה.</li></ul>
<h3>א6. השיפור: מודל קול חדש שתופס 95% מהסכנות</h3>
<p>אחרי M3 החלפנו את „האוזן” של המודל: במקום YAMNet, רשת CLAP שלמדה לקשר בין צלילים לתיאורים שלהם, ומעליה מסווג SVM. בדקנו אותו <strong>פעם אחת</strong> על הקלטות שאף מודל לא שמע. את הסף ואת שלושת כללי ההצלחה קבענו ונעלנו לפני הבדיקה, ולא שינינו אחריה.</p>
<div class="wrap" tabindex="0" id="clap"><table><thead><tr><th>על הסט החדש</th><th>סכנות שנתפסו ({CL["n_pos_fresh2"]})</th><th>רעשים רגילים שסומנו בטעות ({CL["fresh2_neg"]:,})</th><th>AUC</th><th>Precision (כש־37% הם סכנה)</th></tr></thead><tbody>{clap_table}</tbody></table></div>
<p class="note">המודל הקודם מכוון כאן לאותו יעד, 95% זיהוי באימון. Precision מחושב כאילו 37% מהקטעים הם סכנה, כמו באימון. בחיים סכנה נדירה בהרבה, ולכן ה־precision בשטח יהיה נמוך יותר.</p>
<ul><li><strong>המטרה הושגה:</strong> מתוך כל {CL["n_pos"]} הקלטות הסכנה ({CL["n_pos_fresh2"]} מהסט החדש ועוד {CL["n_pos_fresh2_danger"]} צרחות פחד וכאב מוקלטות) נתפסו {CL["caught"]}, כלומר {pct(CL["recall_pooled"])} (רווח סמך 95%: {pct(CL["recall_ci95"][0])}–{pct(CL["recall_ci95"][1])}). שלושת הכללים עברו: זיהוי של 95% לפחות, precision של 59% לפחות, ו־AUC גבוה מהמודל הקודם.</li>
<li><strong>פי שלושה פחות התראות שווא, במחיר פספוס אחד.</strong> כדי לתפוס כמעט הכול, המודל הקודם מסמן בטעות {pct(CLS["fpr_fresh2"])} מהרעשים הרגילים, והמודל החדש {pct(CL["fpr_fresh2"])}. על הסט החדש הוא פספס סכנה אחת שהמודל הקודם תפס ({round(CL["recall_fresh2"] * CL["n_pos_fresh2"])} מתוך {CL["n_pos_fresh2"]}). זה עדיין כ־{CL["fa_h_fresh2"]:.0f} חלונות שווא לשעה על רעשים קשים, ולכן גם הוא שואל את המשתמש ולא מפעיל SOS לבד.</li>
<li><strong>איפה הוא עדיין נכשל:</strong> {CLP["hardneg_playscream"][0]} מתוך {CLP["hardneg_playscream"][1]} צרחות משחק, כמו ילדים שצורחים בצחוק, סומנו כסכנה. מהקול לבדו כמעט אי אפשר להבדיל ביניהן לבין צרחת פחד. צרחות בשירה סומנו פחות: {CLP["hardneg_performance"][0]} מתוך {CLP["hardneg_performance"][1]}. הוא פספס 7 סכנות, ושש מהן הן צרחות פחד וכאב של שחקנים בהקלטת אולפן.</li>
<li><strong>מה המצב:</strong> המודל נמצא באפליקציה מ־21.12.2026. הוא רץ על המכשיר עצמו, וההקלטות לא נשלחות לשום גורם חיצוני. אם הוא לא נטען, האפליקציה חוזרת למודל הקודם. התוצאה, כללי הבדיקה והסקריפט נמצאים ב־<code>m3/clap_final/</code>. קובצי המודל שבאפליקציה נמצאים ב־<code>models/</code>. ההקלטות לא בגיט.</li></ul></section>

<section class="soft" id="area"><h2>ב. הסביבה הלא בטוחה: אילו אזורים מסוכנים</h2>
<p class="lead">כאן הכלל הפשוט ניצח את שלושת המודלים. הוא היחיד שלא פספס אף אזור מסוכן, ועשה את זה בלי להציף בהתראות שווא. לכן אותו בחרנו ב־M3. מאז האפליקציה עברה למודל חדש, שמתמקד באלימות ואיומים (<a href="#area-v2">סעיף ב6</a>).</p>
<p>השאלה: אילו אזורים יהיו מסוכנים ב־2025, לפי נתוני 2023–2024 בלבד? „מסוכן” = שיעור התיקים לתושב הוא לפחות פי 2 מהחציון של אותה עיר. בדקנו על {res['n']} אזורים שהמודלים לא ראו באימון, ו־{res['positives']} מהם היו מסוכנים.</p>
<div class="pic"><p class="cap">כל ריבוע כהה הוא אזור מסוכן שנתפס. כמה שפחות ריבועים ריקים וכתומים, כך השיטה טובה יותר.</p>{picture}<p class="key"><i class="hit"></i>אזור מסוכן שנתפס <i></i>אזור מסוכן שפוספס <i class="false"></i>התראת שווא</p></div></section>

<section id="models"><h2>ב1. שלושה מודלים מול ה־baseline והכלל</h2>
<p>שתי הטעויות: <strong>פספוס</strong> הוא אזור מסוכן שסומן כלא מסוכן. <strong>התראת שווא</strong> היא אזור לא מסוכן שסומן כמסוכן.</p>
<div class="wrap" tabindex="0"><table><thead><tr><th>שיטה</th><th>פספוסים</th><th>התראות שווא</th><th>Recall</th><th>Precision</th><th>Accuracy</th><th>F2 באימון</th></tr></thead><tbody>{table}</tbody></table></div>
<p class="note">כל העמודות מחושבות על ה־test, חוץ מהאחרונה: F2 חושב על {416} אזורי האימון, ולפיו בחרנו.</p></section>

<section class="soft"><h2>ב2. מה בחרנו, ולמה</h2>
<p><strong>בחרנו בכלל: אזור מסומן כמסוכן אם היחס שלו היה 2 ומעלה ב־2023 או ב־2024.</strong></p>
<div class="three"><div><b class="big">{R['FN']}</b>פספוסים. כל אחד משלושת המודלים פספס אזור מסוכן אחד.</div>
<div><b class="big">{R['FP']}</b>התראות שווא, לעומת {T['random_forest']['FP']} עד {G['FP']} במודלים. לא שילמנו על הזיהוי בהצפה.</div>
<div><b class="big">1</b>משפט מספיק כדי להסביר למה אזור סומן. במודל צריך לפרש עשרות עצים או משקלים.</div></div>
<ul><li><strong>לא בחרנו לפי accuracy.</strong> מי שאומר תמיד „לא מסוכן” מקבל {pct(B['accuracy'])} ולא עוזר לאף אחד. בחרנו לפי F2, שנותן ל־recall משקל גדול יותר אבל עדיין מעניש על התראות שווא.</li>
<li><strong>הבחירה נעשתה על האימון בלבד,</strong> לפני שהרצנו את המודלים על ה־test. הכלל קיבל {CV['rule_either_year']['f2']:.3f}, והמודל הטוב ביותר, gradient boosting, קיבל {CV['gradient_boosting']['f2']:.3f}. הפער קטן, אבל הכלל גם פשוט יותר להסבר.</li>
<li><strong>למה המודלים לא ניצחו?</strong> היחס בשנים הקודמות כבר מכיל כמעט את כל המידע. ב־test, ‏gradient boosting הוסיף חמש התראות שווא שאין לכלל, כולן באזורים עם יחס של 1.7 עד 2 ב־2024, ממש מתחת לסף.</li></ul></section>

<section id="sample"><h2>ב3. 30 שורות אקראיות מה־test</h2>
<p>ההגרלה אקראית לגמרי, עם seed קבוע ({0}). המספרים הם היחס לחציון העיר. התוצאה בעמודה האחרונה היא של הכלל שבחרנו.</p>
<div class="wrap" tabindex="0"><table><thead><tr><th>#</th><th>עיר</th><th>אזור</th><th>2023</th><th>2024</th><th>2025</th><th>מה היה</th><th>הכלל אמר</th><th>Gradient boosting אמר</th><th>תוצאה</th></tr></thead><tbody>{rows}</tbody></table></div></section>

<section class="soft"><h2>ב4. ה־30 מול כל ה־test</h2>
<p><strong>ב־30 השורות הכלל צדק ב־{pct(S['accuracy'])}, ובכל ה־test ב־{pct(R['accuracy'])}.</strong> הכלל לא השתנה, רק המדגם.</p>
<ul><li>בכל ה־test יש {R['FP']} התראות שווא, ו־{S['FP']} מהן נפלו במקרה בתוך ה־30. במדגם כזה היינו מצפים לאחת או שתיים.</li>
<li>ב־30 שורות, כל טעות אחת שווה 3.3 נקודות. בכל ה־test היא שווה 0.9. לכן המספר על כל ה־test אמין יותר.</li>
<li>ב־30 השורות היו {S['TP'] + S['FN']} אזורים מסוכנים, והכלל תפס את כולם. גם gradient boosting תפס את כולם עם {SG['FP']} התראות שווא, כך שמ־30 שורות לבדן אי אפשר היה לדעת מי עדיף.</li></ul></section>

<section id="mistake"><h2>ב5. שורה אחת שהכלל טעה בה</h2>
<p><strong>שורה {WRONG_I} בטבלה: {escape(W["city"])}, {escape(W["area_name"])}.</strong> הכלל אמר „מסוכן”, ובפועל האזור לא היה מסוכן ב־2025. זו התראת שווא.</p>
<div class="three"><div><b class="big">{W["ratio_2023"]:.2f}</b>היחס לחציון העיר ב־2023</div>
<div><b class="big">{W["ratio_2024"]:.2f}</b>ב־2024. מעל 2 בשתי השנים, ולכן הכלל סימן „מסוכן”.</div>
<div><b class="big">{W["ratio_2025"]:.2f}</b>ב־2025. {2 - W["ratio_2025"]:.2f} בלבד מתחת לסף 2, ולכן „לא מסוכן”.</div></div>
<ul><li><strong>הסף של הכלל לא אשם.</strong> גם בסף 2.2 האזור היה מסומן, כי ב־2023 היחס שלו היה {W["ratio_2023"]:.2f}. הטעות באה מהקו החד של ההגדרה: הבדל של {2 - W["ratio_2025"]:.2f} מעביר אזור מצד לצד.</li>
<li><strong>גם gradient boosting טעה כאן,</strong> אף שהוא רואה את השינוי בין השנים. היחס ירד שלוש שנים ברציפות, והכלל לא מסתכל על המגמה.</li>
<li><strong>במוצר זו טעות זולה.</strong> האזור עדיין כמעט פי 2 מהחציון של חיפה. התראה בו פחות מזיקה מפספוס של אזור מסוכן באמת.</li></ul></section>

<section class="soft" id="area-v2"><h2>ב6. אחרי M3: מודל אזורים חדש, לאלימות ואיומים</h2>
<p>הכלל של M3 סופר את כל סוגי התיקים. המודל החדש, רגרסיה, חוזה רק תיקי <strong>אלימות ואיומים</strong> לתושב, לפי השנתיים הקודמות. הפרוטוקול נכתב לפני שחושבו תוצאות 2026, והמבחן רץ על 530 האזורים.</p>
<div class="wrap" tabindex="0"><table><thead><tr><th>מבחן 2026</th><th>פספוסים</th><th>התראות שווא</th><th>Recall</th><th>Precision</th><th>F2</th></tr></thead><tbody>{v2_table}</tbody></table></div>
<ul><li><strong>באלימות ואיומים המודל ניצח את הכלל,</strong> בעיקר בפחות התראות שווא: {VM["FP"]} במקום {VR["FP"]}. הפרש ה־F2 הוא 0.034 (רווח סמך 95%: 0.013 עד 0.061).</li>
<li><strong>בכל סוגי התיקים אין שיפור,</strong> והכלל הפשוט נשאר טוב לפחות כמוהו.</li>
<li><strong>מה באפליקציה היום:</strong> התחזית של המודל החדש קובעת כמה האפליקציה רגישה לצלילים, ב־{N_APP} מתוך {N_ALL} האזורים. בכל מקום אחר היא עונה „לא ידוע” ומשתמשת בסף הרגיל.</li>
<li><strong>טעות שמצאנו (28.12.2026):</strong> קודי האזורים של המשטרה הם לפי חלוקת 2011, ואנחנו חיברנו אותם לגבולות ולאוכלוסייה של 2022. ב־{N_OUT} אזורים פחות מחצי מהשטח חופף, ולכן הסרנו אותם מהאפליקציה. כל תוצאות האזורים בדף, גם של M3, עדיין כוללות אותם. השלב הבא: לבנות את הנתונים מחדש על חלוקת 2011.</li>
<li><strong>מגבלות:</strong> 2026 כוללת רק שלושה רבעונים. אותם אזורים מופיעים באימון ובמבחן, בשנים שונות. הגרסה שבאפליקציה אומנה מחדש גם על 2026, ולכן לה עצמה אין עדיין מבחן.</li></ul>
<p class="note">הפרטים, הפרוטוקול והקוד: <code>model/violence_v2/</code>.</p></section>

<section id="audio"><h2>ג. השילוב: אזור לא בטוח, האזנה רגישה יותר</h2>
<p>מודל האזורים אומר <strong>איפה</strong> מסוכן, לפי נתוני עבר. מנוע השמע מנסה לזהות <strong>מה קורה עכשיו</strong>, לפי הצלילים שמסביב. חיברנו ביניהם: הצליל הוא הראיה, והאזור קובע כמה חזקה היא צריכה להיות.</p>
<div class="demo"><label for="ratio">היחס של האזור לחציון העיר: <output id="rv" for="ratio">2.5</output></label>
<input type="range" id="ratio" min="0.5" max="4" step="0.1" value="2.5">
<div class="ends"><span>0.5, מתחת לרגיל</span><span>4, מסוכן מאוד</span></div>
<div class="meter" aria-hidden="true"><i id="snd"></i><u id="thr"></u></div>
<p id="say" aria-live="polite"></p>
<p class="note">הדגמה: אותה צרחה חלשה בכל אזור. הפס הוא עוצמת הזיהוי והקו הוא הסף. הספים הם אלה שבאפליקציה, והצליל עצמו הומצא לצורך ההדגמה.</p></div>
<ol class="steps"><li><strong>מאזין</strong>כשההאזנה הקולית פעילה, המיקרופון קולט קטעי קול מהסביבה.</li>
<li><strong>מנתח</strong>המודל בודק חלונות של 1.5 שניות, על המחשב עצמו, ומחפש צרחה, קול מצוקה, אזעקה, חבטה ועוד.</li>
<li><strong>מתאים לאזור</strong>ככל שהאזור מסוכן יותר, הסף נמוך יותר. בלי צליל אין התראה, ואזור בלי נתונים מקבל סף רגיל.</li>
<li><strong>שואל</strong>אם זוהתה סכנה, קופצת התראה. צליל ברור באזור מסוכן מסומן כסכנה גבוהה. צליל לבדו לא מפעיל SOS: המשתמש צריך לאשר.</li>
<li><strong>לא שומר</strong>בזיהוי ברקע הקול והמיקום לא נשמרים ולא נשלחים. הקלטה נשמרת רק באירוע חירום.</li></ol>
<h3>כמה זה עוזר, וכמה זה עולה</h3>
<div class="wrap" tabindex="0"><table class="sens"><thead><tr><th>צליל</th>{"".join(f"<th>{n}</th>" for _, n in STEPS)}</tr></thead><tbody>{sens}</tbody></table></div>
<p>באזור מסוכן מאוד זיהוי קול המצוקה עולה מ־{DV["0.0"]["recall"]:.1%} ל־{DV["1.0"]["recall"]:.1%}. המחיר הוא יותר אזעקות שווא, ולכן הרגישות עולה רק איפה שיש סיבה, ולא בכל מקום.</p>
<p class="note">הספים נבחרו על קבוצת אימון, והמספרים הם על הקלטות ממקליטים אחרים: {AREA["distress_voice"]["val"]["0.0"]["events"]} של קול מצוקה, {AREA["scream"]["val"]["0.0"]["events"]} צרחות ו־{AREA["alarm"]["val"]["0.0"]["events"]} אזעקות. אלה מדגמים קטנים, ואזעקות השווא נמדדו על צלילים קשים במיוחד. ברחוב המספרים יהיו אחרים. לירי, פיצוץ ושבירת זכוכית אין לנו מדידה, ולכן הסף שלהם לא השתנה.</p>
<h3>המודל של היום מול מודל שאימנו מחדש</h3>
<p>בדקנו על הקלטות מ־Freesound, ממקליטים שלא הופיעו באימון. „היום” הוא המנוע שמזהה סוגי צלילים באפליקציה (לא מודל ה־CLAP מסעיף א6), ו„חדש” הוא מודל שאימנו מחדש.</p>
<div class="wrap" tabindex="0"><table><thead><tr><th>צליל</th><th>הקלטות</th><th>זוהו היום</th><th>זוהו בחדש</th><th>חלונות שגויים: היום ← חדש</th><th>עבר את הבדיקה</th></tr></thead><tbody>{audio}</tbody></table></div>
<p class="note">„עבר” = השיפור מובהק, ואין יותר חלונות שגויים מהמודל הקיים. הבדיקה נפרדת מה־test של האזורים, ואי אפשר להשוות בין המספרים.</p>
<ul><li><strong>גם כאן שתי הטעויות חשובות.</strong> המנוע עדיין מפספס את רוב אירועי הסכנה. אפשר להוריד את הסף ולתפוס יותר, אבל אז יש הרבה יותר התראות שווא. לכן שקט של המערכת לא אומר שהמקום בטוח.</li>
<li><strong>קול מצוקה השתפר פי 2.5 בלי חלונות שגויים נוספים.</strong> המודל החדש עוד לא באפליקציה, כי צריך לכייל מחדש את הכלל שמזהה צעקות חוזרות.</li>
<li><strong>המודל כמעט לא מבדיל בין צעקת פחד לצעקת שמחה.</strong> לכן הוא שואל את המשתמש ולא מפעיל SOS לבד.</li>
<li><strong>מה עוד לא בדקנו:</strong> הרגישות לפי אזור נכתבה באפליקציית Windows ועברה בדיקות קוד, אבל עוד לא נוסתה ברחוב עם מיקרופון אמיתי. גם לא הוכחנו שבאזורים מסוכנים יש יותר צלילי סכנה. השלב הבא הוא בדיקת שטח.</li></ul>
<p><strong>המודל הקולי המשופר:</strong> מודל שמבחין בין 10 סוגי צלילים, ונבדק פעם אחת על 1,240 הקלטות חדשות. כל המספרים, שני סוגי הטעויות ו־30 שורות אקראיות נמצאים ב<a href="sound.html">עמוד המודל הקולי</a>.</p></section>

<section class="soft"><h2>מה המספרים לא מוכיחים</h2>
<ul><li><strong>recall של 100% לא אומר שהכלל מושלם.</strong> יש ב־test רק 18 אזורים מסוכנים. 18 מתוך 18 מתאים גם לכלל שתופס בפועל כ־82% (רווח סמך של 95%).</li>
<li><strong>ההפרש קטן.</strong> מול היער האקראי, הכלל תפס אזור מסוכן אחד יותר ונתן התראת שווא אחת יותר. על test בגודל כזה, הפרש של אזור אחד יכול להיות מקרי.</li>
<li><strong>לכלל יש יתרון קטן לא הוגן.</strong> ניסחנו אותו ב־2.12 אחרי שראינו את תוצאות 2025 של כל 530 האזורים, כולל אזורי ה־test. לכן המספרים שלו קצת אופטימיים. במבחן נקי יותר, על 2026 (שלושה רבעונים, 530 אזורים), הוא קיבל recall של {pct(TR["recall"])} ו־precision של {pct(TR["precision"])}.</li>
<li><strong>הנתונים הם תיקי משטרה ביחס למספר התושבים.</strong> באזורי מסחר ותעשייה יש הרבה מבקרים ומעט תושבים, ולכן היחס שם גבוה. זה לא מדד לסיכון אישי של מי שעובר ברחוב.</li></ul>
<p class="note">הקוד: <code>model/compare_models.py</code>. הנתונים: <code>dashboard/data/cleaned.csv</code>. מחקר השמע: <code>research/hazard_v3_freesound.md</code>.</p></section>
<section id="team"><h2>מי עשה מה</h2>
<p>לפי היסטוריית הקומיטים ב־main. השם של כל אחד מקשר לקומיטים שלו.</p>
<div class="wrap" tabindex="0"><table><thead><tr><th>חבר צוות</th><th>מה עשה</th></tr></thead><tbody>
<tr><td><a href="https://github.com/Ariel-Vibe-Algorithm/LifeGuard-/commits/main?author=danielemb1">דניאל למברסקי</a></td><td><ul>
<li><strong>M2:</strong> הקים את פרויקט הנתונים: ניקוי הנתונים, מחברת ה־EDA, ה־Data Card והדשבורד. התובנה וה־baseline בראש המחברת, נספחי מחקר הקול במחברת, וצינור האימון מחדש על Freesound.</li>
<li><strong>2.12:</strong> <code>baseline.md</code> (שני baselines, confusion matrix, יחידת הפיצול) וחלוקת ה־80/20 לפי אזור.</li>
<li><strong>M3, חלק ב:</strong> שלושת המודלים מול ה־baseline והכלל, הבחירה בכלל, 30 השורות האקראיות וההסבר (ב1–ב4).</li>
<li><strong>M3, חלק ג:</strong> הרגישות לפי אזור באפליקציה (<code>area_risk.py</code>) והכיול שלה, ותיקון התקנת Windows כך שזיהוי הקול פועל.</li>
<li>מיזג את ה־PRים ל־main.</li></ul></td></tr>
<tr><td><a href="https://github.com/Ariel-Vibe-Algorithm/LifeGuard-/commits/main?author=amitmosseri-cpu">עמית מוסרי</a></td><td><ul>
<li><strong>M3, חלק א:</strong> מודל הקול: שלושה מודלים על הקלטות Freesound, המודל של 10 סוגי צלילים ובדיקתו החד־פעמית (84.8%), מודל ה־CLAP (95%, א6), והשורה שהמודל טעה בה (א5).</li>
<li><strong>הדף והמחברת:</strong> סדר הדף, השורה שהכלל טעה בה (ב5), וסעיף „בדיקה כנה” במחברת.</li>
<li><strong>באפליקציה:</strong> חיבור מודל הקול להערכת הסיכון, התראת ירי כבויה כברירת מחדל, ומפתח ההצפנה בשרת.</li></ul></td></tr>
<tr><td><a href="https://github.com/Ariel-Vibe-Algorithm/LifeGuard-/commits/main?author=aamitochen">עמית כהן</a></td><td><ul>
<li><strong>2.12:</strong> <code>rule_errors.md</code> (איפה הכלל של 2024 טועה: 18 אזורים ליד הסף), הוספת 2023 כתכונה (<code>ratio_2023</code>), והכלל „מסוכן ב־2023 או ב־2024”, שהוא הכלל שנבחר בחלק ב.</li></ul></td></tr>
</tbody></table></div>
<p class="note">חלק גדול מהקוד ומהטקסט נכתב בעזרת Claude Code, וזה מסומן בקומיטים (Co-Authored-By).</p></section>
<script>{{
const T = {demo}, $ = id => document.getElementById(id), max = 0.6, sound = 0.36;
const draw = () => {{
  const r = +$("ratio").value, s = Math.min(1, Math.max(0, (r - 1) / 2)), t = T.hi - s * (T.hi - T.lo), on = sound >= t;
  $("rv").textContent = r.toFixed(1);
  $("snd").style.width = sound / max * 100 + "%"; $("snd").className = on ? "on" : "";
  $("thr").style.insetInlineStart = t / max * 100 + "%";
  $("say").textContent = (r >= 2 ? "אזור מסוכן. " : r > 1 ? "אזור קצת מעל הרגיל. " : "אזור רגיל. ")
    + (on ? "הצליל עבר את הסף, והאפליקציה שואלת את המשתמש." : "הצליל לא עבר את הסף, ואין התראה.");
}};
$("ratio").addEventListener("input", draw); draw();
}}</script>
</body></html>
"""
out = HERE.parent / "docs" / "index.html"
out.parent.mkdir(exist_ok=True)
out.write_text(page, encoding="utf-8", newline="\n")
print("written:", out)
