"""Monthly indices matching Fast Images periods; no image downloads or batch tasks.
Requires extract_satellite_imagery.py beside this file and its existing grid.json files.
"""
import os
import argparse, json, time, calendar
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import ee
import pandas as pd
from extract_satellite_imagery import DAM, init, grid

FEATURES={'S1':['VV','VH','water_area_km2'],'S2':['NDWI','MNDWI','water_area_km2']}

def collection(g,sensor):
    region=ee.Geometry.Polygon([g['corners']],None,False)
    if sensor=='S1':
        return (ee.ImageCollection('COPERNICUS/S1_GRD').filterBounds(region)
                .filter(ee.Filter.eq('instrumentMode','IW')).filter(ee.Filter.eq('orbitProperties_pass','DESCENDING'))
                .filter(ee.Filter.listContains('transmitterReceiverPolarisation','VV'))
                .filter(ee.Filter.listContains('transmitterReceiverPolarisation','VH')).select(['VV','VH']))
    c=ee.ImageCollection('COPERNICUS/S2_HARMONIZED').filterBounds(region).filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE',80))
    c=c.linkCollection(ee.ImageCollection('GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED'),['cs_cdf'])
    return c.map(lambda i:i.select(['B3','B8','B11']).updateMask(i.select('cs_cdf').gte(.55)))

def ratio(a,b,name):
    den=a.add(b)
    return a.subtract(b).divide(den).updateMask(den.neq(0)).rename(name)

def calculate(job):
    site,sensor,y,m,g,col,out=job
    month=f'{y}-{m:02d}'; path=out/'checkpoints'/site/sensor/(month+'.json')
    if path.exists():
        try: return json.loads(path.read_text())
        except (ValueError,OSError): pass
    end=f'{y}-{m:02d}-{calendar.monthrange(y,m)[1]:02d}'
    row=dict(site=site,sensor=sensor,month=month,available_date=(pd.Timestamp(end)+pd.Timedelta(days=1)).strftime('%Y-%m-%d'),status='ERROR')
    start=ee.Date(month+'-01'); c=col.filterDate(start,start.advance(1,'month'))
    bands=['VV','VH'] if sensor=='S1' else ['B3','B8','B11']
    empty=ee.Image.constant([0]*len(bands)).rename(bands).updateMask(ee.Image.constant(0))
    im=ee.Image(ee.Algorithms.If(c.size().gt(0),c.median(),empty)).select(bands)
    if sensor=='S1':
        feat=im; wet=im.select('VV').lt(-15)
    else:
        feat=ratio(im.select('B3'),im.select('B8'),'NDWI').addBands(ratio(im.select('B3'),im.select('B11'),'MNDWI'))
        wet=feat.select('MNDWI').gt(0)
    valid=feat.mask().reduce(ee.Reducer.min()).unmask(0,False)
    # Fixed HydroLAKES reference polygon, not the rectangular preview footprint.
    roi=ee.Geometry(g['reference'])
    area=ee.Image.pixelArea().divide(1e6)
    sums=feat.updateMask(valid).multiply(area).unmask(0,False).addBands(area.multiply(valid).rename('valid_area')).addBands(area.multiply(wet.updateMask(valid).unmask(0,False)).rename('water_area')).addBands(area.rename('total_area'))
    expr=sums.reduceRegion(reducer=ee.Reducer.sum(),geometry=roi,crs=g['crs'],scale=30,maxPixels=100000000,tileScale=4)
    for attempt in range(3):
        try:
            d=expr.getInfo(); total=d.get('total_area') or 0; va=d.get('valid_area') or 0
            coverage=100*va/total if total else 0
            row.update(coverage_pct=round(coverage,3),status='PASS' if coverage>=90 else 'LOW_COVERAGE')
            for b in FEATURES[sensor][:-1]: row[b]=d[b]/va if coverage>=90 and va and d.get(b) is not None else None
            row['water_area_km2']=d.get('water_area') if coverage>=90 else None
            row.pop('error',None); path.parent.mkdir(parents=True,exist_ok=True); tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(row)); tmp.replace(path); return row
        except Exception as e:
            row['error']=str(e); time.sleep(2**attempt)
    return row

def save(rows,out):
    df=pd.DataFrame(rows).sort_values(['site','sensor','month']); df.to_csv(out/'satellite_indices_long.csv',index=False)
    parts=[]
    for sensor,features in FEATURES.items():
        d=df[df.sensor==sensor].reindex(columns=['site','month','available_date','status','coverage_pct']+features)
        parts.append(d.rename(columns={x:sensor+'_'+x for x in ['status','coverage_pct']+features}))
    wide=parts[0].merge(parts[1],on=['site','month','available_date'],how='outer').sort_values(['site','month'])
    wide.to_csv(out/'satellite_indices.csv',index=False)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--images-root',default='satellite_imagery'); p.add_argument('--output',default='satellite_indices'); p.add_argument('--workers',type=int,default=6); p.add_argument('--test',action='store_true'); a=p.parse_args(); init()
    root=Path(a.images_root); out=Path(a.output); out.mkdir(parents=True,exist_ok=True)
    jobs=[]
    for site in DAM:
        if not (root/site/'grid.json').exists(): raise FileNotFoundError(root/site/'grid.json')
        g=grid(site,root,256)
        for sensor in FEATURES:
            c=collection(g,sensor)
            periods=[(2022,11)] if a.test else [(y,m) for y in range(2014,2026) for m in range(1,13) if (y,m)>=((2014,10) if sensor=='S1' else (2015,7))]
            jobs.extend((site,sensor,y,m,g,c,out) for y,m in periods)
    rows=[]; t=time.monotonic()
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        for i,f in enumerate(as_completed([pool.submit(calculate,j) for j in jobs]),1):
            r=f.result(); rows.append(r); print(f'{i}/{len(jobs)} {r} | ETA {(time.monotonic()-t)*(len(jobs)-i)/i/60:.1f} min',flush=True)
            if i%25==0: save(rows,out)
    save(rows,out)
if __name__=='__main__': main()
