from base import *
out=root/"scores"
out.mkdir(exist_ok=True)
key=["date","id","parameter","lead","fold","role"]
def join(x,y,match=False):
    z=x.merge(y,on=key,how="left",validate="1:1",suffixes=("","_y"))
    mask=z.actual_y.notna()
    assert len(y)==mask.sum() and (not match or mask.all())
    assert np.allclose(z.loc[mask,"actual"],z.loc[mask,"actual_y"])
    return z.drop(columns=["actual_y","scale_y"])
D=join(pd.read_parquet(root/"reference.parquet"),pd.read_parquet(root/"weather.parquet"),True)
cells=["id","parameter","lead","fold"]
summary=[]
def select(g,names):
    names=[c for c in names if c in g and g[c].notna().all()]
    v=g[g.role=="val"]
    return min(names,key=lambda c:(v[c]-v.actual).abs().mean())
def score(g,names,labs):
    v=g[g.role=="val"]
    t=g[g.role=="eval"]
    for c in names:
        if not g[c].notna().all():continue
        err=t[c]-t.actual
        summary.append([*labs,c,len(t),(v[c]-v.actual).abs().mean(),err.abs().mean(),err.mean(),np.sqrt((err**2).mean()),err.abs().mean()/t.scale.iloc[0]])
for k,g in D.groupby(cells):
    nm=select(g,["local","local_direct","regional","regional_direct"])
    g=g.copy()
    g["HW"]=g[nm]
    score(g,["H","direct","delta","local","local_direct","regional","regional_direct","weather_only","HW"],k)
    D.loc[g.index,"HW"]=g.HW
D.to_parquet(out/"weather_pairs.parquet",index=False)
def save_scores(path):
    pd.DataFrame(summary,columns=cells+["model","n","val","mae","bias","rmse","scaled"]).to_csv(out/path,index=False)
save_scores("weather_scores.csv")
summary=[]
F=pd.concat([pd.read_parquet(root/"fusion"/(i+".parquet")) for i in east],ignore_index=True)
D=D[(D.parameter==up)&D.id.isin(east)&((D.lead==7)|(D.fold==2023))]
D=join(join(D,F,True),pd.read_parquet(root/"search.parquet"))
D=join(D,pd.read_parquet(root/"vision.parquet"))
choices=[];output=[]
for k,g in D.groupby(cells):
    g=g.copy()
    def choose(name,cols):
        winner=select(g,cols)
        g[name]=g[winner]
        choices.append([*k,name,winner])
    def tune(prefix):
        return [f"{prefix}_{j}" for j in range(12)]
    choose("Hplus",["H"]+tune("history"))
    choose("NoImage",["Hplus","HW","network_direct","network_delta"]+tune("hydromet"))
    choose("Flags",["timing_direct","timing_delta"]+tune("flags"))
    choose("Water",["area_direct","area_delta"]+tune("water"))
    choose("Level",["estimate_direct","estimate_delta"])
    # Fixed fallback. Never silently discard evaluation rows.
    for c in ["Flags","Water","Level"]:
        g.loc[~g.joint,c]=g.loc[~g.joint,"NoImage"]
    branches=["Water","Level"]
    if k[0] in focus and k[2]==7:
        choose("Vision",["vision_direct","vision_delta"])
        g.loc[~g.joint,"Vision"]=g.loc[~g.joint,"NoImage"]
        branches.append("Vision")
    choose("Satellite",branches)
    # Simple validation-selected routing, which is allowed to decline new inputs.
    choose("Policy",["NoImage","Flags","Satellite"])
    cols=["NoImage","H","HW","Hplus","Flags","Water","Level","Satellite","Policy","network_direct","network_delta"]
    if "Vision" in g and g.Vision.notna().all():cols.append("Vision")
    if k[2]==7:
        cols+=["S1","S2","area_no_quality","high_quality","past_year","only_HS","only_S","area_direct","timing_direct","measured","measured_timing","measured_area","delay3","delay7","weighted"]
        if k[-1]==2023:
            g["band_low"]=np.minimum(g.quant10,g.network_direct)
            g["band_high"]=np.maximum(g.quant90,g.network_direct)
    score(g,cols,k)
    output.append(g)
save_scores("fusion_scores.csv")
pd.DataFrame(choices,columns=cells+["arm","choice"]).to_csv(out/"selection.csv",index=False)
data=pd.concat(output)
assert not data.duplicated(key).any()
data.to_parquet(out/"paired.parquet",index=False)
t=data[(data.role=="eval")&(data.fold==2023)&(data.lead==7)]
cols=["date","id","actual","scale","H","HW","NoImage","Flags","Water","Level","Satellite","Policy","joint","band_low","band_high"]
t[cols].to_csv(out/"seven_day_forecasts.csv",index=False)
primary=t[t.id.isin(focus)]
assert primary.groupby("id").size().to_dict()=={"balloki":1087,"sulemanki":1043}
assert primary[["NoImage","Flags","Satellite","Policy"]].ge(0).all().all()
# Common calendar blocks across stations, including days with only one eligible station.
def interval(z,ctrl,cand,L):
    idx=pd.date_range("2023-01-01","2025-12-24")
    vals=np.stack([z.assign(loss=(z[c]-z.actual).abs()/z.scale).pivot(index="date",columns="id",values="loss").reindex(idx).to_numpy() for c in [ctrl,cand]])
    N=len(idx)
    rng=np.random.default_rng(20261220)
    # Circular block bootstrap preserves marginal sampling at the record edges.
    ix=((rng.integers(0,N,(2000,int(np.ceil(N/L)),1))+np.arange(L))%N).reshape(2000,-1)[:,:N]
    a,b=np.nanmean(vals,axis=1).mean(axis=1)
    r=[np.nanmean(v[ix],axis=1).mean(axis=1) for v in vals]
    return [a,b,1-b/a,*np.percentile(1-r[1]/r[0],[2.5,97.5])]
boot=[]
for mask,z in [("all",primary),("joint",primary[primary.joint])]:
    for ctrl,cand in [("NoImage","Satellite"),("Flags","Satellite"),("NoImage","Water"),("NoImage","Vision"),("NoImage","Policy"),("H","HW")]:
        for L in [30,60,90]:
            boot.append([mask,ctrl,cand,L,*interval(z,ctrl,cand,L)])
pd.DataFrame(boot,columns=["population","reference","candidate","block","base_error","candidate_error","skill","low","high"]).to_csv(out/"bootstrap.csv",index=False)
pairs=[]
for (i,yr),g in data[(data.fold<2023)&(data.role=="eval")&data.factorial].groupby(["id","fold"]):
    errs=[(g[c]-g.actual).abs().mean() for c in ["timing_direct","area_direct","measured_timing","measured_area"]]
    pairs.append([i,yr,len(g),*errs,errs[0]-errs[1]-errs[2]+errs[3]])
pd.DataFrame(pairs,columns=["id","year","n","missing_flags","missing_area","observed_flags","observed_area","difference_in_gain"]).to_csv(out/"interaction.csv",index=False)
res=[]
for i,g in t.groupby("id"):
    for kind,m in [("all",g.actual.notna()),("high",g.actual>=g.q95),("low",g.actual<=g.q10),("normal",(g.actual>g.q10)&(g.actual<g.q95)),("monsoon",g.date.dt.month.between(6,9)),("other",~g.date.dt.month.between(6,9))]+[(str(year),g.date.dt.year.eq(year)) for year in [2023,2024,2025]]:
        u=g[m]
        res.append([i,kind,len(u),u.actual.between(u.band_low,u.band_high).mean(),(u.band_high-u.band_low).mean(),*[(u[c]-u.actual).abs().mean() for c in ["NoImage","Satellite","Policy","area_direct","weighted"]]])
pd.DataFrame(res,columns=["id","regime","n","coverage","width","reference","satellite","policy","area","weighted"]).to_csv(out/"regimes.csv",index=False)
print("scored",len(data),"paired rows")
