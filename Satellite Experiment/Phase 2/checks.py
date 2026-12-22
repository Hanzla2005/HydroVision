"""Post-run integrity checks, monthly/annual summaries and scheduled fallback simulation."""
from base import *
import json,hashlib
out=root/"scores"
ref=pd.read_parquet(out/"weather_pairs.parquet")
idx=["date","id","parameter","lead","fold","role"]
truth=h[h.p0_ok].set_index(keys).value
def verify(d):
    assert not d.duplicated(idx).any()
    target=d.date+pd.to_timedelta(d.lead,unit="D")
    check=pd.MultiIndex.from_frame(d[keys].assign(date=target))
    assert np.allclose(truth.reindex(check).values,d.actual)
    assert (target.dt.year<np.where(d.role=="val",d.fold,np.where(d.fold==2023,2026,d.fold+1))).all()
    assert (d.date.dt.year>=np.where(d.role=="val",d.fold-2,d.fold)).all()
verify(ref)
score=pd.read_csv(root/"hydro_scores.csv")
current=score[(score.fold==2023)|score.id.isin(india)]
assert current[current.model=="H"].shape[0]==123
for name in ["H","season","direct","delta","HW","xgb","pool1","pool5","local","local_direct"]:
    expected=(ref.fold.eq(2023)|ref.id.isin(india)) if name in ["pool1","pool5"] else np.ones(len(ref),bool)
    assert np.array_equal(ref[name].notna(),expected)
    assert np.isfinite(ref.loc[expected,name]).all() and (ref.loc[expected,name]>=0).all()
support=pd.read_csv(spl/"fold_support.csv")
for (i,p,n,yr,role),g in ref.groupby(["id","parameter","lead","fold","role"]):
    fold="post" if yr==2023 else f"replay_{yr}"
    b=support[(support.fold==fold)&(support.id==i)&(support.parameter==p)&(support.lead==n)&(support.role==("validate" if role=="val" else "evaluate"))]
    assert len(b)==1 and int(b.eligible.iloc[0])==len(g)
    eligible=o[(o.id==i)&(o.parameter==p)&o["eligible"+str(n)]]
    assert g.date.isin(eligible.date).all()
    if role=="val":
        available=[c for c in ["season","persist","anomaly","decay","ridge","direct","delta","xgb","lag14","lag90","fifth","pool1","pool5","GRU"] if g[c].notna().all()]
        assert np.isclose((g.H-g.actual).abs().mean(),min((g[c]-g.actual).abs().mean() for c in available))
wide=ref[((ref.fold==2023)|ref.id.isin(india))&(ref.role=="eval")].copy()
wide["group"]=np.where(wide.id.isin(india),"india_level",wide.parameter)
stats=[]
for (i,p,n),g in wide.groupby(["id","group","lead"]):
    for name in ["H","persist","season","delta","direct","pool1","pool5","xgb","local","local_direct","HW"]:
        y=g.actual;pred=g[name];err=pred-y
        rho=pred.corr(y) if pred.std()>0 and y.std()>0 else np.nan
        kge=1-np.sqrt((rho-1)**2+(pred.std()/y.std()-1)**2+(pred.mean()/y.mean()-1)**2) if y.std()>0 and y.mean()>0 else np.nan
        nse=1-(err**2).sum()/((y-y.mean())**2).sum() if y.std()>0 else np.nan
        stats.append([i,p,n,name,len(g),err.abs().mean(),np.sqrt((err**2).mean()),err.mean(),kge,nse])
stats=pd.DataFrame(stats,columns=["id","group","lead","model","n","mae","rmse","bias","kge","nse"])
stats.to_csv(out/"benchmarks.csv",index=False)
stats.pivot_table(index=["group","lead"],columns="model",values="mae").to_csv(out/"group_mae.csv")
paired=pd.read_parquet(out/"paired.parquet")
verify(paired)
for c in ["Satellite","NoImage","Flags","Policy","Water","Level"]:
    assert paired[c].ge(0).all() and np.isfinite(paired[c]).all()
    if c!="NoImage":assert paired.loc[~paired.joint,c].equals(paired.loc[~paired.joint,"NoImage"])
sel=pd.read_csv(out/"selection.csv")
for r in sel.itertuples():
    g=paired[(paired.id==r.id)&(paired.fold==r.fold)&(paired.lead==r.lead)]
    if r.arm in ["Flags","Water","Level","Vision"]:g=g[g.joint]
    assert np.allclose(g[r.arm],g[r.choice])
outages=pd.read_csv(spl/"outages.csv",parse_dates=["first_issue","last_issue"])
details=[]
for (i,year),g in paired[(paired.role=="eval")&(paired.fold<2023)&paired.factorial].groupby(["id","fold"]):
    for n in ["7d","30d","90d","permanent"]:
        windows=outages[(outages.fold==f"replay_{year}")&(outages.scenario==n)]
        blocked=np.zeros(len(g),bool)
        for a in windows.itertuples():blocked|=g.date.between(a.first_issue,a.last_issue).to_numpy()
        sub=g[blocked]
        for r in sub.itertuples():
            details.append([i,year,n,r.date,r.actual,r.timing_direct,r.area_direct,r.measured_timing,r.measured_area])
blk=pd.DataFrame(details,columns=["id","year","duration","date","actual","missing_flags","missing_area","present_flags","present_area"])
assert not blk.duplicated(["id","duration","date"]).any()
for col in blk.columns[5:]:blk[col]=(blk[col]-blk.actual).abs()
blk.groupby(["id","duration"]).agg(n=("actual","size"),**{c:(c,"mean") for c in blk.columns[5:]}).to_csv(out/"blocked.csv")
r=pd.concat([pd.read_parquet(f) for f in sorted((root/"reservoir").glob("*.parquet"))])
assert r.id.nunique()==3
r["parameter"]=lev;r["fold"]=2023
for k,g in r.groupby("delay"):verify(g)
assert r.groupby(["id","date","lead"]).size().eq(4).all()
assert np.allclose(r.loc[~r.fresh,"reference"],r.loc[~r.fresh,"content"])
t=r[r.role=="eval"].copy()
res=[]
for (i,n,delay),g in t.groupby(["id","lead","delay"]):
    m=[(g[c]-g.actual).abs().mean() for c in ["reference","quality","content","latest","season","met","area","vision"]]
    res.append([i,n,delay,len(g),g.fresh.sum(),g.baseline_name.iloc[0],g.content_name.iloc[0],*m,1-m[2]/m[0],1-m[2]/m[1]])
pd.DataFrame(res,columns=["id","lead","delay","n","fresh","baseline","selected","reference","quality","content","latest","season","met","area","vision","skill","vs_quality"]).to_csv(out/"reservoir_scores.csv",index=False)
bs=[]
for lag in [0,7,30,90]:
    v=t[(t.lead==7)&(t.delay==lag)]
    for c in ["reference","quality"]:
        vals=np.stack([v.assign(err=(v[m]-v.actual).abs()).pivot(index="date",columns="id",values="err").reindex(pd.date_range("2023-01-01","2025-12-24")).to_numpy() for m in [c,"content"]])
        N=vals.shape[1]
        rng=np.random.default_rng(20261220)
        ids=((rng.integers(0,N,size=(2000,19,1))+np.arange(60))%N).reshape(2000,-1)[:,:N]
        x,y=np.nanmean(vals,axis=1).mean(axis=1)
        a,b=[np.nanmean(z[ids],axis=1).mean(axis=1) for z in vals]
        bs.append([lag,c,x,y,1-y/x,*np.percentile(1-b/a,[2.5,97.5])])
pd.DataFrame(bs,columns=["delay","control","control_mae","content_mae","skill","low","high"]).to_csv(out/"level_intervals.csv",index=False)
# No fitted models reported as deployment artifacts.
summary={"status":"PASS","reference_rows":len(ref),"paired_rows":len(paired),"level_latency_rows":len(r),"checks":["target equality","fold dates","P0 support by station lead and fold","nonnegative flow","validation-based hydrological selection","routing and fallback","latency common samples"]}
(root/"study_verification.json").write_text(json.dumps(summary,indent=2))
print(summary)
