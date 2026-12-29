"""Retrain the locked recipe on targets 2023-2026 (2026 = Q1-Q3) and write the next forecast into models/area_risk.json.gz (same schema).
Areas are matched by code, and the misplaced ones (boundary_check.py) are left out of the app."""
from exp import *
import gzip
from boundary_check import MIN_OVERLAP,mask,write
P=paths.ROOT/"models/area_risk.json.gz"
m,p,th=run("violence","B","regression",[2023,2024,2025,2026],2027)
th=json.load(open("test2026.json"))["violence"]["threshold"]  # keep the operating point that was tested; re-picking it here is unstable (0.14)
pred=m.m.predict(feats("violence",2027,"B").to_numpy(float));ratio=pd.Series(np.exp(pred+m.sd*norm.isf(th)),index=us)
assert ((ratio>=2)==(p>=th)).all()
ov=pd.read_csv(paths.DATA/"boundary_overlap.csv",index_col="unit").overlap;d=mask(json.load(gzip.open(P)),us,set(ov.index[ov<MIN_OVERLAP]))
k=[a["unit"] for a in d["areas"]];old=np.array([a["ratio"] for a in d["areas"]])
o=c[["ratio_2024","ratio_2025"]].max(axis=1).loc[k].to_numpy()
if d["version"]=="area_risk_v1": assert np.allclose(old,o)
for a in d["areas"]: a["ratio"]=round(float(ratio[a["unit"]]),3)
d.update(version="area_risk_v2_violence",ratio="forecast of violence+threat cases per resident / city median; >=2 = flagged (model/violence_v2, trained on 2023-2026Q3)")
write(d);new=ratio[k].to_numpy()
print("threshold",th,"sd",m.sd,"flagged old",(old>=2).sum(),"new",(new>=2).sum(),"both",((old>=2)&(new>=2)).sum())
