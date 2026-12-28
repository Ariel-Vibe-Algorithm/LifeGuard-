"""Per-area yearly/quarterly/type counts 2021-2026 for the 530 areas in cleaned.csv + land use, area, geometry."""
import paths
import pandas as pd,numpy as np,json,gzip,urllib.request,urllib.parse
R=str(paths.ROOT)+"/"
c=pd.read_csv(R+"dashboard/data/cleaned.csv",encoding="utf-8-sig")
m={}
for u in c.unit:
    y,p=u.split(":")
    for q in p.split("+"): m[int(y)*10000+int(q)]=u
fr=[]
for y in range(2021,2027):
    d=pd.read_csv(f"raw_{y}.csv",dtype={"FictiveIDNumber":str})
    d=d[d.YeshuvKod.isin(c.yeshuv.unique())]
    d["unit"]=d.StatisticAreaKod.map(m); print(y,len(d),d.unit.notna().sum(),d.Year.unique(),d.Quarter.unique())
    fr.append(d.dropna(subset=["unit"]).assign(year=y))
d=pd.concat(fr)
o=pd.DataFrame({"case":pd.factorize(d.year.astype(str)+d.FictiveIDNumber)[0],**{k:d[k] for k in ["unit","year","Quarter","StatisticGroup","StatisticType"]}})
o.sort_values(["unit","year","Quarter","case","StatisticType"]).to_csv(paths.DATA/"crime_records_2021_2026.csv.gz",index=False,encoding="utf-8",compression={"method":"gzip","mtime":0})
q=d.groupby(["unit","year","Quarter"]).FictiveIDNumber.nunique().rename("n").reset_index(); q.to_csv("quarters.csv",index=False)
y=d.groupby(["unit","year"]).FictiveIDNumber.nunique().unstack(fill_value=0).reindex(c.unit)
for k in (2023,2024,2025):
    e=y[k].values-c[f"cases_{k}"].values; print(k,"diff vs repo: equal",(e==0).mean(),"sum",e.sum(),"max",abs(e).max())
print(y.sum()); print((y==0).sum())
y123=d[(d.year<2026)&d.Quarter.isin(["Q1","Q2","Q3"])|(d.year==2026)]
print(d.groupby(["year","Quarter"]).FictiveIDNumber.nunique().unstack())
print(d.StatisticGroup.value_counts())
y.to_csv("years.csv")
g=[]
for s in c.yeshuv.unique():
    u="https://services8.arcgis.com/JcXY3lLZni6BK4El/arcgis/rest/services/statistical_areas_2022/FeatureServer/0/query?"+urllib.parse.urlencode({"where":f"SEMEL_YISHUV={s}","outFields":"SEMEL_YISHUV,STAT_2022,COD_TIFKUD,Shape__Area","outSR":2039,"geometryPrecision":0,"maxAllowableOffset":5,"f":"json"})
    r=json.load(urllib.request.urlopen(urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"})))
    assert "features" in r and not r.get("exceededTransferLimit"); g+=r["features"]
with open(paths.DATA/"areas_geo.json.gz","wb") as fh, gzip.GzipFile(fileobj=fh,mode="wb",mtime=0,filename="") as z: z.write(json.dumps(g).encode())
print(len(g)); print(pd.Series([f["attributes"]["COD_TIFKUD"] for f in g]).value_counts())
