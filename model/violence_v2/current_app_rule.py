"""The rule the app ships today (all cases, either of the last two years) scored on 2026 violence, next to the new model."""
from exp import *
t=y("violence",2026).to_numpy();a=rules("total",2026)["either_year"].to_numpy();m=pd.read_csv("test2026_violence.csv",index_col=0).m.to_numpy()
print(pd.DataFrame({"app_today":sc(t,a),"model":sc(t,m)}).T.to_string())
rng=np.random.default_rng(0);d=[]
for _ in range(5000):
    i=rng.integers(0,len(t),len(t));d.append(sc(t[i],m[i])["F2"]-sc(t[i],a[i])["F2"])
print("F2 diff CI",np.percentile(d,[2.5,97.5]).round(3))
