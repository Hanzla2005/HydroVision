from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import pandas as pd,numpy as np
from PIL import Image
home=Path(__file__).resolve().parent
audit=home.parent/"01_audit"
root=home.parent/"Phase 2"
scene=next((home.parents[1]/"Datasets/Satellite Dataset").glob("Expanded*ROI"))
h=pd.read_parquet(audit/"hydro.parquet")
a=pd.read_csv(audit/"satellite_labels.csv",parse_dates=["date"])
a=a[a.eligible_label].sort_values(["roi_fraction","square_fraction","observation"],ascending=[False,False,True]).drop_duplicates(["id","sensor","date"])
a=a.merge(h[h.parameter.eq("water_level")&h.p0_ok][["id","date","value"]],on=["id","date"],validate="m:1")
a=a.merge(pd.read_csv(root/"satellite/area.csv"),on="observation",validate="1:1")
a=a.sort_values(["id","sensor","date"]).reset_index(drop=True)
year=a.date.dt.year
start=np.where(a.id.isin(["bhakra","pong","ranjit_sagar"]),2021,2023)
a["role"]=np.where(year<start-1,"train",np.where(year<start,"val","eval"))
old=pd.read_parquet(root/"satellite/level_predictions.parquet")
assert set(a.loc[a.role!="train","observation"])==set(old.observation)
assert len(a)==3038 and a.observation.is_unique
a.to_csv(home/"samples.csv",index=False)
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
with ThreadPoolExecutor(3) as pool:
    f=np.stack(list(pool.map(spatial,a.observation)))
    assert np.allclose(f[:,-1],a.area)
    np.savez(home/"spatial.npz",ids=a.observation.to_numpy(dtype=str),features=f[:,:-1])
print(a.groupby(["sensor","role"]).size())
