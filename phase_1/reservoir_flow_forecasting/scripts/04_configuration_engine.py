"""HydroVision experiment 1: reproducible split manifests, not model training.
Run from project root: python scripts/04_configuration_engine.py
Output manifests are compressed CSVs; pandas.read_csv reads them directly.
"""
from pathlib import Path
import argparse
import hashlib
import json
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
KEY = ['country', 'station', 'parameter']
SPLITS = ('train', 'validation', 'test')
L = 30
MIN_OBS = 21
SEED = 42
HOLDOUT = {'India': {'Pong Reservoir'}, 'Pakistan': {'Kalabagh', 'Sukkur', 'Rasul', 'Trimmu', 'Sulemanki'}}
C_PERIODS = {'India': (2015, 2018, 2022), 'Pakistan': (2012, 2018, 2025)}
RUNS = {
    'A': ('intra_month_original', [3,7], 'retrospective'),
    'A21': ('84_day_blocks', [3,7,21], 'retrospective'),
    'B': ('month_holdout', [3,7,21], 'retrospective'),
    'C': ('chronological', [3,7,21], 'chronological'),
    'D_original': ('interleaved_years', [3,7,21], 'retrospective'),
    'D': ('expanding_window', [3,7,21], 'chronological'),
    'E_original': ('all_years_monsoon_holdout', [3,7,21], 'retrospective'),
    'E': ('chronological_monsoon_test', [3,7,21], 'chronological'),
    'F': ('random_window', [3,7,21], 'intentional_leakage'),
    'G': ('unseen_station_chronological', [3,7,21], 'chronological_spatial'),
    'H': ('historical_cross_station_context', [3,7,21], 'chronological'),
}
# Expanding train set, fixed three-year validation and disjoint test blocks.
D_FOLDS = {'fold_1': (2009,2012,2015), 'fold_2': (2012,2015,2018), 'fold_3': (2015,2018,2021)}

def require(condition, message):
    if not bool(condition):
        raise ValueError(message)

def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()

def chrono(year, cutoffs):
    tr, va, te = cutoffs
    return np.select([year<=tr, year<=va, year<=te], ['train','validation','test'], default='excluded')

def day_labels(run, country, dates, fold):
    y = dates.year.to_numpy(); m = dates.month.to_numpy(); d = dates.day.to_numpy()
    if run == 'A':
        return np.where(d>20,'test',np.where(np.isin(m,[3,6,9,12]),'validation','train'))
    if run == 'A21':
        # Fixed, country-independent calendar anchor. 56 history-split days + 28 test days.
        days = (dates - pd.Timestamp('1982-01-01')).days.to_numpy()
        block, pos = days//84, days%84
        return np.where(pos>=56,'test',np.where(block%4==3,'validation','train'))
    if run == 'B':
        return np.where(np.isin(m,[6,12]),'test',np.where(np.isin(m,[5,11]),'validation','train'))
    if run == 'D_original':
        first = 2001 if country=='India' else 1982
        k = (y-first)%5
        return np.where(k==4,'test',np.where(k==3,'validation','train'))
    if run == 'D':
        return chrono(y,D_FOLDS[fold])
    if run == 'E_original':
        return np.where(np.isin(m,[7,8,9]),'test',np.where(np.isin(m,[10,11]),'validation','train'))
    if run == 'F':
        return np.full(len(dates),'all')
    return chrono(y,C_PERIODS[country])

def coverage_set(ix, n, left, right):
    """Union of inclusive intervals, vectorized difference array."""
    a = np.zeros(n+1,dtype=np.int64)
    np.add.at(a,ix+left,1); np.add.at(a,ix+right+1,-1)
    return np.cumsum(a[:-1])>0

def origins(run, fold, country, station, dates, obs):
    hs = RUNS[run][1]; hmax=max(hs); n=len(dates)
    labels=day_labels(run,country,dates,fold)
    ix=np.arange(L-1,max(L-1,n-hmax),dtype=np.int64)
    c=np.r_[0,np.cumsum(obs,dtype=np.int64)]
    ok=(c[ix+1]-c[ix-L+1]>=MIN_OBS)&obs[ix]
    for h in hs: ok &= obs[ix+h]
    if run!='F':
        ok &= labels[ix]!='excluded'
        for h in range(1,hmax+1): ok &= labels[ix+h]==labels[ix]
    ix=ix[ok]
    if run=='F':
        # 70% development (56% train, 14% validation), 30% test.
        # Deliberately NOT purged; overlap is audited, not concealed.
        seed=int.from_bytes(hashlib.sha256(f'{SEED}|{country}|{station}'.encode()).digest()[:4],'little')
        # Assign by calendar index, so same station-date always gets same split across parameters.
        u=np.random.default_rng(seed).random(n)[ix]
        sp=np.select([u<.56,u<.70],['train','validation'],default='test')
    else:
        sp=labels[ix]
    if run=='E':
        # Complete test origin/target interval must be in July-September.
        mon=dates.month.to_numpy()
        keep=(sp!='test') | ((mon[ix]>=7)&(mon[ix]<=9)&(mon[ix+hmax]>=7)&(mon[ix+hmax]<=9))
        ix,sp=ix[keep],sp[keep]
    if run=='G':
        held=station in HOLDOUT[country]
        keep=(sp=='test') if held else (sp!='test')
        ix,sp=ix[keep],sp[keep]
    return ix,sp,labels,c

def audit_series(run,fold,key,dates,obs,ix,sp,labels):
    hmax=max(RUNS[run][1]); n=len(dates)
    a={}; histories={}; full={}; rows=[]
    for s in SPLITS:
        x=ix[sp==s]
        full[s]=coverage_set(x,n,1,hmax)
        a[s]=full[s]&obs
        histories[s]=coverage_set(x,n,-L+1,0)&obs
        rows.append(dict(configuration=run,fold=fold,**dict(zip(KEY,key)),split=s,origins=len(x),
                         first_origin=dates[x[0]] if len(x) else '',last_origin=dates[x[-1]] if len(x) else '',
                         first_target=dates[x[0]+1] if len(x) else '',last_target=dates[x[-1]+hmax] if len(x) else '',
                         observed_target_dates=int(a[s].sum())))
    tr=ix[sp=='train']; va=ix[sp=='validation']; te=ix[sp=='test']
    overlap=int((a['train']&a['test']).sum())
    overlap_tv=int((a['train']&a['validation']).sum())
    overlap_vt=int((a['validation']&a['test']).sum())
    hist_test=int((histories['train']&a['test']).sum())
    later_train=int(np.sum(tr+hmax>=te[0]+1)) if len(te) else 0
    later_val=int(np.sum(va+hmax>=te[0]+1)) if len(te) else 0
    history_heldout=int((histories['train']&np.isin(labels,['validation','test'])).sum())
    record=dict(configuration=run,fold=fold,**dict(zip(KEY,key)),
                train_test_shared_observed_target_dates=overlap,train_val_shared_observed_target_dates=overlap_tv,
                val_test_shared_observed_target_dates=overlap_vt,train_history_shared_test_target_dates=hist_test,
                train_origins_with_target_at_or_after_first_test_target=later_train,
                validation_origins_with_target_at_or_after_first_test_target=later_val,
                train_history_dates_in_heldout_day_blocks=history_heldout,
                intentional_leakage=(run=='F'),evaluation_type=RUNS[run][2])
    if run!='F': require(not any((overlap,overlap_tv,overlap_vt)),f'{run}: overlapping split targets {key}')
    if RUNS[run][2].startswith('chronological'):
        require(not any((later_train,later_val,hist_test,history_heldout)),f'{run}: chronological leakage {key}')
        if len(tr) and len(va): require(tr[-1]+hmax<va[0]+1,f'{run}: train/val temporal order {key}')
    require(np.all(obs[ix]),'Missing origin')
    for h in RUNS[run][1]: require(np.all(obs[ix+h]),'Missing required ground truth')
    return rows,record

def manifest(run,fold,key,dates,obs,ix,sp,c):
    hs=RUNS[run][1]; hmax=max(hs)
    return pd.DataFrame({**dict(zip(KEY,key)), 'split':sp,'lookback':L,
                         'input_start':dates[ix-L+1],'origin_date':dates[ix],
                         'target_start':dates[ix+1],'target_end':dates[ix+hmax],
                         'target_day3':dates[ix+3], 'target_day7':dates[ix+7],
                         'target_day21':dates[ix+21] if hmax==21 else pd.NaT,
                         'observed_input_days':c[ix+1]-c[ix-L+1],
                         'observed_target_days':c[ix+hmax+1]-c[ix+1]})

def run_engine(root, selected):
    src=root/'data/processed/reservoir_observed_clean.csv'
    out=root/'data/splits/configurations'; logs=root/'logs/configurations'; cfg=root/'configs'
    for p in (out,logs,cfg): p.mkdir(parents=True,exist_ok=True)
    policy=json.loads((cfg/'chronological_split.json').read_text(encoding='utf-8'))
    for r in policy['source_manifest']:
        require(sha(root/'data/raw'/r['file'])==r['sha256'],f'Raw source changed: {r["file"]}')
    data=pd.read_csv(src,parse_dates=['date']).sort_values(KEY+['date'])
    require(len(data)==618732 and data.observed_mask.sum()==513238,'Unexpected clean dataset counts')
    require(data.groupby(KEY).ngroups==40 and data.groupby(['country','station']).ngroups==20,'Unexpected series/stations')
    require(not data.duplicated(KEY+['date']).any(),'Duplicate dates')
    require(data.observed_mask.isin([0,1]).all() and data.value.notna().equals(data.observed_mask.eq(1)),'Mask mismatch')
    require(np.isfinite(data.loc[data.observed_mask.eq(1),'value']).all(),'Nonfinite observations')
    groups=[]
    for key,g in data.groupby(KEY,sort=True):
        dates=pd.DatetimeIndex(g.date); obs=g.observed_mask.to_numpy(dtype=bool)
        require(dates.equals(pd.date_range(dates[0],dates[-1],freq='D')),f'Calendar gap {key}')
        groups.append((key,dates,obs))
    for country, stations in HOLDOUT.items():
        require(stations.issubset(set(data.loc[data.country.eq(country),'station'])),f'Holdout stations missing: {country}')
    counts=[]; audits=[]; group_audits=[]; index=[]
    for run in selected:
        for fold in (D_FOLDS if run=='D' else ['main']):
            chunks=[]; fold_counts=[]
            for key,dates,obs in groups:
                ix,sp,labels,c=origins(run,fold,key[0],key[1],dates,obs)
                rs,au=audit_series(run,fold,key,dates,obs,ix,sp,labels)
                fold_counts.extend(rs); audits.append(au)
                if len(ix): chunks.append(manifest(run,fold,key,dates,obs,ix,sp,c))
            require(bool(chunks),f'No origins: {run}/{fold}')
            df=pd.concat(chunks,ignore_index=True)
            require(not df.duplicated(KEY+['origin_date']).any(),f'Duplicate origins: {run}/{fold}')
            require((df.origin_date<df.target_start).all(),'Input-target order error')
            if run in ('C','H'):
                old=pd.read_csv(root/'data/splits/forecast_origin_manifest.csv',usecols=KEY+['split','origin_date'],parse_dates=['origin_date'])
                cols=KEY+['split','origin_date']
                pd.testing.assert_frame_equal(df[cols].sort_values(cols).reset_index(drop=True),old.sort_values(cols).reset_index(drop=True))
            if run=='G':
                tr=set(zip(df.loc[df.split.eq('train'),'country'],df.loc[df.split.eq('train'),'station']))
                te=set(zip(df.loc[df.split.eq('test'),'country'],df.loc[df.split.eq('test'),'station']))
                va=set(zip(df.loc[df.split.eq('validation'),'country'],df.loc[df.split.eq('validation'),'station']))
                require(not (tr|va)&te,'G heldout station leaked into development')
            # Cross-series chronological check within the permitted model pooling groups.
            for (country,param),g in df.groupby(['country','parameter']):
                bounds={s:(g.loc[g.split.eq(s),'target_start'].min(),g.loc[g.split.eq(s),'target_end'].max()) for s in SPLITS}
                flags={}
                for early,late in [('train','validation'),('train','test'),('validation','test')]:
                    x,y=bounds[early][1],bounds[late][0]
                    flags[f'{early}_ends_before_{late}']=bool(x<y) if pd.notna(x) and pd.notna(y) else None
                if RUNS[run][2].startswith('chronological'):
                    require(all(v is not False for v in flags.values()),f'Cross-series cutoff failure: {run}/{country}/{param}')
                group_audits.append(dict(configuration=run,fold=fold,country=country,parameter=param,**flags))
            filename=f'{run}_{fold}_origins.csv.gz'
            df.to_csv(out/filename,index=False,compression={'method':'gzip','compresslevel':1})
            counts.extend(fold_counts)
            cdf=pd.DataFrame(fold_counts)
            total=cdf.groupby('split').origins.sum().reindex(SPLITS,fill_value=0)
            index.append(dict(configuration=run,fold=fold,manifest=filename,sha256=sha(out/filename),horizons=RUNS[run][1],evaluation_type=RUNS[run][2],counts={s:int(total[s]) for s in SPLITS}))
            print(f'{run:12s} {fold:7s} | train {total.train:>8,} | val {total.validation:>7,} | test {total.test:>7,}',flush=True)
    summary=pd.DataFrame(counts); audit=pd.DataFrame(audits)
    summary.to_csv(logs/'configuration_series_counts.csv',index=False)
    summary.groupby(['configuration','fold','country','split'],as_index=False).origins.sum().to_csv(logs/'configuration_summary.csv',index=False)
    summary[summary.origins.eq(0)].to_csv(logs/'zero_origin_series.csv',index=False)
    audit.to_csv(logs/'split_leakage_audit.csv',index=False)
    audit.groupby(['configuration','fold'],as_index=False)[[c for c in audit if c.endswith('_dates') or 'origins_with_target' in c or c.endswith('_blocks')]].sum().to_csv(logs/'leakage_summary.csv',index=False)
    pd.DataFrame(group_audits).to_csv(logs/'country_parameter_temporal_audit.csv',index=False)
    config=dict(clean_sha256=sha(src),source_manifest=policy['source_manifest'],lookback=L,minimum_observed_input_days=MIN_OBS,seed=SEED,
                chronological_cutoffs=C_PERIODS,rolling_cutoffs=D_FOLDS,holdout_stations={k:sorted(v) for k,v in HOLDOUT.items()},
                model_pooling='country and parameter separately; do not mix country timelines',
                run_definitions={k:dict(name=v[0],horizons=v[1],evaluation_type=v[2]) for k,v in RUNS.items()},
                validation_design={'A':'days 1-20 of Mar/Jun/Sep/Dec','A21':'first 56 days of every fourth 84-day block','B':'May and Nov','D_original':'fourth year of each five-year cycle','E_original':'Oct and Nov','F':'random 14% of origins; approximately 56/14/30 overall'},
                H_feature_policy='Same origins as C; historical same-country other-station predictors only, available by origin. Upstream topology must be separately verified before claiming upstream-specific effects. No features built at this stage.',
                G_scaling_policy='Held-out stations excluded from training and validation; group-level training-only scaling, never held-out station statistics.',
                target_policy='All target calendar days in assigned split except F; common observed endpoints; intermediate missing labels masked; no imputation or scaling performed.',
                manifest_index=index)
    (cfg/'experiment_configurations.json').write_text(json.dumps(config,indent=2),encoding='utf-8')
    print('\nSplit-stage checks complete. A/A21/B/D_original/E_original are retrospective; F is intentionally leaky.')
    print('Full pipeline leakage audit, feature generation and training still pending.')
    print(f'Manifests: {out}\nReports: {logs}')

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--configs',nargs='+',choices=list(RUNS),default=list(RUNS))
    a=p.parse_args(); run_engine(a.root.resolve(),list(dict.fromkeys(a.configs)))
