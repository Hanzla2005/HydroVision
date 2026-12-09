"""HydroVision stage 07: CPU-budgeted direct multi-horizon neural forecasts.
Uses stage-05 features and manifests, stage-06 evaluation/atomic helpers.
Run C first, then all configurations. Checkpoints are per model and include
source hashes and run settings. Never use test metrics for selection.
Architectures are compact local implementations, not exact paper reproductions.
"""
import os
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ.setdefault(k,'4')
import argparse, importlib.util, json, random, time, copy
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.nn import functional as F

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('reservoir_ml',HERE/'06_machine_learning_fixed.py')
ml=importlib.util.module_from_spec(spec); spec.loader.exec_module(ml)
b=ml.b
L=b.L
NAMES=('LSTM','GRU','TCN','NBEATS','DLinear','PatchTST')
GRIDS={
 'LSTM':[dict(width=32,layers=1,dropout=.1,lr=.001),dict(width=64,layers=2,dropout=.15,lr=.0005)],
 'GRU':[dict(width=32,layers=1,dropout=.1,lr=.001),dict(width=64,layers=2,dropout=.15,lr=.0005)],
 'TCN':[dict(width=32,layers=3,dropout=.1,lr=.001),dict(width=48,layers=4,dropout=.15,lr=.0005)],
 'NBEATS':[dict(width=64,layers=2,dropout=.1,lr=.001),dict(width=128,layers=3,dropout=.1,lr=.0005)],
 'DLinear':[dict(kernel=7,lr=.003),dict(kernel=15,lr=.001)],
 'PatchTST':[dict(width=32,layers=1,dropout=.1,lr=.001,patch=6,stride=4),dict(width=48,layers=2,dropout=.15,lr=.0005,patch=10,stride=5)]}

class Recurrent(nn.Module):
    def __init__(self,c,h,p,kind):
        super().__init__(); w=p['width']; n=p['layers']
        self.rnn=(nn.LSTM if kind=='LSTM' else nn.GRU)(c,w,n,batch_first=True,dropout=p['dropout'] if n>1 else 0.)
        self.head=nn.Sequential(nn.Dropout(p['dropout']),nn.Linear(w,h))
    def forward(self,x): return self.head(self.rnn(x.transpose(1,2))[0][:,-1])

class CausalConv(nn.Module):
    def __init__(self,i,o,d):
        super().__init__(); self.pad=2*d; self.conv=nn.Conv1d(i,o,3,dilation=d)
    def forward(self,x): return self.conv(F.pad(x,(self.pad,0)))

class TCN(nn.Module):
    def __init__(self,c,h,p):
        super().__init__(); w=p['width']; self.blocks=nn.ModuleList(); self.skips=nn.ModuleList()
        for k in range(p['layers']):
            i=c if k==0 else w; d=2**k
            self.blocks.append(nn.Sequential(CausalConv(i,w,d),nn.ReLU(),nn.Dropout(p['dropout']),CausalConv(w,w,d),nn.ReLU(),nn.Dropout(p['dropout'])))
            self.skips.append(nn.Conv1d(i,w,1) if i!=w else nn.Identity())
        self.head=nn.Linear(w,h)
    def forward(self,x):
        for block,skip in zip(self.blocks,self.skips): x=F.relu(block(x)+skip(x))
        return self.head(x[:,:,-1])

class NBEATS(nn.Module):
    # Generic backcast/forecast residual blocks on flattened multichannel input.
    def __init__(self,c,h,p):
        super().__init__(); d=c*L; w=p['width']; self.h=h
        self.blocks=nn.ModuleList([nn.Sequential(nn.Linear(d,w),nn.ReLU(),nn.Dropout(p['dropout']),nn.Linear(w,w),nn.ReLU(),nn.Linear(w,d+h)) for _ in range(p['layers'])])
        self.d=d
    def forward(self,x):
        r=x.flatten(1); y=r.new_zeros((len(r),self.h))
        for block in self.blocks:
            z=block(r); r=r-z[:,:self.d]; y=y+z[:,self.d:]
        return y

class DLinear(nn.Module):
    # Moving-average decomposition of value channels; separate mask projection.
    def __init__(self,c,h,p):
        super().__init__(); self.k=p['kernel']; d=c//2*L
        self.trend=nn.Linear(d,h); self.seasonal=nn.Linear(d,h); self.mask=nn.Linear(d,h,bias=False)
    def forward(self,x):
        v=x[:,::2]; mask=x[:,1::2]; pad=self.k//2
        t=F.avg_pool1d(F.pad(v,(pad,pad),mode='replicate'),self.k,stride=1)
        return self.trend(t.flatten(1))+self.seasonal((v-t).flatten(1))+self.mask(mask.flatten(1))

class PatchTST(nn.Module):
    # Shared channel-independent patch encoder; joint output head for target.
    def __init__(self,c,h,p):
        super().__init__(); self.patch=p['patch']; self.stride=p['stride']; self.c=c; w=p['width']
        self.n=(L-self.patch)//self.stride+1
        self.embed=nn.Linear(self.patch,w); self.pos=nn.Parameter(torch.zeros(1,self.n,w)); nn.init.normal_(self.pos,std=.02)
        layer=nn.TransformerEncoderLayer(w,4,2*w,p['dropout'],batch_first=True,activation='gelu')
        self.enc=nn.TransformerEncoder(layer,p['layers'],enable_nested_tensor=False)
        self.head=nn.Sequential(nn.Dropout(p['dropout']),nn.Linear(c*self.n*w,h))
    def forward(self,x):
        z=x.unfold(-1,self.patch,self.stride).reshape(-1,self.n,self.patch)
        z=self.enc(self.embed(z)+self.pos)
        return self.head(z.reshape(len(x),-1))

def model_for(name,c,h,p):
    if name in ('LSTM','GRU'): return Recurrent(c,h,p,name)
    return {'TCN':TCN,'NBEATS':NBEATS,'DLinear':DLinear,'PatchTST':PatchTST}[name](c,h,p)

def seed_all(seed):
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)

def sample(ix,stations,cap,seed):
    """Fixed proportional sample, preserve at least one origin per station."""
    if cap==0 or len(ix)<=cap: return ix.copy()
    rng=np.random.default_rng(seed); ss=np.unique(stations[ix]); b.require(cap>=len(ss),'Sample cap below station count')
    mandatory=np.array([rng.choice(ix[stations[ix]==s]) for s in ss]); rest=np.setdiff1d(ix,mandatory)
    return np.sort(np.r_[mandatory,rng.choice(rest,cap-len(mandatory),replace=False)])

def tensor_data(arr):
    # Baseline layout: value history, mask history, [context value, context mask].
    x=torch.from_numpy(np.ascontiguousarray(arr['X'].reshape(len(arr['X']),-1,L),dtype=np.float32))
    mask=np.isfinite(arr['Z']); z=torch.from_numpy(np.where(mask,arr['Z'],0).astype(np.float32)); mask=torch.from_numpy(mask)
    return x,z,mask

def predict(model,x,arr,meta,ix,batch,device):
    model.eval(); out=[]
    with torch.inference_mode():
        for start in range(0,len(ix),batch):
            ii=ix[start:start+batch]; out.append(model(x[ii].to(device)).cpu().numpy().astype(np.float64))
    z=np.concatenate(out); p=b.inverse(z*meta['scale']+arr['anchor'][ix,None],meta['parameter']); b.require(np.isfinite(p).all(),'Nonfinite prediction')
    return p

def fit(name,p,arr,meta,x,z,mask,tr,va_small,va,leads,args,device,info,candidate):
    seed_all(args.seed); rng=np.random.default_rng(args.seed)
    net=model_for(name,x.shape[1],z.shape[1],p).to(device)
    opt=torch.optim.AdamW(net.parameters(),lr=p['lr'],weight_decay=1e-4)
    best=None; bestscore=float('inf'); bestepoch=0; history=[]; t=time.perf_counter()
    for ep in range(1,args.epochs+1):
        net.train(); total=0.; n=0
        for start in range(0,len(tr),args.batch_size):
            if start==0: order=rng.permutation(tr)
            ii=order[start:start+args.batch_size]; xx=x[ii].to(device); yy=z[ii].to(device); mm=mask[ii].to(device)
            opt.zero_grad(set_to_none=True); pred=net(xx)
            # Missing targets never contribute to loss or gradient.
            loss=F.smooth_l1_loss(pred[mm],yy[mm],reduction='mean',beta=.2)
            b.require(torch.isfinite(loss).item(),'Nonfinite training loss'); loss.backward(); nn.utils.clip_grad_norm_(net.parameters(),1.0); opt.step()
            count=int(mm.sum().item()); total+=float(loss.detach())*count; n+=count
        pv=predict(net,x,arr,meta,va_small,args.eval_batch,device)
        sc=ml.score(arr,va_small,leads,pv[:,leads]); b.require(np.isfinite(sc),'Nonfinite validation score')
        history.append(dict(**info,model=name,candidate=candidate,epoch=ep,train_masked_huber=total/n,early_stop_validation_macro_endpoint_mae=sc,early_stop_origins=len(va_small)))
        if sc<bestscore:
            bestscore=sc; bestepoch=ep; best={k:v.detach().cpu().clone() for k,v in net.state_dict().items()}
        if ep-bestepoch>=args.patience: break
    net.load_state_dict(best); pv=predict(net,x,arr,meta,va,args.eval_batch,device); score=ml.score(arr,va,leads,pv[:,leads])
    trial=dict(**info,model=name,candidate=candidate,parameters=json.dumps(p,sort_keys=True),validation_macro_endpoint_mae=score,best_epoch=bestepoch,epochs_run=ep,early_stop_validation_mae=bestscore,fit_and_validation_seconds=time.perf_counter()-t,parameter_count=sum(v.numel() for v in net.parameters()))
    return best,trial,history

def save_model(path,obj):
    tmp=path.with_suffix('.pt.tmp'); torch.save(obj,tmp); tmp.replace(path)

def aggregate(root,outroot,paths,statuses,args):
    suffix='all' if not args.configs and not args.models else '_'.join(sorted(args.configs or ['all']))+('___'+'_'.join(args.models) if args.models else '')
    ml.atomic_csv(statuses,outroot/f'group_status_{suffix}.csv')
    if not paths: return
    combined={k:pd.concat([pd.read_csv(p/f'{k}.csv') for p in paths],ignore_index=True) for k in ('station_metrics','tuning','fit_audit','runtime','learning_curves')}
    for k,v in combined.items(): ml.atomic_csv(v,outroot/f'{k}_{suffix}.csv')
    r=combined['station_metrics']; macro=r.groupby(ml.DIMS,as_index=False).agg(stations=('station','nunique'),n=('n','sum'),**{k:(k,'mean') for k in ml.METRICS})
    ml.atomic_csv(macro,outroot/f'macro_metrics_{suffix}.csv')
    # Include only evaluated configuration/fold/group combinations in joint comparisons.
    ids=macro[['configuration','fold','country','parameter']].drop_duplicates()
    prior=pd.read_csv(root/'results/machine_learning/baseline_ml_comparison_all.csv').merge(ids,on=list(ids.columns))
    joint=pd.concat([prior,macro],ignore_index=True); ml.atomic_csv(joint,outroot/f'all_model_comparison_{suffix}.csv')
    counts=joint.groupby(['configuration','fold','country','parameter','split','horizon','mode']).n.nunique()
    b.require(counts.eq(1).all(),'Combined macro evaluation counts disagree')
    exact=joint[(joint['mode']=='exact')&(joint['split']=='validation')]
    winners=exact.groupby(['configuration','fold','country','parameter','model'],as_index=False).MAE.mean()
    winners=winners.loc[winners.groupby(['configuration','fold','country','parameter']).MAE.idxmin()]
    ml.atomic_csv(winners,outroot/f'validation_winners_{suffix}.csv')
    print(f'Completed/resumed {len(paths)} neural model fits; {sum(s["status"]=="not_applicable" for s in statuses)} N/A groups. Results: {outroot}',flush=True)

def run(args):
    root=args.root.resolve(); cfg,data=b.load_data(root); torch.set_num_threads(args.threads)
    torch.use_deterministic_algorithms(True)
    device=torch.device('cpu'); seed_all(args.seed)
    entries=[e for e in cfg['manifest_index'] if not args.configs or e['configuration'] in args.configs]; b.require(bool(entries),'No configurations selected')
    names=args.models or list(NAMES); outroot=root/'results/deep_learning'; outroot.mkdir(parents=True,exist_ok=True)
    baseline=pd.read_csv(root/'results/baselines/station_metrics_all.csv'); baseline=baseline[baseline.model.eq('Persistence')]
    prior=pd.read_csv(root/'results/machine_learning/station_metrics_all.csv'); prior=prior[prior.model.eq('RandomForest')]
    paths=[]; statuses=[]
    for entry in entries:
        m=b.load_manifest(root,entry); run_id=entry['configuration']; fold=entry['fold']; leads=np.asarray(entry['horizons'])-1
        for (country,param),g in m.groupby(['country','parameter'],sort=True):
            info=dict(configuration=run_id,fold=fold,country=country,parameter=param); stem=f'{country}_{param}'; group=outroot/run_id/fold/stem; group.mkdir(parents=True,exist_ok=True)
            counts={f'{s}_origins':int(g.split.eq(s).sum()) for s in ('train','validation','test')}
            if run_id=='G' and country=='Pakistan' and param=='level_m' and counts['test_origins']==0:
                b.require(counts['train_origins']>0 and counts['validation_origins']>0,'Unexpected empty G development split')
                status=dict(**info,**counts,model='',status='not_applicable',reason='No held-out Pakistan level station in original G design'); ml.atomic_json(status,group/'not_applicable.json'); statuses.append(status); print(f'N/A {run_id}/{fold}/{stem}',flush=True); continue
            b.require(all(counts.values()),f'Unexpected empty split: {info} {counts}')
            settings={k:getattr(args,k) for k in ('seed','threads','max_train_origins','max_early_stop_origins','epochs','patience','batch_size','eval_batch')}
            sign0=dict(script_sha256=b.sha(Path(__file__)),baseline_sha256=b.sha(HERE/'05_features_and_baselines.py'),ml_helper_sha256=b.sha(HERE/'06_machine_learning_fixed.py'),clean_sha256=cfg['clean_sha256'],manifest_sha256=entry['sha256'],settings=settings,torch_version=str(torch.__version__))
            pending=[]
            for name in names:
                out=group/name; out.mkdir(exist_ok=True); paths.append(out); marker=out/'complete.json'; sign=dict(**sign0,model=name,grid=GRIDS[name]); expected=['station_metrics.csv','tuning.csv','fit_audit.csv','runtime.csv','learning_curves.csv','model.pt','test_predictions.npz','preprocessing.json']
                if not args.force and marker.exists() and all((out/f).is_file() for f in expected) and json.loads(marker.read_text())==sign:
                    statuses.append(dict(**info,**counts,model=name,status='resumed',reason='Compatible checkpoint')); print(f'SKIP {run_id}/{fold}/{stem}/{name}',flush=True)
                else: pending.append((name,out,sign)); marker.unlink(missing_ok=True)
            if not pending: continue
            arr,meta=b.build_group(data,g,entry,country,param); tr_all=np.flatnonzero(arr['split']=='train'); va=np.flatnonzero(arr['split']=='validation'); te=np.flatnonzero(arr['split']=='test'); ev=np.r_[va,te]
            fresh=pd.DataFrame(b.evaluate(arr,arr['persistence'],meta,entry,'Persistence')); key=['station','split','horizon','mode']
            for ref_table,compare_mae in ((baseline,True),(prior,False)):
                ref=ref_table[(ref_table.configuration==run_id)&(ref_table.fold==fold)&(ref_table.country==country)&(ref_table.parameter==param)]
                check=fresh.merge(ref,on=key,suffixes=('_new','_old'),validate='one_to_one'); b.require(len(check)==len(fresh)==len(ref),'Reference metric row mismatch'); b.require(check.n_new.eq(check.n_old).all(),'Reference sample count mismatch')
                if compare_mae: b.require(np.allclose(check.MAE_new,check.MAE_old,rtol=1e-9,atol=1e-8),'Persistence metric mismatch')
            tr=sample(tr_all,arr['station'],args.max_train_origins,args.seed); va_small=sample(va,arr['station'],args.max_early_stop_origins,args.seed+1)
            b.require(np.all(arr['split'][tr]=='train') and np.all(arr['split'][va_small]=='validation'),'Invalid selection scope')
            b.require(not np.intersect1d(tr,ev).size,'Training/evaluation origin overlap')
            x,z,mask=tensor_data(arr); print(f'{run_id}/{fold}/{stem}: {len(tr):,}/{len(tr_all):,} train origins; {len(va):,} validation ({len(va_small):,} early stop); {len(te):,} test',flush=True)
            for name,out,sign in pending:
                t=time.perf_counter(); best=None; trials=[]; history=[]
                for j,p in enumerate(GRIDS[name]):
                    state,trial,hist=fit(name,p,arr,meta,x,z,mask,tr,va_small,va,leads,args,device,info,j); trials.append(trial); history+=hist
                    if best is None or trial['validation_macro_endpoint_mae']<trials[best[0]]['validation_macro_endpoint_mae']: best=(j,state)
                    print(f'  {name} {j+1}/{len(GRIDS[name])}: validation MAE={trial["validation_macro_endpoint_mae"]:.6g}, best epoch={trial["best_epoch"]}/{trial["epochs_run"]}',flush=True)
                j,state=best
                for trial in trials: trial['selected']=trial['candidate']==j
                net=model_for(name,x.shape[1],z.shape[1],GRIDS[name][j]).to(device); net.load_state_dict(state)
                pe=predict(net,x,arr,meta,ev,args.eval_batch,device); pred=np.full(arr['Y'].shape,np.nan); pred[ev]=pe; rows=b.evaluate(arr,pred,meta,entry,name)
                check=pd.DataFrame(rows).merge(fresh,on=key,suffixes=('_new','_old'),validate='one_to_one'); b.require(len(check)==len(fresh) and check.n_new.eq(check.n_old).all(),'Neural evaluation sample mismatch')
                selected_counts=np.isfinite(arr['Z'][tr]).sum(0); eligible_counts=np.isfinite(arr['Z'][tr_all]).sum(0)
                audit=[dict(**info,model=name,lead=k+1,eligible_train_origins=len(tr_all),used_train_origins=len(tr),eligible_train_pairs=int(eligible_counts[k]),used_train_pairs=int(selected_counts[k]),nontraining_origins=int(np.sum(arr['split'][tr]!='train')),train_only_scaler=True,baseline_sample_check=True,ml_sample_check=True,selection_scope='validation_only',first_train_origin=str(pd.Timestamp(arr['origin_date'][tr].min()).date()),last_train_origin=str(pd.Timestamp(arr['origin_date'][tr].max()).date()),early_stop_origins=len(va_small),full_validation_origins=len(va),test_origins=len(te)) for k in range(z.shape[1])]
                save_model(out/'model.pt',dict(model=name,params=GRIDS[name][j],channels=x.shape[1],lookback=L,horizon=z.shape[1],state_dict=state,seed=args.seed,selected_candidate=j))
                np.savez_compressed(out/'test_predictions.npz',station=arr['station'][te].astype(str),origin_date=arr['origin_date'][te],observed=arr['Y'][te],Persistence=arr['persistence'][te],prediction=pred[te])
                np.savez_compressed(out/'selected_origins.npz',train_station=arr['station'][tr].astype(str),train_origin=arr['origin_date'][tr],early_stop_station=arr['station'][va_small].astype(str),early_stop_origin=arr['origin_date'][va_small])
                ml.atomic_json(meta,out/'preprocessing.json'); ml.atomic_csv(rows,out/'station_metrics.csv'); ml.atomic_csv(trials,out/'tuning.csv'); ml.atomic_csv(history,out/'learning_curves.csv'); ml.atomic_csv(audit,out/'fit_audit.csv'); ml.atomic_csv([dict(**info,model=name,seconds=time.perf_counter()-t,selected_candidate=j,train_origins=len(tr),train_pairs=int(selected_counts.sum()))],out/'runtime.csv')
                ml.atomic_json(sign,out/'complete.json'); statuses.append(dict(**info,**counts,model=name,status='completed',reason='')); print(f'  Completed {name} in {time.perf_counter()-t:.1f}s',flush=True)
    aggregate(root,outroot,paths,statuses,args)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--root',type=Path,default=b.ROOT); p.add_argument('--configs',nargs='+'); p.add_argument('--models',nargs='+',choices=NAMES); p.add_argument('--threads',type=int,default=4); p.add_argument('--seed',type=int,default=42); p.add_argument('--max-train-origins',type=int,default=12000,help='0 = all train origins'); p.add_argument('--max-early-stop-origins',type=int,default=4096,help='0 = full validation every epoch'); p.add_argument('--epochs',type=int,default=20); p.add_argument('--patience',type=int,default=5); p.add_argument('--batch-size',type=int,default=256); p.add_argument('--eval-batch',type=int,default=1024); p.add_argument('--force',action='store_true'); args=p.parse_args()
    if min(args.threads,args.epochs,args.patience,args.batch_size,args.eval_batch)<1 or min(args.max_train_origins,args.max_early_stop_origins)<0: p.error('Invalid training settings')
    run(args)
