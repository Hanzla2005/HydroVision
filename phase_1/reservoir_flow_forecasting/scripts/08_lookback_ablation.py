"""Validation-only NBEATS lookback ablation for configurations C and H.
Original stage 07 results are unchanged. All lookbacks share the same eligible
training/validation origins (intersection with 90-day, 70% observed history).
Test origins are deliberately excluded from this optimization study.
"""
import argparse, importlib.util, json, time
from pathlib import Path
import numpy as np
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view
import torch
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('reservoir_dl',HERE/'07_deep_learning.py')
dl=importlib.util.module_from_spec(spec); spec.loader.exec_module(dl)
b=dl.b; ml=dl.ml
LOOKBACKS=(14,30,60,90)

def common_manifest(data,g,country,param):
    chunks=[]; counts=[]
    for station,part in g.groupby('station',sort=True):
        dates,v=data[(country,station,param)]
        ix=dates.get_indexer(pd.DatetimeIndex(part.origin_date))
        ok=ix>=max(LOOKBACKS)-1
        for l in LOOKBACKS:
            valid=np.zeros(len(ix),dtype=bool)
            eligible=ix>=l-1
            valid[eligible]=np.isfinite(sliding_window_view(v,l)[ix[eligible]-l+1]).sum(1)>=int(np.ceil(.7*l))
            ok &= valid
        for split in ('train','validation'):
            sel=part.split.eq(split).to_numpy()
            counts.append(dict(station=station,split=split,original_origins=int(sel.sum()),common_origins=int((sel&ok).sum())))
        chunks.append(part.loc[ok].copy())
    out=pd.concat(chunks,ignore_index=True)
    b.require(set(out.split)=={'train','validation'},'No common train/validation origins')
    for split in ('train','validation'):
        b.require(set(out.loc[out.split.eq(split),'station'])==set(g.loc[g.split.eq(split),'station']),f'Common origins lost a station in {split}; review coverage')
    return out,counts

def manifest_at_length(data,g,country,param,l):
    m=g.copy(); m['lookback']=l
    m['input_start']=m.origin_date-pd.to_timedelta(l-1,unit='D')
    for station,part in m.groupby('station'):
        dates,v=data[(country,station,param)]; ix=dates.get_indexer(pd.DatetimeIndex(part.origin_date))
        m.loc[part.index,'observed_input_days']=np.isfinite(sliding_window_view(v,l)[ix-l+1]).sum(1)
    return m

def set_length(l):
    b.L=l; dl.L=l

def run(args):
    root=args.root.resolve(); cfg,data=b.load_data(root); torch.set_num_threads(args.threads); torch.use_deterministic_algorithms(True)
    device=torch.device('cpu'); original=root/'results/deep_learning/tuning_all.csv'; tuning=pd.read_csv(original)
    tuning=tuning[(tuning.model=='NBEATS')&tuning.selected.eq(True)]
    outroot=root/'results/lookback_ablation'; outroot.mkdir(parents=True,exist_ok=True)
    paths=[]; coverage=[]
    for e in cfg['manifest_index']:
        if e['configuration'] not in args.configs: continue
        set_length(30); manifest=b.load_manifest(root,e); manifest=manifest[manifest.split.isin(['train','validation'])].copy()
        leads=np.asarray(e['horizons'])-1
        for (country,param),g in manifest.groupby(['country','parameter'],sort=True):
            info=dict(configuration=e['configuration'],fold=e['fold'],country=country,parameter=param)
            ref=tuning[(tuning.configuration==e['configuration'])&(tuning.fold==e['fold'])&(tuning.country==country)&(tuning.parameter==param)]
            b.require(len(ref)==1,'Missing unique stage 07 selected NBEATS parameters'); params=json.loads(ref.iloc[0].parameters)
            common,counts=common_manifest(data,g,country,param); coverage.extend([dict(**info,**x) for x in counts])
            for l in LOOKBACKS:
                set_length(l); out=outroot/e['configuration']/e['fold']/f'{country}_{param}'/f'L{l}'; out.mkdir(parents=True,exist_ok=True); paths.append(out)
                signature=dict(**info,lookback=l,params=params,seed=args.seed,epochs=args.epochs,patience=args.patience,train_cap=args.max_train_origins,early_stop_cap=args.max_early_stop_origins,batch_size=args.batch_size,eval_batch=args.eval_batch,threads=args.threads,source=b.sha(Path(__file__)),dl=b.sha(HERE/'07_deep_learning.py'),ml=b.sha(HERE/'06_machine_learning_fixed.py'),baseline=b.sha(HERE/'05_features_and_baselines.py'),data=cfg['clean_sha256'],manifest=e['sha256'],original_tuning=b.sha(original),torch=str(torch.__version__))
                marker=out/'complete.json'
                if not args.force and marker.exists() and json.loads(marker.read_text())==signature and all((out/f).is_file() for f in ('summary.csv','station_metrics.csv','learning_curves.csv','model.pt','preprocessing.json','selected_origins.npz')):
                    print('SKIP',info,l,flush=True); continue
                marker.unlink(missing_ok=True)
                m=manifest_at_length(data,common,country,param,l); arr,meta=b.build_group(data,m,e,country,param)
                tr_all=np.flatnonzero(arr['split']=='train'); va=np.flatnonzero(arr['split']=='validation')
                tr=dl.sample(tr_all,arr['station'],args.max_train_origins,args.seed); vs=dl.sample(va,arr['station'],args.max_early_stop_origins,args.seed+1)
                b.require(not np.intersect1d(tr,va).size and set(arr['split'])=={'train','validation'},'Invalid optimization split')
                x,z,mask=dl.tensor_data(arr); t=time.perf_counter()
                state,trial,hist=dl.fit('NBEATS',params,arr,meta,x,z,mask,tr,vs,va,leads,args,device,dict(**info,lookback=l),0)
                model=dl.model_for('NBEATS',x.shape[1],z.shape[1],params); model.load_state_dict(state)
                pred=np.full(arr['Y'].shape,np.nan); pred[va]=dl.predict(model,x,arr,meta,va,args.eval_batch,device)
                rows=[dict(**row,lookback=l) for row in b.evaluate(arr,pred,meta,e,'NBEATS')]
                summary=dict(**trial,eligible_train_origins=len(tr_all),used_train_origins=len(tr),validation_origins=len(va),early_stop_origins=len(vs),seed=args.seed,seconds=time.perf_counter()-t,test_evaluated=False)
                ml.atomic_csv([summary],out/'summary.csv'); ml.atomic_csv(rows,out/'station_metrics.csv'); ml.atomic_csv(hist,out/'learning_curves.csv'); ml.atomic_json(meta,out/'preprocessing.json')
                dl.save_model(out/'model.pt',dict(model='NBEATS',params=params,channels=x.shape[1],lookback=l,horizon=z.shape[1],state_dict=state,seed=args.seed))
                np.savez_compressed(out/'selected_origins.npz',train_station=arr['station'][tr].astype(str),train_origin=arr['origin_date'][tr],early_stop_station=arr['station'][vs].astype(str),early_stop_origin=arr['origin_date'][vs],validation_station=arr['station'][va].astype(str),validation_origin=arr['origin_date'][va])
                ml.atomic_json(signature,marker)
                print(f"{e['configuration']}/{country}/{param} L={l}: val MAE={trial['validation_macro_endpoint_mae']:.6g}, train={len(tr)}/{len(tr_all)}, val={len(va)}, epoch={trial['best_epoch']}",flush=True)
    b.require(bool(paths),'No matching runs')
    suffix='_'.join(sorted(args.configs)); summary=pd.concat([pd.read_csv(p/'summary.csv') for p in paths],ignore_index=True)
    station=pd.concat([pd.read_csv(p/'station_metrics.csv') for p in paths],ignore_index=True)
    curves=pd.concat([pd.read_csv(p/'learning_curves.csv') for p in paths],ignore_index=True)
    key=['configuration','fold','country','parameter','station','split','horizon','mode']
    b.require(station.groupby(key).n.nunique().eq(1).all(),'Unequal evaluation counts across lengths')
    b.require(station.groupby(key).lookback.nunique().eq(len(LOOKBACKS)).all(),'Incomplete lookback results')
    groups=['configuration','fold','country','parameter']; winners=summary.loc[summary.groupby(groups).validation_macro_endpoint_mae.idxmin()]
    macro=station.groupby(ml.DIMS+['lookback'],as_index=False).agg(stations=('station','nunique'),n=('n','sum'),**{k:(k,'mean') for k in ml.METRICS})
    for name,df in [('summary',summary),('station_metrics',station),('macro_metrics',macro),('learning_curves',curves),('validation_winners',winners),('coverage',pd.DataFrame(coverage))]: ml.atomic_csv(df,outroot/f'{name}_{suffix}.csv')
    print('\nValidation-selected lookbacks:\n',winners[groups+['lookback','validation_macro_endpoint_mae']].to_string(index=False)); print('No test predictions or test metrics generated. Results:',outroot)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--root',type=Path,default=b.ROOT); p.add_argument('--configs',nargs='+',choices=['C','H'],default=['C','H']); p.add_argument('--seed',type=int,default=42); p.add_argument('--threads',type=int,default=4); p.add_argument('--epochs',type=int,default=20); p.add_argument('--patience',type=int,default=5); p.add_argument('--batch-size',type=int,default=256); p.add_argument('--eval-batch',type=int,default=1024); p.add_argument('--max-train-origins',type=int,default=12000); p.add_argument('--max-early-stop-origins',type=int,default=4096); p.add_argument('--force',action='store_true'); args=p.parse_args()
    if min(args.threads,args.epochs,args.patience,args.batch_size,args.eval_batch)<1 or min(args.max_train_origins,args.max_early_stop_origins)<0: p.error('Invalid settings')
    run(args)
