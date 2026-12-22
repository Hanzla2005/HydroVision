import sys
from pathlib import Path
home=Path(__file__).resolve().parent
sys.path.insert(0,str(home.parent/"Phase 2"))
from fusion import *
from sklearn.decomposition import PCA
from pathlib import Path
flow=int(sys.argv[1])
dirs=home/f"flow{flow}"
dirs.mkdir(exist_ok=True)
p=root/"satellite"
z=np.load(p/"frozen448.npz")
ix=pd.Index(z["ids"]).get_indexer(q.index)
assert np.array_equal(z["ids"][ix],q.index.to_numpy()) and min(ix)>=0
feats=pd.DataFrame(z["features"][ix],index=q.index)
def calibrate(site,sensor):
    g=q[(q.id==site)&(q.sensor==sensor)]
    preds=pd.Series(np.nan,index=g.index)
    for yr in sorted(g.date.dt.year.unique()):
        # Even the first day of the year is separated by >90 d from calibration labels.
        cutoff=pd.Timestamp(min(yr,2021),1,1)-pd.Timedelta(days=91)
        train=g[g.primary&g.eligible_label&(g.date<cutoff)]
        test=g[g.date.dt.year==yr]
        if len(train)<15:continue
        model=make_pipeline(StandardScaler(),PCA(n_components=min(12,len(train)//3),svd_solver="full"))
        model.fit(feats.loc[train.index])
        x=pd.DataFrame(model.transform(feats.loc[g.index]),index=g.index)
        x.columns=x.columns.astype(str)
        x=x.join(g[["area","roi_fraction","square_fraction"]])
        assert x.index.equals(g.index)
        reg=make_pipeline(StandardScaler(),Ridge(alpha=10)).fit(x.loc[train.index],train.y)
        preds.loc[test.index]=reg.predict(x.loc[test.index])
    return preds
for site in ["chashma","mangla","tarbela"]:
    g=df[(df.id==site)&(df.parameter==lev)].set_index("date")
    T,A,_,fresh=sensors([site],g.index,2023)
    V=pd.DataFrame(index=g.index)
    for sensor in ["S1","S2"]:
        u=j[(j.id==site)&(j.sensor==sensor)&(j.delay_days==1)].set_index("date").reindex(g.index)
        V[sensor+"est"]=u.observation.map(calibrate(site,sensor)).where(u.fresh.eq(True))
    W=met(site,g.index)
    if flow:
        for par in [up,"downstream_discharge"]:
            f=h[(h.id==site)&(h.parameter==par)].set_index("date").y.reindex(g.index)
            W[par]=f
            for k in [7,30]:W[par+str(k)]=f.rolling(k,min_periods=k//2).mean()
    rows=[]
    for n in [3,7,21]:
        y=g.y.shift(-n).to_numpy()
        train,val,test=split(g.index,n,2023)
        target_dates=g.index+pd.Timedelta(days=n)
        train &= target_dates<=pd.Timestamp("2020-09-30")
        val &= target_dates<=pd.Timestamp("2022-09-30")
        observed=np.isfinite(y)
        # A common evaluation mask only. No future or blackout eligibility indicator is fed to models.
        delays=[0,1,3,7,14,21]
        common=observed.copy()
        for lag in delays:common &= g.y.shift(lag).notna().to_numpy()
        for lag in delays:
            s=g.y.shift(lag)
            tr=train&observed&s.notna().to_numpy()
            va=val&common
            te=test&common
            use=va|te
            r=pd.DataFrame(index=g.index[use])
            r["id"]=site;r["lead"]=n;r["delay"]=lag;r["actual"]=y[use]
            r["flow"]=flow
            r["role"]=np.where(va[use],"val","eval")
            r["fresh"]=fresh[use]
            X=features(s,n)
            # Same 91-day guard on calendar estimates for the first validation origin.
            past=g.y.loc[:"2020-09-30"]
            cal=past.groupby(past.index.strftime("%m%d")).median()
            def seasonal(d):return cal.reindex(d.strftime("%m%d")).fillna(past.median()).to_numpy()
            r["latest"]=s[use]
            r["season"]=seasonal(r.index+pd.Timedelta(days=n))
            r["anomaly"]=r.season+r.latest-seasonal(r.index-pd.Timedelta(days=lag))
            Z=X.join(W)
            for name,B in [("history",X),("met",Z),("flags",Z.join(T)),("area",Z.join(T).join(A)),("vision",Z.join(T).join(A).join(V))]:
                r[name]=fit("LGB",B,y,tr,use)
                r[name+"_delta"]=r.latest+fit("LGB",B,y-s.to_numpy(),tr,use)
            def choose(names):
                v=r[r.role=="val"]
                return min(names,key=lambda c:(v[c].where(v.fresh,v.reference) if "reference" in v else v[c]).sub(v.actual).abs().mean())
            base=choose(["latest","season","anomaly","history","history_delta","met","met_delta"])
            r["reference"]=r[base]
            r["baseline_name"]=base
            for name,options in [("quality",["flags","flags_delta"]),("content",["area","area_delta","vision","vision_delta"])]:
                winner=choose(options)
                r[name]=r[winner].where(r.fresh,r.reference)
                r[name+"_name"]=winner
            rows.append(r.reset_index())
        print(site,n,flush=True)
    pd.concat(rows).to_parquet(dirs/f"{site}.parquet",index=False)
