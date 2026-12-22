"""Observation support, eligibility, outage calendar and temporal partitions. No estimators."""
from sources import root,out,h,v,sid
import pandas as pd
import numpy as np

spl=root/"02_splits"
spl.mkdir(exist_ok=True)
x=pd.read_parquet(out/"hydro.parquet")
w=pd.read_parquet(out/"weather.parquet")
levels=x[x.parameter=="water_level"][["id","date","observed","p0_ok","value"]]
q=pd.read_parquet(out/"acquisitions.parquet")
q["id"]=q.site.map(sid)
q=q.merge(levels,on=["id","date"],how="left",validate="m:1")
q["has_label"]=q.observed.eq(True)
q["eligible_label"]=q.p0_ok.eq(True)&q.has_images
q["roi90_label"]=q.eligible_label&q.roi_fraction.ge(.90)
assert q.loc[q.has_images,"has_label"].sum()==3093
q[["id","date","sensor","observation","has_images","has_label","eligible_label","roi90_label","roi_fraction","square_fraction","status","assumed_available_utc"]].to_csv(out/"satellite_labels.csv",index=False)
q.groupby(["id","sensor"]).agg(candidates=("date","size"),saved=("has_images","sum"),labelled=("eligible_label","sum"),roi90=("roi90_label","sum")).to_csv(out/"sensor_support.csv")
a=pd.read_csv(h/"Major_Satellite_Indices/satellite_indices.csv")
b=pd.read_csv(h/"Fast_Images_256/quality_log.csv")
passed=b[b.status=="PASS_COVERAGE"].groupby(["site","month"]).sensor.nunique()
a["images_ok"]=a.set_index(["site","month"]).index.isin(passed[passed==2].index)
a["indices_ok"]=a.S1_status.eq("PASS")&a.S2_status.eq("PASS")&a.filter(regex="(_VV|_VH|_NDWI|_MNDWI|_km2)$").notna().all(axis=1)
a["id"]=a.site.map(sid)
a["date"]=pd.to_datetime(a.month)+pd.offsets.MonthEnd(0)
a["first_issue_day"]=a.date+pd.Timedelta(days=4)
a=a.merge(levels,how="left",on=["id","date"],validate="1:1")
c=pd.read_csv(v/"results/validation/common_samples.csv")
c["id"]=c.reservoir.map(sid)
c["date"]=pd.to_datetime(c.ground_truth_date)
a=a.merge(c[["id","date","ground_truth_level_m","split"]],on=["id","date"],how="left",validate="1:1")
a["legacy_common"]=a.split.notna()
a["qc_common"]=a.images_ok&a.indices_ok&a.p0_ok.eq(True)
a["label_difference_m"]=a.value-a.ground_truth_level_m
assert [len(a),a.images_ok.sum(),a.indices_ok.sum(),(a.images_ok&a.indices_ok).sum(),a.legacy_common.sum()]==[810,675,648,636,484]
a.to_csv(out/"monthly_reconciliation.csv",index=False)
print("monthly",a.qc_common.sum(),"membership differences",(a.legacy_common!=a.qc_common).sum(),"value differences",a.label_difference_m.abs().gt(.001).sum())
days=pd.date_range("1982-01-01","2025-12-31")
clock=pd.DataFrame({"date":days,"issue":days.tz_localize("UTC")+pd.Timedelta(hours=4)})
# Source acquisition times are start times. Separate an end-of-acquisition guard from the delay.
recent={}
joins=[]
for (site,sensor),g in q[q.has_images].groupby(["id","sensor"]):
    for delay in [1,3,7]:
        g=g.copy()
        g["ready"]=g.last_scene_utc+pd.Timedelta(hours=24*delay+1)
        z=pd.merge_asof(clock[clock.date.dt.year>=2014],g[["ready","observation","last_scene_utc","roi_fraction"]].sort_values("ready"),left_on="issue",right_on="ready",direction="backward")
        z["age_hours"]=(z.issue-z.last_scene_utc).dt.total_seconds()/3600
        z["fresh"]=z.age_hours.le(360)
        z["id"]=site
        z["sensor"]=sensor
        z["delay_days"]=delay
        joins.append(z)
        if delay==1:recent[site,sensor]=z.set_index("date").fresh.reindex(days,fill_value=False)
j=pd.concat(joins,ignore_index=True)
j.to_parquet(spl/"asof_satellite.parquet",index=False)
measured={i:g.set_index("date").p0_ok.reindex(days,fill_value=False).shift(1,fill_value=False) for i,g in levels.groupby("id")}
weather={i:g.set_index("first_issue_day").complete.reindex(days,fill_value=False).rolling(7).sum().eq(7) for i,g in w.groupby("id")}
corridors={"balloki":["ranjit_sagar"],"sidhnai":["ranjit_sagar"],"sulemanki":["bhakra","pong"],"islam":["bhakra","pong"]}
origins=[]
for (i,p),g in x.groupby(["id","parameter"]):
    ok=g.set_index("date").p0_ok.reindex(days,fill_value=False)
    base=ok.shift(1,fill_value=False) if g.country.iloc[0]=="India" else ok
    r=pd.DataFrame(index=days)
    r["id"]=i
    r["parameter"]=p
    r["origin_observed"]=base
    r["history30"]=base.rolling(30).sum().ge(21)
    r["local_weather"]=weather[i]
    ss=corridors.get(i,[i] if i in measured else [])
    r["reservoir_count"]=len(ss)
    r["all_recent"]=bool(ss)
    r["all_measured"]=bool(ss)
    r["all_weather"]=weather[i]
    for s in ss:
        r["all_recent"]&=recent[s,"S1"]|recent[s,"S2"]
        r["all_measured"]&=measured[s]
        if s in {"ranjit_sagar","bhakra","pong"}:
            r.loc["2023-01-01":,"all_measured"]=False
        r["all_weather"]&=weather[s]
    for n in [3,7,21]:
        r["target"+str(n)]=ok.shift(-n,fill_value=False)
        r["eligible"+str(n)]=r.origin_observed&r.history30&r["target"+str(n)]
    r["all_leads"]=r.eligible3&r.eligible7&r.eligible21
    origins.append(r.loc[g.date.min():g.date.max()].rename_axis("date").reset_index())
o=pd.concat(origins,ignore_index=True)
o.to_parquet(spl/"origin_flags.parquet",index=False)
o.groupby(["id","parameter"]).agg({c:"sum" for c in ["eligible3","eligible7","eligible21","all_leads"]}).to_csv(spl/"eligible_counts.csv")
# Inclusive calendar bounds. Evaluation truth must close within its block.
folds=[]
for name,start,end in [(f"replay_{y}",y,y) for y in range(2017,2023)]+[("post",2023,2025)]+[(f"event_{y}",y,y) for y in [2010,2020,2022,2023,2025]]:
    for role,lo,hi in [("train",1982,start-3),("validate",start-2,start-1),("evaluate",start,end)]:
        first=pd.Timestamp(lo,1,1)
        last=pd.Timestamp(hi,12,31)
        folds.append([name,role,first,last,last-pd.Timedelta(days=21)])
f=pd.DataFrame(folds,columns=["fold","role","first_origin","last_target","last_common_origin"])
f.to_csv(spl/"folds.csv",index=False)
stats=[]
for row in f.itertuples():
    for n in [3,7,21]:
        sub=o[o.date.between(row.first_origin,row.last_target-pd.Timedelta(days=n))&o["eligible"+str(n)]].copy()
        sub["joint"]=sub.all_recent&sub.all_weather
        sub["factorial"]=sub.joint&sub.all_measured
        sub["common"]=sub.all_leads&sub.date.le(row.last_common_origin)
        m=sub.groupby(["id","parameter"]).agg(eligible=("date","size"),first=("date","min"),last=("date","max"),weather=("local_weather","sum"),joint=("joint","sum"),factorial=("factorial","sum"),common=("common","sum")).reset_index()
        stats.append(m.assign(fold=row.fold,role=row.role,lead=n))
stats=pd.concat(stats,ignore_index=True)
stats.to_csv(spl/"fold_support.csv",index=False)
focus=stats[(stats.role=="evaluate")&stats.id.isin(corridors)&~stats.fold.str.startswith("event")]
focus.to_csv(spl/"eastern_support.csv",index=False)
print(focus[(focus.fold=="post")&(focus.lead==7)].to_string(index=False))
outages=[]
for r in f[f.role=="evaluate"].itertuples():
    for year in range(r.first_origin.year,r.last_target.year+1):
        for month in [1,4,7,10]:
            start=pd.Timestamp(year,month,1)
            for n in [7,30,90]:
                outages.append([r.fold,str(n)+"d",start,start+pd.Timedelta(days=n-1)])
    outages.append([r.fold,"permanent",r.first_origin,r.last_target])
pd.DataFrame(outages,columns=["fold","scenario","first_issue","last_issue"]).to_csv(spl/"outages.csv",index=False)
events=[]
retention=[]
for site,limit in {"balloki":90000,"sidhnai":60000,"sulemanki":120000,"islam":120000}.items():
    y=x[(x.id==site)&(x.parameter=="downstream_discharge")].sort_values("date")
    local=o[(o.id==site)&(o.parameter=="downstream_discharge")].set_index("date")
    for period,start,end in [("before",2015,2022),("post",2023,2025)]:
        base=y[y.date.dt.year.between(start,end)&y.p0_ok]
        for n in [3,7,21]:
            allowed=local[local["eligible"+str(n)]&(local.index.year>=start)]
            for group,part in base.groupby(base.value.ge(limit)):
                dates=part.date-pd.Timedelta(days=n)
                retention.append([site,period,n,"high" if group else "other",len(part),dates.isin(allowed.index).sum(),dates.isin(allowed[allowed.all_weather&allowed.all_recent].index).sum()])
    for year,g in y.groupby(y.date.dt.year):
        high=g.p0_ok&g.value.ge(limit)
        events.append([site,limit,year,len(g),g.p0_ok.sum(),high.sum()])
pd.DataFrame(events,columns=["id","high_cusecs","year","days","observed","high_days"]).to_csv(out/"event_support.csv",index=False)
pd.DataFrame(retention,columns=["id","period","lead","class","observed_days","eligible_days","joint_days"]).to_csv(out/"event_retention.csv",index=False)
print("origins",len(o),"joined",len(j),"QC acquisition labels",q.eligible_label.sum())
