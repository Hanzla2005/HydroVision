from pathlib import Path
import re,html,hashlib,csv,json
import pandas as pd
root=Path(__file__).resolve().parent
dest=root.parents[1]
old=(dest/"HydroVision-Supervisor-Report-P0.html").read_text(encoding="utf8")
pre="research_next/Phase 2/"
def fmt(s):
    s=html.escape(s)
    s=re.sub(r'\*\*(.+?)\*\*',r'<strong>\1</strong>',s)
    def link(m):
        t,url=m.groups()
        if url.startswith("https"):return f'<a href="{url}">{t}</a>'
        assert (root/url).is_file(),url
        if url.startswith("../../HydroVision-"):url="#"+url.split("-")[-1][:-3].lower()
        elif "P0.md" in url:url="#p0"
        else:url=pre+url
        return f'<a href="{url}">{t}</a>'
    return re.sub(r'\[([^\]]+)\]\(([^)]+)\)',link,s)
def fig(s):
    return '<figure style="margin:18px 0;break-inside:avoid"><svg viewBox="0 0 800 290" width="100%" role="img" xmlns="http://www.w3.org/2000/svg" style="font:15px Segoe UI,Arial;background:#f6fafb">'+s+'</svg></figure>'
def label(x,y,s,style=''):
    return f'<text x="{x}" y="{y}" fill="#133447" {style}>{s}</text>'
def bars():
    r=pd.read_csv(root/"scores/level_intervals.csv").query("control=='reference'")
    s='<title>Seven-day level forecast errors by age of the newest level measurement in metres</title>'
    s+=label(16,25,"Seven-day level forecast  /  MAE in metres",'font-weight="bold"')
    for y,col,t in [(47,"#657e95","Without satellite"),(70,"#00786e","With satellite")]:
        s+=f'<rect x="564" y="{y-11}" width="14" height="11" fill="{col}"/>'+label(587,y,t)
    for j,a in enumerate(r.itertuples()):
        y=66+j*57
        s+=label(14,y+9,"Current" if not a.delay else f"{a.delay} days old")
        for v,c,k in [(a.control_mae,"#657e95",0),(a.content_mae,"#00786e",19)]:
            w=141*v
            s+=f'<rect x="128" y="{y-11+k}" width="{w}" height="15" fill="{c}"/>'+label(136+w,y+2+k,f"{v:.3f}")
    return fig(s)
def forest():
    a=pd.read_csv(root/"scores/bootstrap.csv").query("population=='all' and block==60 and candidate=='Satellite' and reference=='NoImage'")
    b=pd.read_csv(root/"scores/level_intervals.csv").query("control=='reference'")
    s='<title>Relative error reduction with 95 percent paired intervals</title>'+label(16,24,"Satellite skill vs no-image control  /  positive values favor satellite",'font-weight="bold"')
    for k in [-10,0,10,20,30,40]:
        x=335+k*10
        color="#567280" if k==0 else "#d7e2e5"
        s+=f'<path d="M{x} 38 V252" stroke="{color}"/>'+label(x,272,str(k)+"%",'text-anchor="middle"')
    for j,r in enumerate(pd.concat([a,b]).itertuples()):
        y=60+j*43
        x,l,u=[335+1000*v for v in (r.skill,r.low,r.high)]
        col="#a44832" if r.skill<0 else "#00786e"
        name="Flow · cross-border" if j==0 else "Level · "+("current" if r.delay==0 else f"{r.delay:.0f} days old")
        s+=label(12,y+5,name)+f'<path d="M{l} {y} H{u} M{l} {y-5} v10 M{u} {y-5} v10" stroke="{col}" stroke-width="2"/><circle cx="{x}" cy="{y}" r="5" fill="{col}"/>'+label(x,y-10,f"{100*r.skill:+.1f}%",'text-anchor="middle"')
    return fig(s)
out=['<section id="results"><small>RESEARCH RECORD 03 &nbsp; / &nbsp; LATEST RESULTS</small>']
table=False
for line in (root/"RESULTS.md").read_text(encoding="utf8").splitlines()+[""]:
    if line.startswith("|"):
        if line.startswith("|---"):continue
        tag="td" if table else "th"
        if not table:out.append('<div class="table"><table>');table=True
        out.append("<tr>"+"".join(f"<{tag}>{fmt(s)}</{tag}>" for s in line.strip("|").split("|"))+"</tr>")
        continue
    if table:out.append("</table></div>");table=False
    if not line:continue
    if line.startswith("#"):
        tag="h"+str(len(line.split()[0]));line=line.lstrip("# ")
    else:tag="p"
    out.append(f"<{tag}>{fmt(line)}</{tag}>")
    if line.startswith("The strongest interpretation"):out.append(forest())
    if line.startswith("The no-image model selects"):out.append(bars())
out.append('<aside><strong>Historical record follows.</strong> P0 and the initial research plan are retained in their original form. Their approval requests and proposed work describe earlier stages.</aside></section>')
s=old.replace("<main>","<main>"+"\n".join(out)).replace('<nav>','<nav><a href="#results">Study results</a>').replace("Latest P0 findings","P0 audit").replace("<title>HydroVision | Research records 01 and 02</title>","<title>HydroVision | Research results and evidence</title>")
assert not set(re.findall('href="#([^"]+)"',s))-set(re.findall('id="([^"]+)"',s))
assert s.count("<table>")==s.count("</table>") and s.count("<svg")==2
for anchor in re.findall('href="([^"]+)"',s):
    if not anchor.startswith(("https:","#","http:")):assert (dest/anchor).exists(),anchor
file=dest/"HydroVision-Research-Results.html"
file.write_text(s,encoding="utf8")
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
for row in csv.DictReader((root.parent/"checksums.csv").open()):
    assert sha(root.parent/row["path"])==row["sha256"]
assert json.loads((root/"study_verification.json").read_text())["status"]=="PASS"
files=[p for p in sorted(root.rglob("*")) if p.is_file() and p.name!="study_hashes.csv"]+[file]
pd.DataFrame([(p.relative_to(dest).as_posix(),p.stat().st_size,sha(p)) for p in files],columns=["path","bytes","sha256"]).to_csv(root/"study_hashes.csv",index=False)
print("Verified report links, P0 hashes and study inventory",len(files),s.count("<table>"))
