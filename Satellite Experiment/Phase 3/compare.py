from pathlib import Path
import pandas as pd,numpy as np
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
home=Path(__file__).resolve().parent
old=home.parent/"Phase 2/satellite"
a=pd.read_csv(home/"samples.csv")
shape=np.load(home/"spatial.npz")
assert np.array_equal(shape["ids"],a.observation)
S=shape["features"]
z=np.load(old/"frozen448.npz")
ix=pd.Index(z["ids"]).get_indexer(a.observation)
assert min(ix)>=0 and np.array_equal(z["ids"][ix],a.observation.to_numpy())
F=z["features"][ix]
pred=pd.read_parquet(old/"level_predictions.parquet").set_index("observation")
pre=pd.read_csv(old/"level_scores.csv")
fine=pd.read_csv(home/"tuned/predictions.csv")
assert not fine.duplicated(["observation","seed","tuned"]).any()
assert len(fine)==len(pred)*6 and set(fine.observation)==set(pred.index)
tuned=fine.pivot(index="observation",columns=["tuned","seed"],values="prediction")
results=[];forecasts=[]
for (site,sensor),g in a.groupby(["id","sensor"]):
    train=g[g.role=="train"];hold=g[g.role!="train"].copy()
    y=train.value
    d=hold.set_index("observation")[["value","role","sensor","date","id"]].copy()
    assert np.allclose(pred.loc[d.index,"y"],d.value)
    for row in pre[(pre.id==site)&(pre.sensor==sensor)].itertuples():
        d[row.family]=pred.loc[d.index,row.choice]
    for op,name in [(0,"frozen_head"),(1,"tuned_head")]:
        d[name]=tuned.loc[d.index,op].mean(axis=1)
    e=make_pipeline(StandardScaler(),PCA(n_components=12,svd_solver="full")).fit(F[train.index]).transform(F)
    area=a[["area","roi_fraction","square_fraction"]].to_numpy()
    for variant,X in [("validity",S[:,128:]),("shape",np.column_stack([area,S])),("shape_rgb",np.column_stack([area,S,e]))]:
        losses={}
        for alpha in [1.,10.,100.,1000.]:
            reg=make_pipeline(StandardScaler(),Ridge(alpha=alpha)).fit(X[train.index],y)
            estimate=reg.predict(X[hold.index])
            val=hold.role.eq("val").to_numpy()
            losses[alpha]=(np.abs(estimate[val]-hold.value.to_numpy()[val]).mean(),estimate)
        choice=min(losses,key=lambda k:losses[k][0])
        d[variant]=losses[choice][1]
        d[variant+"_alpha"]=choice
    cols=["season","area_curve","img224","mix224","img448","mix448","validity","shape","shape_rgb","frozen_head","tuned_head"]
    assert np.isfinite(d[cols]).all().all()
    valid=d[d.role=="val"]
    test=d[d.role=="eval"]
    best=min(cols,key=lambda c:(valid[c]-valid.value).abs().mean())
    for col in cols:
        err=test[col]-test.value
        results.append([site,sensor,col,col==best,len(train),len(valid),len(test),(valid[col]-valid.value).abs().mean(),err.abs().mean(),np.sqrt((err**2).mean()),err.mean()])
    forecasts.append(d.reset_index())
score=pd.DataFrame(results,columns=["id","sensor","method","selected","train","val","test","val_mae","test_mae","rmse","bias"])
assert len(score)==132 and score.selected.sum()==12
pd.concat(forecasts).to_parquet(home/"level_predictions.parquet",index=False)
score.to_csv(home/"sensor_scores.csv",index=False)
m=score.groupby(["sensor","method"])[["val_mae","test_mae","rmse","bias"]].mean()
m.to_csv(home/"sensor_macro.csv")
print(m.round(3))
