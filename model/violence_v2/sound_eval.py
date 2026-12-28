import paths
import sys,glob,os,numpy as np,pandas as pd
sys.path.insert(0,str(paths.ROOT))
import sound_danger as S
from scipy.io import wavfile
from scipy.signal import resample_poly
from math import gcd
from multiprocessing import Pool
def rd(p):
    sr,x=wavfile.read(p);x=x.astype(np.float32)/(32768 if x.dtype==np.int16 else 2147483648 if x.dtype==np.int32 else 1)
    if x.ndim>1:x=x.mean(1)
    g=gcd(sr,16000);return resample_poly(x,16000//g,sr//g) if sr!=16000 else x
def f(a):
    src,cl,p=a;S.load()
    try:return src,cl,os.path.basename(p),S.clap_score(rd(p))
    except Exception as e:return src,cl,os.path.basename(p),None
if __name__=="__main__":
    m=pd.read_csv(glob.glob("au/esc/*/meta/esc50.csv")[0]);d=os.path.dirname(glob.glob("au/esc/*/audio/*.wav")[0])
    J=[("esc50",r.category,f"{d}/{r.filename}") for r in m.groupby("category").head(20).itertuples()]
    n=pd.read_csv("au/ns.csv");w={os.path.basename(p):p for p in glob.glob("au/ns/**/*.wav",recursive=True)}
    fc=[k for k in n.columns if n[k].astype(str).isin(w).mean()>.5];cc=[k for k in n.columns if "lass" in k and n[k].dtype!=int]
    print(n.columns.tolist(),fc,cc)
    if fc:
        J+=[("nonspeech7k",getattr(r,"cl"),w[r.fn]) for r in pd.DataFrame({"cl":n[cc[-1]],"fn":n[fc[0]].astype(str)}).itertuples() if r.fn in w]
    print(len(J))
    with Pool(2) as p: R=p.map(f,J,chunksize=10)
    pd.DataFrame(R,columns=["src","cls","file","score"]).to_csv("sound_scores.csv",index=False);print("done")
