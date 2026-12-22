"""Add a frozen-encoder downstream branch before scoring the flow test."""
from fusion import *
from sklearn.decomposition import PCA
p=root/"satellite"
z=np.load(p/"frozen448.npz")
lookup=pd.Index(z["ids"])
positions=lookup.get_indexer(q.index)
assert np.array_equal(z["ids"][positions],q.index.to_numpy()) and (positions>=0).all()
features448=pd.DataFrame(z["features"][positions],index=q.index)
@lru_cache(None)
def image_estimate(site,sensor,year):
    g=q[(q.id==site)&(q.sensor==sensor)]
    feat=features448.loc[g.index]
    assert feat.index.equals(g.index)
    pred=pd.Series(np.nan,index=g.index)
    for cutoff in sorted({min(yr,year-2) for yr in g.date.dt.year}):
        train=g[g.eligible_label&g.primary&(g.date.dt.year<cutoff)]
        sub=g[g.date.dt.year.clip(upper=year-2)==cutoff]
        if len(train)<15:continue
        assert train.date.max()<sub.date.min()
        model=make_pipeline(StandardScaler(),PCA(n_components=min(12,len(train)//3),svd_solver="full"))
        model.fit(feat.loc[train.index])
        matrix=pd.DataFrame(model.transform(feat),index=g.index)
        matrix.columns=matrix.columns.astype(str)
        matrix=matrix.join(g[["area","roi_fraction","square_fraction"]])
        assert matrix.index.equals(g.index)
        reg=make_pipeline(StandardScaler(),Ridge(alpha=10))
        reg.fit(matrix.loc[train.index],train.y)
        pred.loc[sub.index]=reg.predict(matrix.loc[sub.index])
    return pred
rows=[];level_predictions=[]
for i in focus:
    g=df[(df.id==i)&(df.parameter==up)].set_index("date")
    sites=parents[i]
    C=context(i,g.index)
    X,W,G=inputs(i,g,7)
    for year in range(2017,2024):
        T,A,_,fresh=sensors(sites,g.index,year)
        V=pd.DataFrame(index=g.index)
        for site in sites:
            for sensor in ["S1","S2"]:
                l=image_estimate(site,sensor,year)
                level_predictions.append(l.rename("estimate_m").to_frame().assign(fold=year).reset_index())
                u=j[(j.id==site)&(j.sensor==sensor)&(j.delay_days==1)].set_index("date").reindex(g.index)
                V[site+sensor+"m"]=u.observation.map(l).where(u.fresh.eq(True))
        B=pd.concat([X,W,G,C,T,V],axis=1)
        s,Y,tr,va,te,r=task(g,7,year)
        use=va|te
        r["vision_direct"]=fit("LGB",B,Y,tr,use).clip(0)
        r["vision_delta"]=(s[use].to_numpy()+fit("LGB",B,Y-s.to_numpy(),tr,use)).clip(0)
        rows.append(r.reset_index())
        print(i,year,flush=True)
pd.concat(rows).to_parquet(root/"vision.parquet",index=False)
pd.concat(level_predictions).to_csv(p/"forward_image_estimates.csv",index=False)
