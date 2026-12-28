from exp import *
import hashlib
sel=json.load(open("selection.json"));out={}
bk=np.array([int(hashlib.sha256(f"{u.split(':')[0]}:{u}".encode()).hexdigest(),16)%100 for u in us])<20
rng=np.random.default_rng(0);B=rng.integers(0,len(us),(5000,len(us)))
def f2v(t,p):
    tp=(t&p)[B].sum(1);fp=((1-t)&p)[B].sum(1);fn=(t&(1-p))[B].sum(1);return 5*tp/(5*tp+4*fn+fp)
for tgt in RT:
    mn,fs=sel[tgt].split("/");m,p,th=run(tgt,fs,mn,[2023,2024,2025],2026);t=y(tgt,2026).to_numpy()
    r={k:v.to_numpy() for k,v in rules(tgt,2026).items()};r["model"]=(p>=th).astype(int)
    # descriptive: model at the same number of flags as either_year
    k=r["either_year"].sum();q=np.zeros(len(t),int);q[np.argsort(-p)[:k]]=1;r["model_same_flags"]=q
    print("\n==",tgt,"2026 positives",t.sum(),"th",round(th,2),"test areas",bk.sum())
    print(pd.DataFrame({k:sc(t,v) for k,v in r.items()}).T.to_string());print("AP",average_precision_score(t,p),"ll",log_loss(t,p))
    base=f2v(t,r["either_year"])
    for k in("model","model_same_flags"):
        d=f2v(t,r[k])-base;print(k,"F2 diff",round(d.mean(),3),np.percentile(d,[2.5,97.5]).round(3))
    print("calibration");b=pd.cut(p,[-1,.05,.2,.5,.8,1.01]);print(pd.DataFrame({"p":p,"t":t}).groupby(b).agg(n=("t","size"),pred=("p","mean"),real=("t","mean")).round(3).to_string())
    e=pd.DataFrame({"city":c.city.values,"name":c.area_name.values,"r24":RT[tgt][2024].values,"r25":RT[tgt][2025].values,"r26":RT[tgt][2026].values,"p":p,"t":t,"m":r["model"]},index=us).round(2)
    e.to_csv(f"test2026_{tgt}.csv",encoding="utf-8-sig");print("missed\n",e[(e.t==1)&(e.m==0)].to_string())
    fpn=e[(e.t==0)&(e.m==1)];print("FP r26 >=1.7:",(fpn.r26>=1.7).sum(),"of",len(fpn))
    out[tgt]={k:sc(t,v) for k,v in r.items()}|{"threshold":float(th)}
json.dump(out,open("test2026.json","w"),indent=1)
a,b=y("total",2025),y("violence",2025);print("\n2025 total vs violence",pd.crosstab(a,b))
