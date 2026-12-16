# -*- coding: utf-8 -*-
"""
get_yamnet.py - מוריד את מודל YAMNet (Google, Apache-2.0, ~16MB), שבלעדיו אין זיהוי צלילים ב-Windows.

  python tools/get_yamnet.py

נשמר ב-research/models/yamnet/ (לא במאגר) רק אם טביעת האצבע זהה לזו שרשומה ב-server/web/models/yamnet.json.
"""
import hashlib
import io
import json
import os
import sys
import tarfile
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "https://www.kaggle.com/api/v1/models/google/yamnet/tfLite/tflite/1/download"
DEST = os.path.join(ROOT, "research", "models", "yamnet", "yamnet_float_embeddings.tflite")


def expected_sha256():
    with open(os.path.join(ROOT, "server", "web", "models", "yamnet.json"), encoding="utf-8") as fh:
        return json.load(fh)["source_sha256"]


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    want = expected_sha256()
    if os.path.exists(DEST):
        with open(DEST, "rb") as fh:
            if hashlib.sha256(fh.read()).hexdigest() == want:
                print("YAMNet כבר מותקן")
                return 0
    try:
        req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as r:
            blob = r.read()
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
            member = next(m for m in tar if m.isfile() and m.name.endswith(".tflite"))
            model = tar.extractfile(member).read()       # קוראים לזיכרון בלבד - שום נתיב מהארכיון לא נכתב לדיסק
    except Exception as exc:  # noqa: BLE001
        print(f"ההורדה נכשלה: {exc}")
        return 1
    if hashlib.sha256(model).hexdigest() != want:
        print("טביעת האצבע של הקובץ לא תואמת - הקובץ לא נשמר")
        return 1
    os.makedirs(os.path.dirname(DEST), exist_ok=True)
    with open(DEST + ".tmp", "wb") as fh:
        fh.write(model)
    os.replace(DEST + ".tmp", DEST)
    print("YAMNet הותקן")
    return 0


if __name__ == "__main__":
    sys.exit(main())
