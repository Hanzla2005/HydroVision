from pathlib import Path
import argparse
import numpy as np
import pandas as pd
from PIL import Image

SITES = ['Tarbela','Mangla','Chashma','GobindSagar','Pong','RanjitSagar']
FEATURES = ['S1_VV','S1_VH','S1_water_area_km2','S2_NDWI','S2_MNDWI','S2_water_area_km2']

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--dataset',type=Path,default=Path('data/satellite_dataset.xlsx'))
    p.add_argument('--images',type=Path,default=Path(r'F:\Hanzla\Fast_Images_256'))
    p.add_argument('--output',type=Path,default=Path('results/validation'))
    p.add_argument('--metadata-only',action='store_true',help='Audit workbook only; no image verification or training manifest')
    a=p.parse_args()
    if not a.dataset.is_file(): p.error(f'Dataset not found: {a.dataset}')
    if not a.metadata_only and not a.images.is_dir(): p.error(f'Image directory not found: {a.images}')
    a.output.mkdir(parents=True,exist_ok=True)
    sheets=pd.read_excel(a.dataset,sheet_name=None,header=5)
    if set(sheets)!=set(SITES): raise ValueError(f'Unexpected sheets: {list(sheets)}')
    audit=[]; eligible=[]; summary=[]
    for site in SITES:
        d=sheets[site].copy(); d['reservoir']=site
        d['month']=pd.to_datetime(d['month'],format='%Y-%m',errors='raise')
        if d.month.duplicated().any(): raise ValueError(f'Duplicate month: {site}')
        d=d.sort_values('month')
        d['ground_truth_date']=pd.to_datetime(d.ground_truth_date,errors='coerce')
        for c in FEATURES+['ground_truth_level_m']: d[c]=pd.to_numeric(d[c],errors='coerce')
        d['label_valid']=np.isfinite(d.ground_truth_level_m)&(d.ground_truth_date==d.month+pd.offsets.MonthEnd(0))
        if site in SITES[3:]: d['label_valid'] &= d.month.dt.year<=2022
        d['indices_valid']=np.isfinite(d[FEATURES]).all(axis=1)&d.S1_status.eq('PASS')&d.S2_status.eq('PASS')
        d['candidate']=d.label_valid&d.indices_valid&d.S1_pair_valid.eq(True)&d.S2_pair_valid.eq(True)
        for idx,r in d.iterrows():
            issues=[]
            if not r.label_valid: issues.append('missing_or_invalid_label')
            if not r.indices_valid: issues.append('invalid_indices')
            if not r.candidate and not issues: issues.append('pair_not_valid')
            if r.candidate and not a.metadata_only:
                for sensor in ['S1','S2']:
                    path=a.images/str(r[f'{sensor}_image_path'])
                    try:
                        with Image.open(path) as im:
                            im.load()
                            if im.size!=(256,256): raise ValueError(f'unexpected size {im.size}')
                            arr=np.asarray(im.convert('RGB'))
                            if arr.max()==arr.min(): raise ValueError('constant image')
                    except Exception as e: issues.append(f'{sensor}: {e}')
            audit.append({'reservoir':site,'month':r.month.strftime('%Y-%m'),'candidate':bool(r.candidate),'status':'; '.join(issues) if issues else ('NOT_CHECKED' if a.metadata_only else 'PASS')})
            if r.candidate and not issues and not a.metadata_only: eligible.append(r.to_dict())
        summary.append({'reservoir':site,'monthly_records':len(d),'valid_labels':int(d.label_valid.sum()),'workbook_candidates':int(d.candidate.sum())})
    pd.DataFrame(audit).to_csv(a.output/'audit.csv',index=False)
    s=pd.DataFrame(summary)
    if not a.metadata_only:
        e=pd.DataFrame(eligible)
        if e.empty: raise RuntimeError('No verified samples; inspect audit.csv')
        e['split']=''
        for site,g in e.groupby('reservoir',sort=False):
            ids=g.sort_values('month').index; n=len(ids); t=int(n*.7); v=int(n*.15)
            if min(t,v,n-t-v)<2: raise ValueError(f'Insufficient samples: {site}')
            e.loc[ids[:t],'split']='train'; e.loc[ids[t:t+v],'split']='validation'; e.loc[ids[t+v:],'split']='test'
        e.to_csv(a.output/'common_samples.csv',index=False)
        counts=e.groupby(['reservoir','split']).size().unstack(fill_value=0).reset_index()
        s=s.merge(counts,on='reservoir',how='left').fillna(0)
    s.to_csv(a.output/'summary.csv',index=False)
    print(s.to_string(index=False)); print('\nTotals:\n',s.select_dtypes('number').sum().to_string()); print(f'\nSaved: {a.output}')
if __name__=='__main__': main()
