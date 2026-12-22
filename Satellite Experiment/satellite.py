"""P0 inventory only. Never modify the archive."""
from pathlib import Path
import hashlib, json
import pandas as pd
import numpy as np
from PIL import Image

root = Path(__file__).resolve().parent
out = root / "01_audit"
out.mkdir(exist_ok=True)
d = root.parent / "Datasets/Satellite Dataset/Expanded_Satellite_Images_30m_ROI"
h = root.parents[1]
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

files = sorted(p for p in d.rglob("*") if p.is_file())
hashes = []
for p in files:
    hashes.append((p.relative_to(d).as_posix(),p.stat().st_size,digest(p)))
pd.DataFrame(hashes,columns=["path","bytes","sha256"]).to_csv(out/"image_files.csv",index=False)
q = pd.read_csv(d/"quality_log.csv")
m = pd.DataFrame(json.loads((d/"candidate_manifest.json").read_text())).rename(columns={"key":"acquisition_id"})
q = q.merge(m,on=["site","sensor","date","acquisition_id"],how="outer",validate="1:1",indicator=True)
assert q._merge.eq("both").all()
q = q.drop(columns="_merge")
rois = {p.parent.name:np.array(Image.open(p))>0 for p in d.glob("*/roi_mask_1500m.png")}
records = []
for r in q.itertuples():
    stem = f"{r.site}_{r.date}_{r.sensor}_"+hashlib.sha1(r.acquisition_id.encode()).hexdigest()[:12]
    base = d/r.site/r.sensor/r.date[:4]
    meta = base/"Metadata"/(stem+".json")
    paths = [base/k/(stem+".png") for k in ["Colorful Image","Processed Image","Valid Mask"]]
    if r.status=="ERROR":
        assert not meta.exists()
    else:
        j=json.loads(meta.read_text())
        assert all(j[k]==getattr(r,k) for k in ("site","date","sensor","acquisition_id","status","coverage_pct"))
    assert all(p.exists()==(r.status=="PASS_COVERAGE") for p in paths)
    a={"observation":stem,"has_metadata":meta.exists(),"has_images":paths[0].exists()}
    if a["has_images"]:
        for k,p in zip(["rgb","water","valid"],paths):
            a[k]=p.relative_to(d).as_posix()
        v=np.array(Image.open(paths[-1]))>0
        roi=rois[r.site]
        assert v.shape==roi.shape and v.mean()>=.90 and abs(v.mean()*100-r.coverage_pct)<=.00501
        a.update(square_fraction=v.mean(),roi_fraction=v[roi].mean(),full=bool(v.all()))
    records.append(a)
q=pd.concat([q,pd.DataFrame(records)],axis=1)
q["date"]=pd.to_datetime(q.date)
q["last_scene_utc"]=pd.to_datetime(q.source_times_ms.map(max),unit="ms",utc=True)
q["assumed_available_utc"]=(q.last_scene_utc+pd.Timedelta(hours=25)).where(q.has_images)
assert q.observation.is_unique and len(q)==8958
q.to_parquet(out/"acquisitions.parquet",index=False)
print("Image inventory complete",len(files),len(q))
