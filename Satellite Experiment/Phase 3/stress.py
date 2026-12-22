from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
import numpy as np,pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.linear_model import Ridge
home=Path(__file__).resolve().parent
audit=home.parent/"01_audit"
root=home.parent/"Phase 2"
scene=next((home.parents[1]/"Datasets/Satellite Dataset").glob("Expanded*ROI"))
rois={p.parent.name:np.asarray(Image.open(p))>0 for p in scene.glob("*/roi_mask_1500m.png")}
def spatial(name):
    site,date,sensor,_=name.split("_")
    p=scene/site/sensor/date[:4]
    roi=rois[site]
    wet=np.asarray(Image.open(p/"Processed Image"/(name+".png")).getchannel("B"))==255
    valid=np.asarray(Image.open(p/"Valid Mask"/(name+".png")))>0
    assert not (wet&~(valid&roi)).any()
    # Count horizontal and vertical wet/dry transitions only when both pixels are observable in ROI.
    seen=valid&roi
    edge=np.zeros_like(wet)
    edge[1:]|=(wet[1:]!=wet[:-1])&seen[1:]&seen[:-1]
    edge[:,1:]|=(wet[:,1:]!=wet[:,:-1])&seen[:,1:]&seen[:,:-1]
    def grid(mask):
        return np.asarray(Image.fromarray(mask.astype("float32")).resize((8,8),Image.Resampling.BOX)).ravel()
    return np.r_[grid(wet),grid(edge),grid(seen),wet.sum()*.0009]

sites=["chashma","mangla","tarbela"]
h=pd.read_parquet(audit/"hydro.parquet")
q=pd.read_csv(audit/"satellite_labels.csv",parse_dates=["date"])
q=q[q.has_images&q.id.isin(sites)].merge(pd.read_csv(root/"satellite/area.csv"),on="observation",validate="1:1")
samples=pd.read_csv(home/"samples.csv")
q=q.merge(samples[["observation","value"]],on="observation",how="left",validate="1:1")
z=np.load(home/"spatial.npz")
idx=pd.Index(z["ids"]).get_indexer(q.observation)
S=z["features"][idx].copy()
S[idx<0]=np.stack([spatial(n)[:-1] for n in q.observation[idx<0]])
im=np.load(root/"satellite/frozen448.npz")
ii=pd.Index(im["ids"]).get_indexer(q.observation)
assert (ii>=0).all() and (im["ids"][ii]==q.observation).all()
F=im["features"][ii]
a=q[["area","roi_fraction","square_fraction"]].to_numpy()
q["proxy"]=np.nan

allj=pd.read_parquet(home.parent/"02_splits/asof_satellite.parquet")
records=[]
for fold in [2020,2021,2022,2023]:
    q["proxy"]=np.nan
    for (site,sensor),g in q.groupby(["id","sensor"]):
        for year,t in g[g.date.dt.year>=fold-4].groupby(g.date.dt.year):
            cutoff=pd.Timestamp(min(year,fold-2),1,1)-pd.Timedelta(days=91)
            train=g[g.value.notna()&(g.date<cutoff)]
            if len(train)<15:continue
            assert train.date.max()<cutoff
            tr=train.index
            te=t.index
            norm=StandardScaler().fit(F[tr]).transform(F)
            e=PCA(n_components=min(12,len(tr)//3),svd_solver="full").fit(norm[tr]).transform(norm)
            X=np.column_stack([a,S,e])
            scaler=StandardScaler().fit(X[tr])
            model=Ridge(alpha=10).fit(scaler.transform(X[tr]),train.value)
            safe=scaler.transform(X[te].clip(X[tr].min(0),X[tr].max(0)))
            q.loc[te,"proxy"]=model.predict(safe).clip(train.value.min(),train.value.max())
            q.loc[te,"fit_end"]=train.date.max()
    
    for site in sites:
        b=h[h.id.eq(site)&h.parameter.eq("water_level")].set_index("date")
        past=b.value.where(b.p0_ok).loc[:pd.Timestamp(fold-3,9,30)]
        lookup={}
        days=past.index.day_of_year.to_numpy()
        for length in range(7,29):
            diff=past.shift(-length)-past
            for day in range(1,367):
                dist=np.abs(days-day)
                lookup[length,day]=diff[(dist<=15)|(dist>=351)].median()
        def delta(dates,target):
            return np.array([lookup[(t-a).days,a.day_of_year] for a,t in zip(dates,target)])
    
        for flow in ([0,1] if fold==2023 else [0]):
            data=pd.read_parquet(home/(f"flow{flow}" if fold==2023 else "earlier")/(site+".parquet"))
            if fold<2023:data=data[data.fold==fold]
            else:data=data[data.lead==7]
            for delivery in ([1,3,7] if fold==2023 else [1]):
                j=allj[allj.fresh&allj.id.eq(site)&allj.delay_days.eq(delivery)].sort_values("last_scene_utc").drop_duplicates("date",keep="last")
                j=j.merge(q[["observation","proxy","date","fit_end"]].rename(columns={"date":"pass_date"}),on="observation",validate="m:1").set_index("date")
                assert (j.ready<=j.issue).all()
                for lag,t in data.groupby("delay"):
                    t=t.copy().set_index("date")
                    origin=t.index-pd.Timedelta(days=lag)
                    target=t.index+pd.Timedelta(days=7)
                    t["gauge_rule"]=t.latest+delta(origin,target)
                    t["pass_date"]=j.pass_date
                    t["proxy"]=j.proxy
                    t["one_year_ago"]=j.proxy.reindex(t.index-pd.Timedelta(days=365)).to_numpy()
                    t["newer"]=(t.pass_date>origin)&t.proxy.notna()
                    t["joint"]=t.newer&t.one_year_ago.notna()
                    move=delta(t.pass_date.fillna(pd.Series(origin,index=t.index)),target)
                    t["proxy_rule"]=t.proxy+move
                    t["sham_rule"]=t.one_year_ago+move
                    val=t.role=="val"
                    for name,left,right,mask in [("gauge","reference","gauge_rule",t.latest.notna()),("updated","gauge","proxy_rule",t.newer),("paired","gauge","proxy_rule",t.joint),("sham","gauge","sham_rule",t.joint)]:
                        def blend(w):return t[left]+w*(t[right]-t[left]).where(mask,0.)
                        weight=min([0,.25,.5,.75,1],key=lambda w:(blend(w)[val]-t.actual[val]).abs().mean())
                        t[name]=blend(weight)
                    t["fold"]=fold;t["flow"]=flow;t["delivery"]=delivery
                    records.append(t[t.role=="eval"].reset_index()[["id","date","delay","fold","flow","delivery","actual","gauge","updated","paired","sham","newer","joint"]])
        print(fold,site,flush=True)
r=pd.concat(records,ignore_index=True)
assert np.isfinite(r[["updated","sham","paired","gauge"]]).all().all()
check=pd.read_csv(home/"updates.csv")
for row in check.itertuples():
    m=r[(r.id==row.id)&r.delay.eq(row.delay)&r.fold.eq(2023)&r.flow.eq(row.flow)&r.delivery.eq(1)]
    assert np.isclose(row.updated,(m.updated-m.actual).abs().mean())
r.to_parquet(home/"stress.parquet",index=False)
for c in ["updated","gauge","paired","sham"]:r[c]=(r[c]-r.actual).abs()
r.groupby(["flow","delivery","fold","id","delay"])[["updated","gauge","paired","sham","newer","joint"]].mean().to_csv(home/"stress.csv")
