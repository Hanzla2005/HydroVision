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
for (site,sensor),g in q.groupby(["id","sensor"]):
    for year,t in g[g.date.dt.year>=2020].groupby(g.date.dt.year):
        cutoff=pd.Timestamp(min(year,2021),1,1)-pd.Timedelta(days=91)
        train=g[g.value.notna()&(g.date<cutoff)]
        assert train.date.max()<cutoff and len(train)>=15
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
q[q.proxy.notna()].to_csv(home/"forward_proxy.csv",index=False)
j=pd.read_parquet(home.parent/"02_splits/asof_satellite.parquet")
j=j[j.fresh&j.id.isin(sites)&j.date.dt.year.ge(2021)&j.delay_days.eq(1)].sort_values("last_scene_utc").drop_duplicates(["id","date"],keep="last")
j=j.merge(q[["observation","proxy","date","fit_end"]].rename(columns={"date":"pass_date"}),on="observation",validate="m:1")
assert j.proxy.notna().all() and (j.ready<=j.issue).all() and (j.fit_end<j.pass_date).all()
results=[]
for site in sites:
    b=h[h.id.eq(site)&h.parameter.eq("water_level")].set_index("date")
    past=b.value.where(b.p0_ok).loc[:"2020-09-30"]
    lookup={}
    for length in range(7,29):
        diff=past.shift(-length)-past
        for day in range(1,367):
            dist=np.abs(diff.index.day_of_year-day)
            lookup[length,day]=diff[(dist<=15)|(dist>=351)].median()
    def delta(dates,target):
        return np.array([lookup[(t-a).days,a.day_of_year] for a,t in zip(dates,target)])
    for flow in [0,1]:
        data=pd.read_parquet(home/f"flow{flow}"/(site+".parquet"))
        for lag,t in data[data.lead.eq(7)].groupby("delay"):
            t=t.merge(j[j.id.eq(site)][["date","pass_date","proxy","observation"]],on="date",how="left",validate="1:1")
            origin=t.date-pd.Timedelta(days=lag)
            target=t.date+pd.Timedelta(days=7)
            t["gauge_rule"]=t.latest+delta(origin,target)
            t["newer"]=t.pass_date>origin
            t["proxy_rule"]=t.proxy+delta(t.pass_date.fillna(origin),target)
            val=t.role=="val"
            for name,left,right,mask in [("gauge","reference","gauge_rule",t.latest.notna()),("updated","gauge","proxy_rule",t.newer)]:
                def blend(w):return t[left]+w*(t[right]-t[left]).where(mask,0.)
                weight=min([0,.25,.5,.75,1],key=lambda w:(blend(w)[val]-t.actual[val]).abs().mean())
                t[name]=blend(weight)
                t[name+"_weight"]=weight
            assert np.allclose(t.loc[~t.newer,"updated"],t.loc[~t.newer,"gauge"])
            results.append(t)
d=pd.concat(results,ignore_index=True)
d.to_parquet(home/"update_forecasts.parquet",index=False)
t=d[d.role=="eval"].copy()
assert len(t)==3067*12
for c in ["reference","gauge","updated","content"]:t[c]=(t[c]-t.actual).abs()
t.groupby(["flow","id","delay"]).agg(n=("actual","size"),newer=("newer","sum"),reference=("reference","mean"),gauge=("gauge","mean"),updated=("updated","mean"),content=("content","mean"),gauge_weight=("gauge_weight","first"),proxy_weight=("updated_weight","first")).to_csv(home/"updates.csv")
print(pd.read_csv(home/"updates.csv").groupby(["flow","delay"])[["reference","gauge","updated","content"]].mean())
