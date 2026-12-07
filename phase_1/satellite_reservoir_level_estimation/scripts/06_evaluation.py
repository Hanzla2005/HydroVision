from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path('results'); OUT=ROOT/'final_evaluation'
SOURCES={'baselines':'Baseline','indices_only':'E1','indices_mlp':'E1','images_only':'E2','combined':'E3'}
MET=['MAE_m','RMSE_m','R2','NRMSE_pct','Bias_m','Skill']
KEY=['reservoir','split','month']

def main():
    OUT.mkdir(parents=True,exist_ok=True); figs=OUT/'figures'; figs.mkdir(exist_ok=True)
    manifest=pd.read_csv(ROOT/'validation/common_samples.csv'); manifest['month']=pd.to_datetime(manifest.month).dt.strftime('%Y-%m')
    expected=manifest[manifest.split.isin(['validation','test'])][KEY+['ground_truth_level_m']]
    assert not expected.duplicated(KEY).any()
    pp=[]; hh=[]
    for folder,exp in SOURCES.items():
        p=pd.read_csv(ROOT/folder/'predictions.csv'); p['experiment']=exp; pp.append(p)
        h=ROOT/folder/'training_history.csv'
        if h.exists():
            t=pd.read_csv(h); t['experiment']=exp
            if 'model' not in t: t['model']='MLP'
            hh.append(t)
    p=pd.concat(pp,ignore_index=True); p['month']=pd.to_datetime(p.month).dt.strftime('%Y-%m')
    assert not p.duplicated(['experiment','model']+KEY).any(), 'Duplicate predictions'
    for name,g in p.groupby(['experiment','model']):
        check=expected.merge(g,on=KEY,how='outer',indicator=True,validate='one_to_one')
        if not check._merge.eq('both').all() or not np.allclose(check.actual_m,check.ground_truth_level_m) or not np.isfinite(check.predicted_m).all(): raise ValueError(f'Prediction alignment failed: {name}')
    base=p[(p.experiment=='Baseline')&(p.model=='Climatology')][KEY+['predicted_m']].rename(columns={'predicted_m':'climatology_m'})
    p=p.merge(base,on=KEY,validate='many_to_one'); p['residual_m']=p.predicted_m-p.actual_m
    rows=[]
    for key,g in p.groupby(['experiment','model','reservoir','split']):
        y=g.actual_m.to_numpy(); e=g.residual_m.to_numpy(); mae=np.abs(e).mean(); rmse=np.sqrt(np.mean(e**2)); b=np.abs(g.climatology_m-y).mean(); ss=np.sum((y-y.mean())**2)
        rows.append(dict(zip(['experiment','model','reservoir','split'],key),n=len(g),MAE_m=mae,RMSE_m=rmse,R2=1-np.sum(e**2)/ss if ss else np.nan,NRMSE_pct=100*rmse/np.ptp(y) if np.ptp(y) else np.nan,Bias_m=e.mean(),Skill=1-mae/b if b else np.nan))
    m=pd.DataFrame(rows); macro=m.groupby(['experiment','model','split'])[MET].mean().reset_index()
    val=m[(m.split=='validation')&(m.experiment!='Baseline')]
    winners=val.sort_values(['MAE_m','experiment','model']).drop_duplicates(['experiment','reservoir'])[['experiment','reservoir','model','MAE_m']].rename(columns={'MAE_m':'validation_MAE_m'})
    selected=m.merge(winners,on=['experiment','reservoir','model']); selmacro=selected.groupby(['experiment','split'])[MET].mean().reset_index()
    overall=macro[(macro.split=='validation')&(macro.experiment!='Baseline')].sort_values('MAE_m').drop_duplicates('experiment')[['experiment','model']]
    chosen=macro.merge(overall,on=['experiment','model']); best=overall.merge(macro[macro.split=='validation'],on=['experiment','model']).sort_values('MAE_m').iloc[0]
    test=p[p.split=='test']; comparison=chosen[chosen.split=='test']; final=test[(test.experiment==best.experiment)&(test.model==best.model)]
    tables={'Macro metrics':macro,'Reservoir metrics':m,'Validation winners':winners,'Selected metrics':selected,'Selected macro':selmacro,'Fixed model comparison':chosen,'Predictions':p,'Split counts':manifest.groupby(['reservoir','split']).size().unstack(fill_value=0).reset_index()}
    if hh: tables['Training history']=pd.concat(hh,ignore_index=True)
    for name,t in tables.items(): t.to_csv(OUT/(name.lower().replace(' ','_')+'.csv'),index=False)
    with pd.ExcelWriter(OUT/'Satellite_Experiment_Results.xlsx',engine='openpyxl') as w:
        for name,t in tables.items():
            t.to_excel(w,sheet_name=name,index=False); ws=w.sheets[name]; ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
    def save(name):
        plt.tight_layout(); plt.savefig(figs/(name+'.png'),dpi=220,bbox_inches='tight'); plt.close()
    t=macro[macro.split=='test'].copy(); t['label']=t.experiment+' / '+t.model
    for metric in MET:
        s=t.sort_values(metric); plt.figure(figsize=(9,7)); plt.barh(s.label,s[metric]); plt.xlabel(metric); plt.title('Macro test '+metric); save('macro_'+metric)
        pivot=m[m.split=='test'].assign(label=lambda x:x.experiment+' / '+x.model).pivot(index='label',columns='reservoir',values=metric)
        plt.figure(figsize=(11,8)); plt.imshow(pivot,aspect='auto',cmap='viridis'); plt.colorbar(label=metric); plt.xticks(range(len(pivot.columns)),pivot.columns,rotation=30,ha='right'); plt.yticks(range(len(pivot)),pivot.index)
        for i in range(len(pivot)):
            for j in range(len(pivot.columns)):
                v=pivot.iloc[i,j]; plt.text(j,i,f'{v:.2f}',ha='center',va='center',fontsize=7,color='white',bbox=dict(facecolor='black',alpha=.35,pad=1,edgecolor='none'))
        save('heatmap_'+metric)
    for site,g in final.groupby('reservoir'):
        g=g.sort_values('month'); dates=pd.to_datetime(g.month)
        plt.figure(figsize=(9,4)); plt.plot(dates,g.actual_m,'o-',label='Actual'); plt.plot(dates,g.predicted_m,'s--',label=f'{best.experiment} {best.model}'); plt.plot(dates,g.climatology_m,':',label='Climatology'); plt.ylabel('Level (m)'); plt.title(site+' test observations'); plt.legend(); plt.gcf().autofmt_xdate(); save(site+'_timeseries')
        plt.figure(figsize=(5,5)); plt.scatter(g.actual_m,g.predicted_m); lo=min(g.actual_m.min(),g.predicted_m.min()); hi=max(g.actual_m.max(),g.predicted_m.max()); plt.plot([lo,hi],[lo,hi],'--'); plt.xlabel('Actual (m)'); plt.ylabel('Predicted (m)'); plt.title(site); save(site+'_scatter')
        plt.figure(figsize=(8,3)); plt.axhline(0,linestyle='--'); plt.plot(dates,g.residual_m,'o-'); plt.ylabel('Prediction - actual (m)'); plt.gcf().autofmt_xdate(); save(site+'_residuals')
    if hh:
        for (exp,model,site),g in tables['Training history'].groupby(['experiment','model','reservoir']):
            fig,ax=plt.subplots(figsize=(7,4)); ax.plot(g.epoch,g.train_scaled_MSE,label='Training scaled MSE'); ax.set_ylabel('Scaled MSE'); ax.set_xlabel('Epoch'); ax2=ax.twinx(); ax2.plot(g.epoch,g.validation_MAE_m,'--',label='Validation MAE'); ax2.set_ylabel('MAE (m)'); ax.legend(loc='upper left'); ax2.legend(loc='upper right'); ax.set_title(f'{exp} {model} {site}'); save(f'learning_{exp}_{model}_{site}')
    print('Fixed model per experiment, selected by macro validation MAE:'); print(comparison.round(3).to_string(index=False)); print('\nReservoir-specific validation selections (macro):'); print(selmacro.round(3).to_string(index=False)); print('\nOverall validation winner:',best.experiment,best.model); print('Saved:',OUT)
    (OUT/'notes.txt').write_text('Macro metrics are equal-weight means across reservoirs. Skill is mean reservoir-relative skill. Selection uses validation MAE only. Test observations are monthly, not future forecasts. Small temporally dependent test sets limit inference; no statistical significance claimed. Learning curves use different units on separate axes. No retraining performed.\n')
if __name__=='__main__': main()
