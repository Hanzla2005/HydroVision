"""Validate source identity and audit the local QC derivative without fitting."""
from pathlib import Path
import json, hashlib
import numpy as np
import pandas as pd

root=Path(__file__).resolve().parent
out=root/"01_audit"
out.mkdir(exist_ok=True)
h=root.parents[1]
d=root.parent/"Datasets"
e=h/"December Week 2/Experiment 1"
old=e/"results/hydrovision_21pt_v2"
v=h/"Transboundary Flood Prediction - v2"
red=h/"Reduction Factors/results"
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def sid(s):
    return {"Gobind Sagar-Bhakra":"bhakra","Thein-Ranjit Sagar":"ranjit_sagar","GobindSagar":"bhakra","RanjitSagar":"ranjit_sagar","POWER":"nowshera","Thein":"ranjit_sagar","Gobind":"bhakra"}.get(s,s.lower())

def main():
    source=json.loads((old/"fingerprints.json").read_text())["sources"]
    inputs=list(d.glob("*/*.xlsx"))+[old/n for n in ["daily.parquet","rejected_cells.parquet","fingerprints.json","experiment_policy.json"]]+[e/"scripts/experiment_data.py",red/"nodes.csv",red/"edges.csv",h/"hydrovision_acquisition_images_roi.py",h/"Fast_Images_256/quality_log.csv",h/"Major_Satellite_Indices/satellite_indices.csv",v/"data/satellite_dataset.xlsx",v/"results/validation/common_samples.csv",v/"results/validation/audit.csv"]
    copies=[f/"India_CWC_3_Reservoirs.xlsx" for f in [d/"Reservoir Dataset",e/"data/raw",h/"Experiment 1 - Reservoir/data/raw",h/"Reduction Factors/data/raw"]]
    pd.DataFrame([(str(p),p.stat().st_size,sha(p)) for p in sorted(set(inputs+copies))],columns=["source","bytes","sha256"]).to_csv(out/"sources.csv",index=False)
    for p in (d/"Reservoir Dataset").glob("*.xlsx"):
        assert sha(p)==source[p.name.split("_")[0]]
    phase2="5a2d808be157e8afde0d93dc697a65d1edec633ac59f27670a5c859985901276"
    assert len({sha(p) for p in copies})==1
    (out/"provenance.json").write_text(json.dumps(dict(local=source,phase2_india=phase2,matched=source["India"]==phase2,local_identical_copies=len(copies)),indent=2))
    nodes=pd.read_csv(red/"nodes.csv")
    edges=pd.read_csv(red/"edges.csv").iloc[:,:11]
    nodes.to_csv(out/"stations_v1.csv",index=False)
    edges.to_csv(out/"edges_v1.csv",index=False)
    x=pd.read_parquet(old/"daily.parquet")
    x["id"]=x.station.map(sid)
    assert set(x.id)==set(nodes.station)
    key=["id","parameter","date"]
    assert not x.duplicated(key).any() and x.observed.equals(x.value.notna())
    assert x.observed.sum()==528610
    assert np.isfinite(x.loc[x.observed,"value"]).all()
    assert (x.loc[x.observed,"value"]>=0).all()
    assert set(x[x.id=="nowshera"].parameter)=={"downstream_discharge"}
    rejected=pd.read_parquet(old/"rejected_cells.parquet")
    rejected.to_csv(out/"cell_rejections.csv.gz",index=False,compression={"method":"gzip","mtime":0})
    rejected.groupby(["station","parameter","reason"]).size().to_csv(out/"rejection_counts.csv")
    x["review_flag"]=False
    x["reason_p0"]=""
    summary=[]
    for sheet,t in pd.read_excel(copies[0],sheet_name=None).items():
        obs=x[x.sheet==sheet].set_index("date").value.sort_index()
        raw=t.set_index("Date")["Reservoir Level (m)"].sort_index()
        assert raw.index.equals(obs.index) and np.allclose(raw,obs,equal_nan=True)
        summary.append([sheet,len(obs),obs.count(),0])
    pd.DataFrame(summary,columns=["sheet","days","numeric","daily_mismatches"]).to_csv(out/"india_reconciliation.csv",index=False)
    for sheet,t in pd.read_excel(d/"Reservoir Dataset/Pakistan_FFC_18_Points.xlsx",sheet_name=None).items():
        for col in t.columns:
            param={"U/S":"upstream_discharge","D/S":"downstream_discharge","Reservoir":"water_level"}.get(str(col).split(" ")[0])
            if not param:continue
            part=x[(x.sheet==sheet)&(x.parameter==param)&x.observed]
            assert len(part)>0
            rows=part.accepted_cells.str.extract(r'(\d+)')[0].astype(int)-2
            raw=pd.to_numeric(t.iloc[rows][col],errors="coerce").to_numpy()
            assert (pd.to_datetime(t.iloc[rows].Date).to_numpy()==part.date.to_numpy()).all()
            assert np.allclose(raw*(.3048 if param=="water_level" else 1),part.value),sheet
    # Quarantine whole station-days with a suspect level cell pending manual review.
    bad=x[x.quality_reason.eq("level_range_review")][["id","date"]]
    x=x.merge(bad.assign(bad_level=True),how="left",on=["id","date"],validate="m:1")
    x.loc[x.bad_level.eq(True),"reason_p0"]="station_day_level_review"
    for site,(low,high) in {"tarbela":(1250,1600),"chashma":(600,700),"mangla":(900,1300),"ranjit_sagar":(450,540),"bhakra":(400,520),"pong":(370,440)}.items():
        flag=x.id.eq(site)&x.parameter.eq("water_level")&x.observed&~x.original_value.between(low,high)
        x.loc[flag,"reason_p0"]="sensitivity_level_band"
    x["review_flag"]=x.reason_p0.ne("")
    x["p0_ok"]=x.observed&~x.review_flag
    x[x.review_flag].to_csv(out/"quarantine.csv",index=False)
    x.groupby(["id","parameter"]).agg(days=("date","size"),observed=("observed","sum"),eligible=("p0_ok","sum")).to_csv(out/"series_support.csv")
    x.drop(columns="bad_level").to_parquet(out/"hydro.parquet",index=False)
    weather=[]
    for f in sorted((d/"Weather Dataset").glob("*.xlsx")):
        for sheet,t in pd.read_excel(f,sheet_name=None).items():
            t=t[["Date","Rain","T2M","RH2M"]].copy()
            t["id"]=sid(sheet.split("_")[0])
            t["source"]=f.name
            t["sheet"]=sheet
            t["excel_row"]=np.arange(len(t))+2
            t["Date"]=pd.to_datetime(t.Date,errors="coerce")
            weather.append(t)
    w=pd.concat(weather,ignore_index=True)
    assert set(w.id)==set(nodes.station)
    assert not w[w.Date.notna()].duplicated(["id","Date"]).any()
    cols=["Rain","T2M","RH2M"]
    invalid=w[cols].eq(-999)|w[cols].isna()
    w[invalid.any(axis=1)|w.Date.isna()].to_csv(out/"weather_rejections.csv",index=False)
    w[cols]=w[cols].mask(invalid)
    w=w.dropna(subset=["Date"])
    assert w.Rain.dropna().ge(0).all() and w.RH2M.dropna().between(0,100).all()
    w["complete"]=w[cols].notna().all(axis=1)
    w["first_issue_day"]=w.Date+pd.Timedelta(days=3)
    w.to_parquet(out/"weather.parquet",index=False)
    w[w.complete].groupby("id").Date.agg(["min","max","size"]).to_csv(out/"weather_support.csv")
    print("verified",len(x),x.p0_ok.sum(),len(w),flush=True)

if __name__=="__main__":main()
