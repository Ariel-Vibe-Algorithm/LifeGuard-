# -*- coding: utf-8 -*-
"""
sound_confirm.py - "דעה שנייה" לצליל שנשמע כמו צרחה: האם גם YAMNet שומע צעקה, ולא צחוק / קהל / ילדים / שיעול.

זה **לא מסנן**: צליל שלא אומת לא נמחק ולא משתיק התראה או הערכת סיכון. הוא רק לא מספיק לבדו כדי שמד הסכנה יכתוב
"לא בטוח" (danger_meter): צריך עוד בסיס - חזרה בתוך דקה, אזור בסיכון, או דירוג של המשתמש/ת.
למה לא מסנן: במבחן חד-פעמי (model/violence_v2/README_HE.md) הוא הוריד סימוני שווא מ-9 ל-6 מתוך 848, אבל איבד 7 צרחות
מתוך 73 - יותר מהקריטריון שנקבע מראש.
"""
import csv
import os

import numpy as np

MARGIN = -1.5               # log(צעקה) - log(מבלבל), נבחר בחצי הפיתוח
SURE_SCORE = 1.3            # ציון CLAP שמעליו לא צריך דעה שנייה (false_alarm_memory.SAFETY_FLOOR)
SCREAM = ("Screaming", "Shout", "Yell", "Bellow")
CONFUSERS = ("Laughter", "Baby laughter", "Giggle", "Snicker", "Belly laugh", "Chuckle, chortle", "Cheering", "Applause",
             "Clapping", "Crowd", "Children playing", "Children shouting", "Chatter", "Crying, sobbing",
             "Baby cry, infant cry", "Cough", "Sneeze", "Singing", "Music", "Animal", "Domestic animals, pets", "Dog",
             "Bark", "Cat", "Meow", "Bird", "Fowl", "Livestock, farm animals, working animals", "Burping, eructation",
             "Speech")
_IDX = {}


def _index():
    if not _IDX:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models", "yamnet_class_map.csv")
        with open(path, encoding="utf-8") as fh:
            names = [r["display_name"] for r in csv.DictReader(fh)]
        _IDX["confuser"] = [names.index(c) for c in CONFUSERS]
        _IDX["scream"] = [names.index(c) for c in SCREAM]
    return _IDX


def confirmed(yamnet_scores, clap_score=None):
    """yamnet_scores: [frames, 521] של אותו חלון. True = שני המודלים מסכימים, או שציון CLAP גבוה מאוד."""
    if clap_score is not None and float(clap_score) >= SURE_SCORE:
        return True
    ix, s = _index(), np.asarray(yamnet_scores, dtype=np.float64)
    if s.size == 0:
        return False
    top = s.max(axis=0)
    return bool(np.log(top[ix["scream"]].max() + 1e-4) - np.log(top[ix["confuser"]].max() + 1e-4) >= MARGIN)
