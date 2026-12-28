"""Does each area's code mean the same place in both CBS editions? Police codes follow the 2011 areas; our borders and
population are the 2022 ones, joined by code. Writes dataset/boundary_overlap.csv and removes from models/area_risk.json.gz
the areas whose two borders overlap by less than MIN_OVERLAP: the app then answers "unknown" there, never "safe".

overlap = intersection / union. Empty = not checkable: CBS publishes no 2011 border for one of the area's codes.
"""
import paths
import gzip,json,urllib.parse,urllib.request
import pandas as pd
from shapely.geometry import Polygon
from shapely.ops import unary_union
MIN_OVERLAP=0.5
APP=paths.ROOT/"models/area_risk.json.gz"
# CBS (ISRAEL_CBS_GIS): socio-economic index 2021, published on the 2011 areas. Only the codes and borders are read.
LAYER="https://services2.arcgis.com/xMRYm7cNgdR5RN6F/arcgis/rest/services/SOEC_Stat11_2021/FeatureServer/27"
def shape(rings): return unary_union([Polygon(r).buffer(0) for r in rings if len(r)>3])
def fetch_2011(yeshuv):
    out=[]
    while True:
        q={"where":f"SEMEL_YISH={int(yeshuv)}","outFields":"SEMEL_YISH,STAT11","outSR":2039,"geometryPrecision":0,"resultOffset":len(out),"f":"json"}
        r=json.load(urllib.request.urlopen(urllib.request.Request(LAYER+"/query?"+urllib.parse.urlencode(q),headers={"User-Agent":"Mozilla/5.0"}),timeout=120))
        if not r.get("features"): raise SystemExit(f"no 2011 borders for {yeshuv}: {r.get('error')}")
        out+=r["features"]
        if not r.get("exceededTransferLimit"): return out
def overlaps(c):
    p11={(f["attributes"]["SEMEL_YISH"],f["attributes"]["STAT11"]):shape(f["geometry"]["rings"]) for y in sorted(c.yeshuv.unique()) for f in fetch_2011(y)}
    p22={(f["attributes"]["SEMEL_YISHUV"],f["attributes"]["STAT_2022"]):shape(f["geometry"]["rings"]) for f in json.load(gzip.open(paths.DATA/"areas_geo.json.gz"))}
    def one(u):
        y,p=u.split(":");k=sorted({(int(y),int(q)) for q in p.split("+")})
        if any(x not in p11 for x in k): return None
        a,b=unary_union([p11[x] for x in k]),unary_union([p22[x] for x in k]);return round(a.intersection(b).area/a.union(b).area,3)
    return pd.DataFrame({"unit":c.unit,"overlap":[one(u) for u in c.unit]})
def mask(doc,units,bad):
    """Give every area its code (once: the file used to rely on row order) and drop the misplaced ones."""
    if any("unit" not in a for a in doc["areas"]):
        assert len(doc["areas"])==len(units),"areas without codes must be in cleaned.csv order"
        for a,u in zip(doc["areas"],units): a["unit"]=u
    doc["areas"]=[a for a in doc["areas"] if a["unit"] not in bad]
    doc["excluded"]=f"{len(bad)} areas whose 2011 and 2022 borders overlap by less than half (model/violence_v2/boundary_check.py)"
    return doc
def write(doc):
    with open(APP,"wb") as raw,gzip.GzipFile(fileobj=raw,mode="wb",mtime=0,filename="") as f: f.write(json.dumps(doc,ensure_ascii=False,separators=(",",":")).encode())
if __name__=="__main__":
    c=pd.read_csv(paths.ROOT/"dashboard/data/cleaned.csv",encoding="utf-8-sig");o=overlaps(c)
    o.to_csv(paths.DATA/"boundary_overlap.csv",index=False)
    bad=set(o.unit[o.overlap<MIN_OVERLAP]);d=mask(json.load(gzip.open(APP)),list(c.unit),bad);write(d)
    print(f"{len(o)} areas: {(o.overlap>=.9).sum()} same place, {(o.overlap<.05).sum()} no overlap, {o.overlap.isna().sum()} not checkable; removed {len(bad)}, app has {len(d['areas'])}")
