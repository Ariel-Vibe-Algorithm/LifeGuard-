"""Retrain the locked recipe on targets 2023-2026 (2026 = Q1-Q3) and write the next forecast into models/area_risk.json.gz (same schema)."""
from exp import *
import gzip
P=paths.ROOT/"models/area_risk.json.gz"
m,p,th=run("violence","B","regression",[2023,2024,2025,2026],2027)
th=json.load(open("test2026.json"))["violence"]["threshold"]  # keep the operating point that was tested; re-picking it here is unstable (0.14)
pred=m.m.predict(feats("violence",2027,"B").to_numpy(float));ratio=np.exp(pred+m.sd*norm.isf(th))
assert ((ratio>=2)==(p>=th)).all()
d=json.load(gzip.open(P));old=np.array([a["ratio"] for a in d["areas"]])
o=c[["ratio_2024","ratio_2025"]].max(axis=1).to_numpy();
if d["version"]=="area_risk_v1": assert np.allclose(old,o)
for a,r in zip(d["areas"],ratio): a["ratio"]=round(float(r),3)
d.update(version="area_risk_v2_violence",ratio="forecast of violence+threat cases per resident / city median; >=2 = flagged (model/violence_v2, trained on 2023-2026Q3)")
with open(P,"wb") as raw,gzip.GzipFile(fileobj=raw,mode="wb",mtime=0,filename="") as f: f.write(json.dumps(d,ensure_ascii=False,separators=(",",":")).encode())
print("threshold",th,"sd",m.sd,"flagged old",(old>=2).sum(),"new",(ratio>=2).sum(),"both",((old>=2)&(ratio>=2)).sum())
