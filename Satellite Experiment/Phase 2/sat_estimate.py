from base import *
from sklearn.decomposition import PCA
from sklearn.isotonic import IsotonicRegression
p=root/"satellite"
a=pd.read_csv(audit/"satellite_labels.csv",parse_dates=["date"])
a=a[a.has_images].merge(pd.read_csv(p/"area.csv"),on="observation",validate="1:1")
a=a.merge(h[h.parameter==lev][["id","date","y"]],on=["id","date"],how="left",validate="m:1")
assert a.eligible_label.eq(a.y.notna()).all()
a["month"]=a.date.dt.month
# Label-blind deduplication for level scoring only, most complete pass first.
a=a.sort_values(["roi_fraction","square_fraction","observation"],ascending=[False,False,True]).reset_index(drop=True)
a["primary"]=~a.duplicated(["id","sensor","date"])
F={}
for size in [224,448]:
    z=np.load(p/f"frozen{size}.npz")
    lookup=pd.Index(z["ids"])
    positions=lookup.get_indexer(a.observation)
    assert lookup.is_unique and a.index.equals(pd.RangeIndex(len(a))) and (positions>=0).all()
    assert np.array_equal(z["ids"][positions],a.observation.to_numpy())
    F[size]=z["features"][positions]
    assert np.isfinite(F[size]).all()
score=[];oof=[]
for (site,sensor),g in a.groupby(["id","sensor"]):
    last=2022 if site in india else 2025
    start=last-1 if site in india else 2023
    labelled=g[g.eligible_label&g.primary]
    # Fixed last 2 years in India, last 3 in Pakistan. Train until preceding validation year.
    for year in range(2017,2026):
        train=labelled[labelled.date.dt.year<year]
        test=g[g.date.dt.year==year]
        if len(train)<15 or test.empty:continue
        model=IsotonicRegression(increasing=True,out_of_bounds="clip").fit(train.area,train.y)
        oof.append(test[["id","date","observation","sensor"]].assign(estimated_m=model.predict(test.area),last_training=train.date.max()))
    train=labelled[labelled.date.dt.year<start-1]
    test=labelled[labelled.date.dt.year>=start-1].copy()
    print(site,sensor,len(train),len(test),flush=True)
    if len(train)<10 or test.empty:continue
    test["role"]=np.where(test.date.dt.year==start-1,"val","eval")
    test["season"]=test.month.map(train.groupby("month").y.median()).fillna(train.y.median())
    test["area_curve"]=IsotonicRegression(increasing=True,out_of_bounds="clip").fit(train.area,train.y).predict(test.area)
    test["train_n"]=len(train)
    test["train_end"]=train.date.max()
    tr=train.index
    te=test.index
    for size,feats in F.items():
        n=min(12,len(train)//3)
        pca=make_pipeline(StandardScaler(),PCA(n_components=n,svd_solver="full"))
        pca.fit(feats[tr])
        E=pca.transform(feats)
        for name,matrix in [(f"img{size}",E),(f"mix{size}",np.column_stack([E,a.area,a.roi_fraction,a.square_fraction]))]:
            for alpha in [1.,10.,100.]:
                model=make_pipeline(StandardScaler(),Ridge(alpha=alpha)).fit(matrix[tr],train.y)
                test[name+"_"+str(int(alpha))]=model.predict(matrix[te])
    score.append(test)
pred=pd.concat(score)
pred.to_parquet(p/"level_predictions.parquet",index=False)
O=pd.concat(oof)
assert (O.last_training<O.date).all() and O.observation.is_unique
O.to_csv(p/"prior_level.csv",index=False)
stats=[]
for (site,sensor),g in pred.groupby(["id","sensor"]):
    v=g[g.role=="val"]
    t=g[g.role=="eval"]
    if len(v)<3 or len(t)<3:continue
    for name in ["season","area_curve","img224","mix224","img448","mix448"]:
        cols=[c for c in g if c==name or c.startswith(name+"_")]
        best=min(cols,key=lambda c:(v[c]-v.y).abs().mean())
        stats.append([site,sensor,name,best,len(v),len(t),(v[best]-v.y).abs().mean(),(t[best]-t.y).abs().mean()])
pd.DataFrame(stats,columns=["id","sensor","family","choice","nval","ntest","validation_mae","test_mae"]).to_csv(p/"level_scores.csv",index=False)
