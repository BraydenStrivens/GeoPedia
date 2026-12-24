"""
Extract Kazakhstan's administrative boundaries from the OSM PBF.

OSM admin levels in Kazakhstan:
    2: Country (kept for the national outline)
    4: Regions (oblystar) and cities of republican significance
    5: Districts of the republican cities, where mapped
    6: Districts (audandar) and cities of regional significance

Pass 1 copies the boundary=administrative relations of these levels, with
the ways and nodes they use, into a small PBF. Pass 2 assembles their
polygons and writes one GeoJSON per level with all of their tags except
boundary and type. Nothing is filtered by country here: boundaries of
neighbouring countries that reach into the extract are removed by the
inspect and process scripts.

Inputs:
    data/raw/countries/kazakhstan/osm/kazakhstan-261222.osm.pbf

Outputs:
    data/intermediate/countries/kazakhstan/admin/
        admin-boundaries.osm.pbf
        osm-admin-level-2.geojson
        osm-admin-level-4.geojson
        osm-admin-level-5.geojson
        osm-admin-level-6.geojson

Usage (without -I: osmium is in the user site-packages):
    python scripts/countries/asia/kazakhstan/process/extract-osm-admin.py
"""

import json
import os
import sys
import time

from collections import Counter
from pathlib import Path

import osmium
import shapely


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = ROOT / "data/raw/countries/kazakhstan/osm/kazakhstan-261222.osm.pbf"

OUTPUT_DIR = ROOT / "data/intermediate/countries/kazakhstan/admin"

FILTERED_PATH = OUTPUT_DIR / "admin-boundaries.osm.pbf"

ADMIN_LEVELS = ("4", "5", "6")

COUNTRY_ISO = "KZ"

# Tags that describe the relation itself rather than the unit.
DROPPED_TAGS = {"boundary", "type"}


def print_heading(title):
    print()
    print("=" * 70)
    print(title)
    print("=" * 70)


def relative(path):
    # libosmium cannot open non-ASCII absolute paths on Windows.
    return os.path.relpath(path)


def filter_relations():
    print_heading("PASS 1: FILTERING ADMIN RELATIONS")

    started = time.perf_counter()

    counts = Counter()

    with osmium.BackReferenceWriter(
        relative(FILTERED_PATH),
        ref_src=relative(INPUT_PATH),
        overwrite=True,
    ) as writer:
        processor = osmium.FileProcessor(relative(INPUT_PATH), osmium.osm.RELATION)

        for relation in processor:
            tags = relation.tags

            if tags.get("boundary") != "administrative":
                continue

            level = tags.get("admin_level")

            if level not in ADMIN_LEVELS and not (
                level == "2" and tags.get("ISO3166-1") == COUNTRY_ISO
            ):
                continue

            counts[level] += 1
            writer.add_relation(relation)

    for level, count in sorted(counts.items()):
        print(f"  admin_level {level}: {count:,} relations")

    print(f"Filtered file: {FILTERED_PATH.stat().st_size / 1e6:,.1f} MB")
    print(f"Elapsed: {time.perf_counter() - started:,.1f} s")


def build_polygons():
    print_heading("PASS 2: ASSEMBLING POLYGONS")

    started = time.perf_counter()

    factory = osmium.geom.WKBFactory()

    features = {level: [] for level in ("2", *ADMIN_LEVELS)}
    failures = Counter()

    processor = (
        osmium.FileProcessor(relative(FILTERED_PATH))
        .with_locations()
        .with_areas()
        .with_filter(osmium.filter.EntityFilter(osmium.osm.AREA))
    )

    for area in processor:
        if area.from_way():
            continue

        tags = area.tags
        level = tags.get("admin_level")

        if level not in features or tags.get("boundary") != "administrative":
            continue

        try:
            geometry = shapely.from_wkb(factory.create_multipolygon(area))
        except RuntimeError:
            failures[level] += 1
            continue

        if not geometry.is_valid:
            geometry = shapely.make_valid(geometry)

        features[level].append({
            "type": "Feature",
            "id": area.orig_id(),
            "properties": {
                "osm_id": area.orig_id(),
                **{tag.k: tag.v for tag in tags if tag.k not in DROPPED_TAGS},
            },
            "geometry": shapely.geometry.mapping(geometry),
        })

    for level, items in features.items():
        path = OUTPUT_DIR / f"osm-admin-level-{level}.geojson"

        path.write_text(
            json.dumps(
                {"type": "FeatureCollection", "features": items},
                ensure_ascii=False,
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )

        print(
            f"  admin_level {level}: {len(items):,} polygons "
            f"({failures[level]} failed) -> {path.name} "
            f"({path.stat().st_size / 1e6:,.1f} MB)"
        )

    print(f"Elapsed: {time.perf_counter() - started:,.1f} s")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    if not INPUT_PATH.is_file():
        raise FileNotFoundError(INPUT_PATH)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    started = time.perf_counter()

    filter_relations()
    build_polygons()

    print_heading("PROCESSING SUMMARY")
    print(f"Total elapsed: {time.perf_counter() - started:,.1f} s")


if __name__ == "__main__":
    main()
