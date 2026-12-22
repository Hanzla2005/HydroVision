"""HydroVision: original-acquisition Sentinel imagery with reservoir-focused processed masks.
Requires an authorized Earth Engine project and existing satellite dependencies.

Changes vs the earlier script:
- Original colorful imagery remains unchanged.
- Processed masks are restricted to a buffered HydroLAKES reservoir ROI to reduce
  mountain-shadow false positives.
- Optional ROI mask PNG is saved per site for quick verification.
- Coverage filtering is intentionally kept unchanged unless explicitly adjusted.
"""
import argparse
import csv
import hashlib
import io
import json
import math
import os
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import ee
import numpy as np
import requests
from PIL import Image, ImageDraw
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform

DAM = {'Tarbela': (72.69698, 34.08970), 'Mangla': (73.64290, 33.14179),
       'Chashma': (71.38021, 32.43677), 'GobindSagar': (76.53720, 31.38855),
       'Pong': (76.05174, 31.99344), 'RanjitSagar': (75.76540, 32.48447)}
SOURCES = {'S1': 'COPERNICUS/S1_GRD', 'S2': 'COPERNICUS/S2_HARMONIZED'}
START = {'S1': '2014-10-01', 'S2': '2015-07-01'}
BANDS = {'S1': ['VV'], 'S2': ['B4', 'B3', 'B2', 'B11']}
FIELDS = ['site', 'sensor', 'date', 'acquisition_id', 'status', 'coverage_pct', 'error']


def initialize(project):
    if not project:
        raise SystemExit('Set EE_PROJECT or pass --project with your authorized Earth Engine project ID.')
    try:
        ee.Initialize(project=project)
    except Exception:
        ee.Authenticate()
        ee.Initialize(project=project)


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, indent=2), encoding='utf-8')
    tmp.replace(path)


def grid(site, root, scale, size):
    path = root / site / 'grid.json'
    if path.exists():
        g = json.loads(path.read_text())
        if g.get('grid_mode') != ('fixed_size' if size else 'fixed_scale') or (size and g['n'] != size) or (not size and g['pixel_metres'] != scale):
            raise ValueError(f'{path}: grid differs; use a separate output directory.')
        return g
    lon, lat = DAM[site]
    pt = ee.Geometry.Point([lon, lat])
    lakes = ee.FeatureCollection('projects/sat-io/open-datasets/HydroLakes/lake_poly_v10')
    f = lakes.filterBounds(pt.buffer(15000)).map(lambda x: x.set('distance', x.geometry().distance(pt, 100))).sort('distance').first()
    geom = ee.Feature(f).geometry().getInfo()
    crs = f'EPSG:{32600 + int((lon + 180) // 6) + 1}'
    fw = Transformer.from_crs('EPSG:4326', crs, always_xy=True)
    bw = Transformer.from_crs(crs, 'EPSG:4326', always_xy=True)
    x0, y0, x1, y1 = transform(fw.transform, shape(geom)).bounds
    side = max(x1 - x0, y1 - y0) + 4000
    n = size or math.ceil(side / scale)
    s = side / n if size else scale
    side = n * s
    left, top = (x0 + x1 - side) / 2, (y0 + y1 + side) / 2
    corners = [bw.transform(x, y) for x, y in [(left, top), (left + side, top), (left + side, top - side), (left, top - side), (left, top)]]
    g = dict(n=n, crs=crs, transform=[s, 0, left, 0, -s, top], corners=corners,
             pixel_metres=s, reference=geom, grid_mode='fixed_size' if size else 'fixed_scale')
    write_json(path, g)
    return g


def pixel_coords(x, y, g):
    s, _, left, _, _, top = g['transform']
    col = (x - left) / s
    row = (top - y) / s
    return col, row


def polygon_to_mask(poly, g):
    """Rasterize a shapely Polygon/MultiPolygon into the imagery grid."""
    canvas = Image.new('L', (g['n'], g['n']), 0)
    draw = ImageDraw.Draw(canvas)

    def draw_poly(p):
        ext = [pixel_coords(x, y, g) for x, y in np.asarray(p.exterior.coords)]
        draw.polygon(ext, fill=1)
        for ring in p.interiors:
            hole = [pixel_coords(x, y, g) for x, y in np.asarray(ring.coords)]
            draw.polygon(hole, fill=0)

    if poly.geom_type == 'Polygon':
        draw_poly(poly)
    elif poly.geom_type == 'MultiPolygon':
        for p in poly.geoms:
            draw_poly(p)
    else:
        raise ValueError(f'Unsupported ROI geometry type: {poly.geom_type}')
    return np.array(canvas, dtype=bool)


def reservoir_roi_mask(site, g, buffer_metres, root, save_preview):
    """Create a buffered ROI mask around the HydroLAKES reservoir polygon."""
    preview = root / site / f'roi_mask_{int(buffer_metres)}m.png'
    if preview.exists():
        try:
            arr = np.array(Image.open(preview))
            if arr.shape == (g['n'], g['n']):
                return arr > 0
        except Exception:
            pass
    geom = shape(g['reference'])
    fw = Transformer.from_crs('EPSG:4326', g['crs'], always_xy=True)
    projected = transform(fw.transform, geom)
    buffered = projected.buffer(buffer_metres)
    mask = polygon_to_mask(buffered, g)
    if save_preview:
        preview.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray((mask.astype(np.uint8) * 255)).save(preview)
    return mask


def raw_collection(g, kind):
    region = ee.Geometry.Polygon([g['corners']], None, False)
    col = ee.ImageCollection(SOURCES[kind]).filterBounds(region)
    if kind == 'S1':
        return col.filter(ee.Filter.eq('instrumentMode', 'IW')).filter(ee.Filter.eq('orbitProperties_pass', 'DESCENDING')).filter(ee.Filter.listContains('transmitterReceiverPolarisation', 'VV'))
    return col.filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', 80))


def discover(col, kind, start, end):
    """Group adjacent slices/tiles of the same acquisition, never different passes."""
    def tag(i):
        if kind == 'S1':
            key = ee.String(i.get('platform_number')).cat('_').cat(ee.Number(i.get('orbitNumber_start')).format('%d'))
        else:
            key = ee.String(i.get('DATATAKE_IDENTIFIER'))
        return i.set('_hv_record', ee.Dictionary({'key': key, 'index': i.get('system:index'), 'ms': i.get('system:time_start')}))
    records = col.filterDate(start, end).map(tag).aggregate_array('_hv_record').getInfo()
    groups = defaultdict(list)
    for rec in records:
        groups[rec['key']].append(rec)
    result = []
    for key, members in groups.items():
        members.sort(key=lambda r: (r['ms'], r['index']))
        dt = datetime.fromtimestamp(members[0]['ms'] / 1000, tz=timezone.utc)
        result.append(dict(key=key, date=dt.date().isoformat(), timestamp=dt.isoformat(),
                           ids=[r['index'] for r in members], source_times_ms=[r['ms'] for r in members]))
    return sorted(result, key=lambda r: (r['timestamp'], r['key']))


def acquisition_image(kind, ids):
    col = ee.ImageCollection.fromImages([ee.Image(f'{SOURCES[kind]}/{i}') for i in ids])
    if kind == 'S1':
        col = col.select(BANDS[kind])
    else:
        col = col.linkCollection(ee.ImageCollection('GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED'), ['cs_cdf'])
        col = col.map(lambda i: i.select(BANDS[kind]).updateMask(i.select('cs_cdf').gte(.55)))
    im = col.sort('system:index').mosaic().select(BANDS[kind])
    valid = im.mask().reduce(ee.Reducer.min()).rename('valid').unmask(0, False)
    return im.unmask(0, False).addBands(valid).toFloat()


def download_tile(im, g, x, y, w, h):
    s, _, left, _, _, top = g['transform']
    params = dict(format='NPY', crs=g['crs'], crs_transform=[s, 0, left+x*s, 0, -s, top-y*s], dimensions=[w, h])
    for attempt in range(3):
        try:
            r = requests.get(im.getDownloadURL(params), timeout=120)
            r.raise_for_status()
            a = np.load(io.BytesIO(r.content), allow_pickle=False)
            if a.shape != (h, w):
                raise ValueError(f'Unexpected tile shape {a.shape}; expected {(h,w)}')
            return a
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def render(job, root, tile, minimum, roi_buffer_metres):
    site, kind, g, acq, roi_mask = job
    date = acq['date']
    suffix = hashlib.sha1(acq['key'].encode()).hexdigest()[:12]
    stem = f'{site}_{date}_{kind}_{suffix}'
    folder = root / site / kind / date[:4]
    paths = [folder / d / (stem + '.png') for d in ['Colorful Image', 'Processed Image', 'Valid Mask']]
    meta = folder / 'Metadata' / (stem + '.json')
    row = dict(site=site, sensor=kind, date=date, acquisition_id=acq['key'], status='ERROR')
    try:
        if meta.exists():
            previous = json.loads(meta.read_text())
            if previous.get('status') == 'PASS_COVERAGE' and all(p.exists() for p in paths):
                try:
                    for p in paths:
                        with Image.open(p) as pic:
                            if pic.size != (g['n'], g['n']):
                                raise ValueError('wrong image size')
                            pic.verify()
                    return {k: previous[k] for k in FIELDS if k in previous}
                except Exception:
                    pass
            elif previous.get('status') == 'LOW_COVERAGE' and previous.get('minimum_coverage') == minimum:
                return {k: previous[k] for k in FIELDS if k in previous}
        im = acquisition_image(kind, acq['ids'])
        n = g['n']
        rgb = np.empty((n, n, 3), dtype=np.uint8)
        mask = np.empty_like(rgb)
        valid = np.empty((n, n), dtype=np.uint8)
        for y in range(0, n, tile):
            for x in range(0, n, tile):
                h, w = min(tile, n-y), min(tile, n-x)
                a = download_tile(im, g, x, y, w, h)
                v = a['valid'] > .5
                roi = roi_mask[y:y+h, x:x+w]
                if kind == 'S1':
                    c = np.repeat(np.clip((a['VV'] + 25) / 25, 0, 1)[..., None], 3, axis=2)
                    wet = a['VV'] < -15
                else:
                    c = np.clip(np.stack([a[b] for b in BANDS[kind][:3]], axis=-1) / 3000, 0, 1) ** (1 / 1.3)
                    wet = a['B3'] > a['B11']
                # Restrict processed water detection to the buffered reservoir ROI.
                wet = wet & roi & v
                c = (c * 255).astype(np.uint8)
                c[~v] = [127, 127, 127]
                m = np.zeros_like(c)
                m[wet] = [31, 120, 255]
                m[~v] = [127, 127, 127]
                rgb[y:y+h, x:x+w], mask[y:y+h, x:x+w], valid[y:y+h, x:x+w] = c, m, v.astype(np.uint8) * 255
        coverage = float(np.count_nonzero(valid) / valid.size)
        row['coverage_pct'] = round(100 * coverage, 2)
        row['status'] = 'PASS_COVERAGE' if coverage >= minimum else 'LOW_COVERAGE'
        if row['status'] == 'PASS_COVERAGE':
            for p, arr in zip(paths, [rgb, mask, valid]):
                p.parent.mkdir(parents=True, exist_ok=True)
                tmp = p.with_suffix('.tmp')
                Image.fromarray(arr).save(tmp, format='PNG')
                tmp.replace(p)
        write_json(meta, dict(row,
                              type='original_acquisition',
                              timestamp_utc=acq['timestamp'],
                              source_scene_ids=acq['ids'],
                              source_times_ms=acq['source_times_ms'],
                              pixel_metres=g['pixel_metres'],
                              dimensions=[n, n],
                              minimum_coverage=minimum,
                              roi_buffer_metres=roi_buffer_metres,
                              filename=stem + '.png'))
    except Exception as e:
        row['status'] = 'ERROR'
        row['error'] = str(e)
    return row


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project', default=os.environ.get('EE_PROJECT'))
    p.add_argument('--output', default='Expanded_Satellite_Images')
    p.add_argument('--sites', nargs='+', choices=list(DAM), default=list(DAM))
    p.add_argument('--sensors', nargs='+', choices=['S1', 'S2'], default=['S1', 'S2'])
    p.add_argument('--start', default='2014-10-01')
    p.add_argument('--end', default='2026-01-01', help='Exclusive end date')
    p.add_argument('--scale', type=float, default=30)
    p.add_argument('--size', type=int, help='Optional fixed-size grid instead of fixed metre resolution; use a different output folder')
    p.add_argument('--tile', type=int, default=1024)
    p.add_argument('--workers', type=int, default=2)
    p.add_argument('--minimum-coverage', type=float, default=.90)
    p.add_argument('--roi-buffer-metres', type=float, default=1500,
                   help='Buffer around the HydroLAKES reservoir polygon used only for processed masks')
    p.add_argument('--no-roi-preview', action='store_true', help='Do not save site-level ROI preview PNGs')
    p.add_argument('--test', action='store_true', help='Only November 2022')
    p.add_argument('--plan', action='store_true', help='List acquisition counts without downloading')
    a = p.parse_args()
    if not (0 < a.minimum_coverage <= 1 and 0 < a.tile <= 1024 and a.workers >= 1 and a.scale > 0 and (a.size is None or a.size > 0) and a.roi_buffer_metres >= 0):
        p.error('Invalid scale, size, workers, tile size, coverage or ROI buffer')
    initialize(a.project)
    root = Path(a.output)
    root.mkdir(parents=True, exist_ok=True)
    start, end = ('2022-11-01', '2022-12-01') if a.test else (a.start, a.end)
    if start >= end:
        p.error('Start must precede exclusive end')

    roi_masks = {}
    jobs = []
    for site in a.sites:
        g = grid(site, root, a.scale, a.size)
        roi_masks[site] = reservoir_roi_mask(site, g, a.roi_buffer_metres, root, save_preview=not a.no_roi_preview)
        print(f'{site}: {g["n"]} x {g["n"]} at {g["pixel_metres"]:.2f} m | ROI buffer {a.roi_buffer_metres:.0f} m', flush=True)
        for kind in a.sensors:
            col = raw_collection(g, kind)
            for year in range(int(start[:4]), int(end[:4]) + 1):
                lo = max(start, START[kind], f'{year}-01-01')
                hi = min(end, f'{year+1}-01-01')
                if lo >= hi:
                    continue
                acquisitions = discover(col, kind, lo, hi)
                jobs.extend((site, kind, g, x, roi_masks[site]) for x in acquisitions)
                print(f'{site} {kind} {year}: {len(acquisitions)} candidate acquisitions', flush=True)
    print(f'Total candidate acquisitions: {len(jobs)} (before coverage checks)', flush=True)
    write_json(root / 'candidate_manifest.json', [dict(site=s, sensor=k, **x) for s, k, g, x, roi in jobs])
    if a.plan:
        return

    log = root / 'quality_log.csv'
    rows = {}
    if log.exists():
        with log.open(newline='', encoding='utf-8') as f:
            for r in csv.DictReader(f):
                rows[(r['site'], r['sensor'], r['acquisition_id'])] = r

    def checkpoint():
        tmp = log.with_suffix('.tmp')
        with tmp.open('w', newline='', encoding='utf-8') as f:
            w = csv.DictWriter(f, fieldnames=FIELDS)
            w.writeheader()
            w.writerows(rows.values())
        tmp.replace(log)

    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        futures = [pool.submit(render, j, root, a.tile, a.minimum_coverage, a.roi_buffer_metres) for j in jobs]
        for i, fu in enumerate(as_completed(futures), 1):
            row = fu.result()
            rows[(row['site'], row['sensor'], row['acquisition_id'])] = row
            checkpoint()
            print(f'{i}/{len(jobs)} {row}', flush=True)
    print('Finished. See quality_log.csv for accepted/rejected/failed acquisitions.', flush=True)


if __name__ == '__main__':
    main()
