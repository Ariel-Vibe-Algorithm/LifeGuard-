import paths
import sys,os,json,hashlib,numpy as np,pandas as pd
os.environ["OMP_NUM_THREADS"]="1"
sys.path.insert(0,str(paths.ROOT));sys.path.insert(0,str(paths.ROOT/"model/violence_v2"))
import sound_danger as S
from sound_eval import rd
from multiprocessing import Pool
Y=None
def f(a):
    global Y
    if Y is None:
        from research_tools.yamnet_detector import Yamnet
        Y=Yamnet();S.load()
    try:
        x=rd(f"au/fsd/FSD50K.eval_audio/{a}.wav")[:15*16000];W=S.windows(x)
        cs,_=S.window_details(x);return a,cs,np.stack([Y.analyze(np.pad(w,(0,max(0,15600-len(w)))).astype(np.float32),16000)[0].max(0) for w in W])
    except Exception as e: return a,None,str(e)
NEG=["Laughter","Cheering","Crowd","Child_speech_and_kid_speaking","Applause","Crying_and_sobbing","Sneeze","Cough","Singing","Speech","Dog","Cat","Bird","Clapping","Walk_and_footsteps","Music","Whispering","Breathing","Gasp","Sigh","Burping_and_eructation","Chatter","Conversation"]
if __name__=="__main__":
    g=pd.read_csv("au/gt/FSD50K.ground_truth/eval.csv");info=json.load(open("au/md/FSD50K.metadata/eval_clips_info_FSD50K.json"))
    L=g.labels.str.split(",").map(set);pos=L.map(lambda s:"Screaming" in s);sh=L.map(lambda s:bool(s&{"Shout","Yell"}))&~pos
    main=L.map(lambda s:next((n for n in NEG if n in s),None));neg=~pos&~sh&main.notna()
    g["kind"]=np.where(pos,"scream",np.where(sh,"shout","neg"));g["main"]=main
    g=g[pos|sh|neg];n=g[g.kind=="neg"].groupby("main",group_keys=False).head(110)
    g=pd.concat([g[g.kind!="neg"],n]);g["up"]=[info[str(i)]["uploader"] for i in g.fname]
    g["dev"]=[int(hashlib.sha256(u.encode()).hexdigest(),16)%2==0 for u in g.up]
    print(g.groupby("kind").size(),g[g.kind=="neg"].main.value_counts().to_dict(),g.groupby(["kind","dev"]).size(),flush=True)
    pass
    with Pool(2) as p:R=p.map(f,g.fname.tolist(),chunksize=8)
    bad=[r for r in R if r[1] is None];print("failed",len(bad),bad[:2])
    import sound_confirm as C;ix=C._index();K=g.set_index("fname");rows=[]
    for f_,c,y in R:
        if c is None: continue
        m=np.log(y[:,ix["scream"]].max(1)+1e-4)-np.log(y[:,ix["confuser"]].max(1)+1e-4);k=K.loc[f_]
        rows+=[dict(fname=f_,kind=k.kind,main=k["main"],dev=k.dev,window=i,clap=float(c[i]),margin=float(m[i])) for i in range(len(c))]
    pd.DataFrame(rows).to_csv(paths.DATA/"sound_test_scores.csv.gz",index=False,compression={"method":"gzip","mtime":0});print("done")
