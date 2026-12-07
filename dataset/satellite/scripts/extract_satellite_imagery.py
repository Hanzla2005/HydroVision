"""Low-resolution monthly satellite composites, direct downloads (no export tasks)."""
import os
import argparse, calendar, csv, io, json, time, math
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
import ee, requests, numpy as np
from PIL import Image
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform

PROJECT=os.environ.get('EE_PROJECT')
DAM={'Tarbela':(72.69698,34.08970),'Mangla':(73.64290,33.14179),'Chashma':(71.38021,32.43677),'GobindSagar':(76.53720,31.38855),'Pong':(76.05174,31.99344),'RanjitSagar':(75.76540,32.48447)}

def init():
    if not PROJECT: raise RuntimeError('Set EE_PROJECT to your Earth Engine project ID')
    try: ee.Initialize(project=PROJECT)
    except Exception:
        ee.Authenticate(); ee.Initialize(project=PROJECT)

def cancel():
    tasks=[t for t in ee.batch.Task.list() if t.state in ('READY','RUNNING')]
    for t in tasks:
        try: t.cancel(); print('Cancellation requested:',t.id,flush=True)
        except Exception as e: print('Cancellation failed:',t.id,e,flush=True)
    print('Cancellation requests attempted:',len(tasks))

def grid(site,root,n):
    p=root/site/'grid.json'; p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():
        g=json.loads(p.read_text()); assert g['n']==n,'Use a new output folder for a different size'; return g
    lon,lat=DAM[site]; pt=ee.Geometry.Point([lon,lat]); lakes=ee.FeatureCollection('projects/sat-io/open-datasets/HydroLakes/lake_poly_v10')
    f=lakes.filterBounds(pt.buffer(15000)).map(lambda x:x.set('distance',x.geometry().distance(pt,100))).sort('distance').first()
    geom=ee.Feature(f).geometry().getInfo(); crs='EPSG:'+str(32600+int((lon+180)//6)+1)
    fw=Transformer.from_crs('EPSG:4326',crs,always_xy=True); bw=Transformer.from_crs(crs,'EPSG:4326',always_xy=True)
    lake=transform(fw.transform,shape(geom)); x0,y0,x1,y1=lake.bounds
    side=max(x1-x0,y1-y0)+4000; cx=(x0+x1)/2; cy=(y0+y1)/2; s=side/n
    left=cx-side/2; top=cy+side/2
    corners=[bw.transform(x,y) for x,y in [(left,top),(left+side,top),(left+side,top-side),(left,top-side),(left,top)]]
    g={'n':n,'crs':crs,'transform':[s,0,left,0,-s,top],'corners':corners,'pixel_metres':s,'reference':geom}
    p.write_text(json.dumps(g)); return g

def collections(g,kind):
    region=ee.Geometry.Polygon([g['corners']],None,False)
    if kind=='S1':
        return (ee.ImageCollection('COPERNICUS/S1_GRD').filterBounds(region).filter(ee.Filter.eq('instrumentMode','IW')).filter(ee.Filter.eq('orbitProperties_pass','DESCENDING')).filter(ee.Filter.listContains('transmitterReceiverPolarisation','VV')).select('VV'))
    c=ee.ImageCollection('COPERNICUS/S2_HARMONIZED').filterBounds(region).filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE',80))
    c=c.linkCollection(ee.ImageCollection('GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED'),['cs_cdf'])
    return c.map(lambda i:i.select(['B4','B3','B2','B11']).updateMask(i.select('cs_cdf').gte(.55)))

def render(job):
    site,kind,year,month,g,col,root=job; date=f'{year}-{month:02d}'; folder=root/site/kind/str(year); name=f'{site}_{date}_{kind}.png'
    paths=[folder/'Colorful Image'/name,folder/'Processed Image'/name,folder/'Valid Mask'/name]; meta=folder/'Metadata'/f'{site}_{date}_{kind}.json'
    if meta.exists() and all(p.exists() for p in paths):
        try:
            for p in paths:
                with Image.open(p) as im: im.verify()
            return json.loads(meta.read_text())
        except Exception: pass
    row={'site':site,'sensor':kind,'month':date,'type':'monthly_median','status':'ERROR'}
    start=ee.Date(date+'-01'); c=col.filterDate(start,start.advance(1,'month'))
    for attempt in range(3):
        try:
            bands=['VV'] if kind=='S1' else ['B4','B3','B2','B11']; empty=ee.Image.constant([0]*len(bands)).rename(bands).updateMask(ee.Image.constant(0))
            im=ee.Image(ee.Algorithms.If(c.size().gt(0),c.median(),empty)).select(bands)
            valid=im.mask().reduce(ee.Reducer.min()).rename('valid').unmask(0,False)
            out=im.unmask(0,False).addBands(valid).toFloat()
            url=out.getDownloadURL({'format':'NPY','crs':g['crs'],'crs_transform':g['transform'],'dimensions':[g['n'],g['n']]})
            r=requests.get(url,timeout=120); r.raise_for_status(); a=np.load(io.BytesIO(r.content),allow_pickle=False)
            v=a['valid']>.5; coverage=float(v.mean()); row['coverage_pct']=round(100*coverage,2)
            if coverage<.90:
                row['status']='LOW_COVERAGE'; return row
            if kind=='S1':
                rgb=np.repeat(np.clip((a['VV']+25)/25,0,1)[...,None],3,axis=2); wet=a['VV']<-15
            else:
                rgb=np.clip(np.stack([a[b] for b in bands[:3]],axis=-1)/3000,0,1)**(1/1.3); wet=a['B3']>a['B11']
            rgb=(rgb*255).astype('uint8'); rgb[~v]=[127,127,127]
            mask=np.zeros_like(rgb); mask[wet & v]=[31,120,255]; mask[~v]=[127,127,127]
            for p,arr in zip(paths,[rgb,mask,v.astype('uint8')*255]):
                p.parent.mkdir(parents=True,exist_ok=True); tmp=p.with_suffix('.tmp'); Image.fromarray(arr).save(tmp,format='PNG'); tmp.replace(p)
            row['status']='PASS_COVERAGE'; meta.parent.mkdir(parents=True,exist_ok=True); meta.write_text(json.dumps(row)); return row
        except Exception as e:
            row['error']=str(e); time.sleep(2**attempt)
    return row

def main():
    p=argparse.ArgumentParser(); p.add_argument('--cancel-all',action='store_true'); p.add_argument('--output',default='satellite_imagery'); p.add_argument('--size',type=int,default=256); p.add_argument('--workers',type=int,default=6); p.add_argument('--test',action='store_true'); p.add_argument('--sites',nargs='+',choices=list(DAM),default=list(DAM)); a=p.parse_args(); init()
    if a.cancel_all: cancel(); return
    root=Path(a.output); jobs=[]
    for site in a.sites:
        g=grid(site,root,a.size)
        for kind in ['S1','S2']:
            col=collections(g,kind)
            periods=[(2022,11)] if a.test else [(y,m) for y in range(2014,2026) for m in range(1,13) if (y,m)>=( (2014,10) if kind=='S1' else (2015,7))]
            jobs.extend((site,kind,y,m,g,col,root) for y,m in periods)
    log=root/'quality_log.csv'; fields=['site','sensor','month','type','status','coverage_pct','error']; t=time.monotonic()
    with log.open('a',newline='',encoding='utf-8') as f, ThreadPoolExecutor(max_workers=a.workers) as pool:
        w=csv.DictWriter(f,fieldnames=fields); 
        if f.tell()==0:w.writeheader()
        futures=[pool.submit(render,j) for j in jobs]
        for i,fu in enumerate(as_completed(futures),1):
            row=fu.result(); w.writerow(row); f.flush(); elapsed=(time.monotonic()-t)/60; print(f'{i}/{len(jobs)} {row} | ETA {elapsed*(len(jobs)-i)/i:.1f} min',flush=True)
if __name__=='__main__':main()
