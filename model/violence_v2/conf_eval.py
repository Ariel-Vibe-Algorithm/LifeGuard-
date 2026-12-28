import paths
import sys,json,numpy as np,pandas as pd
sys.path.insert(0,str(paths.ROOT));import sound_danger as S;S.load();I=S._STATE["info"]
d_=pd.read_csv(paths.DATA/"sound_test_scores.csv.gz")          # one row per 1.5 s window (written by conf_score.py)
g=d_.drop_duplicates("fname")[["fname","kind","main","dev"]].reset_index(drop=True)
Z={f:(x.clap.to_numpy(),x.margin.to_numpy()) for f,x in d_.groupby("fname")}
def thr(r): 
    t=S.threshold(I["high_threshold"],r);a,b=S._STATE["model"]["platt"];return (np.log(t/(1-t))-b)/a
def fire(rule,m,T):
    o=[]
    for f in g.fname:
        c,d=Z[f];h=c>=T
        if rule=="a":o.append(h.any())
        if rule=="b":o.append((h&(d>=m)).any())
        if rule=="c":o.append(h.sum()>=2)
        if rule=="d":o.append((h&((d>=m)|(c>=1.3))).any())
    return np.array(o)
def rep(mask,rule,m,r):
    v=fire(rule,m,thr(r));k=g.kind.to_numpy();x=lambda q:(int(v[mask&(k==q)].sum()),int((mask&(k==q)).sum()));return dict(rule=rule,m=m,ratio=r,scream=x("scream"),shout=x("shout"),false=x("neg"))
dev=g.dev.to_numpy()
if sys.argv[1]=="dev":
    rows=[rep(dev,"a",0,1),rep(dev,"c",0,1)]+[rep(dev,q,m,1) for q in"bd" for m in(-6,-5,-4,-3,-2.5,-2,-1.5,-1,-.5,0,.5,1)]
    d=pd.DataFrame(rows);print(d.to_string());b=d.scream[0][0]/d.scream[0][1]
    ok=d[[b-s[0]/s[1]<=.05+1e-9 for s in d.scream]];c=ok.loc[[min(ok.index,key=lambda i:(ok.false[i][0],-ok.scream[i][0]))]].iloc[0];print(c.to_dict());json.dump({"rule":c.rule,"m":float(c.m)},open("conf_sel.json","w"))
else:
    s=json.load(open("conf_sel.json"))
    print(pd.DataFrame([rep(~dev,q,m,r) for r in(1,2,3) for q,m in(("a",0),(s["rule"],s["m"]),("c",0))]).to_string())
    k=g.kind.to_numpy()=="neg"
    for q,m in(("a",0),(s["rule"],s["m"])):
        v=fire(q,m,thr(1));print(q,g[k&~dev&v].main.value_counts().to_dict())
