from pathlib import Path
import pandas as pd,numpy as np
out=Path(__file__).resolve().parent
home=out.parent/"Phase 3"
sites=["chashma","mangla","tarbela"]
lags=[0,1,3,7,14,21]
h=pd.read_parquet(out.parent/"01_audit/hydro.parquet")
q=pd.read_csv(home/"forward_proxy.csv",parse_dates=["date","fit_end"])
j=pd.read_parquet(home.parent/"02_splits/asof_satellite.parquet")
j=j[j.fresh&j.id.isin(sites)&j.date.dt.year.ge(2021)&j.delay_days.eq(1)].sort_values("last_scene_utc").drop_duplicates(["id","date"],keep="last")
j=j.merge(q[["observation","proxy","date","fit_end"]].rename(columns={"date":"pass_date"}),on="observation",validate="m:1")
assert j.proxy.notna().all() and (j.ready<=j.issue).all() and (j.fit_end<j.pass_date).all()
results=[]
for site in sites:
    b=h[h.id.eq(site)&h.parameter.eq("water_level")].set_index("date")
    past=b.value.where(b.p0_ok).loc[:"2020-09-30"]
    lookup={}
    for length in range(3,43):
        diff=past.shift(-length)-past
        for day in range(1,367):
            dist=np.abs(diff.index.day_of_year-day)
            lookup[length,day]=diff[(dist<=15)|(dist>=351)].median()
    def delta(dates,target):
        return np.array([lookup[(t-a).days,a.day_of_year] for a,t in zip(dates,target)])
    for flow in [0,1]:
        data=pd.read_parquet(home/f"flow{flow}"/(site+".parquet"))
        for (lead,lag),t in data.groupby(["lead","delay"]):
            t=t.merge(j[j.id.eq(site)][["date","pass_date","proxy","observation"]],on="date",how="left",validate="1:1")
            origin=t.date-pd.Timedelta(days=lag)
            target=t.date+pd.Timedelta(days=lead)
            t["gauge_rule"]=t.latest+delta(origin,target)
            t["newer"]=t.pass_date>origin
            t["proxy_rule"]=t.proxy+delta(t.pass_date.fillna(origin),target)
            val=t.role=="val"
            for name,left,right,mask in [("gauge","reference","gauge_rule",t.latest.notna()),("timing","gauge","quality",t.newer),("updated","gauge","proxy_rule",t.newer)]:
                def blend(w):return t[left]+w*(t[right]-t[left]).where(mask,0.)
                weight=min([0,.25,.5,.75,1],key=lambda w:(blend(w)[val]-t.actual[val]).abs().mean())
                t[name]=blend(weight)
                t[name+"_weight"]=weight
            assert np.allclose(t.loc[~t.newer,"updated"],t.loc[~t.newer,"gauge"])
            lo,hi=past.quantile([.1,.9])
            t["tail"]=np.select([t.actual<=lo,t.actual>=hi],["low","high"],default="middle")
            t["anchor"]=origin
            results.append(t)
d=pd.concat(results,ignore_index=True)

keys=["flow","id","date","delay"]
old=pd.read_parquet(home/"update_forecasts.parquet").set_index(keys).sort_index()
new=d.query("lead==7").set_index(keys).sort_index()
assert old.index.equals(new.index) and np.allclose(old.updated,new.updated)
t=d.query("role=='eval'").copy()
assert len(t)==12*(3091+3067+2983)
t.to_parquet(out/"predictions.parquet",index=False)
cols=["gauge","timing","updated"]
for c in cols:t[c]=(t[c]-t.actual).abs()
def score(g,extra,file):
    k=["flow","lead","delay"]+extra
    z=g.groupby(k+["id"])[cols].mean()
    z.to_csv(out/(file+"_sites.csv"))
    r=z.groupby(k).mean()
    r["n"]=g.groupby(k).size()
    r["sites"]=z.groupby(k).size()
    r["skill"]=1-r.updated/r.gauge
    r.to_csv(out/(file+".csv"))
score(t,[],"summary")
score(t,["tail"],"tails")
v=t[(t.anchor-pd.Timestamp("2023-01-01")).dt.days%28==0]
v=v.groupby(["flow","lead","id","anchor"]).filter(lambda g:sorted(g.delay)==lags)
score(v,[],"outages")
rng=np.random.default_rng(20261220)
intervals=[]
for (flow,n),g in t.groupby(["flow","lead"]):
    index=pd.date_range("2023-01-01",pd.Timestamp("2025-12-31")-pd.Timedelta(days=n))
    N=len(index)
    ix=((rng.integers(0,N,size=(2000,int(np.ceil(N/60)),1))+np.arange(60))%N).reshape(2000,-1)[:,:N]
    counts=np.array([np.bincount(v,minlength=N) for v in ix],dtype=float)
    def stats(c):
        fields=g.pivot(index="date",columns=["delay","id"],values=c).sort_index(axis=1).reindex(index)
        assert list(fields.columns.levels[0])==lags
        a=fields.to_numpy()
        boot=(counts@np.nan_to_num(a))/(counts@np.isfinite(a).astype(float))
        return fields.mean().values.reshape(6,3).mean(axis=1),boot.reshape(2000,6,3).mean(axis=2)
    y,Y=stats("updated")
    scores=[];replays=[]
    for control in ["gauge","timing"]:
        x,X=stats(control)
        scores.append(1-y/x);replays.append(1-Y/X)
    scores=np.array(scores)
    replays=np.stack(replays,axis=1)
    scale=replays.std(axis=0,ddof=1)
    critical=np.percentile(np.max(np.abs((replays-scores)/np.maximum(scale,1e-12)),axis=(1,2)),95)
    for j,c in enumerate(["gauge","timing"]):
        for k,lag in enumerate(lags):
            skill=scores[j,k];rad=critical*scale[j,k]
            intervals.append([flow,n,lag,c,skill,*np.percentile(replays[:,j,k],[2.5,97.5]),skill-rad,skill+rad])
ci=pd.DataFrame(intervals,columns=["flow","lead","delay","control","skill","low","high","sim_low","sim_high"])
ci.to_csv(out/"update_intervals.csv",index=False)
