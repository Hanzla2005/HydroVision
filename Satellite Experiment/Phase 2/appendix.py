from base import *
from openpyxl.styles import PatternFill,Font
from openpyxl.utils import get_column_letter
from openpyxl import load_workbook
from importlib.metadata import version
import sys,hashlib
out=root/"scores"
truth=h[h.p0_ok].set_index(["id","parameter","date"]).value
def check(t):
    y=pd.MultiIndex.from_arrays([t.id,[lev]*len(t),t.date+pd.Timedelta(days=7)])
    assert np.allclose(truth.reindex(y),t.actual)
d=pd.concat([pd.read_parquet(root/"replication"/(i+".parquet")) for i in ["tarbela","mangla","chashma"]])
check(d)
d=d[d.role=="eval"].copy()
assert not d.duplicated(["date","id","delay"]).any()
assert d.date.dt.year.ge(d.fold).all() and (d.date+pd.Timedelta(days=7)).dt.year.le(d.fold.clip(lower=0).replace(2023,2025)).all()
assert d.groupby(["id","date"]).delay.size().isin([2,3]).all()
for c in ["reference","content","quality"]:d[c]=(d[c]-d.actual).abs()
d.groupby(["id","fold","flow_available","delay"]).agg(n=("actual","size"),reference=("reference","mean"),quality=("quality","mean"),content=("content","mean")).to_csv(out/"replication.csv")
s=pd.read_parquet(out/"sensitivity.parquet")
check(s)
assert not s.duplicated(["id","date","lag","delivery"]).any()
assert s.groupby(["id","date"]).size().eq(6).all()
checkrows=pd.read_csv(out/"reservoir_scores.csv").query("lead==7 and delay==30")
assert checkrows.n.sum()*6==len(s)
# Supplemental equal-site relative skills and calendar stability.
rows=[]
for f in (root/"reservoir").glob("*.parquet"):
    y=pd.read_parquet(f)
    y=y[(y.role=="eval")&(y.lead==7)]
    for (site,lag,year),g in y.groupby(["id","delay",y.date.dt.year]):
        rows.append([site,lag,year,len(g),*[(g[c]-g.actual).abs().mean() for c in ["reference","quality","content"]]])
pd.DataFrame(rows,columns=["id","delay","year","n","reference","quality","content"]).to_csv(out/"level_years.csv",index=False)
# Summary tables without raw observations.
tabs={"Group MAE":"group_mae","Reference models":"benchmarks","Selection":"selection","Eastern scores":"fusion_scores","Intervals":"bootstrap","Regimes":"regimes","Outages":"blocked","Interaction":"interaction","Level estimation":"../satellite/level_scores","Level forecasts":"reservoir_scores","Level intervals":"level_intervals","Year checks":"level_years","Earlier replay":"replication","Sensor delays":"sensitivity","Weather":"weather_scores","Hydrology":"../hydro_scores"}
book=root/"HydroVision-results.xlsx"
with pd.ExcelWriter(book,engine="openpyxl") as writer:
    info=[("Scope","Historical research. No live predictions or deployed system."),("Period","Pakistan 2023-25, India 2022. Fold is first evaluation year. Earlier replay years listed separately."),("Units","U/S and D/S in cusecs. Water levels in metres. Group MAE averages stations equally."),("H / HW","Validation-selected history / history and weather. Local direct and delta have paired weather counterparts."),("NoImage","Validation winner including local hydrology, weather and available domestic routing options."),("Flags","Image age and ROI quality added to hydrometeorological features. No water content."),("Satellite","Validation-selected area or estimated-level model, with fallback. Vision available for primary sites at 7 days."),("Policy","Validation winner among NoImage, Flags and Satellite."),("Intervals","Skill = 1 minus error ratio. Fraction units. Paired 60-day circular blocks primary. Other blocks sensitivity."),("Level forecasts","Delay is age of latest level in days. Keep issue dates matched. Skill is relative to reference."),("Sensor delays","Delivery days plus one hour. Fixed direct trees. Sham is one-year shifted area. Fresh is a fraction."),("Primary","Balloki and Sulemanki U/S at 7 days. Reservoir latency results are exploratory."),("Important","Forecast date counts overlap across leads and folds. See supervisor report for limitations.")]
    pd.DataFrame(info,columns=["Read first","Description"]).to_excel(writer,index=False,sheet_name="Guide")
    for name,f in tabs.items():
        pd.read_csv(out/(f+".csv")).to_excel(writer,sheet_name=name,index=False)
    for ws in writer.book:
        ws.freeze_panes="B2"
        ws.auto_filter.ref=ws.dimensions
        ws.sheet_view.showGridLines=False
        for j,col in enumerate(ws.columns,1):
            ws.column_dimensions[get_column_letter(j)].width=min(110 if ws.title=="Guide" else 32,max(14,max(len(str(c.value)) for c in col)+3))
            for c in col:
                if c.row==1:
                    c.fill=PatternFill("solid",fgColor="123E55")
                    c.font=Font(color="FFFFFF",bold=True)
                elif c.row%2==0:c.fill=PatternFill("solid",fgColor="EAF4F3")
                if isinstance(c.value,float):c.number_format="#,##0.0000"
                if ws.title=="Guide":
                    from openpyxl.styles import Alignment
                    c.alignment=Alignment(wrap_text=True,vertical="center")
                    ws.row_dimensions[c.row].height=34
assert len(load_workbook(book,read_only=True).sheetnames)==len(tabs)+1
(root/"versions.txt").write_text(sys.version+"\n"+"\n".join(f"{pkg}=={version(pkg)}" for pkg in ["numpy","pandas","lightgbm","xgboost","scikit-learn","pyarrow","openpyxl","pillow"])+"\nSeparate CUDA environment for gru.py and images.py embed: torch 2.5.1+cu121, torchvision 0.20.1+cu121")
print("Summary workbook verified",len(tabs)+1)
