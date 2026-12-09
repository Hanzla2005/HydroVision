"""HydroVision: conservative observed-data finalization and chronological split C.
Run: python scripts/03_finalize_and_split.py
No value imputation, scaling, model training, or target fabrication here.
"""
from pathlib import Path
import argparse
import hashlib
import json
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
KEY = ['country', 'station', 'parameter']
HORIZONS = (3, 7, 21)
LOOKBACKS = (14, 30, 60, 90)
PRIMARY_LOOKBACK = 30
MIN_OBS_FRACTION = .70
PERIODS = {
    'India': {'train': ('2001-01-01', '2015-12-31'),
              'validation': ('2016-01-01', '2018-12-31'),
              'test': ('2019-01-01', '2022-12-31')},
    'Pakistan': {'train': ('1982-01-01', '2012-12-31'),
                 'validation': ('2013-01-01', '2018-12-31'),
                 'test': ('2019-01-01', '2025-12-31')},
}
EXPECTED = {'India': (3, 3, 8035), 'Pakistan': (17, 37, 16071)}

def require(condition, message):
    if not bool(condition):
        raise ValueError(message)

def assign_splits(country, dates):
    labels = np.full(len(dates), '', dtype=object)
    for split, (start, end) in PERIODS[country].items():
        inside = (dates >= pd.Timestamp(start)) & (dates <= pd.Timestamp(end))
        require(not np.any(labels[inside] != ''), 'Overlapping split boundaries')
        labels[inside] = split
    require(np.all(labels != ''), 'Unassigned calendar dates')
    return labels

def candidate_origins(observed, labels, lookback):
    """Origin t uses dates t-L+1..t; all target dates t+1..t+21 stay in split.
    Origin itself must be observed for persistence. Exact 3/7/21 targets must
    all be observed to compare horizons and models on common origins.
    Intermediate target days may be missing (future loss must be masked).
    """
    observed = np.asarray(observed, dtype=bool)
    labels = np.asarray(labels)
    n = len(observed)
    ix = np.arange(lookback - 1, max(lookback - 1, n - max(HORIZONS)))
    if len(ix) == 0:
        return ix, ix, ix, ix, ix, ix
    same = labels[ix] == labels[ix + 21]
    # The production split labels are contiguous. Check all future dates too.
    for h in range(1, 22):
        same &= labels[ix + h] == labels[ix]
    eligible = ix[same]
    cumulative = np.r_[0, np.cumsum(observed, dtype=np.int64)]
    history_counts = cumulative[eligible + 1] - cumulative[eligible - lookback + 1]
    enough = history_counts >= int(np.ceil(MIN_OBS_FRACTION * lookback))
    history_ok = eligible[enough & observed[eligible]]
    endpoint_ok = np.logical_and.reduce([observed[history_ok + h] for h in HORIZONS])
    common = history_ok[endpoint_ok]
    complete = common[(cumulative[common + 22] - cumulative[common + 1]) == 21]
    return eligible, history_ok, common, complete, cumulative, history_counts

def run(root):
    pre = root / 'data/processed/reservoir_observed_provisional.csv'
    previous = root / 'logs/preprocessing'
    out = root / 'data/processed'; splitdir = root / 'data/splits'
    logs = root / 'logs/finalization'; config = root / 'configs'
    for p in (out, splitdir, logs, config): p.mkdir(parents=True, exist_ok=True)
    hashes = pd.read_csv(previous / 'source_hashes.csv')
    require(len(hashes) == 2 and set(hashes.country) == set(PERIODS), 'Unexpected source manifest')
    for r in hashes.itertuples(index=False):
        source = root / 'data/raw' / r.file
        require(hashlib.sha256(source.read_bytes()).hexdigest() == r.sha256,
                f'Source hash mismatch: {r.file}. Rerun preprocessing.')
    data = pd.read_csv(pre, parse_dates=['date'])
    need = KEY + ['date', 'value', 'status', 'observed_mask']
    require(set(need).issubset(data.columns), 'Missing columns in provisional data')
    require(len(data) == 618732, 'Unexpected calendar row count')
    require(data[KEY+['date']].notna().all().all(), 'Missing series/date identifier')
    require(not data.duplicated(KEY+['date']).any(), 'Duplicate series-date keys')
    require(set(data.observed_mask.unique()).issubset({0,1}), 'Invalid observed mask')
    require(data.status.eq('observed').equals(data.observed_mask.eq(1)), 'Status/mask mismatch')
    require(data.value.notna().equals(data.observed_mask.eq(1)), 'Value/mask mismatch')
    require(np.isfinite(data.loc[data.observed_mask.eq(1),'value']).all(), 'Nonfinite observations')
    require(data.loc[data.observed_mask.eq(1),'value'].ge(0).all(), 'Negative observations')
    require(data.observed_mask.sum() == 513238, 'Observation count changed from reviewed run')
    # Cross-check the provisional data against the uploaded preprocessing summary.
    actual = data.groupby(KEY+['status']).size().rename('days').sort_index()
    reported = pd.read_csv(previous/'quality_summary.csv').set_index(KEY+['status']).days.sort_index()
    require(actual.equals(reported), 'Quality summary differs from provisional dataset')
    for country, (stations, series, days) in EXPECTED.items():
        sub = data[data.country.eq(country)]
        require(sub.station.nunique() == stations, f'{country}: station count mismatch')
        sizes = sub.groupby(KEY).size()
        require(len(sizes) == series and sizes.eq(days).all(), f'{country}: calendar shape mismatch')
    require(data.groupby(KEY).ngroups == 40, 'Expected 40 series')
    data = data[need].sort_values(KEY+['date']).reset_index(drop=True)
    manifests=[]; feasibility=[]; summaries=[]; gap_rows=[]
    data['split']=''
    for key, group in data.groupby(KEY, sort=False):
        country, station, param = key
        identifiers = dict(zip(KEY,key))
        dates = pd.DatetimeIndex(group.date)
        require(dates.equals(pd.date_range(dates[0], dates[-1], freq='D')), f'Non-daily calendar: {key}')
        require(str(dates[0].date()) == PERIODS[country]['train'][0] and str(dates[-1].date()) == PERIODS[country]['test'][1], f'Calendar boundaries differ: {key}')
        obs=group.observed_mask.to_numpy(dtype=bool)
        labels=assign_splits(country, dates)
        data.loc[group.index,'split']=labels
        # Report missing runs; do not fill any gap here.
        changes=np.diff(np.r_[False,~obs,False].astype(np.int8))
        for start,end in zip(np.flatnonzero(changes==1),np.flatnonzero(changes==-1)):
            gap_rows.append(dict(**identifiers, gap_start=dates[start],gap_end=dates[end-1], days=end-start))
        for split in PERIODS[country]:
            mask=labels==split
            summaries.append(dict(**identifiers,split=split,start=dates[mask][0],end=dates[mask][-1],days=int(mask.sum()),observed=int(obs[mask].sum()),coverage_pct=100*obs[mask].mean()))
        for lookback in LOOKBACKS:
            eligible, hist, common, complete, cumulative, _ = candidate_origins(obs,labels,lookback)
            for split in PERIODS[country]:
                e=eligible[labels[eligible]==split]; h=hist[labels[hist]==split]; c=common[labels[common]==split]; f=complete[labels[complete]==split]
                feasibility.append(dict(**identifiers,split=split,lookback=lookback,eligible_calendar_origins=len(e),history_eligible=len(h),day3_observed=int(obs[h+3].sum()),day7_observed=int(obs[h+7].sum()),day21_observed=int(obs[h+21].sum()),common_3_7_21_origins=len(c),complete_21_day_origins=len(f)))
            if lookback==PRIMARY_LOOKBACK and len(common):
                m=pd.DataFrame({**identifiers,'split':labels[common],'lookback':lookback,'input_start':dates[common-lookback+1],'origin_date':dates[common],'target_start':dates[common+1],'target_day3':dates[common+3],'target_day7':dates[common+7],'target_day21':dates[common+21], 'observed_input_days':cumulative[common+1]-cumulative[common-lookback+1], 'observed_target_days':cumulative[common+22]-cumulative[common+1]})
                require((m.input_start<=m.origin_date).all() and (m.origin_date<m.target_start).all(), 'Input/target ordering failure')
                manifests.append(m)
    summary=pd.DataFrame(summaries); counts=pd.DataFrame(feasibility)
    origins=pd.concat(manifests,ignore_index=True)
    require(not origins.duplicated(KEY+['origin_date']).any(),'Duplicate primary forecast origins')
    for (country,split), g in origins.groupby(['country','split']):
        start,end=map(pd.Timestamp,PERIODS[country][split])
        require(g.origin_date.ge(start).all() and g.target_day21.le(end).all(), 'Target boundary leakage')
        require(g.target_start.eq(g.origin_date+pd.Timedelta(days=1)).all(),'Target timestamp error')
    data.to_csv(out/'reservoir_observed_clean.csv',index=False)
    summary.to_csv(splitdir/'chronological_split_summary.csv',index=False)
    origins.to_csv(splitdir/'forecast_origin_manifest.csv',index=False)
    counts.to_csv(logs/'window_feasibility.csv',index=False)
    pd.DataFrame(gap_rows).to_csv(logs/'missing_gaps.csv',index=False)
    counts[(counts.lookback==PRIMARY_LOOKBACK)&(counts.common_3_7_21_origins==0)].to_csv(logs/'series_without_eligible_origins.csv',index=False)
    policy={'configuration':'C_chronological','periods':PERIODS,'horizons_days':HORIZONS,'primary_lookback':PRIMARY_LOOKBACK,'lookbacks_for_feasibility_only':LOOKBACKS,'min_observed_input_fraction':MIN_OBS_FRACTION,'origin_must_be_observed':True,'common_endpoints_required':True,'full_target_interval_in_split':True,'intermediate_missing_targets':'retain masks; never fill labels','history':'past observed values only; earlier split history allowed for validation/test','cleaning':'retain stage 02 accepted observations only; no marker reinterpretation, correction, clipping or interpolation','scale_fit':'not performed here; future training only','source_manifest':hashes.to_dict('records')}
    (config/'chronological_split.json').write_text(json.dumps(policy,indent=2),encoding='utf-8')
    print(f'Finalized {len(data):,} series-days, {data.observed_mask.sum():,} accepted observations, 40 series.')
    print('\nChronological coverage:')
    print(summary.groupby(['country','split'])[['days','observed']].sum().to_string())
    p=counts[counts.lookback==PRIMARY_LOOKBACK]
    print('\nCommon 3/7/21-day origins (30-day history):')
    print(p.groupby(['country','split'])[['common_3_7_21_origins','complete_21_day_origins']].sum().to_string())
    print('\nSeries with zero eligible origins in any split:')
    print(p.loc[p.common_3_7_21_origins.eq(0),KEY+['split']].to_string(index=False))
    print('\nStage checks passed: source hashes, unique dates, masks, calendar continuity, chronological target boundaries.')
    print('No imputation, scaling or model fitting performed. Full pipeline leakage audit is still pending.')
    print(f'Reports: {logs}')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',type=Path,default=ROOT)
    run(parser.parse_args().root.resolve())
