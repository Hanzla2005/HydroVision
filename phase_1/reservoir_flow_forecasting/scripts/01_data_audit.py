from pathlib import Path
import pandas as pd
import numpy as np
import hashlib

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'logs' / 'data_audit'
OUT.mkdir(parents=True, exist_ok=True)
files = {'India': 'India_CWC_3_Reservoirs.xlsx', 'Pakistan': 'Pakistan_FFC_17_Points.xlsx'}
summary, columns, gaps, duplicates, issues, provenance = [], [], [], [], [], []
for country, filename in files.items():
    path = ROOT / 'data' / 'raw' / filename
    provenance.append(dict(country=country, file=filename, sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
    book = pd.ExcelFile(path)
    print(f'\n{country}: {len(book.sheet_names)} sheets')
    for sheet in book.sheet_names:
        df = pd.read_excel(book, sheet_name=sheet)
        df.columns = [str(c).strip() for c in df.columns]
        base = dict(country=country, station=sheet)
        date_cols = [c for c in df.columns if c.lower() == 'date']
        if not date_cols:
            issues.append(dict(**base, issue='No exact Date column', detail=str(list(df.columns))))
            continue
        raw = df[date_cols[0]]
        dates = pd.to_datetime(raw, errors='coerce', format='mixed', dayfirst=True).dt.normalize()
        # Numeric Excel serial dates need separate interpretation.
        numeric = raw.map(lambda x: isinstance(x, (int, float, np.number)) and not isinstance(x, bool)) & raw.notna()
        dates.loc[numeric] = pd.to_datetime(pd.to_numeric(raw[numeric]), unit='D', origin='1899-12-30', errors='coerce')
        valid = dates.dropna()
        unique = pd.DatetimeIndex(valid.unique()).sort_values()
        missing = pd.date_range(unique.min(), unique.max()).difference(unique) if len(unique) else pd.DatetimeIndex([])
        dup = dates.notna() & dates.duplicated(keep=False)
        summary.append(dict(**base, rows=len(df), start=unique.min() if len(unique) else None, end=unique.max() if len(unique) else None, unique_dates=len(unique), invalid_or_missing_dates=int(dates.isna().sum()), duplicate_date_rows=int(dup.sum()), missing_calendar_days=len(missing), median_interval_days=unique.to_series().diff().dt.days.median(), columns=' | '.join(df.columns)))
        for d in missing:
            gaps.append(dict(**base, date=d))
        for i in df.index[dup]:
            duplicates.append(dict(**base, excel_row=int(i)+2, parsed_date=dates.loc[i], values=str(df.loc[i].to_dict())))
        for c in df.columns:
            s = df[c]
            n = pd.to_numeric(s, errors='coerce').replace([np.inf,-np.inf],np.nan)
            q = n.quantile([.01,.25,.5,.75,.99])
            columns.append(dict(**base, parameter=c, dtype=str(s.dtype), missing=int(s.isna().sum()), nonmissing=int(s.notna().sum()), numeric_count=int(n.notna().sum()), nonnumeric_count=int((s.notna() & n.isna()).sum()), negative_count=int((n<0).sum()), zero_count=int((n==0).sum()), minimum=n.min(), maximum=n.max(), mean=n.mean(), std=n.std(), p01=q.loc[.01], median=q.loc[.5], p99=q.loc[.99]))
        print(f'  {sheet}: {len(df)} rows, {len(missing)} missing days, {int(dup.sum())} duplicate-date rows')
    if len(book.sheet_names) != (3 if country=='India' else 17):
        issues.append(dict(country=country, station='', issue='Unexpected sheet count', detail=str(len(book.sheet_names))))
for name, rows, headers in [('station_summary',summary,[]),('parameter_audit',columns,[]),('missing_dates',gaps,['country','station','date']),('duplicate_dates',duplicates,['country','station','excel_row','parsed_date','values']),('issues',issues,['country','station','issue','detail']),('source_hashes',provenance,[])]:
    pd.DataFrame(rows, columns=headers or None).to_csv(OUT / f'{name}.csv',index=False)
print(f'\nAudit complete: {len(summary)} sheets with Date columns. Reports: {OUT}')
print('Review date parsing, units, metadata columns and duplicate records before preprocessing. No source data changed.')
