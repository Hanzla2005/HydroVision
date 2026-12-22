from pathlib import Path
import pandas as pd,numpy as np,json
home=Path(__file__).resolve().parent
lags=[0,1,3,7,14,21]
x=pd.read_parquet(home.parent/"01_audit/hydro.parquet")
truth=x[x.p0_ok&x.parameter.eq("water_level")].set_index(["id","date"]).value
data=[]
for folder in ["flow0","flow1","earlier"]:
    a=pd.concat([pd.read_parquet(home/folder/(site+".parquet")) for site in ["chashma","mangla","tarbela"]],ignore_index=True)
    if folder=="earlier":a["lead"]=7;a["flow"]=0
    else:a["fold"]=2023
    data.append(a)
d=pd.concat(data,ignore_index=True)
assert set(d.delay)==set(lags)
key=["id","date","fold","lead","flow"]
assert not d.duplicated(key+["delay"]).any()
assert d.groupby(key).delay.size().eq(6).all()
assert np.isfinite(d[["actual","latest","quality","reference","content"]]).all().all()
target=d.date+pd.to_timedelta(d.lead,unit="D")
assert np.allclose(truth.reindex(pd.MultiIndex.from_arrays([d.id,target])),d.actual)
assert np.allclose(truth.reindex(pd.MultiIndex.from_arrays([d.id,d.date-pd.to_timedelta(d.delay,unit="D")])),d.latest)
assert ((d.role.eq("eval")&(d.date.dt.year>=d.fold)&(target.dt.year<=d.fold.replace(2023,2025)))|(d.role.eq("val")&(d.date.dt.year>=d.fold-2)&(target.dt.year<=d.fold-1)&((target.dt.year<d.fold-1)|(target.dt.month<=9)))).all()
for c in ["quality","content"]:
    assert np.allclose(d.loc[~d.fresh,c],d.loc[~d.fresh,"reference"])
group=["id","fold","flow","lead","delay"]
summary=[]
for k,t in d.groupby(group):
    v=t[t.role=="val"];w=t[t.role=="eval"]
    row=[*k,len(v),len(w),int(w.fresh.sum())]
    for c,options in [("reference",["latest","season","anomaly","history","history_delta","met","met_delta"]),("quality",["flags","flags_delta"]),("content",["area","area_delta","vision","vision_delta"])]:
        mse=lambda col: (v[col].where(v.fresh,v.reference) if c!="reference" else v[col]).sub(v.actual).abs().mean()
        nm=min(options,key=mse)
        expected=t[nm].where(t.fresh,t.reference) if c!="reference" else t[nm]
        assert np.allclose(expected,t[c])
        row.extend([nm,(w[c]-w.actual).abs().mean()])
    summary.append(row)
s=pd.DataFrame(summary,columns=group+["nval","ntest","fresh","ref_name","reference","quality_name","quality","content_name","content"])
s["skill"]=1-s.content/s.reference
s["skill_quality"]=1-s.content/s.quality
s.to_csv(home/"site_scores.csv",index=False)
t=d[(d.role=="eval")&d.fold.eq(2023)].copy()
for c in ["reference","quality","content"]:t[c]=(t[c]-t.actual).abs()
agg=s.groupby(["fold","flow","lead","delay"])[["reference","quality","content"]].mean().reset_index()
agg["skill"]=1-agg.content/agg.reference
agg["vs_quality"]=1-agg.content/agg.quality
agg.to_csv(home/"delay_macro.csv",index=False)
t.groupby(["flow","lead","delay","id",t.date.dt.year])[["reference","quality","content"]].mean().to_csv(home/"by_year.csv")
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
    y,Y=stats("content")
    scores=[];replays=[]
    for control in ["reference","quality"]:
        x,X=stats(control)
        scores.append(1-y/x);replays.append(1-Y/X)
    scores=np.array(scores)
    replays=np.stack(replays,axis=1)
    scale=replays.std(axis=0,ddof=1)
    critical=np.percentile(np.max(np.abs((replays-scores)/np.maximum(scale,1e-12)),axis=(1,2)),95)
    for j,c in enumerate(["reference","quality"]):
        for k,lag in enumerate(lags):
            skill=scores[j,k];rad=critical*scale[j,k]
            intervals.append([flow,n,lag,c,skill,*np.percentile(replays[:,j,k],[2.5,97.5]),skill-rad,skill+rad])
ci=pd.DataFrame(intervals,columns=["flow","lead","delay","control","skill","low","high","sim_low","sim_high"])
ci.to_csv(home/"intervals.csv",index=False)
ab=pd.read_parquet(home/"ablation_predictions.parquet")
assert len(ab)==len(t[t.flow.eq(0)])
assert np.allclose(ab.actual,truth.reindex(pd.MultiIndex.from_arrays([ab.id,ab.date+pd.to_timedelta(ab.lead,unit="D")])))
assert not ab.duplicated(["id","date","delay","lead"]).any()
assert not ab.merge(t[t.flow.eq(0)],on=["id","date","lead","delay"],how="left",indicator=True)._merge.ne("both").any()
report=dict(status="PASS",rows=len(d),delays=lags,leads=sorted(t.lead.unique().tolist()),test_dates=t.groupby("lead").size().div(12).astype(int).to_dict(),checks=["source target parity","allowed lag parity","same days across delays","chronological boundaries","validation selections","stale satellite fallback","matched 7-arm dates"])
(home/"verification.json").write_text(json.dumps(report,indent=2))
print(report)
print(agg.query("fold==2023 and lead==7").round(4).to_string(index=False))
