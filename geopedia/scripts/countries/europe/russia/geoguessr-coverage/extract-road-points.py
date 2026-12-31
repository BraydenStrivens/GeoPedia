"""
Extract road sample points for Russia's GeoGuessr coverage checks.

Reads the Geofabrik extract, keeps the drivable roads (motorway down to
residential, plus tracks: much of Russia's rural coverage runs on dirt tracks;
service roads and paths are left out, since Google rarely drives them), and thins each road to points roughly SPACING_M apart.
Each point keeps its road class, so the coverage checks can try major roads
first.

These points are only candidate locations: whether a point has Street View
coverage is asked of Google by geojson-coverage.py and town-coverage.py.
Re-run this only when the extract changes; the filtered roads are reused
while they are newer than the extract.

Inputs:
    data/raw/countries/russia/osm/russia-261216.osm.pbf

Outputs:
    data/intermediate/countries/russia/geoguessr/roads.osm.pbf  (filtered roads)
    data/intermediate/countries/russia/geoguessr/road-points.npz

Usage (without -I: osmium is in the user site-packages):
    python scripts/countries/europe/russia/geoguessr-coverage/extract-road-points.py
"""

import math
import os
import sys
import time

from collections import Counter
from pathlib import Path

import numpy as np
import osmium


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = ROOT / "data/raw/countries/russia/osm/russia-261216.osm.pbf"
OUTPUT_DIR = ROOT / "data/intermediate/countries/russia/geoguessr"
FILTERED_PATH = OUTPUT_DIR / "roads.osm.pbf"
OUTPUT_PATH = OUTPUT_DIR / "road-points.npz"

SPACING_M = 500  # Russia: wider than usual to keep the point count manageable

# Lower class = tried first. Links share the class of their road.
ROAD_CLASSES = {
    "motorway": 0,
    "trunk": 0,
    "primary": 1,
    "secondary": 2,
    "tertiary": 3,
    "unclassified": 4,
    "residential": 4,
    "living_street": 4,
    "track": 5,
}

CLASS_LABELS = {
    0: "motorway / trunk",
    1: "primary",
    2: "secondary",
    3: "tertiary",
    4: "unclassified / residential",
    5: "track",
}

EARTH_RADIUS_M = 6_371_000


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def relative(path):
    # libosmium cannot open non-ASCII absolute paths on Windows.
    return os.path.relpath(path)


def road_class(tags):
    highway = tags.get("highway")

    if highway is None:
        return None

    return ROAD_CLASSES.get(highway.removesuffix("_link"))


def filter_roads(input_path, filtered_path):
    print_heading("PASS 1: FILTERING ROADS")

    started = time.perf_counter()
    counts = Counter()

    with osmium.BackReferenceWriter(relative(filtered_path), ref_src=relative(input_path), overwrite=True) as writer:
        for way in osmium.FileProcessor(relative(input_path), osmium.osm.WAY):
            cls = road_class(way.tags)

            if cls is None:
                continue

            counts[cls] += 1
            writer.add_way(way)

    for cls, count in sorted(counts.items()):
        print(f"  {CLASS_LABELS[cls]:28} {count:>10,} ways")

    print(f"Filtered file: {filtered_path.stat().st_size / 1e6:,.1f} MB")
    print(f"Elapsed: {time.perf_counter() - started:,.1f} s")


def distance_m(lon1, lat1, lon2, lat2):
    # Equirectangular approximation: accurate enough at sampling scale.
    x = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2))
    y = math.radians(lat2 - lat1)

    return EARTH_RADIUS_M * math.hypot(x, y)


def sample_points(filtered_path):
    print_heading("PASS 2: SAMPLING POINTS")

    started = time.perf_counter()

    lons, lats, classes = [], [], []
    length_m = Counter()

    processor = (
        osmium.FileProcessor(relative(filtered_path))
        .with_locations()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.WAY))
    )

    for way in processor:
        cls = road_class(way.tags)

        if cls is None:
            continue

        nodes = [(node.lon, node.lat) for node in way.nodes if node.location.valid()]

        if not nodes:
            continue

        # Keep the first vertex, then every vertex at least SPACING_M on from
        # the last kept one.
        kept_lon, kept_lat = nodes[0]
        lons.append(kept_lon)
        lats.append(kept_lat)
        classes.append(cls)

        previous = nodes[0]
        since_kept = 0.0

        for lon, lat in nodes[1:]:
            step = distance_m(previous[0], previous[1], lon, lat)
            length_m[cls] += step
            since_kept += step
            previous = (lon, lat)

            if since_kept >= SPACING_M:
                lons.append(lon)
                lats.append(lat)
                classes.append(cls)
                since_kept = 0.0

    lons = np.array(lons)
    lats = np.array(lats)
    classes = np.array(classes, dtype=np.int8)

    # Roads meeting at a junction share a vertex: keep one point per spot,
    # with the best class.
    order = np.argsort(classes, kind="stable")
    keys = np.round((lons[order] + 180) * 1e5).astype(np.int64) * 10**8 + np.round(
        (lats[order] + 90) * 1e5
    ).astype(np.int64)
    _, first = np.unique(keys, return_index=True)
    keep = np.sort(order[first])

    print(f"Points before de-duplication: {len(lons):,}")
    print(f"Points: {len(keep):,}")
    print(f"Elapsed: {time.perf_counter() - started:,.1f} s")

    return lons[keep], lats[keep], classes[keep], length_m


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print_heading("RUSSIA GEOGUESSR ROAD POINTS")
    print(f"Input: {INPUT_PATH.relative_to(ROOT)}")

    if FILTERED_PATH.exists() and FILTERED_PATH.stat().st_mtime > INPUT_PATH.stat().st_mtime:
        print(f"\nReusing filtered roads: {FILTERED_PATH.relative_to(ROOT)}")
    else:
        filter_roads(INPUT_PATH, FILTERED_PATH)

    lons, lats, classes, length_m = sample_points(FILTERED_PATH)

    if len(lons) == 0:
        raise ValueError("No road points extracted.")

    np.savez_compressed(OUTPUT_PATH, lon=lons, lat=lats, cls=classes)

    print_heading("PROCESSING SUMMARY")

    counts = Counter(classes.tolist())

    for cls, label in CLASS_LABELS.items():
        print(f"  {label:28} {length_m[cls] / 1000:>10,.0f} km  {counts[cls]:>10,} points")

    print(f"Spacing: about {SPACING_M} m along each road")
    print(f"Wrote {OUTPUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
