"""Portable, local report bundle. No source workbooks, model weights or image archive."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import re,html
root=Path(__file__).resolve().parent
dest=root.parents[1]
report=dest/"HydroVision-Research-Results.html"
s=report.read_text(encoding="utf8")
files={report}
for href in re.findall('href="([^"]+)"',s):
    if not href.startswith(("http","#")):files.add((dest/html.unescape(href)).resolve())
files.update([root/n for n in ["RESULTS.md","RUNBOOK.md","study_verification.json","versions.txt","DESIGN.md","OUTAGES.md"]])
files.update([dest/n for n in ["HydroVision-Audit.md","HydroVision-Research.md","HydroVision-Literature.md"]])
files.update(f for f in (root/"scores").glob("*.csv") if f.name!="seven_day_forecasts.csv")
files.add(root/"search_space.csv")
# Link to the embedded P0 narrative from Markdown without shipping data ledgers.
bundle=dest/"HydroVision-Supervisor-Pack.zip"
with ZipFile(bundle,"w",compression=ZIP_DEFLATED) as z:
    for f in sorted(files):
        name=f.relative_to(dest).as_posix()
        if f.name=="RESULTS.md":
            z.writestr(name,f.read_text(encoding="utf8").replace("../00_protocol/P0.md","../../HydroVision-Research-Results.html#p0"))
        else:z.write(f,name)
    z.writestr("Start here.txt","Extract the entire folder. Open HydroVision-Research-Results.html in a browser. The Excel workbook is under research_next/Phase 2. The latest results appear first. Earlier research plans and references follow. The package contains summaries and paired forecast records, not government source files or a runnable model. Check data-sharing permissions before distributing the paired values outside the research team.")
with ZipFile(bundle) as z:
    assert z.testzip() is None
    assert all(f.relative_to(dest).as_posix() in z.namelist() for f in files)
    print(len(z.namelist()),bundle.stat().st_size)
