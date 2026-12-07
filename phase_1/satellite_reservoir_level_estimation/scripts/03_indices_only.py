from pathlib import Path
import numpy as np
import pandas as pd
import joblib
from sklearn.linear_model import Ridge
from sklearn.ensemble import RandomForestRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor
from importlib import import_module
b=import_module('02_baselines')

def main():
    d=pd.read_csv('results/validation/common_samples.csv',parse_dates=['month'])
    out=Path('results/indices_only'); out.mkdir(parents=True,exist_ok=True)
    models=Path('models/indices_only'); models.mkdir(parents=True,exist_ok=True)
    rows=[]; preds=[]; tuning=[]
    for site,g in d.groupby('reservoir',sort=False):
        tr,va,te=[g[g.split==s].sort_values('month') for s in ['train','validation','test']]
        assert tr.month.max()<va.month.min() and va.month.max()<te.month.min()
        X=tr[b.FEATURES]; y=tr[b.TARGET]; clim=tr.groupby(tr.month.dt.month)[b.TARGET].mean()
        grids={'Ridge':[(str(a),make_pipeline(StandardScaler(),Ridge(alpha=a))) for a in [.01,.1,1,10,100]],'RandomForest':[(f'depth={dep},leaf={leaf}',RandomForestRegressor(n_estimators=300,max_depth=dep,min_samples_leaf=leaf,random_state=42,n_jobs=2)) for dep in [3,6,None] for leaf in [2,4]],'XGBoost':[(f'depth={dep},trees={n}',XGBRegressor(n_estimators=n,max_depth=dep,learning_rate=.05,subsample=.9,colsample_bytree=.9,random_state=42,n_jobs=2)) for dep in [2,3] for n in [100,250]]}
        winners=[]
        for name,candidates in grids.items():
            scored=[]
            for param,m in candidates:
                m.fit(X,y); err=float(np.abs(m.predict(va[b.FEATURES])-va[b.TARGET]).mean()); scored.append((err,param,m)); tuning.append(dict(reservoir=site,model=name,parameters=param,validation_MAE=err))
            err,param,m=min(scored,key=lambda z:z[0]); winners.append((err,name,param,m))
        best=min(winners,key=lambda z:z[0])[1]
        for err,name,param,m in winners:
            joblib.dump(m,models/f'{site}_{name}.joblib')
            for split,z in [('validation',va),('test',te)]:
                p=m.predict(z[b.FEATURES]); actual=z[b.TARGET].to_numpy(); base=z.month.dt.month.map(clim).fillna(y.mean()).to_numpy()
                rows.append(dict(reservoir=site,split=split,model=name,parameters=param,selected=name==best,n=len(z),**b.metrics(actual,p,base)))
                preds.extend(dict(reservoir=site,split=split,model=name,selected=name==best,month=month.strftime('%Y-%m'),actual_m=a,predicted_m=q) for month,a,q in zip(z.month,actual,p))
        print(site,'validation winner:',best,flush=True)
    r=pd.DataFrame(rows); r.to_csv(out/'metrics.csv',index=False); pd.DataFrame(preds).to_csv(out/'predictions.csv',index=False); pd.DataFrame(tuning).to_csv(out/'tuning.csv',index=False)
    cols=list(b.metrics([1,2],[1,2],[2,1])); summary=r.groupby(['split','model'])[cols].mean().reset_index(); summary.to_csv(out/'summary.csv',index=False)
    selected=r[r.selected].groupby('split')[cols].mean(); selected.to_csv(out/'selected_summary.csv')
    print(summary[summary.split=='test'].round(3).to_string(index=False)); print('\nValidation-selected models:\n',selected.round(3)); print('Saved:',out)
if __name__=='__main__': main()
