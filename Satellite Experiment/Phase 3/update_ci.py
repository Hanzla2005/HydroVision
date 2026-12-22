from pathlib import Path
import pandas as pd
import numpy as np
home=Path(__file__).resolve().parent
lags=[0,1,3,7,14,21]
t=pd.read_parquet(home/'stress.parquet').query('fold==2023 and delivery==1').copy()
assert len(t)==3067*12
t['lead']=7
for col in ['updated','gauge']:t[col]=(t[col]-t.actual).abs()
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
    for control in ["gauge"]:
        x,X=stats(control)
        scores.append(1-y/x);replays.append(1-Y/X)
    scores=np.array(scores)
    replays=np.stack(replays,axis=1)
    scale=replays.std(axis=0,ddof=1)
    critical=np.percentile(np.max(np.abs((replays-scores)/np.maximum(scale,1e-12)),axis=(1,2)),95)
    for j,c in enumerate(["gauge"]):
        for k,lag in enumerate(lags):
            skill=scores[j,k];rad=critical*scale[j,k]
            intervals.append([flow,n,lag,c,skill,*np.percentile(replays[:,j,k],[2.5,97.5]),skill-rad,skill+rad])
ci=pd.DataFrame(intervals,columns=["flow","lead","delay","control","skill","low","high","sim_low","sim_high"])
ci.to_csv(home/"update_intervals.csv",index=False)
