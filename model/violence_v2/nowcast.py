"""Does updating the area level as new quarters arrive beat keeping last calendar year's level? violence target, per quarter."""
from exp import *
from scipy.stats import nbinom
d=rec[rec.vio];q=d.groupby(["unit","year","Quarter"]).FictiveIDNumber.nunique().unstack([1,2],fill_value=0).reindex(us,fill_value=0)
cols=[(y,f"Q{k}") for y in YEARS for k in range(1,5) if (y,f"Q{k}") in q.columns];n=q[cols].to_numpy(float);C=len(cols)
pop=c["pop"].to_numpy(float);city=c.city.to_numpy();E=np.zeros_like(n)
for ci in np.unique(city): i=city==ci;E[i]=pop[i,None]*n[i].sum(0)/pop[i].sum()
med=lambda r:r/pd.Series(r).groupby(city).transform("median").to_numpy()
def filt(phi,k0=1.):
    a=np.full(len(us),k0);b=np.full(len(us),k0);M=np.zeros_like(n);ll=np.zeros(C)
    for t in range(C):
        M[:,t]=a/b;ll[t]=nbinom.logpmf(n[:,t],a,b/(b+E[:,t])).mean();a=phi*a+n[:,t]+(1-phi)*k0;b=phi*b+E[:,t]+(1-phi)*k0
    return M,ll
yr=np.array([x[0] for x in cols]);dev=(yr>=2023)&(yr<=2025)
S={p:filt(p)[1][dev].mean() for p in(.3,.5,.6,.7,.8,.9,.95,1.)};print("dev loglik by forgetting factor",{k:round(v,4) for k,v in S.items()})
phi=max(S,key=S.get);M,ll=filt(phi);print("phi",phi,"half-life quarters",np.log(.5)/np.log(phi) if phi<1 else None)
def ev(ts,name):
    A={"static (last calendar year)":[], "updated each quarter":[]};T=[];
    for t in ts:
        y0=yr[t]-1;i=yr==y0;st=med(n[:,i].sum(1)/pop);T.append((med(n[:,t]/pop)>=2).astype(int))
        A["static (last calendar year)"].append(st);A["updated each quarter"].append(med(M[:,t]))
    T=np.concatenate(T);print(name,"pos",T.sum())
    R={k:np.concatenate(v) for k,v in A.items()}
    for k,v in R.items(): print("  ",k,sc(T,(v>=2).astype(int)),"AP",round(average_precision_score(T,v),3))
    rng=np.random.default_rng(0);N=len(us);ds=[]
    Z=T.reshape(-1,N);P=[(v>=2).astype(int).reshape(-1,N) for v in R.values()]
    for _ in range(3000):
        i=rng.integers(0,N,N);ds.append(sc(Z[:,i].ravel(),P[1][:,i].ravel())["F2"]-sc(Z[:,i].ravel(),P[0][:,i].ravel())["F2"])
    print("   F2 diff CI",np.percentile(ds,[2.5,97.5]).round(3))
ev([t for t in range(C) if yr[t]in(2024,2025) and cols[t][1]!="Q1"],"DEV 2024-25 Q2-Q4")
ev([t for t in range(C) if yr[t]==2026 and cols[t][1]!="Q1"],"TEST 2026 Q2-Q3")
