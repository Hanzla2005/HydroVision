"""HydroVision: CPU-budgeted lead-conditioned tree models, same manifests as stage 05.
Run: python scripts/06_machine_learning.py --configs C
Then: python scripts/06_machine_learning.py (resumes completed groups).
All available observed training targets are eligible; default deterministic budget
120000 origin/lead pairs per group, balanced across leads. 0 disables budget.
Two candidates per family; selection on validation station-macro endpoint MAE.
No test targets used in fitting, feature stats, sampling or tuning.
"""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ.setdefault(key,'4')
import argparse, importlib.util, json, time, hashlib
from pathlib import Path
import numpy as np
import pandas as pd
import joblib
from sklearn.ensemble import RandomForestRegressor
from xgboost import XGBRegressor
from lightgbm import LGBMRegressor

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('reservoir_baselines',HERE/'05_features_and_baselines.py')
b=importlib.util.module_from_spec(spec); spec.loader.exec_module(b)
SEED=42
# Exact original stage-06 source hashes (LF/CRLF); only orchestration changed.
LEGACY_SCRIPT_HASHES=['213998fc78807c5d7ed6d1e90f54952801fb0ac26e21773c0f170b8a7e57969f', '6f4c5e8b138c7509a18ef6702877ca095414a73c66424f9692e6a7f01087a001']
MODELS={
 'RandomForest':[dict(n_estimators=80,max_depth=10,min_samples_leaf=8,max_features=0.7),dict(n_estimators=120,max_depth=16,min_samples_leaf=5,max_features=0.7)],
 'XGBoost':[dict(n_estimators=180,max_depth=4,learning_rate=.07,subsample=.9,colsample_bytree=.9,reg_lambda=3),dict(n_estimators=300,max_depth=6,learning_rate=.04,subsample=.9,colsample_bytree=.9,reg_lambda=5)],
 'LightGBM':[dict(n_estimators=180,num_leaves=31,max_depth=6,learning_rate=.07,min_child_samples=30,reg_lambda=3),dict(n_estimators=300,num_leaves=63,max_depth=8,learning_rate=.04,min_child_samples=40,reg_lambda=5)]}
DIMS=['configuration','fold','country','parameter','split','model','horizon','mode']
METRICS=['MAE','RMSE','NMAE_pct','NSE','KGE','bias','skill','high_flow_MAE']

def design(x, i, j):
    # A single shared model conditions on lead, in days / 21 (fixed constant).
    return np.column_stack((x[i],np.asarray(j,dtype=np.float32)/21.+np.float32(1/21))).astype(np.float32,copy=False)

def train_pairs(arr,budget):
    tr=np.flatnonzero(arr['split']=='train'); h=arr['Z'].shape[1]
    rng=np.random.default_rng(SEED); ii=[]; jj=[]; eligible=[]
    # Balanced lead budget; all available pairs used if cap is disabled or not reached.
    counts=np.isfinite(arr['Z'][tr]).sum(axis=0)
    if not counts.all(): raise ValueError('No labels for some training leads')
    caps=counts.copy()
    if budget and counts.sum()>budget:
        if budget<h: raise ValueError('Budget smaller than horizon')
        caps=np.minimum(counts,budget//h)
        left=budget-int(caps.sum())
        while left:
            avail=np.flatnonzero(caps<counts)
            if not len(avail): break
            inc=np.minimum(counts[avail]-caps[avail],max(1,left//len(avail)))
            if inc.sum()>left: inc=inc[:left]
            caps[avail[:len(inc)]]+=inc; left-=int(inc.sum())
    for j in range(h):
        ix=tr[np.isfinite(arr['Z'][tr,j])]; eligible.append(len(ix))
        if len(ix)>caps[j]: ix=np.sort(rng.choice(ix,int(caps[j]),replace=False))
        ii.append(ix); jj.append(np.full(len(ix),j,dtype=np.int32))
    i=np.concatenate(ii); j=np.concatenate(jj)
    b.require(np.all(arr['split'][i]=='train'),'Nontraining pair selected')
    z=arr['Z'][i,j]; b.require(np.isfinite(z).all(),'Missing training target')
    return i,j,z,eligible

def estimator(name,params,threads):
    common=dict(random_state=SEED,n_jobs=threads)
    if name=='RandomForest': return RandomForestRegressor(**common,**params)
    if name=='XGBoost': return XGBRegressor(**common,**params,tree_method='hist',objective='reg:squarederror',verbosity=0)
    return LGBMRegressor(**common,**params,verbosity=-1,deterministic=True,force_col_wise=True)

def predict(model,arr,meta,ix,leads):
    out=np.empty((len(ix),len(leads)),dtype=float)
    for k,j in enumerate(leads):
        for start in range(0,len(ix),20000):
            sub=ix[start:start+20000]; x=design(arr['X'],sub,np.full(len(sub),j,dtype=np.int32))
            # LightGBM sklearn wrapper can warn about feature names; use native booster.
            z=model.booster_.predict(x,num_threads=model.n_jobs) if hasattr(model,'booster_') else model.predict(x)
            out[start:start+len(sub),k]=b.inverse(z.astype(float)*meta['scale']+arr['anchor'][sub],meta['parameter'])
    b.require(np.isfinite(out).all(),'Nonfinite predictions')
    return out

def score(arr,ix,leads,p):
    y=arr['Y'][ix][:,leads]; st=arr['station'][ix]
    b.require(np.isfinite(y).all(),'Missing validation endpoint')
    return float(np.mean([np.abs(p[st==s]-y[st==s]).mean() for s in np.unique(st)]))

def atomic_csv(rows,path):
    tmp=path.with_suffix(path.suffix+'.tmp'); pd.DataFrame(rows).to_csv(tmp,index=False); tmp.replace(path)

def atomic_json(obj,path):
    tmp=path.with_suffix(path.suffix+'.tmp'); tmp.write_text(json.dumps(obj,indent=2),encoding='utf-8'); tmp.replace(path)

def compatible_checkpoint(marker, sign, out, expected):
    if not marker.exists() or not all((out/f).is_file() for f in expected):
        return False
    try:
        old=json.loads(marker.read_text())
    except (ValueError, OSError):
        return False
    if old==sign:
        return True
    if old.get('script_sha256') not in LEGACY_SCRIPT_HASHES:
        return False
    return {**old,'script_sha256':sign['script_sha256']}==sign


def run(args):
    root=args.root.resolve(); cfg,data=b.load_data(root)
    entries=[e for e in cfg['manifest_index'] if not args.configs or e['configuration'] in args.configs]
    b.require(bool(entries),'No selected configurations')
    outroot=root/'results/machine_learning'; outroot.mkdir(parents=True,exist_ok=True)
    baseline_path=root/'results/baselines/station_metrics_all.csv'
    b.require(baseline_path.exists(),'Run stage 05 for all configurations first')
    baseline=pd.read_csv(baseline_path); baseline=baseline[baseline.model.eq('Persistence')]
    paths=[]; statuses=[]
    for entry in entries:
        m=b.load_manifest(root,entry); run_id=entry['configuration']; fold=entry['fold']; leads=np.asarray(entry['horizons'])-1
        for (country,param),g in m.groupby(['country','parameter'],sort=True):
            stem=f'{country}_{param}'; out=outroot/run_id/fold/stem; out.mkdir(parents=True,exist_ok=True)
            sign=dict(script_sha256=b.sha(Path(__file__)),baseline_script_sha256=b.sha(HERE/'05_features_and_baselines.py'),clean_sha256=cfg['clean_sha256'],manifest_sha256=entry['sha256'],budget=args.max_train_pairs,threads=args.threads,seed=SEED,models=MODELS)
            marker=out/'complete.json'
            info=dict(configuration=run_id,fold=fold,country=country,parameter=param)
            split_counts={f'{k}_origins':int(g.split.eq(k).sum()) for k in ('train','validation','test')}
            # G holds out only flow stations in Pakistan. Do not fabricate a level test or change the split.
            if run_id=='G' and country=='Pakistan' and param=='level_m' and split_counts['test_origins']==0:
                b.require(split_counts['train_origins']>0 and split_counts['validation_origins']>0,'Unexpected empty G development split')
                ref_test=baseline[(baseline.configuration==run_id)&(baseline.fold==fold)&(baseline.country==country)&(baseline.parameter==param)&(baseline.split=='test')]
                b.require(ref_test.empty,'Baseline has unexpected G level test rows')
                b.require(not marker.exists(),'Unexpected existing completion marker for G level; review before proceeding')
                status=dict(**info,**split_counts,status='not_applicable',reason='No held-out Pakistan reservoir-level station in original G design')
                atomic_json(status,out/'not_applicable.json'); statuses.append(status)
                print(f'N/A {run_id}/{fold}/{stem}: {status["reason"]}',flush=True); continue
            b.require(all(split_counts.values()),f'Unexpected missing split: {run_id}/{fold}/{stem} {split_counts}')
            paths.append(out)
            expected=['station_metrics.csv','tuning.csv','fit_audit.csv','runtime.csv','test_predictions.npz','preprocessing.json']+[f'{name}.joblib' for name in MODELS]
            if not args.force and compatible_checkpoint(marker,sign,out,expected):
                statuses.append(dict(**info,**split_counts,status='resumed',reason='Verified existing compatible checkpoint'))
                print(f'SKIP {run_id}/{fold}/{stem} (complete)',flush=True); continue
            marker.unlink(missing_ok=True)
            start=time.perf_counter(); arr,meta=b.build_group(data,g,entry,country,param)
            # Verify stage-05 persistence metrics match regenerated evaluation samples.
            ref=baseline[(baseline.configuration==run_id)&(baseline.fold==fold)&(baseline.country==country)&(baseline.parameter==param)]
            key=['station','split','horizon','mode']; fresh=pd.DataFrame(b.evaluate(arr,arr['persistence'],meta,entry,'Persistence'))
            check=fresh.merge(ref,on=key,suffixes=('_new','_old'),validate='one_to_one')
            b.require(len(check)==len(fresh)==len(ref),'Baseline evaluation row mismatch')
            b.require(check.n_new.eq(check.n_old).all() and np.allclose(check.MAE_new,check.MAE_old,rtol=1e-9,atol=1e-8),'Baseline evaluation mismatch')
            i,j,z,eligible=train_pairs(arr,args.max_train_pairs); x=design(arr['X'],i,j)
            va=np.flatnonzero(arr['split']=='validation'); te=np.flatnonzero(arr['split']=='test'); ev=np.r_[va,te]
            b.require(len(va)>0 and len(te)>0,'Missing validation/test origins')
            rows=[]; tuning=[]; timings=[]; preds={}
            counts=np.bincount(j,minlength=arr['Z'].shape[1]); unique=np.unique(i)
            audit=[dict(**info,lead=k+1,eligible_train_pairs=int(eligible[k]),used_train_pairs=int(counts[k]),train_origins_used=int(len(unique)),nontraining_pairs=int(np.sum(arr['split'][i]!='train')),train_only_scaler=True,baseline_sample_check=True,selection_scope='validation_only') for k in range(len(counts))]
            atomic_json(meta,out/'preprocessing.json')
            print(f'{run_id}/{fold}/{stem}: {len(i):,}/{sum(eligible):,} training pairs; {len(va):,} validation; {len(te):,} test',flush=True)
            for name,grid in MODELS.items():
                t=time.perf_counter(); best=None; bestscore=np.inf; trials=[]
                for k,params in enumerate(grid):
                    model=estimator(name,params,args.threads); ts=time.perf_counter(); model.fit(x,z)
                    pv=predict(model,arr,meta,va,leads); sc=score(arr,va,leads,pv)
                    b.require(np.isfinite(sc),'Nonfinite validation score')
                    trials.append(dict(**info,model=name,candidate=k,parameters=json.dumps(params,sort_keys=True),validation_macro_endpoint_mae=sc,fit_and_validation_seconds=time.perf_counter()-ts))
                    print(f'  {name} candidate {k+1}/{len(grid)} val MAE={sc:.5g}',flush=True)
                    if sc<bestscore: bestscore=sc; best=model; bestk=k
                for trial in trials: trial['selected']=trial['candidate']==bestk
                tuning.extend(trials)
                # Only selected model sees test features. Test labels used by evaluation only.
                pe=predict(best,arr,meta,ev,np.arange(arr['Y'].shape[1]))
                pred=np.full(arr['Y'].shape,np.nan); pred[ev]=pe
                rows.extend(b.evaluate(arr,pred,meta,entry,name)); preds[name]=pred[te]
                joblib.dump(best,out/f'{name}.joblib',compress=3)
                timings.append(dict(**info,model=name,seconds=time.perf_counter()-t,selected_candidate=bestk,train_pairs=len(i)))
                print(f'  selected {name} candidate {bestk+1} | {timings[-1]["seconds"]:.1f}s',flush=True)
            atomic_csv(rows,out/'station_metrics.csv'); atomic_csv(tuning,out/'tuning.csv'); atomic_csv(audit,out/'fit_audit.csv'); atomic_csv(timings,out/'runtime.csv')
            np.savez_compressed(out/'test_predictions.npz',station=arr['station'][te].astype(str),origin_date=arr['origin_date'][te],observed=arr['Y'][te],Persistence=arr['persistence'][te],**preds)
            atomic_json(sign,marker); statuses.append(dict(**info,**split_counts,status='completed',reason='')); print(f'Completed {run_id}/{fold}/{stem} in {time.perf_counter()-start:.1f}s',flush=True)
    suffix='all' if not args.configs else '_'.join(sorted(args.configs))
    atomic_csv(statuses,outroot/f'group_status_{suffix}.csv')
    b.require(bool(paths),'No applicable groups selected; see group status report')
    combined={f:pd.concat([pd.read_csv(p/f'{f}.csv') for p in paths],ignore_index=True) for f in ('station_metrics','tuning','fit_audit','runtime')}
    for name,df in combined.items(): atomic_csv(df,outroot/f'{name}_{suffix}.csv')
    r=combined['station_metrics']; macro=r.groupby(DIMS,as_index=False).agg(stations=('station','nunique'),n=('n','sum'),**{k:(k,'mean') for k in METRICS})
    atomic_csv(macro,outroot/f'macro_metrics_{suffix}.csv')
    # Combined baseline + ML comparisons, preserving original baseline outputs.
    bm=pd.read_csv(root/'results/baselines/macro_metrics_all.csv'); ids=macro[['configuration','fold']].drop_duplicates(); bm=bm.merge(ids,on=['configuration','fold'])
    both=pd.concat([bm,macro],ignore_index=True); atomic_csv(both,outroot/f'baseline_ml_comparison_{suffix}.csv')
    exact=both[(both['mode']=='exact')&(both['split']=='validation')]; exact=exact.merge(macro[['configuration','fold','country','parameter']].drop_duplicates(),on=['configuration','fold','country','parameter']); winners=exact.groupby(['configuration','fold','country','parameter','model'],as_index=False).MAE.mean(); winners=winners.loc[winners.groupby(['configuration','fold','country','parameter']).MAE.idxmin()]; atomic_csv(winners,outroot/f'validation_winners_{suffix}.csv')
    print(f'\nCompleted/resumed {len(paths)} applicable groups; {sum(x["status"]=="not_applicable" for x in statuses)} N/A. Results: {outroot}',flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--root',type=Path,default=b.ROOT); p.add_argument('--configs',nargs='+'); p.add_argument('--threads',type=int,default=4); p.add_argument('--max-train-pairs',type=int,default=120000); p.add_argument('--force',action='store_true'); args=p.parse_args()
    if args.threads<1 or args.max_train_pairs<0: p.error('Invalid threads or budget')
    run(args)
