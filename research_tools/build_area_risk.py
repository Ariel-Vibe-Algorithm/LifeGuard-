# -*- coding: utf-8 -*-
"""
build_area_risk.py - בונה את models/area_risk.json.gz: גבול + יחס לכל אחד מ-530 האזורים של dashboard/data/cleaned.csv.

  python research_tools/build_area_risk.py
  cd model/violence_v2 && python deploy.py      # התחזית במקום היחס, והסרת אזורים שהגבול שלהם לא תואם לקוד המשטרה

יחס = הגבוה מבין ratio_2024, ratio_2025 (שתי השנים האחרונות). אזור שלא נמצא בקובץ הנקי לא נכנס, ולכן באפליקציה הוא
"לא ידוע". גבולות: הלמ"ס, אזורים סטטיסטיים 2022 (שכבת ArcGIS ציבורית שמפרסמת Systematics), מפושטים ל-~5 מ'.
"""
import csv
import datetime
import gzip
import json
import os
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSV_PATH = os.path.join(ROOT, "dashboard", "data", "cleaned.csv")
OUT = os.path.join(ROOT, "models", "area_risk.json.gz")
LAYER = "https://services8.arcgis.com/JcXY3lLZni6BK4El/arcgis/rest/services/statistical_areas_2022/FeatureServer/0"


def fetch(yeshuv):
    q = {"where": f"SEMEL_YISHUV={int(yeshuv)}", "outFields": "STAT_2022", "outSR": 4326, "geometryPrecision": 5,
         "maxAllowableOffset": 0.00005, "f": "json"}
    req = urllib.request.Request(LAYER + "/query?" + urllib.parse.urlencode(q), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as fh:
        d = json.load(fh)
    if d.get("exceededTransferLimit") or "features" not in d:
        raise SystemExit(f"תשובה חלקית או שגויה ליישוב {yeshuv}")
    return {str(f["attributes"]["STAT_2022"]): f["geometry"]["rings"] for f in d["features"]}


def main():
    with open(CSV_PATH, encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    geo = {y: fetch(y) for y in sorted({r["yeshuv"] for r in rows})}
    areas = []
    for r in rows:
        polys = [[[round(v * 1e5) for lon, lat in ring for v in (lat, lon)] for ring in geo[r["yeshuv"]][code]]
                 for code in sorted(set(r["unit"].split(":")[1].split("+")))]      # KeyError = קוד בלי גבול -> נכשל בקול
        lats = [v for p in polys for ring in p for v in ring[0::2]]
        lons = [v for p in polys for ring in p for v in ring[1::2]]
        areas.append({"unit": r["unit"], "ratio": max(float(r["ratio_2024"]), float(r["ratio_2025"])),
                      "box": [min(lats), min(lons), max(lats), max(lons)], "polys": polys})
    doc = {"version": "area_risk_v1", "retrieved": datetime.date.today().isoformat(),
           "attribution": "הלשכה המרכזית לסטטיסטיקה (הלמ\"ס), אזורים סטטיסטיים 2022",
           "license": "https://www.cbs.gov.il/he/Pages/רישיון-שימוש.aspx", "layer": LAYER,
           "ratio": "max(ratio_2024, ratio_2025), dashboard/data/cleaned.csv", "areas": areas}
    with open(OUT, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0, filename="") as fh:
        fh.write(json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    n = [a["ratio"] for a in areas]
    print(f"{len(areas)} אזורים, {sum(x >= 2 for x in n)} בסיכון גבוה, {sum(1 < x < 2 for x in n)} מוגבר, {os.path.getsize(OUT):,} בתים")


if __name__ == "__main__":
    main()
