import paths
import pandas as pd,numpy as np,json,gzip,sys,warnings
from shapely.geometry import Polygon
from shapely.ops import unary_union
from sklearn.linear_model import LogisticRegression,Ridge
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.model_selection import GroupKFold,cross_val_predict
from sklearn.metrics import log_loss,average_precision_score
from scipy.stats import norm
warnings.filterwarnings("ignore")
VIO={"(תקיפה (למעט עובדי ציבור","איומים","חבלה גופנית חמורה","קטטות והפרעות ברחובות","תקיפת עובדי צבור בתפקיד","שוד בנסיבות חמורות","שוד","תקיפה לשם גניבה","חטיפת ארנקים","סחיטה","רצח","נסיון לרצח","עבירות אחרות כלפי חיי אדם","ידוי אבנים","נשקתחמושת וחמרי נפץ","הטרדה מינית","מעשה מגונה בכח","אינוס בכח או באיומים"}
c=pd.read_csv(paths.ROOT/"dashboard/data/cleaned.csv",encoding="utf-8-sig").set_index("unit")
rec=pd.read_csv(paths.DATA/"crime_records_2021_2026.csv.gz").rename(columns={"case":"FictiveIDNumber"}); rec["vio"]=rec.StatisticType.isin(VIO)
YEARS=range(2021,2027)
def cnt(d): return d.groupby(["unit","year"]).FictiveIDNumber.nunique().unstack(fill_value=0).reindex(index=c.index,columns=YEARS,fill_value=0)
def ratio(n,eps=0.0):
    r=(n+eps).div(c["pop"],axis=0); return r/r.groupby(c.city).transform("median")
N={"total":cnt(rec),"violence":cnt(rec[rec.vio])}
RT={k:ratio(v) for k,v in N.items()}
H2={k:ratio(cnt(d[d.Quarter.isin(["Q3","Q4"])]),.5) for k,d in (("total",rec),("violence",rec[rec.vio]))}
SH={g:cnt(rec[rec.StatisticGroup==g]).div(N["total"]) for g in ["עבירות כלפי הרכוש","עבירות מרמה","עבירות כלפי המוסר"]}
SH["vio"]=N["violence"].div(N["total"])
geo={}
for f in json.load(gzip.open(paths.DATA/"areas_geo.json.gz")):
    a=f["attributes"]; geo[(a["SEMEL_YISHUV"],a["STAT_2022"])]=(unary_union([Polygon(r).buffer(0) for r in f["geometry"]["rings"] if len(r)>3]),a["COD_TIFKUD"])
G={};use={}
for u in c.index:
    y,p=u.split(":");ps=[geo[(int(y),int(q))] for q in sorted(set(p.split("+")))]
    G[u]=unary_union([x[0] for x in ps]);use[u]=int(any(x[1]!=1 for x in ps))
area=pd.Series({u:g.area/1e6 for u,g in G.items()})
us=list(c.index);NB={u:[v for v in us if v!=u and c.yeshuv[v]==c.yeshuv[u] and G[u].distance(G[v])<30] for u in us}
cent=pd.Series(G).map(lambda g:g.centroid)
def nb(s): return pd.Series({u:(s[NB[u]].mean() if NB[u] else 0.) for u in us})
L=lambda s:np.log(s.clip(lower=.05))
def feats(tgt,T,fs):
    R=RT[tgt];a,b=R[T-1],R[T-2]
    x=pd.DataFrame({"l1":L(a),"l2":L(b),"mx":np.log(np.maximum(a,b).clip(lower=.05)),"chg":a-b,"pop":np.log(c["pop"]),"visitor":c.is_visitor_area})
    if fs in"BC":
        x["h2"]=L(H2[tgt][T-1]);x["other"]=L(RT["violence" if tgt=="total" else "total"][T-1])
        for k,v in SH.items(): x["sh_"+k]=(v[T-1]+v[T-2])/2
    if fs=="C":
        x["dens"]=np.log(c["pop"]/area);x["use"]=pd.Series(use);x["nb"]=nb(L(a))
        x["city_sd"]=L(a).groupby(c.city).transform("std")
    return x
def y(tgt,T): return (RT[tgt][T]>=2).astype(int)
class RegP:
    """ridge on log ratio, then P(log ratio >= log 2) from out-of-fold residual spread"""
    def fit(s,X,yy,lt,g):
        s.m=make_pipeline(StandardScaler(),Ridge(5.));o=cross_val_predict(s.m,X,lt,groups=g,cv=GroupKFold(5))
        s.sd=1.4826*np.median(abs(lt-o)); s.sd=max(s.sd,np.std((lt-o)[(o>.2)&(o<1.2)])); s.m.fit(X,lt);return s
    def p(s,X): return norm.sf((np.log(2)-s.m.predict(X))/s.sd)
class Clf:
    def __init__(s,m): s.m=m
    def fit(s,X,yy,lt,g): s.m.fit(X,yy);return s
    def p(s,X): return s.m.predict_proba(X)[:,1]
MODELS={"regression":RegP,"logistic":lambda:Clf(make_pipeline(StandardScaler(),LogisticRegression(C=.3,max_iter=2000))),
 "boosting":lambda:Clf(HistGradientBoostingClassifier(max_depth=3,learning_rate=.05,max_iter=100,min_samples_leaf=20,random_state=0))}
def sc(t,p):
    t,p=np.asarray(t),np.asarray(p);tp=int((p&t).sum());fp=int((p&(1-t)).sum());fn=int(((1-p)&t).sum())
    return dict(TP=tp,FN=fn,FP=fp,recall=round(tp/(tp+fn),3),precision=round(tp/max(tp+fp,1),3),acc=round(float((t==p).mean()),3),F2=round(5*tp/(5*tp+4*fn+fp),3))
GRID=np.arange(.05,.951,.01)
def run(tgt,fs,mn,trainT,T):
    X=pd.concat([feats(tgt,t,fs) for t in trainT]).to_numpy(float);yy=np.concatenate([y(tgt,t) for t in trainT])
    lt=np.concatenate([L(RT[tgt][t]) for t in trainT]);g=np.tile(np.arange(len(us)),len(trainT))
    oof=np.zeros(len(yy))
    for a,b in GroupKFold(5).split(X,yy,g): oof[b]=MODELS[mn]().fit(X[a],yy[a],lt[a],g[a]).p(X[b])
    f2=lambda t:sc(yy,(oof>=t).astype(int))["F2"]; th=max(GRID,key=f2)
    m=MODELS[mn]().fit(X,yy,lt,g);return m,m.p(feats(tgt,T,fs).to_numpy(float)),th
def rules(tgt,T):
    a,b=RT[tgt][T-1],RT[tgt][T-2];return {"always_no":0*(a>=2).astype(int),"last_year":(a>=2).astype(int),"either_year":((a>=2)|(b>=2)).astype(int)}
def dev():
    ch={}
    for tgt in RT:
        rows=[]
        for T,tr in ((2024,[2023]),(2025,[2023,2024])):
            for k,v in rules(tgt,T).items(): rows.append(dict(m=k,T=T,**sc(y(tgt,T),v)))
            for fs in"ABC":
                for mn in MODELS:
                    _,p,th=run(tgt,fs,mn,tr,T);t=y(tgt,T)
                    rows.append(dict(m=f"{mn}/{fs}",T=T,ll=log_loss(t,np.clip(p,1e-4,1-1e-4)),ap=average_precision_score(t,p),th=th,**sc(t,(p>=th).astype(int))))
        d=pd.DataFrame(rows);a=d.groupby("m")[["ll","ap","recall","precision","F2"]].mean().sort_values("ll").round(3)
        print("\n==",tgt,"positives",{T:int(y(tgt,T).sum()) for T in range(2023,2026)});print(a.to_string());ch[tgt]=a.index[0];a.to_csv(f"dev_{tgt}.csv")
    json.dump(ch,open("selection.json","w"));print(ch)
if __name__=="__main__": dev()
