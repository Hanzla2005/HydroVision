from weather import *
from sklearn.isotonic import IsotonicRegression
from functools import lru_cache
j=pd.read_parquet(spl/"asof_satellite.parquet")
q=pd.read_csv(audit/"satellite_labels.csv",parse_dates=["date"]).merge(pd.read_csv(root/"satellite/area.csv"),on="observation")
q=q.merge(h[h.parameter==lev][["id","date","y"]],on=["id","date"],how="left")
q=q.sort_values(["roi_fraction","square_fraction","observation"],ascending=[False,False,True])
q["primary"]=~q.duplicated(["id","sensor","date"])
q=q.set_index("observation")
@lru_cache(None)
def estimate(site,sensor,year):
    g=q[(q.id==site)&(q.sensor==sensor)]
    preds=pd.Series(np.nan,index=g.index)
    for yr,sub in g.groupby(g.date.dt.year):
        cutoff=min(yr,year-2)
        train=g[g.eligible_label&g.primary&(g.date.dt.year<cutoff)]
        if len(train)>=15:
            assert train.date.max()<sub.date.min()
            m=IsotonicRegression(increasing=True,out_of_bounds="clip").fit(train.area,train.y)
            preds.loc[sub.index]=m.predict(sub.area)
    return preds

def sensors(sites,index,year,delay=1):
    timing=pd.DataFrame(index=index)
    content=pd.DataFrame(index=index)
    est=pd.DataFrame(index=index)
    recent=pd.Series(True,index=index)
    for site in sites:
        fresh=pd.Series(False,index=index)
        for sensor in ["S1","S2"]:
            u=j[(j.id==site)&(j.sensor==sensor)&(j.delay_days==delay)].set_index("date").reindex(index)
            ok=u.fresh.eq(True)
            fresh|=ok
            key=site+sensor
            timing[key+"age"]=u.age_hours.where(ok)
            timing[key+"quality"]=u.roi_fraction.where(ok)
            content[key+"area"]=u.observation.map(q.area).where(ok)
            content[key+"diff"]=content[key+"area"].diff(14)
            est[key+"m"]=u.observation.map(estimate(site,sensor,year)).where(ok)
        recent &=fresh
    return timing,content,est,recent

def context(i,index):
    a=pd.DataFrame(index=index)
    ds=h[h.parameter=="downstream_discharge"]
    own=ds[ds.id==i].set_index("date").y.reindex(index)
    a["local_ds"]=own
    a["local_ds7"]=own.rolling(7,min_periods=3).mean()
    if i in ["islam","sidhnai"]:
        parent=parents[i][-1]
        flow=ds[ds.id==parent].set_index("date").y.reindex(index)
        for k in [1,2,3,4,5]:a[f"parent_ds{k}"]=flow.shift(k)
    return a

def measure(sites,index):
    A=pd.DataFrame(index=index)
    for site in sites:
        L=h[(h.id==site)&(h.parameter==lev)].set_index("date").y.reindex(index).shift(1)
        A[site+"level"]=L
        A[site+"delta7"]=L.diff(7)
    A.loc["2023":,:]=np.nan
    return A
out=root/"fusion"
out.mkdir(exist_ok=True)
if __name__=="__main__":
    for i in east:
        g=df[(df.id==i)&(df.parameter==up)].set_index("date")
        sites=[p for p in parents[i] if p in india]
        C=context(i,g.index)
        M=measure(sites,g.index)
        rows=[]
        for year in range(2017,2024):
            T,A,E,fresh=sensors(sites,g.index,year)
            assert fresh.eq(g.all_recent).all()
            for n in ([3,7,21] if year==2023 else [7]):
                s,Y,tr,va,te,r=task(g,n,year)
                if tr.sum()<100 or va.sum()<20 or te.sum()==0:continue
                use=va|te
                X,W,G=inputs(i,g,n)
                B=pd.concat([X,W,G,C],axis=1)
                r["joint"]=(fresh&g.all_weather)[use]
                r["factorial"]=(fresh&g.all_weather&g.all_measured)[use]
                r["has_measure"]=g.all_measured[use]
                def run(name,features,target="direct",train=tr,weight=None):
                    change=target=="delta"
                    y=Y-s.to_numpy() if change else Y
                    p=fit("LGB",features,y,train,use,weight=weight)
                    if change:p+=s[use].to_numpy()
                    r[name]=np.maximum(p,0)
                for mode in ["direct","delta"]:
                    run("network_"+mode,B,mode)
                    run("timing_"+mode,B.join(T),mode)
                    run("area_"+mode,B.join(T).join(A),mode)
                    run("estimate_"+mode,B.join(T).join(E),mode)
                if n==7:
                    run("only_HS",X.join(T).join(A))
                    run("only_S",X.iloc[:,:4].join(T).join(A))
                    for sensor in ["S1","S2"]:
                        run(sensor,B.join(T.filter(like=sensor)).join(A.filter(like=sensor)))
                    run("area_no_quality",B.join(A))
                    run("high_quality",B.join(T).join(A.where(pd.concat([T[c.replace("area","quality").replace("diff","quality")].ge(.95).rename(c) for c in A],axis=1))))
                    run("past_year",B.join(T).join(A.shift(365)))
                    if year<2023:
                        run("measured",B.join(M))
                        run("measured_timing",B.join(M).join(T))
                        run("measured_area",B.join(M).join(T).join(A))
                    if year==2023:
                        for delay in [3,7]:
                            Td,Ad,_,available=sensors(sites,g.index,year,delay)
                            run(f"delay{delay}",B.join(Td).join(Ad))
                            r[f"fresh{delay}"]=(available&g.all_weather)[use]
                        qa,qb=np.quantile(Y[tr],[.9,.95])
                        weights=np.where(Y[tr]>=qb,5.,np.where(Y[tr]>=qa,3.,1.))
                        run("weighted",B.join(T).join(A),weight=weights)
                        r["q95"]=qb
                        r["q10"]=np.quantile(Y[tr],.1)
                        for quant in [.1,.9]:
                            model=lgb.LGBMRegressor(objective="quantile",alpha=quant,n_estimators=75,num_leaves=15,min_child_samples=35,max_bin=63,n_jobs=2,learning_rate=.065,verbosity=-1)
                            model.fit(B.loc[tr],Y[tr])
                            r[f"quant{int(quant*100)}"]=model.predict(B.loc[use]).clip(0)
                rows.append(r.reset_index())
            print(i,year,flush=True)
        pd.concat(rows).to_parquet(out/(i+".parquet"),index=False)
