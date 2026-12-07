from pathlib import Path
from importlib import import_module
import copy
import numpy as np
import pandas as pd
import torch
from torch import nn
from sklearn.preprocessing import StandardScaler
b=import_module('02_baselines')

def main():
    torch.set_num_threads(2)
    d=pd.read_csv('results/validation/common_samples.csv',parse_dates=['month'])
    out=Path('results/indices_mlp'); out.mkdir(parents=True,exist_ok=True)
    models=Path('models/indices_mlp'); models.mkdir(parents=True,exist_ok=True)
    rows=[]; preds=[]; history=[]
    for site,g in d.groupby('reservoir',sort=False):
        tr,va,te=[g[g.split==s].sort_values('month') for s in ['train','validation','test']]
        assert tr.month.max()<va.month.min() and va.month.max()<te.month.min()
        xs=StandardScaler().fit(tr[b.FEATURES]); ys=StandardScaler().fit(tr[[b.TARGET]])
        def x(z): return torch.tensor(xs.transform(z[b.FEATURES]),dtype=torch.float32)
        def y(z): return torch.tensor(ys.transform(z[[b.TARGET]]),dtype=torch.float32)
        xt,yt,xv=x(tr),y(tr),x(va)
        torch.manual_seed(42)
        net=nn.Sequential(nn.Linear(6,32),nn.ReLU(),nn.Dropout(.15),nn.Linear(32,16),nn.ReLU(),nn.Dropout(.15),nn.Linear(16,1))
        opt=torch.optim.Adam(net.parameters(),lr=.001,weight_decay=.001)
        best=float('inf'); state=None; epoch_best=0
        for epoch in range(1,501):
            net.train(); opt.zero_grad(); loss=nn.functional.mse_loss(net(xt),yt); loss.backward(); opt.step()
            net.eval()
            with torch.no_grad(): p=ys.inverse_transform(net(xv).numpy()).ravel()
            err=float(np.abs(p-va[b.TARGET].to_numpy()).mean())
            history.append(dict(reservoir=site,epoch=epoch,train_scaled_MSE=loss.item(),validation_MAE_m=err))
            if err<best-1e-6: best=err; state=copy.deepcopy(net.state_dict()); epoch_best=epoch
            if epoch-epoch_best>=40: break
        net.load_state_dict(state); net.eval()
        torch.save(dict(state_dict=state,features=b.FEATURES,x_mean=xs.mean_.tolist(),x_scale=xs.scale_.tolist(),y_mean=ys.mean_.tolist(),y_scale=ys.scale_.tolist(),best_epoch=epoch_best),models/f'{site}_MLP.pt')
        clim=tr.groupby(tr.month.dt.month)[b.TARGET].mean()
        for split,z in [('validation',va),('test',te)]:
            with torch.no_grad(): p=ys.inverse_transform(net(x(z)).numpy()).ravel()
            actual=z[b.TARGET].to_numpy(); base=z.month.dt.month.map(clim).fillna(tr[b.TARGET].mean()).to_numpy()
            rows.append(dict(reservoir=site,split=split,model='MLP',n=len(z),best_epoch=epoch_best,**b.metrics(actual,p,base)))
            preds.extend(dict(reservoir=site,split=split,model='MLP',month=m.strftime('%Y-%m'),actual_m=a,predicted_m=q) for m,a,q in zip(z.month,actual,p))
        print(f'{site}: best epoch {epoch_best}, validation MAE {best:.3f} m',flush=True)
    r=pd.DataFrame(rows); r.to_csv(out/'metrics.csv',index=False); pd.DataFrame(preds).to_csv(out/'predictions.csv',index=False); pd.DataFrame(history).to_csv(out/'training_history.csv',index=False)
    cols=list(b.metrics([1,2],[1,2],[2,1])); summary=r.groupby(['split','model'])[cols].mean().reset_index(); summary.to_csv(out/'summary.csv',index=False)
    print(summary.round(3).to_string(index=False)); print('Saved:',out)
if __name__=='__main__': main()
