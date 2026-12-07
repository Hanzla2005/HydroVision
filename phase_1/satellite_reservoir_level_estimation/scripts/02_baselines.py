from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FEATURES=['S1_VV','S1_VH','S1_water_area_km2','S2_NDWI','S2_MNDWI','S2_water_area_km2']
TARGET='ground_truth_level_m'
def metrics(y,p,base):
    y,p,base=map(lambda x:np.asarray(x,dtype=float),(y,p,base))
    e=p-y; mae=np.abs(e).mean(); rmse=np.sqrt(np.mean(e**2)); span=np.ptp(y); ss=np.sum((y-y.mean())**2); b=np.abs(base-y).mean()
    return dict(MAE_m=mae,RMSE_m=rmse,R2=1-np.sum(e**2)/ss if ss>0 else np.nan,NRMSE_pct=100*rmse/span if span>0 else np.nan,Bias_m=e.mean(),Skill=1-mae/b if b>0 else np.nan)
def main():
    d=pd.read_csv('results/validation/common_samples.csv',parse_dates=['month'])
    out=Path('results/baselines'); out.mkdir(parents=True,exist_ok=True)
    rows=[]; preds=[]
    for site,g in d.groupby('reservoir',sort=False):
        tr=g[g.split=='train']; va=g[g.split=='validation']; te=g[g.split=='test']
        assert tr.month.max()<va.month.min() and va.month.max()<te.month.min()
        # Fixed baselines: fit on train only, no tuning.
        mean=tr[TARGET].mean(); clim=tr.groupby(tr.month.dt.month)[TARGET].mean()
        lr=make_pipeline(StandardScaler(),LinearRegression()).fit(tr[FEATURES],tr[TARGET])
        for split,z in [('validation',va),('test',te)]:
            y=z[TARGET].to_numpy(); b=z.month.dt.month.map(clim).fillna(mean).to_numpy()
            for name,p in [('Mean',np.full(len(z),mean)),('Climatology',b),('LinearRegression',lr.predict(z[FEATURES]))]:
                rows.append(dict(reservoir=site,split=split,model=name,n=len(z),**metrics(y,p,b)))
                preds.extend(dict(reservoir=site,split=split,model=name,month=m.strftime('%Y-%m'),actual_m=a,predicted_m=q) for m,a,q in zip(z.month,y,p))
    r=pd.DataFrame(rows); r.to_csv(out/'metrics.csv',index=False); pd.DataFrame(preds).to_csv(out/'predictions.csv',index=False)
    summary=r.groupby(['split','model'])[list(metrics([1,2],[1,2],[2,1]))].mean().reset_index(); summary.to_csv(out/'summary.csv',index=False)
    print(r[r.split=='test'].round(3).to_string(index=False)); print('\nMacro averages (test):\n',summary[summary.split=='test'].round(3).to_string(index=False)); print('\nSaved:',out)
if __name__=='__main__': main()
