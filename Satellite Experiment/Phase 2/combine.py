from base import *
files=lambda p:pd.concat([pd.read_parquet(f) for f in sorted((root/p).glob("*.parquet"))],ignore_index=True)
d=files("hydro")
k=["id","parameter","date","lead","fold","role"]
p=files("pool")
assert not d.duplicated(k).any() and not p.duplicated(k).any()
d=d.merge(p[k+["pool1","pool5","actual"]],on=k,how="left",validate="1:1",suffixes=("","_p"))
assert d.actual_p.notna().sum()==len(p)
assert np.allclose(d.dropna(subset=["actual_p"]).actual,d.actual_p.dropna())
d=d.drop(columns="actual_p")
folder=root/"neural"
seq=pd.read_csv(folder/"keys.csv",parse_dates=["date"])
f=np.load(folder/"input.npz")
gru=[]
for j,n in enumerate([3,7,21]):
    pred=seq[["id","date"]].copy()
    pred["parameter"]=up
    pred["fold"]=2023
    pred["lead"]=n
    pred["role"]=np.where(f["M"][:,j]==2,"val","eval")
    for seed in [11,23,42,67,101]:
        pred["seed"+str(seed)]=(seq.start+seq.scale*np.load(folder/f"pred{seed}.npz")["pred"][:,j]).clip(lower=0)
    pred["GRU"]=pred.filter(regex="^seed").mean(axis=1)
    gru.append(pred[f["M"][:,j]>=2])
gru=pd.concat(gru)
d=d.merge(gru,on=k,how="left",validate="1:1")
assert d.GRU.count()==len(gru)
metrics=[]
for key,g in d.groupby(["id","parameter","lead","fold"]):
    cols=[c for c in g if c not in k+["actual","scale"] and g[c].notna().all()]
    v=g[g.role=="val"]
    t=g[g.role=="eval"]
    scores={c:(v[c]-v.actual).abs().mean() for c in cols}
    winner=min((c for c in cols if not c.startswith("seed")),key=scores.get)
    d.loc[g.index,"H"]=g[winner]
    for c in cols+["H"]:
        nm=winner if c=="H" else c
        diff=t[nm]-t.actual
        metrics.append([*key,c,nm,len(v),len(t),scores[nm],diff.abs().mean(),(diff.pow(2).mean())**.5,diff.mean(),diff.abs().mean()/g.scale.iloc[0]])
assert d.H.ge(0).all()
d.to_parquet(root/"reference.parquet",index=False)
pd.DataFrame(metrics,columns=["id","parameter","lead","fold","model","chosen","nval","ntest","validation","mae","rmse","bias","scaled"]).to_csv(root/"hydro_scores.csv",index=False)
print(len(metrics),len(d))
