from pathlib import Path
from importlib import import_module
import argparse, copy, hashlib
import numpy as np
import pandas as pd
import torch
from torch import nn
from torchvision import models, transforms
from PIL import Image
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.pipeline import make_pipeline
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor
from xgboost import XGBRegressor
import joblib
b=import_module('02_baselines')

class Branch(nn.Sequential):
    def __init__(self):
        super().__init__(nn.Conv2d(3,8,5,stride=2,padding=2),nn.ReLU(),nn.MaxPool2d(2),nn.Conv2d(8,16,3,padding=1),nn.ReLU(),nn.MaxPool2d(2),nn.Conv2d(16,32,3,padding=1),nn.ReLU(),nn.AdaptiveAvgPool2d((2,2)),nn.Flatten())
class FusionCNN(nn.Module):
    def __init__(self):
        super().__init__(); self.s1=Branch(); self.s2=Branch(); self.indices=nn.Sequential(nn.Linear(6,16),nn.ReLU()); self.head=nn.Sequential(nn.Linear(272,32),nn.ReLU(),nn.Dropout(.2),nn.Linear(32,1))
    def forward(self,x):
        images, indices=x
        return self.head(torch.cat([self.s1(images[:,0]),self.s2(images[:,1]),self.indices(indices)],1))

def main():
    p=argparse.ArgumentParser(); p.add_argument('--images',type=Path,default=Path(r'F:\Hanzla\Fast_Images_256')); p.add_argument('--threads',type=int,default=4); a=p.parse_args()
    torch.set_num_threads(a.threads); torch.manual_seed(42)
    d=pd.read_csv('results/validation/common_samples.csv',parse_dates=['month']).reset_index(drop=True)
    assert len(d)==484 and d.split.value_counts().to_dict()=={'train':335,'test':79,'validation':70}, 'Manifest differs from fixed experiment'
    out=Path('results/combined'); out.mkdir(parents=True,exist_ok=True); md=Path('models/combined'); md.mkdir(parents=True,exist_ok=True)
    paths=[[a.images/str(r[f'{s}_image_path']) for s in ['S1','S2']] for _,r in d.iterrows()]
    fingerprint=hashlib.sha256(str([(str(f),f.stat().st_size,f.stat().st_mtime_ns) for pair in paths for f in pair]).encode()).hexdigest()
    cache=Path('results/images_only/image_features.npz')
    if not cache.exists(): raise FileNotFoundError('Run E2 first: missing image feature cache')
    with np.load(cache) as c:
        if str(c['fingerprint'])!=fingerprint: raise ValueError('Image cache fingerprint mismatch; rerun E2')
        features=c['features'].copy()
    if features.shape!=(len(d),1024) or not np.isfinite(features).all(): raise ValueError('Invalid image features')
    indices=d[b.FEATURES].to_numpy(dtype=float,copy=True)
    if not np.isfinite(indices).all(): raise ValueError('Invalid satellite indices')
    features=np.concatenate([features,indices],axis=1)
    print('Reusing E2 image features:',features.shape,flush=True)
    prep=transforms.Compose([transforms.Resize((64,64)),transforms.ToTensor()]); imgs=[]
    for pair in paths:
        batch=[]
        for f in pair:
            with Image.open(f) as im: batch.append(prep(im.convert('RGB')))
        imgs.append(torch.stack(batch))
    imgs=torch.stack(imgs); rows=[]; preds=[]; history=[]; tuning=[]
    for site,g in d.groupby('reservoir',sort=False):
        tr,va,te=[g[g.split==s].sort_values('month') for s in ['train','validation','test']]; assert tr.month.max()<va.month.min()<te.month.min() and va.month.max()<te.month.min()
        y=tr[b.TARGET].to_numpy(); clim=tr.groupby(tr.month.dt.month)[b.TARGET].mean(); ncomp=min(16,len(tr)-1)
        def record(name,pv,pt):
            for split,z,pred in [('validation',va,pv),('test',te,pt)]:
                actual=z[b.TARGET].to_numpy(); base=z.month.dt.month.map(clim).fillna(y.mean()).to_numpy(); rows.append(dict(reservoir=site,split=split,model=name,n=len(z),**b.metrics(actual,pred,base))); preds.extend(dict(reservoir=site,split=split,model=name,month=m.strftime('%Y-%m'),actual_m=v,predicted_m=q) for m,v,q in zip(z.month,actual,pred))
        def preprocess():
            return ColumnTransformer([('image',make_pipeline(StandardScaler(),PCA(n_components=ncomp,random_state=42)),list(range(1024))),('indices',StandardScaler(),list(range(1024,1030)))])
        def pipe(m): return make_pipeline(preprocess(),m)
        grids={'Ridge':[(str(v),pipe(Ridge(alpha=v))) for v in [.01,.1,1,10,100]],'RandomForest':[(f'{dep}/{leaf}',pipe(RandomForestRegressor(n_estimators=300,max_depth=dep,min_samples_leaf=leaf,random_state=42,n_jobs=2))) for dep in [3,6,None] for leaf in [2,4]],'XGBoost':[(f'{dep}/{n}',pipe(XGBRegressor(n_estimators=n,max_depth=dep,learning_rate=.05,subsample=.9,colsample_bytree=.9,random_state=42,n_jobs=2))) for dep in [2,3] for n in [100,250]]}
        for name,grid in grids.items():
            scores=[]
            for param,m in grid:
                m.fit(features[tr.index],y); err=np.abs(m.predict(features[va.index])-va[b.TARGET]).mean(); scores.append((err,m)); tuning.append(dict(reservoir=site,model=name,parameters=param,validation_MAE=err))
            _,m=min(scores,key=lambda x:x[0]); joblib.dump(m,md/f'{site}_{name}.joblib'); record(name,m.predict(features[va.index]),m.predict(features[te.index]))
        scaler=preprocess().fit(features[tr.index]); joblib.dump(scaler,md/f'{site}_MLP_preprocess.joblib')
        xf=torch.tensor(scaler.transform(features),dtype=torch.float32); ys=StandardScaler().fit(y.reshape(-1,1)); yt=torch.tensor(ys.transform(y.reshape(-1,1)),dtype=torch.float32)
        idx_scaler=StandardScaler().fit(indices[tr.index]); joblib.dump(idx_scaler,md/f'{site}_FusionCNN_preprocess.joblib')
        idx_tensor=torch.tensor(idx_scaler.transform(indices),dtype=torch.float32)
        for name,xx in [('MLP',xf),('FusionCNN',imgs)]:
            def inputs(ids):
                ids=torch.tensor(np.array(ids,dtype=np.int64,copy=True))
                return xx[ids] if name=='MLP' else (xx[ids],idx_tensor[ids])
            torch.manual_seed(42); net=nn.Sequential(nn.Linear(ncomp+6,32),nn.ReLU(),nn.Dropout(.15),nn.Linear(32,16),nn.ReLU(),nn.Linear(16,1)) if name=='MLP' else FusionCNN(); opt=torch.optim.Adam(net.parameters(),lr=.001,weight_decay=.001); best=float('inf'); epoch_best=0; state=None
            def predict(z):
                net.eval()
                with torch.no_grad(): return ys.inverse_transform(net(inputs(z.index.to_numpy())).numpy()).ravel()
            for epoch in range(1,301 if name=='MLP' else 151):
                net.train(); order=torch.randperm(len(tr)); losses=[]
                for ids in order.split(16):
                    opt.zero_grad(); loss=nn.functional.mse_loss(net(inputs(tr.index.to_numpy()[ids.numpy()])),yt[ids]); loss.backward(); opt.step(); losses.append(loss.item()*len(ids))
                err=float(np.abs(predict(va)-va[b.TARGET]).mean()); history.append(dict(reservoir=site,model=name,epoch=epoch,train_scaled_MSE=sum(losses)/len(tr),validation_MAE_m=err))
                if err<best-1e-6: best=err; epoch_best=epoch; state=copy.deepcopy(net.state_dict())
                if epoch-epoch_best>=30: break
            net.load_state_dict(state); torch.save(dict(state_dict=state,y_mean=ys.mean_.tolist(),y_scale=ys.scale_.tolist(),best_epoch=epoch_best,ncomp=ncomp),md/f'{site}_{name}.pt'); record(name,predict(va),predict(te)); print(f'{site} {name}: epoch {epoch_best}, validation MAE {best:.3f}',flush=True)
    r=pd.DataFrame(rows); r.to_csv(out/'metrics.csv',index=False); pd.DataFrame(preds).to_csv(out/'predictions.csv',index=False); pd.DataFrame(history).to_csv(out/'training_history.csv',index=False); pd.DataFrame(tuning).to_csv(out/'tuning.csv',index=False)
    cols=list(b.metrics([1,2],[1,2],[2,1])); summary=r.groupby(['split','model'])[cols].mean().reset_index(); summary.to_csv(out/'summary.csv',index=False)
    winners=r[r.split=='validation'].sort_values('MAE_m').drop_duplicates('reservoir')[['reservoir','model']]; selected=r.merge(winners,on=['reservoir','model']); selected.groupby('split')[cols].mean().to_csv(out/'selected_summary.csv'); winners.to_csv(out/'selected_models.csv',index=False); print(summary.round(3).to_string(index=False)); print('Validation-selected models:\n',winners.to_string(index=False)); print('Saved:',out)
if __name__=='__main__': main()
