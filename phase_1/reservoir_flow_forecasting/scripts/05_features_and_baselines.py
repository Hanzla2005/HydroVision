"""HydroVision reservoir experiment: shared causal features + four baselines.
Run from project root: python scripts/05_features_and_baselines.py
All 13 manifests are supported; --configs C for a first full-data smoke run.
No weather, satellite or future observations are used as features.
"""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ.setdefault(k,'4')
import argparse, hashlib, json, time
from pathlib import Path
import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

ROOT=Path(__file__).resolve().parent.parent
KEY=['country','station','parameter']
SPLITS=('train','validation','test')
ALPHAS=(0.1,1.,10.,100.,1000.)
L=30

def require(ok,msg):
    if not bool(ok): raise ValueError(msg)

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''): h.update(b)
    return h.hexdigest()

def union(ix,n,a,b):
    z=np.zeros(n+1,np.int64)
    np.add.at(z,ix+a,1); np.add.at(z,ix+b+1,-1)
    return np.cumsum(z[:-1])>0

def season(dates):
    # Fixed 366-day calendar; March 1 has same index in leap/non-leap years.
    d=pd.DatetimeIndex(dates)
    return d.dayofyear.to_numpy()-1+((~d.is_leap_year)&(d.month.to_numpy()>2)).astype(int)

def climatology_table(dates,values):
    idx=season(dates); ok=np.isfinite(values)
    return (np.bincount(idx[ok],weights=values[ok],minlength=366),np.bincount(idx[ok],minlength=366))

def seasonal_predict(table, fallback):
    sums,counts=table
    s=sum(np.roll(sums,k) for k in range(-15,16))
    n=sum(np.roll(counts,k) for k in range(-15,16))
    return np.divide(s,n,out=fallback.copy(),where=n>0)

def transform(v,param):
    return np.log1p(v) if param.endswith('cusecs') else v

def inverse(v,param):
    # Avoid floating overflow; clipping at float64 numerical limits is not physical clipping.
    if param.endswith('cusecs'): v=np.expm1(np.clip(v,-50,80))
    return np.maximum(v,0.)

def fill_windows(w,fallback):
    """Forward-fill only INSIDE each input window; leading gaps use train-only median."""
    valid=np.isfinite(w)
    ix=np.maximum.accumulate(np.where(valid,np.arange(w.shape[1]),-1),axis=1)
    f=np.take_along_axis(w,np.maximum(ix,0),axis=1)
    return np.where(ix>=0,f,fallback),valid

def trend(w,h):
    x=np.arange(-6,1,dtype=float)[None,:]; v=w[:,-7:]; m=np.isfinite(v)
    n=m.sum(1); safe=np.where(m,v,0.); sx=(m*x).sum(1); sy=safe.sum(1)
    den=n*(m*x*x).sum(1)-sx*sx
    slope=np.divide(n*(safe*x).sum(1)-sx*sy,den,out=np.zeros(len(v)),where=(n>=2)&(den>0))
    return np.maximum(w[:,-1,None]+slope[:,None]*np.arange(1,h+1),0.)

def load_data(root):
    cfg=json.loads((root/'configs/experiment_configurations.json').read_text(encoding='utf-8'))
    p=root/'data/processed/reservoir_observed_clean.csv'
    require(sha(p)==cfg['clean_sha256'],'Clean data hash mismatch')
    for r in cfg['source_manifest']:
        require(sha(root/'data/raw'/r['file'])==r['sha256'],'Raw source hash mismatch: '+r['file'])
    df=pd.read_csv(p,usecols=KEY+['date','value','observed_mask'],parse_dates=['date'])
    require(not df.duplicated(KEY+['date']).any(),'Duplicate cleaned observations')
    require(df.value.notna().equals(df.observed_mask.eq(1)),'Observation mask mismatch')
    require(np.isfinite(df.value.dropna()).all() and df.value.dropna().ge(0).all(),'Invalid accepted values')
    data={}
    for key,g in df.sort_values('date').groupby(KEY):
        dates=pd.DatetimeIndex(g.date); v=g.value.to_numpy(float)
        require(dates.equals(pd.date_range(dates[0],dates[-1],freq='D')),f'Calendar gap: {key}')
        data[key]=(dates,v)
    return cfg,data

def load_manifest(root,entry):
    p=root/'data/splits/configurations'/entry['manifest']
    require(sha(p)==entry['sha256'],'Manifest hash mismatch: '+p.name)
    cols=['input_start','origin_date','target_start','target_end']
    m=pd.read_csv(p,parse_dates=cols)
    require(not m.duplicated(KEY+['origin_date']).any(),'Duplicate origins')
    require(m.split.isin(SPLITS).all(),'Unexpected split')
    require(m.lookback.eq(L).all(),'Lookback mismatch')
    require((m.origin_date-m.input_start).dt.days.eq(L-1).all(),'Input bounds mismatch')
    require((m.target_start-m.origin_date).dt.days.eq(1).all(),'Target start mismatch')
    require((m.target_end-m.origin_date).dt.days.eq(max(entry['horizons'])).all(),'Target end mismatch')
    for s in SPLITS: require(int(m.split.eq(s).sum())==entry['counts'][s],f'Count mismatch: {s}')
    return m

def build_group(data, manifest, entry, country, param):
    """Returns arrays grouped by country and parameter. Reuse for ML/DL models.
    X = normalized input history + observed mask (+ H context history/mask).
    Y = raw observed targets (NaN if missing), Z = transformed/scaled residual targets.
    The scale and fallback use only unique observed TRAIN input dates.
    """
    h=max(entry['horizons']); run=entry['configuration']; group={}
    if entry['evaluation_type'].startswith('chronological'):
        for earlier,later in [('train','validation'),('train','test'),('validation','test')]:
            a=manifest.loc[manifest.split.eq(earlier),'target_end']
            b=manifest.loc[manifest.split.eq(later),'target_start']
            require(a.empty or b.empty or a.max()<b.min(),f'Chronological group target overlap: {earlier}/{later}')
    raw_fit=[]; tables={}; train_audit=[]; train_stations=set()
    for station,g in manifest.groupby('station',sort=True):
        dates,v=data[(country,station,param)]
        ix=dates.get_indexer(pd.DatetimeIndex(g.origin_date)); sp=g.split.to_numpy()
        require((ix>=L-1).all() and (ix+h<len(v)).all(),'Window out of bounds')
        tr=ix[sp=='train']; hist=union(tr,len(v),-L+1,0)&np.isfinite(v)
        tar=union(tr,len(v),1,h)&np.isfinite(v)
        if len(tr):
            train_stations.add(station); raw_fit.append(v[hist]); tables[station]=climatology_table(dates[tar],v[tar])
            if entry['evaluation_type'].startswith('chronological'):
                require(dates[hist].max()<=g.loc[g.split.eq('train'),'origin_date'].max(),'Scaler future history')
                require(dates[tar].max()<=g.loc[g.split.eq('train'),'target_end'].max(),'Climatology future labels')
        train_audit.append(dict(station=station,train_input_observations=int(hist.sum()),train_target_observations=int(tar.sum()),
            first_fit_date=str(dates[hist].min().date()) if hist.any() else '',last_fit_date=str(dates[hist].max().date()) if hist.any() else ''))
        group[station]=(dates,v,ix,sp,g)
    require(bool(raw_fit),f'No training observations for {country}/{param}')
    if run=='G':
        hold={station for station,(_,_,_,sp,_) in group.items() if (sp=='test').any()}
        require(not train_stations&hold,'Held-out station in fit')
    fit_raw=np.concatenate(raw_fit); fit=transform(fit_raw,param)
    mean=float(fit.mean()); scale=max(float(fit.std()),1e-6); median=float(np.median(fit)); rawmean=float(fit_raw.mean())
    high=float(np.quantile(fit_raw,.95)); require(np.isfinite([mean,scale,median,high]).all(),'Nonfinite fitted stats')
    total=(sum(t[0] for t in tables.values()),sum(t[1] for t in tables.values()))
    group_clim=seasonal_predict(total,np.full(366,rawmean))
    # H: aligned same-country, same-parameter historical context from OTHER stations.
    # No upstream or routing claim; no observation after the forecast origin.
    context={}
    if run=='H':
        frame=pd.DataFrame({s:pd.Series(v,index=d) for (c,s,p),(d,v) in data.items() if c==country and p==param})
        transformed=transform(frame.to_numpy(float),param)
        sm=np.nansum(transformed,axis=1); ct=np.isfinite(transformed).sum(1)
        for s in frame:
            v=transform(frame[s].to_numpy(float),param); count=ct-np.isfinite(v)
            context[s]=pd.Series(np.divide(sm-np.nan_to_num(v,nan=0.),count,out=np.full(len(v),np.nan),where=count>0),index=frame.index)
    chunks=[]
    for station,(dates,v,ix,sp,g) in group.items():
        w=sliding_window_view(v,L)[ix-L+1]; y=sliding_window_view(v,h)[ix+1]
        require(np.isfinite(w[:,-1]).all(),'Missing latest observation')
        require((np.isfinite(w).sum(1)==g.observed_input_days.to_numpy()).all(),'Input mask/count mismatch')
        require((np.isfinite(y).sum(1)==g.observed_target_days.to_numpy()).all(),'Target mask/count mismatch')
        for lead in entry['horizons']: require(np.isfinite(y[:,lead-1]).all(),'Missing endpoint label')
        f,mask=fill_windows(transform(w,param),median)
        x=np.concatenate([(f-mean)/scale,mask.astype(float)],axis=1)
        if run=='H':
            cv=context[station].reindex(dates).to_numpy(); cw=sliding_window_view(cv,L)[ix-L+1]
            cf,cm=fill_windows(cw,median); x=np.concatenate([x,(cf-mean)/scale,cm.astype(float)],axis=1)
        anchor=transform(w[:,-1],param)
        z=(transform(y,param)-anchor[:,None])/scale
        sd=season(dates)[ix[:,None]+np.arange(1,h+1)]
        clim=seasonal_predict(tables[station],group_clim) if station in tables else group_clim
        chunks.append(dict(X=x.astype(np.float32),Y=y,Z=z.astype(np.float32),anchor=anchor,
            persistence=np.repeat(w[:,-1,None],h,axis=1),climatology=clim[sd],trend=trend(w,h),
            station=np.repeat(station,len(ix)),origin_date=dates[ix].to_numpy(),split=sp))
    arr={k:np.concatenate([r[k] for r in chunks]) for k in chunks[0]}
    require(np.isfinite(arr['X']).all(),'Nonfinite model features')
    require(np.array_equal(np.isfinite(arr['Y']),np.isfinite(arr['Z'])),'Target mask altered')
    meta=dict(country=country,parameter=param,transform='log1p' if param.endswith('cusecs') else 'identity',
        mean=mean,scale=scale,median=median,training_high_flow_q95=high,fit_observations=len(fit),
        fit_stations=sorted(train_stations),fit_audit=train_audit,features=arr['X'].shape[1],
        context='same-country same-parameter other-station history' if run=='H' else 'none')
    return arr,meta

def ridge(arr,meta,horizons):
    """Direct residual Ridge for every lead, missing target labels excluded.
    Intercept unpenalized; validation macro MAE on endpoint days selects alpha.
    """
    x=arr['X']; tr=arr['split']=='train'; va=arr['split']=='validation'; z=arr['Z']
    require(tr.any() and va.any(),'No group train/validation samples')
    xt=np.column_stack((np.ones(tr.sum()),x[tr])).astype(np.float64)
    xv=np.column_stack((np.ones(va.sum()),x[va])).astype(np.float64)
    h=z.shape[1]; p=xt.shape[1]; co=np.empty((len(ALPHAS),p,h)); pen=np.eye(p); pen[0,0]=0
    for j in range(h):
        yy=z[tr,j]; ok=np.isfinite(yy); require(ok.any(),f'No training label at lead {j+1}')
        xx=xt[ok]; gram=xx.T@xx; rhs=xx.T@yy[ok].astype(float)
        for i,a in enumerate(ALPHAS): co[i,:,j]=np.linalg.solve(gram+a*pen,rhs)
    scores=[]; stations=arr['station'][va]; y=arr['Y'][va]; js=np.array(horizons)-1
    for i,a in enumerate(ALPHAS):
        pred=inverse((xv@co[i])*meta['scale']+arr['anchor'][va,None],meta['parameter'])
        score=float(np.mean([np.mean(np.abs(pred[stations==s][:,js]-y[stations==s][:,js])) for s in np.unique(stations)]))
        scores.append(dict(alpha=a,validation_macro_endpoint_mae=score))
    best=int(np.argmin([r['validation_macro_endpoint_mae'] for r in scores])); b=co[best]
    pred=inverse((x@b[1:]+b[0])*meta['scale']+arr['anchor'][:,None],meta['parameter'])
    return pred,b,ALPHAS[best],scores

def metrics(y,p,base,high):
    ok=np.isfinite(y); y=y[ok]; p=p[ok]; base=base[ok]
    require(np.isfinite(p).all() and np.isfinite(base).all(),'Nonfinite predictions')
    n=len(y)
    if not n: return dict(n=0,MAE=np.nan,RMSE=np.nan,NMAE_pct=np.nan,NSE=np.nan,KGE=np.nan,bias=np.nan,skill=np.nan,high_flow_n=0,high_flow_MAE=np.nan)
    e=p-y; mae=np.abs(e).mean(); m=y.mean(); v=np.sum((y-m)**2); sy=y.std(); sp=p.std(); bm=np.abs(base-y).mean()
    r=np.corrcoef(y,p)[0,1] if n>1 and sy>0 and sp>0 else np.nan
    kge=1-np.sqrt((r-1)**2+(sp/sy-1)**2+(p.mean()/m-1)**2) if sy>0 and m!=0 and np.isfinite(r) else np.nan
    hi=y>=high
    return dict(n=n,MAE=mae,RMSE=np.sqrt(np.mean(e**2)),NMAE_pct=100*mae/abs(m) if m else np.nan,
        NSE=1-np.sum(e**2)/v if v>0 else np.nan,KGE=kge,bias=e.mean(),skill=1-mae/bm if bm>0 else np.nan,
        high_flow_n=int(hi.sum()),high_flow_MAE=np.abs(e[hi]).mean() if hi.any() else np.nan)

def evaluate(arr,pred,meta,entry,model):
    rows=[]
    for split in ('validation','test'):
        for s in np.unique(arr['station'][arr['split']==split]):
            ix=(arr['split']==split)&(arr['station']==s); y=arr['Y'][ix]; p=pred[ix]; b=arr['persistence'][ix]
            for h in entry['horizons']:
                for mode,cols in [('exact',slice(h-1,h)),('cumulative',slice(0,h))]:
                    rows.append(dict(configuration=entry['configuration'],fold=entry['fold'],country=meta['country'],parameter=meta['parameter'],station=s,split=split,model=model,horizon=h,mode=mode,
                        **metrics(y[:,cols],p[:,cols],b[:,cols],meta['training_high_flow_q95'] if meta['parameter'].endswith('cusecs') else np.inf)))
    return rows

def run(root,selected,save_predictions=True):
    cfg,data=load_data(root); entries=[e for e in cfg['manifest_index'] if not selected or e['configuration'] in selected]
    require(bool(entries),'No selected manifests')
    summary_dir=root/'results/baselines'; summary_dir.mkdir(parents=True,exist_ok=True)
    all_rows=[]; all_tuning=[]; all_audit=[]; runtime=[]
    for entry in entries:
        start=time.perf_counter(); m=load_manifest(root,entry); run_id=entry['configuration']; fold=entry['fold']
        out=summary_dir/run_id/fold; out.mkdir(parents=True,exist_ok=True); rows=[]; tune=[]; audit=[]
        for (country,param),g in m.groupby(['country','parameter'],sort=True):
            t=time.perf_counter(); arr,meta=build_group(data,g,entry,country,param)
            pred,b,alpha,scores=ridge(arr,meta,entry['horizons']); meta['ridge_alpha']=alpha
            preds={'Persistence':arr['persistence'],'Climatology':arr['climatology'],'LinearTrend':arr['trend'],'Ridge':pred}
            stem=f'{country}_{param}'; test=arr['split']=='test'
            for name,p in preds.items(): rows+=evaluate(arr,p,meta,entry,name)
            for score in scores: tune.append(dict(configuration=run_id,fold=fold,country=country,parameter=param,selected=score['alpha']==alpha,**score))
            for a in meta['fit_audit']: audit.append(dict(configuration=run_id,fold=fold,country=country,parameter=param,fit_scope='unique observed train input dates',**a))
            np.savez_compressed(out/f'{stem}_ridge_weights.npz',coef=b)
            (out/f'{stem}_preprocessing.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
            if save_predictions:
                np.savez_compressed(out/f'{stem}_test_predictions.npz',station=arr['station'][test].astype(str),origin_date=arr['origin_date'][test],observed=arr['Y'][test],**{k:v[test] for k,v in preds.items()})
            runtime.append(dict(configuration=run_id,fold=fold,country=country,parameter=param,seconds=time.perf_counter()-t))
            print(f'  {run_id}/{fold} | {stem} | {len(g):,} origins | Ridge alpha={alpha:g}',flush=True)
        pd.DataFrame(rows).to_csv(out/'station_metrics.csv',index=False); pd.DataFrame(tune).to_csv(out/'ridge_tuning.csv',index=False); pd.DataFrame(audit).to_csv(out/'feature_fit_audit.csv',index=False)
        all_rows+=rows; all_tuning+=tune; all_audit+=audit
        print(f'Completed {run_id}/{fold} in {time.perf_counter()-start:.1f}s',flush=True)
    # Combine every completed selected run. A subset invocation writes its own summary,
    # preserving existing full-run summaries and per-run output folders.
    suffix='all' if not selected else '_'.join(sorted(selected))
    r=pd.DataFrame(all_rows); r.to_csv(summary_dir/f'station_metrics_{suffix}.csv',index=False)
    pd.DataFrame(all_tuning).to_csv(summary_dir/f'ridge_tuning_{suffix}.csv',index=False)
    pd.DataFrame(all_audit).to_csv(summary_dir/f'feature_fit_audit_{suffix}.csv',index=False)
    pd.DataFrame(runtime).to_csv(summary_dir/f'runtime_{suffix}.csv',index=False)
    dims=['configuration','fold','country','parameter','split','model','horizon','mode']
    macro=r.groupby(dims,as_index=False).agg(stations=('station','nunique'),n=('n','sum'),**{k:(k,'mean') for k in ['MAE','RMSE','NMAE_pct','NSE','KGE','bias','skill','high_flow_MAE']})
    macro.to_csv(summary_dir/f'macro_metrics_{suffix}.csv',index=False)
    print('\nTest exact-horizon macro metrics (country/parameter separate):')
    print(macro.loc[macro.split.eq('test')&macro['mode'].eq('exact'),dims+['stations','MAE','NSE','skill']].to_string(index=False,max_rows=40))
    print(f'\nResults: {summary_dir}\nFeature fit checks passed for completed runs. Retrospective and F risks remain by design. Full advanced-model leakage audit is pending.')

if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('--root',type=Path,default=ROOT); p.add_argument('--configs',nargs='+'); p.add_argument('--no-predictions',action='store_true'); a=p.parse_args()
    run(a.root.resolve(),a.configs,not a.no_predictions)
