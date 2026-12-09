"""HydroVision reservoir preprocessing, stage 2A: conservative observed-data audit.
No interpolation, scaling, target generation, or model fitting. Review outputs before training.
Run from project root: python scripts/02_preprocessing.py
"""
from pathlib import Path
import argparse, hashlib, json, re
from collections import Counter
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
SOURCES = {'India': ('India_CWC_3_Reservoirs.xlsx', 3, '2001-01-01', '2022-12-31', 'ccaa00d7392cf1b54f964cd8f6294f0df55b64e4ee5f16af1bdeca9b33e5d9fb'), 'Pakistan': ('Pakistan_FFC_17_Points.xlsx', 17, '1982-01-01', '2025-12-31', '18b90c82f12a7d24feffcf6d16fbdb39cdec56955844867c7825ba678d16a1ee')}
FIELDS = {'U/S (cusecs)': ('upstream_cusecs', 1.), 'D/S (cusecs)': ('downstream_cusecs', 1.), 'Reservoir Level (ft)': ('level_m', .3048), 'Reservoir Level (m)': ('level_m', 1.)}
# Provisional REVIEW screens, NOT official operating limits. No clipping or correction.
LEVEL_REVIEW_FT = {'Tarbela': (1000, 1700), 'Mangla': (700, 1400), 'Chashma': (500, 800)}
FLOW_REVIEW_MAX = 5_000_000.
NUM = re.compile(r'[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?\Z')
COMMA_NUM = re.compile(r'[+-]?\d{1,3}(?:,\d{3})+(?:\.\d+)?\Z')

def parse(value):
    if pd.isna(value) or str(value).strip() == '': return np.nan, 'blank'
    s = str(value).strip()
    if COMMA_NUM.fullmatch(s): s = s.replace(',', '')
    if NUM.fullmatch(s):
        n = float(s)
        return (n, 'numeric') if np.isfinite(n) else (np.nan, 'unresolved_text')
    if s in {'-', '_', '--', '\u2013', '\u2014'}: return np.nan, 'dash_marker'
    if s.upper() in {'NIL', 'NR', 'N/A', 'NA', 'NAN', 'NONE'}: return np.nan, 'unresolved_marker'
    return np.nan, 'unresolved_text'

def review(country, station, col, n):
    if n < 0: return 'negative'
    if 'cusecs' in col and n > FLOW_REVIEW_MAX: return 'extreme_flow_review'
    if col == 'Reservoir Level (ft)' and station in LEVEL_REVIEW_FT:
        lo, hi = LEVEL_REVIEW_FT[station]
        if not lo <= n <= hi: return 'level_range_review'
    if col == 'Reservoir Level (m)' and not 0 < n < 1000: return 'level_range_review'
    return ''

def resolve(group):
    """Never prefer the later row or average conflicting values."""
    numbers = group.loc[group.kind == 'numeric', 'numeric'].unique()
    ambiguous = group.kind.isin(['unresolved_marker','unresolved_text']).any()
    if len(numbers) > 1: return np.nan, 'conflicting_numeric'
    if len(numbers) == 1 and ambiguous: return np.nan, 'numeric_with_unresolved_text'
    if len(numbers) == 0:
        return np.nan, ('unresolved_text' if ambiguous else 'missing')
    return float(numbers[0]), 'observed'

def run(root):
    raw = root/'data/raw'; out = root/'data/processed'; logs = root/'logs/preprocessing'; out.mkdir(parents=True,exist_ok=True); logs.mkdir(parents=True,exist_ok=True)
    daily=[]; quality=[]; issues=[]; duplicates=[]; annual=[]; tokens=Counter(); refs=[]; manifest=[]
    for country,(filename, expected,start,end,digest) in SOURCES.items():
        path=raw/filename
        actual=hashlib.sha256(path.read_bytes()).hexdigest()
        if actual!=digest: raise ValueError(f'{filename}: hash differs from audit; rerun audit before continuing. Actual {actual}')
        manifest.append({'country':country,'file':filename,'sha256':actual})
        with pd.ExcelFile(path,engine='openpyxl') as book:
            if len(book.sheet_names)!=expected: raise ValueError(f'{country}: unexpected sheet count')
            for station in book.sheet_names:
                df=pd.read_excel(book,sheet_name=station,keep_default_na=False)
                dates=pd.to_datetime(df['Date'],errors='coerce').dt.normalize()
                if dates.isna().any() or dates.min()!=pd.Timestamp(start) or dates.max()!=pd.Timestamp(end): raise ValueError(f'{station}: date mismatch')
                columns=[c for c in FIELDS if c in df.columns]
                wanted=1 if country=='India' else (3 if station in LEVEL_REVIEW_FT else 2)
                if len(columns)!=wanted: raise ValueError(f'{station}: unexpected measurement columns {columns}')
                for col in df.columns:
                    if col.startswith('Reference specifications') or col in ('Value','Full Reservoir Level (m)'):
                        counts=df[col].astype(str).value_counts()
                        for value,count in counts.items():
                            if value.strip(): refs.append(dict(country=country,station=station,column=col,value=value,count=int(count)))
                calendar=pd.date_range(start,end,freq='D')
                for col in columns:
                    param,factor=FIELDS[col]
                    parsed=[parse(v) for v in df[col]]
                    g=pd.DataFrame({'date':dates,'excel_row':np.arange(2,len(df)+2),'raw':df[col].astype(str),'numeric':[p[0] for p in parsed],'kind':[p[1] for p in parsed]})
                    for (kind,token),count in g[g.kind!='numeric'].groupby(['kind','raw']).size().items(): tokens[(country,station,param,kind,token)]+=int(count)
                    # Single records use vectorized parsing; only repeated dates need arbitration.
                    repeated=g.date.duplicated(keep=False)
                    singles=g.loc[~repeated].copy().set_index('date')
                    vals=singles['numeric'].copy(); status=singles.kind.map({'numeric':'observed','blank':'missing','dash_marker':'missing','unresolved_marker':'unresolved_text','unresolved_text':'unresolved_text'})
                    for date,group in g[repeated].groupby('date'):
                        n,reason=resolve(group); vals.loc[date]=n; status.loc[date]=reason
                        duplicates.append(dict(country=country,station=station,parameter=param,date=date.date(),excel_rows=' | '.join(group.excel_row.astype(str)),raw_values=json.dumps(group.raw.tolist()),resolution=reason,resolved_source_value=n))
                    vals=vals.reindex(calendar); status=status.reindex(calendar).fillna('missing_calendar_date')
                    for date,n in vals.dropna().items():
                        flag=review(country,station,col,n)
                        if flag:
                            issues.append(dict(country=country,station=station,parameter=param,date=date.date(),source_value=n,flag=flag))
                            status.loc[date]=flag
                    candidate=vals.where(status.eq('observed'))*factor
                    frame=pd.DataFrame({'country':country,'station':station,'date':calendar,'parameter':param,'source_column':col,'source_numeric':vals.to_numpy(),'value':candidate.to_numpy(),'status':status.to_numpy(),'observed_mask':status.eq('observed').astype(int).to_numpy()})
                    daily.append(frame)
                    for reason,count in status.value_counts().items(): quality.append(dict(country=country,station=station,parameter=param,status=reason,days=int(count)))
                    for year,chunk in frame.groupby(frame.date.dt.year):
                        a=chunk.value.dropna(); positive=a[a>0]
                        annual.append(dict(country=country,station=station,parameter=param,year=year,days=len(chunk),observed=len(a),coverage_pct=100*len(a)/len(chunk),zero_count=int((a==0).sum()),min=a.min(),median=a.median(),positive_median=positive.median(),p99=a.quantile(.99),max=a.max()))
                print(f'{country} | {station}: {len(columns)} series, {len(calendar)} calendar days')
    data=pd.concat(daily,ignore_index=True)
    assert not data.duplicated(['country','station','parameter','date']).any()
    assert data.loc[data.observed_mask.eq(0),'value'].isna().all()
    assert data.loc[data.observed_mask.eq(1),'value'].notna().all()
    assert data.groupby(['country','station','parameter']).ngroups==40
    data.to_csv(out/'reservoir_observed_provisional.csv',index=False)
    pd.DataFrame(quality).to_csv(logs/'quality_summary.csv',index=False)
    pd.DataFrame(duplicates).to_csv(logs/'duplicate_resolution.csv',index=False)
    pd.DataFrame(issues,columns=['country','station','parameter','date','source_value','flag']).to_csv(logs/'range_review.csv',index=False)
    pd.DataFrame([dict(country=k[0],station=k[1],parameter=k[2],kind=k[3],token=k[4],count=v) for k,v in tokens.items()]).to_csv(logs/'text_tokens.csv',index=False)
    a=pd.DataFrame(annual).sort_values(['country','station','parameter','year'])
    prev=a.groupby(['country','station','parameter']).positive_median.shift(1)
    a['positive_median_ratio_to_previous_year']=a.positive_median/prev.replace(0,np.nan)
    a['large_scale_change_review']=a.positive_median_ratio_to_previous_year.gt(100)|a.positive_median_ratio_to_previous_year.lt(.01)
    a.to_csv(logs/'annual_statistics.csv',index=False)
    pd.DataFrame(refs).to_csv(logs/'reference_metadata.csv',index=False)
    pd.DataFrame(manifest).to_csv(logs/'source_hashes.csv',index=False)
    print('\nPROVISIONAL ONLY: review marker meanings, scale changes and range flags before model training.')
    print(f'40 series | {len(data):,} series-days | {int(data.observed_mask.sum()):,} provisional numeric observations')
    print(data.status.value_counts().to_string())
    print(f'Reports: {logs}')

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--root',type=Path,default=ROOT); args=p.parse_args(); run(args.root.resolve())
