"""Inspect Ireland's CSO and geoBoundaries administrative GeoJSON datasets.

Inputs: data/raw/countries/ireland/{cso,geoboundaries}/
Output: data/intermediate/countries/ireland/admin-inspection-report.txt
Usage: python scripts/countries/europe/ireland/inspect/admin.py
"""
import time
from collections import Counter, defaultdict
from pathlib import Path

import ijson
from shapely.geometry import shape
from shapely.validation import explain_validity

ROOT = Path(__file__).resolve().parents[5]
RAW = ROOT / 'data/raw/countries/ireland'
REPORT = ROOT / 'data/intermediate/countries/ireland/admin-inspection-report.txt'
FILES = [
    'cso/Dublin_Rest_of_Leinster,_Munster_Connacht_and_Ulster_(part_of).geojson',
    'cso/ie_county_26.geojson',
    'cso/ie_county_31.geojson',
    'cso/ie_lea.geojson',
    'cso/Electoral_Divisions_3409.geojson',
    'geoboundaries/geoBoundaries-IRL-ADM1.geojson',
    'geoboundaries/geoBoundaries-IRL-ADM2.geojson',
    'geoboundaries/geoBoundaries-IRL-ADM3.geojson',
]


def geometry_counts(geometry):
    if geometry.is_empty:
        return 0, 0
    if geometry.geom_type == 'Polygon':
        return 1, len(geometry.exterior.coords) + sum(len(r.coords) for r in geometry.interiors)
    if hasattr(geometry, 'geoms'):
        counts = [geometry_counts(part) for part in geometry.geoms]
        return sum(p for p, c in counts), sum(c for p, c in counts)
    return 0, len(geometry.coords)


def inspect(path, write):
    write('\n' + '=' * 80)
    write(str(path.relative_to(ROOT)))
    write(f'Size: {path.stat().st_size:,} bytes')
    fields = defaultdict(Counter)
    values = defaultdict(Counter)
    samples = []
    records = []
    ids = Counter()
    types = Counter()
    invalid = []
    bounds = [float('inf'), float('inf'), -float('inf'), -float('inf')]
    count = polygons = coordinates = empty = invalid_count = 0
    with path.open('rb') as file:
        for feature in ijson.items(file, 'features.item', use_float=True):
            count += 1
            props = feature.get('properties') or {}
            records.append(props)
            if len(samples) < 3:
                samples.append(props)
            if feature.get('id') is not None:
                ids[str(feature['id'])] += 1
            for key, value in props.items():
                fields[key][type(value).__name__] += 1
                values[key][repr(value)] += 1
            raw = feature.get('geometry')
            if raw is None:
                empty += 1
                continue
            geom = shape(raw)
            types[geom.geom_type] += 1
            if geom.is_empty:
                empty += 1
                continue
            if not geom.is_valid:
                invalid_count += 1
                if len(invalid) < 10:
                    invalid.append((count, explain_validity(geom)))
            p, c = geometry_counts(geom)
            polygons += p
            coordinates += c
            x1, y1, x2, y2 = geom.bounds
            bounds = [min(bounds[0], x1), min(bounds[1], y1), max(bounds[2], x2), max(bounds[3], y2)]
    write(f'Features: {count:,}')
    write(f'Geometry types: {dict(types)}')
    write(f'Polygons: {polygons:,}; coordinates: {coordinates:,}')
    write(f'Empty/null: {empty}; invalid: {invalid_count}')
    write(f'Invalid examples: {invalid}')
    write(f'Bounds (raw CRS): {bounds if count > empty else None}')
    write(f'Top-level IDs: {sum(ids.values())}; distinct: {len(ids)}')
    write('\nPROPERTIES')
    for key in sorted(fields):
        counter = values[key]
        write(f'{key}: types={dict(fields[key])}, missing={count-sum(fields[key].values())}, distinct={len(counter)}')
        write(f'  Examples: {counter.most_common(5)}')
        if any(token in key.lower() for token in ('name', 'label', 'county', 'province', 'district', 'lea', 'authority', 'code', 'id')):
            duplicates = [(v, n) for v, n in counter.most_common() if n > 1 and v not in ('None', "''")]
            write(f'  Repeated values: {len(duplicates)}; examples: {duplicates[:15]}')
    write('\nSAMPLE PROPERTIES')
    for sample in samples:
        write(repr(sample))
    if count <= 200:
        write('\nALL FEATURE PROPERTIES')
        for index, props in enumerate(records, 1):
            write(f'{index}: {props!r}')
    return values


def compare(left, right, write):
    write('\nPOTENTIAL NAME / IDENTIFIER MATCHES')
    for a, av in left.items():
        if len(av) < 2:
            continue
        for b, bv in right.items():
            if len(bv) < 2:
                continue
            aset = {v.casefold() for v in av if v not in ('None', "''")}
            bset = {v.casefold() for v in bv if v not in ('None', "''")}
            common = aset & bset
            if len(common) < 2 or len(common) / min(len(aset), len(bset)) < .5:
                continue
            write(f'{a} vs {b}: {len(common)} shared; {len(aset-bset)} CSO-only; {len(bset-aset)} geoBoundaries-only')
            write(f'  CSO-only examples: {sorted(aset-bset)[:30]}')
            write(f'  geoBoundaries-only examples: {sorted(bset-aset)[:30]}')


def main():
    start = time.perf_counter()
    for name in FILES:
        if not (RAW / name).is_file():
            raise FileNotFoundError(RAW / name)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    with REPORT.open('w', encoding='utf-8') as file:
        def write(line=''):
            file.write(line + '\n')
        write('IRELAND ADMINISTRATIVE DATA INSPECTION')
        results = []
        for name in FILES:
            print(f'Inspecting {name}...', flush=True)
            results.append(inspect(RAW / name, write))
        write('\nCOUNTY DATASET COMPARISON')
        compare(results[1], results[5], write)
        write('\nLEA DATASET COMPARISON')
        compare(results[3], results[7], write)
        write(f'\nElapsed: {time.perf_counter()-start:.2f} seconds')
    print(f'Report: {REPORT.relative_to(ROOT)}')


if __name__ == '__main__':
    main()