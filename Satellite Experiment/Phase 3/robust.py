"""Post-diagnostic sensitivity. Clip inputs on training ranges and use a non-extrapolating tree control."""
from pathlib import Path
import pandas as pd,numpy as np
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.decomposition import PCA
home=Path(__file__).resolve().parent
a=pd.read_csv(home/"samples.csv")
z=np.load(home/"spatial.npz")
assert (z["ids"]==a.observation).all()
S=z["features"]
im=np.load(home.parent/"Phase 2/satellite/frozen448.npz")
ix=pd.Index(im["ids"]).get_indexer(a.observation)
assert min(ix)>=0 and np.array_equal(im["ids"][ix],a.observation)
F=im["features"][ix]
area=a[["area","roi_fraction","square_fraction"]].to_numpy()
pred=[];stats=[]
for (site,sensor),g in a.groupby(["id","sensor"]):
    tr=g[g.role=="train"].index
    te=g[g.role!="train"].index
    y=a.loc[tr,"value"]
    d=a.loc[te,["id","sensor","observation","value","role","date"]].copy()
    emb=StandardScaler().fit(F[tr]).transform(F)
    e=PCA(n_components=12,svd_solver="full").fit(emb[tr]).transform(emb)
    X=np.column_stack([area,S,e])
    norm=StandardScaler().fit(X[tr])
    d["max_abs_z"]=np.abs(norm.transform(X[te])).max(axis=1)
    d["feature"]=np.abs(norm.transform(X[te])).argmax(axis=1)
    guarded=norm.transform(X[te].clip(X[tr].min(0),X[tr].max(0)))
    d["guarded_ridge"]=Ridge(alpha=10).fit(norm.transform(X[tr]),y).predict(guarded).clip(y.min(),y.max())
    for name,data in [("area_tree",area),("shape_tree",X[:,:195]),("hybrid_tree",X)]:
        d[name]=ExtraTreesRegressor(n_estimators=200,max_features=.7,random_state=42,n_jobs=2).fit(data[tr],y).predict(data[te])
    for name in ["guarded_ridge","area_tree","shape_tree","hybrid_tree"]:
        assert d[name].between(y.min()-1e-6,y.max()+1e-6).all()
        for role,b in d.groupby("role"):
            err=(b[name]-b.value).abs()
            stats.append([site,sensor,role,name,len(err),err.mean(),np.sqrt((err**2).mean()),err.max()])
    pred.append(d)
pd.concat(pred).to_parquet(home/"guarded.parquet",index=False)
scores=pd.DataFrame(stats,columns=["id","sensor","role","method","n","mae","rmse","max_error"])
scores.to_csv(home/"guarded_scores.csv",index=False)
print(scores.query('role=="eval"').groupby(["sensor","method"]).agg(mae=("mae","mean"),rmse=("rmse","mean"),worst=("max_error","max")))
