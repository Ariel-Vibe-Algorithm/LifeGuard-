# -*- coding: utf-8 -*-
"""
area_sensitivity.py - כיול הרגישות לפי אזור: כמה מותר להוריד את הסף, ומה זה עולה.

  python research_tools/area_sensitivity.py     # -> models/area_sensitivity.json + research/area_sensitivity.md

הסף המרבי נבחר על Freesound **train** (המודל שבאפליקציה לא אומן על Freesound), בתקציב TARGET_FA_H. המדידה על **val**,
ממקליטים אחרים. ה-test לא נטען (כבר נוצל). קטגוריות בלי נתונים ב-Freesound (ירי, פיצוץ, זכוכית) לא משתנות.
"""
import json
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from research_tools import hazard_eval_stream as E  # noqa: E402

CATS = ("distress_voice", "scream", "alarm")     # רק צלילים שמקפיצים התראה (בינוני ומעלה) ויש להם מדידה
TARGET_FA_H = 10.0
STEPS = (0.0, 0.5, 1.0)
OUT = os.path.join(ROOT, "models", "area_sensitivity.json")
REPORT = os.path.join(ROOT, "research", "area_sensitivity.md")


def normal_threshold(cat):
    """הסף שבאפליקציה, ישירות מקובץ המודל (acoustic_ai_module.threshold מחזיר ברירת מחדל כש-YAMNet לא זמין)."""
    if cat == "distress_voice":
        with np.load(os.path.join(ROOT, "models", "distress_head.npz"), allow_pickle=False) as d:
            return float(json.loads(str(d["info"][0]))["threshold_logit"])
    return float(E.shipped_v1_threshold(cat))


def measure(P, thr):
    ev, alarms = P["ev_scores"], E.stream_alarms(P["neg_scores"], P["neg_clips"], P["neg_starts"], thr)
    hits = int((ev >= thr).sum())
    return {"hits": hits, "events": len(ev), "recall": hits / len(ev), "recall_ci95": list(E.wilson(hits, len(ev))),
            "alarms": int(alarms), "fa_per_h": alarms / E.neg_hours(len(P["neg_scores"]))}


def main():
    data = {s: E.load_split(s) for s in ("train", "val")}
    doc = {"version": "area_sensitivity_v1", "created": time.strftime("%Y-%m-%d"), "target_fa_per_h_train": TARGET_FA_H,
           "chosen_on": "freesound train", "measured_on": "freesound val (other uploaders)", "categories": {}}
    for cat in CATS:
        P = {s: E.prepare(cat, d, m, i, T, d["v1"][:, T.TARGETS.index(cat)]) for s, (d, m, i, T) in data.items()}
        assert not set(P["train"]["ev_users"]) & set(P["val"]["ev_users"])
        base = normal_threshold(cat)
        low = E.pick_threshold(E.sweep(*(P["train"][k] for k in ("ev_scores", "neg_scores", "neg_clips", "neg_starts"))),
                               TARGET_FA_H)
        assert low < base, cat
        doc["categories"][cat] = {"normal_threshold": base, "max_sensitivity_threshold": low,
                                  "val": {str(s): measure(P["val"], base - s * (base - low)) for s in STEPS}}
    with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, ensure_ascii=False, indent=1, default=float)
    name = {0.0: "רגיל (יחס עד 1, או לא ידוע)", 0.5: "סיכון גבוה (יחס 2)", 1.0: "סיכון גבוה מאוד (יחס 3 ומעלה)"}
    L = ["# רגישות לצלילים לפי רמת הסיכון של האזור", "",
         f"נוצר ע\"י `research_tools/area_sensitivity.py` ({doc['created']}). הספים נבחרו על Freesound train, והמספרים כאן "
         "הם על val, ממקליטים אחרים.", "",
         "| צליל | אזור | זוהו | זיהוי [רווח סמך 95%] | אזעקות שווא בשעה (גולמי) |", "|---|---|---|---|---|"]
    for cat, c in doc["categories"].items():
        for s in STEPS:
            v = c["val"][str(s)]
            L.append(f"| {E.HE[cat]} | {name[s]} | {v['hits']}/{v['events']} | **{v['recall']:.1%}** "
                     f"[{v['recall_ci95'][0]:.1%}, {v['recall_ci95'][1]:.1%}] | {v['fa_per_h']:.1f} |")
    L += ["", "## מגבלות", "",
          "- אזעקות השווא נמדדו על הקלטות Freesound, שרובן צלילים קשים, וב-val יש פחות משעה לכל קטגוריה. זה לא שיעור "
          "בשטח. באפליקציה יש גם קיבוץ ושקט אחרי תגובה, שלא נמדדו כאן.",
          "- רוב האירועים עדיין מתפספסים גם ברגישות המרבית.",
          "- לא נמדד אם באזורים מסוכנים יש באמת יותר צלילי סכנה. ההנחה הזו היא מדיניות, ורק בדיקת שטח יכולה לאמת אותה.",
          "- ירי, פיצוץ ושבירת זכוכית: אין להם נתונים כאן, ולכן הסף שלהם לא משתנה.", ""]
    with open(REPORT, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L))
    print("\n".join(L))


if __name__ == "__main__":
    main()
