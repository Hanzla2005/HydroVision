"""Independent checks on serialized P0 outputs. Run without Python optimization."""
from sources import root,out,sha,sid
from pathlib import Path
import pandas as pd
import numpy as np
import json,sys
assert __debug__
s=root/"02_splits"
o=pd.read_parquet(s/"origin_flags.parquet")
x=pd.read_parquet(out/"hydro.parquet")
k=["id","parameter","date"]
assert len(o)==len(x)==634803 and not o.duplicated(k).any()
assert o.groupby(k[:2]).ngroups==41
assert (x.p0_ok<=x.observed).all() and not x.loc[x.review_flag,"p0_ok"].any()
truth=x[x.p0_ok].set_index(k).index
def probe(table,delta):
    return pd.MultiIndex.from_frame(table[k].assign(date=table.date+pd.to_timedelta(delta,unit="D"))).isin(truth)
origin=probe(o,-o.id.isin(["bhakra","pong","ranjit_sagar"]).astype(int))
assert np.array_equal(origin,o.origin_observed)
for n in [3,7,21]:
    assert np.array_equal(probe(o,n),o["target"+str(n)])
    assert (o["eligible"+str(n)]==(origin&o.history30&o["target"+str(n)])).all()
assert (o.all_leads==(o.eligible3&o.eligible7&o.eligible21)).all()
edges=pd.read_csv(out/"edges_v1.csv")
assert len(edges)==20 and not edges.duplicated(["source","target"]).any()
nodes=set(o.id)
assert nodes==set(edges.source)|set(edges.target)
for i in range(21):
    sources=nodes-set(edges[edges.source.isin(nodes)].target)
    assert sources
    nodes-=sources
    if not nodes:break
assert not nodes
w=pd.read_parquet(out/"weather.parquet")
assert (w.first_issue_day-w.Date).dt.days.eq(3).all()
assert not w[["Rain","RH2M","T2M"]].eq(-999).any().any()
a=pd.read_csv(out/"monthly_reconciliation.csv",parse_dates=["first_issue_day","date"])
assert (a.first_issue_day>a.date).all() and a.legacy_common.equals(a.qc_common)
assert a.loc[a.legacy_common,"label_difference_m"].abs().le(.001).all()
j=pd.read_parquet(s/"asof_satellite.parquet")
assert not j.duplicated(["date","id","sensor","delay_days"]).any()
q=pd.read_parquet(out/"acquisitions.parquet")
q["id"]=q.site.map(sid)
assert q.observation.is_unique
j=j[j.ready.notna()].copy()
assert (j.ready<=j.issue).all() and (j.age_hours>=24*j.delay_days+1).all()
assert j.fresh.eq(j.age_hours<=360).all()
assert j.observation.isin(q[q.has_images].observation).all()
for (i,sensor,delay),g in j.groupby(["id","sensor","delay_days"]):
    available=q[(q.id==i)&(q.sensor==sensor)&q.has_images].last_scene_utc.sort_values()+pd.Timedelta(hours=24*delay+1)
    pos=available.searchsorted(g.issue,side="right")-1
    assert (pos>=0).all() and (available.iloc[pos].array==g.ready.array).all()
f=pd.read_csv(s/"folds.csv",parse_dates=["first_origin","last_target","last_common_origin"])
support=pd.read_csv(s/"fold_support.csv",parse_dates=["first","last"])
for name,g in f.groupby("fold"):
    assert list(g.role)==["train","validate","evaluate"]
    assert (g.last_target.iloc[:-1].values<g.first_origin.iloc[1:].values).all()
    assert (g.last_target-g.last_common_origin).dt.days.eq(21).all()
z=support.merge(f,on=["fold","role"],validate="m:1")
assert (z["first"]>=z.first_origin).all()
assert (z["last"]+pd.to_timedelta(z.lead,unit="D")<=z.last_target).all()
assert (z.factorial<=z.joint).all() and (z.joint<=z.eligible).all()
assert not o[(o.date.dt.year>2022)&o.id.isin(["balloki","sidhnai","sulemanki","islam"])].all_measured.any()
t=pd.read_csv(s/"outages.csv",parse_dates=["first_issue","last_issue"]).merge(f[f.role=="evaluate"],on="fold")
assert (t.first_issue>=t.first_origin).all() and (t.last_issue<=t.last_target).all()
for n in [7,30,90]:
    b=t[t.scenario==str(n)+"d"]
    assert (b.last_issue-b.first_issue).dt.days.eq(n-1).all()
for row in pd.read_csv(out/"sources.csv").itertuples():
    assert sha(Path(row.source))==row.sha256
rec=dict(status="PASS",python=sys.version,pandas=pd.__version__,numpy=np.__version__,series=41,days=len(o),accepted=int(x.p0_ok.sum()),folds=f.fold.nunique(),outage_windows=len(t),satellite_rows=len(q),monthly_matched=int(a.qc_common.sum()),checks=["source digests","unique station series dates","all eligible origins and target dates checked against QC table","quarantine exclusions","graph topology","weather delay and flags","monthly membership and label parity","latest available satellite and age","fold boundaries","outage calendar","post-2022 eastern measurement block"])
(root/"verification.json").write_text(json.dumps(rec,indent=2))
pd.DataFrame([(p.relative_to(root).as_posix(),p.stat().st_size,sha(p)) for p in sorted(root.rglob("*")) if p.is_file() and p.name!="checksums.csv"],columns=["path","bytes","sha256"]).to_csv(root/"checksums.csv",index=False)
print(rec)
