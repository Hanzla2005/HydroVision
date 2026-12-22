from pathlib import Path
import pandas as pd, os, hashlib, zipfile
from openpyxl import load_workbook
from openpyxl.styles import PatternFill, Font
os.chdir(Path(__file__).resolve().parent)
def read(name):return pd.read_csv(name+".csv")
s=read("stress").groupby(["flow","delivery","fold","delay"],as_index=False).mean(numeric_only=True)
s["gain"]=1-s.updated/s.gauge
u=read("update_intervals").merge(s.query("delivery==1 and fold==2023").rename(columns={"gauge":"base"}),on=["flow","delay"])
assert (u.skill-u.gain).abs().max()<1e-8
u=u[["flow","delay","base","updated","skill","sim_low","sim_high","newer"]]
def table(t):
    return t.to_html(index=False,border=0,float_format=lambda x:f"{x:.3f}")
def pct(t):
    t=t.copy()
    for c in ["skill","sim_low","sim_high","newer","gain"]:
        if c in t:t[c]=t[c].map(lambda x:f"{x:.2%}")
    return table(t)
m=read("delay_macro").query("fold==2023")
html="""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>HydroVision | Delayed gauges</title>
<style>body{margin:auto;max-width:940px;padding:4vw;color:#15354a;font:17px/1.55 system-ui}h1,h2,a{color:#00695f}h1{line-height:1.12;font-size:2.3em}aside{background:#e6f5f2;padding:18px;border-left:5px solid teal}table{display:block;overflow:auto;font-size:.86em;font-variant-numeric:tabular-nums;border-collapse:collapse}th,td{padding:6px 9px;text-align:right}th{background:#15354a;color:white}tr:nth-child(even){background:#edf4f8}h2{break-after:avoid}tr,aside{break-inside:avoid}@media print{body{font-size:12px;padding:0}table{overflow:visible}}</style>
<b>HYDROVISION &nbsp; / &nbsp; RESEARCH RECORD 04 &nbsp; / &nbsp; DECEMBER 2026</b>
<h1>When can a satellite update help a reservoir forecast?</h1>
<aside>When the last level was three weeks old and discharge was unavailable, a newer image reduced seven-day forecast error from 2.630 to 1.966 metres. This exploratory result merits independent replication. At a one-week delay the same method made forecasts worse.</aside>
<h2>1 · The question changed</h2>
<p>Our original satellite work estimated the level near image acquisition. A good estimate can still be redundant when a gauge reports daily. We therefore simulated delayed local water levels at Chashma, Mangla and Tarbela. The forecast issued at day t predicts the level at t + h using the latest allowed level at t − d. With d = 21 and h = 7 the last gauge and target are 28 days apart. All gauge delays are in days. Discharge is either withheld (flow 0) or included where recorded (flow 1). This is a simulated interruption with known truth, so real outage behaviour remains uncertain.</p>
<p>Use 09:00 Pakistan time, weather through t − 3, assumed image availability after 25 hours and expiry at 360 hours. Verify actual publication times before operational use. Match dates across delays, including valid levels at all six offsets. Train through September 2020, select on January 2021 through September 2022, evaluate 2023–25. The three leads have 3,091, 3,067 and 2,983 site-days per condition. Dates sharing one image are dependent. MAE averages absolute errors within each site, then weights sites equally. Positive skill means lower MAE.</p>
<h2>2 · The planned comparison fell short</h2>
<p>Validation selected a no-image reference from persistence, seasonal median, anomaly persistence and direct or change-based LightGBM with level history and optional weather. Compare timing and coverage alone against satellite content including water area, change and optional image-derived levels. Fall back to the reference when stale. At seven days ahead and 21 days of delay without flow, content improved 7.17% against the reference and 6.44% against timing and quality. The simultaneous 95% band against the reference ran from −0.75% to +15.10%. This misses the planned requirement of ≥5% improvement with a positive lower bound against both controls. Chashma gained 4.38%, Mangla 15.50% and Tarbela lost 1.11% against the reference.</p>
<p>Below are all leads at the longest delay. The large 21-day forecast gain without discharge shrinks sharply against the timing control. See the workbook for every delay. In a separate matched direct-tree comparison at seven days without flow, history alone scored 2.607 m and adding both weather and satellite scored 2.541 m. History plus satellite scored 2.522 m. More inputs did not guarantee an improvement.</p>"""+pct(m.query("delay==21").drop(columns=["fold","vs_quality"]))+"""
<h2>3 · Improving the satellite measurement</h2>
<p>We retained 3,038 labelled site–sensor days from 3,092 eligible records across the three Pakistani sites and Bhakra, Pong and Ranjit Sagar. Pick one high-coverage acquisition per site, sensor and day. Radar train/validation/test counts were 992/173/344 and optical 822/200/507. India tested in 2021–22 after 2020 validation, Pakistan in 2023–25 after 2022 validation. These are contemporaneous estimates in metres.</p>
<table><tr><th>Estimator</th><th>Radar MAE</th><th>Optical MAE</th></tr>
<tr><td>Frozen ResNet-18, neural head</td><td>3.451</td><td>5.139</td></tr><tr><td>Last block tuned</td><td>2.015</td><td>3.342</td></tr><tr><td>Frozen 448 + area Ridge</td><td>2.256</td><td>2.334</td></tr><tr><td>Spatial Ridge</td><td>1.440</td><td>2.262</td></tr><tr><td>Spatial + image Ridge</td><td>1.059</td><td>1.975</td></tr><tr><td>Bounded Ridge, exploratory</td><td>0.978</td><td>0.812</td></tr><tr><td>Spatial + image ExtraTrees, exploratory</td><td>1.041</td><td>0.841</td></tr></table>
<p>Fine-tuning used 224 pixels and three seeds. We used cached weights and did not conduct a larger backbone sweep. Spatial inputs summarize wet area, wet/dry transitions and valid coverage on an 8 × 8 grid. A nearly constant training coverage feature extrapolated severely on 19 May 2024 at Tarbela. Optical Ridge produced 789.11 m against 447.46 m observed. Optical macro RMSE was 8.084 m. After inspecting this error we clipped inputs and output to training ranges, giving 449.20 m on that date. Bounds can suppress unprecedented extremes. Preserve the original failure and validate bounds separately.</p>
<h2>4 · Follow-up using only newer observations</h2>
<p>Rebuild the bounded estimate per site and sensor from earlier years with a 91-day calibration buffer and a training cutoff. Add the historical median level change over the remaining time to target, using seasonal neighbours within 15 calendar days. Blend this estimate only when its pass date is newer than the allowed gauge. Select weights 0, ¼, ½, ¾ or 1 on validation. The gauge comparator gets the same seasonal correction option. Newer is the average fraction of dates eligible for an update. Zero and one day give identical predictions by design.</p>"""+pct(u)+"""
<p>sim_low and sim_high are approximate simultaneous 95% limits across the six delays within each flow setting. We resampled 2,000 synchronized 60-day circular blocks across reservoirs. The planned analysis also grouped both controls within lead. These bands cannot correct for inspecting past test outcomes, choosing the follow-up afterwards, or having only three reservoirs. The 14-day signal remains uncertain.</p>
<h2>5 · Can the result survive a harder test?</h2>
<p>Seven-day lead, 21-day delay. Folds 2020–22 represent separate annual replays. Fold 2023 covers 2023–25. Delivery varies satellite latency in days, independently of gauge delay. Paired and sham branches allow updates on identical eligible dates using current imagery or the proxy available 365 days earlier, respectively. Both can fall back to the gauge model and choose their own validation weight. This tests seasonal substitution. It does not establish causality.</p>"""+pct(s.query("delay==21")[["flow","delivery","fold","gauge","updated","gain","paired","sham"]])+"""
<h2>6 · Decision for the paper</h2>
<p>Prioritize whether fresh imagery recovers skill during prolonged gauge delays. Freeze this rule before evaluating a new period. Recheck timing-only controls with the same blend, extreme levels, clustered outages, and all three forecast leads. No evidence here establishes transboundary discharge improvements, reservoir release prediction or flood warnings. Keep the original downstream comparison separate.</p>
<p>The local matched record ends in 2025. The <a href="https://ffd.pmd.gov.pk/bulletin/109/download#page=3">FFD bulletin for 19 September 2026</a> gives a potential 06:00 level source in feet. Reconcile timestamps, units, station definitions and revisions, then obtain matching imagery before evaluating a locked model. A bulletin alone cannot supply an independent test.</p>
<h2>Reading trail</h2>
<p>Read <a href="https://doi.org/10.5194/hess-26-5493-2022">Nearing and colleagues</a> for the role of recent observations, <a href="https://doi.org/10.3390/rs13163279">Peña-Luque and colleagues</a> for the temporal aggregation of reservoir imagery, and <a href="https://doi.org/10.1016/j.jag.2025.104523">Dossou Codjia and colleagues</a> for satellite water extent. Our experiment asks whether the observation remains useful after realistic timing constraints. The numerical results here are HydroVision experiments.</p>"""
Path("HydroVision-Phase3.html").write_text(html,encoding="utf8")
with pd.ExcelWriter("HydroVision-Phase3.xlsx",engine="openpyxl") as w:
    for name,t in [("Newer pass",u),("Stress summary",s)]+[(k,read(k)) for k in "delay_macro intervals updates update_intervals site_scores by_year stress ablation_scores sensor_macro sensor_scores guarded_scores".split()]:
        t.to_excel(w,sheet_name=name,index=False)
        ws=w.sheets[name];ws.freeze_panes="B2";ws.auto_filter.ref=ws.dimensions
        for col in ws.columns:
            c=col[0];c.fill=PatternFill("solid",fgColor="14485A");c.font=Font(color="FFFFFF",bold=True)
            ws.column_dimensions[c.column_letter].width=max(14,max(len(str(a.value)) for a in col if a.data_type=="s")+3)
            for a in col[1:]:
                if isinstance(a.value,float):a.number_format="0.00%" if c.value in "skill low high sim_low sim_high vs_quality gain".split() else "0.0000"
assert len(load_workbook("HydroVision-Phase3.xlsx",read_only=True).sheetnames)==13
files=[*Path().glob("*.py"),*Path().glob("*.md"),*Path().glob("HydroVision-Phase3.*x"),Path("verification.json"),Path("HydroVision-Phase3.html")]
Path("SHA256.txt").write_text("".join(hashlib.sha256(f.read_bytes()).hexdigest()+"  "+f.name+"\n" for f in sorted(files)))
with zipfile.ZipFile("HydroVision-Phase3.zip","w",zipfile.ZIP_DEFLATED) as z:
    for f in files+[Path("SHA256.txt")]:z.write(f)
assert zipfile.ZipFile("HydroVision-Phase3.zip").testzip() is None
