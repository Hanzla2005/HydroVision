"""Earlier replay and alternate telemetry availability. Seven day lead only."""
from fusion import *
from sklearn.decomposition import PCA
p=root/"satellite"
outdir=root/"replication"
outdir.mkdir(exist_ok=True)
z=np.load(p/"frozen448.npz")
ix=pd.Index(z["ids"]).get_indexer(q.index)
assert min(ix)>=0 and np.array_equal(z["ids"][ix],q.index.to_numpy())
feat=pd.DataFrame(z["features"][ix],index=q.index)
@lru_cache(None)
def prep(i,sensor,yr):
    g=q[(q.id==i)&(q.sensor==sensor)]
    train=g[g.primary&g.eligible_label&(g.date<pd.Timestamp(yr,1,1)-pd.Timedelta(days=91))]
    if len(train)<15:return pd.Series(np.nan,index=g.index)
    t=make_pipeline(StandardScaler(),PCA(n_components=min(12,len(train)//3),svd_solver="full"))
    t.fit(feat.loc[train.index])
    d=pd.DataFrame(t.transform(feat.loc[g.index]),index=g.index)
    d.columns=d.columns.astype(str)
    d=d.join(g[["area","roi_fraction","square_fraction"]])
    return pd.Series(make_pipeline(StandardScaler(),Ridge(alpha=10)).fit(d.loc[train.index],train.y).predict(d),index=g.index)
for i in ["chashma","mangla","tarbela"]:
    g=df[(df.id==i)&(df.parameter==lev)].set_index("date")
    W=met(i,g.index)
    C=pd.DataFrame(index=g.index)
    for par in [up,"downstream_discharge"]:
        f=h[(h.id==i)&(h.parameter==par)].set_index("date").y.reindex(g.index)
        C[par]=f
        for k in [7,30]:C[par+str(k)]=f.rolling(k,min_periods=k//2).mean()
    y=g.y.shift(-7).to_numpy()
    common=np.isfinite(y)
    for k in [0,7,30,90]:common &=g.y.shift(k).notna().to_numpy()
    result=[]
    for year in [2020,2021,2022,2023]:
        T,A,_,fresh=sensors([i],g.index,year)
        V=pd.DataFrame(index=g.index)
        for sensor in ["S1","S2"]:
            b=q[(q.id==i)&(q.sensor==sensor)]
            values=pd.Series(np.nan,index=b.index)
            for yr in b.date.dt.year.unique():
                loc=b.index[b.date.dt.year==yr]
                values.loc[loc]=prep(i,sensor,min(yr,year-2)).loc[loc]
            u=j[(j.id==i)&(j.sensor==sensor)&(j.delay_days==1)].set_index("date").reindex(g.index)
            V[sensor+"est"]=u.observation.map(values).where(u.fresh.eq(True))
        train,val,test=split(g.index,7,year)
        last=pd.Timestamp(year-3,9,30)
        target=g.index+pd.Timedelta(days=7)
        train &= target<=last
        val &= target<=pd.Timestamp(year-1,9,30)
        past=g.y.loc[:last]
        cal=past.groupby(past.index.strftime("%m%d")).median()
        def seasonal(d):return cal.reindex(d.strftime("%m%d")).fillna(past.median()).to_numpy()
        for lag in ([0,30,90] if year<2023 else [30,90]):
            s=g.y.shift(lag)
            tr=train&np.isfinite(y)&s.notna().to_numpy()
            va=val&common
            te=test&common
            use=va|te
            X=features(s,7)
            Z=X.join(W)
            if year==2023:Z=Z.join(C)
            r=pd.DataFrame(index=g.index[use])
            r["id"]=i;r["fold"]=year;r["delay"]=lag;r["actual"]=y[use]
            r["flow_available"]=year==2023
            r["role"]=np.where(va[use],"val","eval")
            r["latest"]=s[use]
            r["season"]=seasonal(r.index+pd.Timedelta(days=7))
            r["anomaly"]=r.season+r.latest-seasonal(r.index-pd.Timedelta(days=lag))
            for name,B in [("history",X),("met",Z),("flags",Z.join(T)),("area",Z.join(T).join(A)),("vision",Z.join(T).join(A).join(V))]:
                r[name]=fit("LGB",B,y,tr,use)
                r[name+"_delta"]=r.latest+fit("LGB",B,y-s.to_numpy(),tr,use)
            v=r[r.role=="val"]
            for name,opts in [("reference",["latest","season","anomaly","history","history_delta","met","met_delta"]),("quality",["flags","flags_delta"]),("content",["area","area_delta","vision","vision_delta"])]:
                nm=min(opts,key=lambda c:(v[c]-v.actual).abs().mean())
                r[name]=r[nm] if name=="reference" else r[nm].where(fresh[use],r.reference)
                r[name+"_name"]=nm
            result.append(r.reset_index())
        print(i,year,flush=True)
    pd.concat(result).to_parquet(outdir/f"{i}.parquet",index=False)
