"""
Extract Kyrgyzstan's administrative boundaries from the OSM PBF.

OSM admin levels in Kyrgyzstan:
    2: Country (kept for the national outline)
    4: Regions (облустар) and the cities of Bishkek and Osh
    5-8: Districts (райондор) and lower units, depending on how they are mapped

Pass 1 copies the boundary=administrative relations of these levels, with
the ways and nodes they use, into a small PBF. Pass 2 assembles their
polygons and writes one GeoJSON per level with all of their tags except
boundary and type. Nothing is filtered by country here: boundaries of
neighbouring countries that reach into the extract are removed by the
inspect and process scripts.

Geofabrik's Kyrgyzstan extract leaves out way 1463718683, a 12-node
stretch of the Kazakhstan border used by Talas Region and the country.
Without it neither polygon closes, so a repair pass copies the missing
member ways of REPAIRED_RELATIONS, with their nodes, from the Kazakhstan
extract into the filtered PBF.

Inputs:
    data/raw/countries/kyrgyzstan/osm/kyrgyzstan-261227.osm.pbf
    data/raw/countries/kazakhstan/osm/kazakhstan-261222.osm.pbf

Outputs:
    data/intermediate/countries/kyrgyzstan/admin/
        admin-boundaries.osm.pbf
        osm-admin-level-2.geojson
        osm-admin-level-4.geojson
        osm-admin-level-5.geojson
        osm-admin-level-6.geojson
        osm-admin-level-7.geojson
        osm-admin-level-8.geojson

Usage (without -I: osmium is in the user site-packages):
    python scripts/countries/asia/kyrgyzstan/process/extract-osm-admin.py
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

INPUT_PATH = ROOT / "data/raw/countries/kyrgyzstan/osm/kyrgyzstan-261227.osm.pbf"

OUTPUT_DIR = ROOT / "data/intermediate/countries/kyrgyzstan/admin"

FILTERED_PATH = OUTPUT_DIR / "admin-boundaries.osm.pbf"

# Neighbouring extract that holds the border ways missing from INPUT_PATH.
SUPPLEMENT_PATH = ROOT / "data/raw/countries/kazakhstan/osm/kazakhstan-261222.osm.pbf"

# Relations whose missing member ways are copied from SUPPLEMENT_PATH.
REPAIRED_RELATIONS = {
    178009: "Kyrgyzstan",
    178023: "Talas Region",
}

EXPECTED_SUPPLEMENTED_WAYS = {1463718683}

ADMIN_LEVELS = ("4", "5", "6", "7", "8")

COUNTRY_ISO = "KG"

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


def tags_of(obj):
    return {tag.k: tag.v for tag in obj.tags}


def repair_relations():
    print_heading("PASS 1B: REPAIRING RELATIONS")

    started = time.perf_counter()

    nodes = {}
    ways = {}
    relations = {}

    # Objects are copied out, as osmium invalidates them after each step.
    for obj in osmium.FileProcessor(relative(FILTERED_PATH)):
        if obj.is_node():
            nodes[obj.id] = osmium.osm.mutable.Node(
                id=obj.id,
                location=(obj.location.lon, obj.location.lat),
                tags=tags_of(obj),
            )
        elif obj.is_way():
            ways[obj.id] = osmium.osm.mutable.Way(
                id=obj.id,
                nodes=[node.ref for node in obj.nodes],
                tags=tags_of(obj),
            )
        else:
            relations[obj.id] = osmium.osm.mutable.Relation(
                id=obj.id,
                members=[(member.type, member.ref, member.role) for member in obj.members],
                tags=tags_of(obj),
            )

    missing = {
        ref
        for relation_id in REPAIRED_RELATIONS
        for member_type, ref, _ in relations[relation_id].members
        if member_type == "w" and ref not in ways
    }

    print(f"Missing member ways: {sorted(missing)}")

    if missing != EXPECTED_SUPPLEMENTED_WAYS:
        raise ValueError(f"Expected missing ways {EXPECTED_SUPPLEMENTED_WAYS}, found {missing}.")

    for way in osmium.FileProcessor(relative(SUPPLEMENT_PATH), osmium.osm.WAY):
        if way.id in missing:
            ways[way.id] = osmium.osm.mutable.Way(
                id=way.id,
                nodes=[node.ref for node in way.nodes],
                tags=tags_of(way),
            )

    if not missing <= set(ways):
        raise ValueError(f"Ways not in the supplement: {missing - set(ways)}")

    needed = {ref for way_id in missing for ref in ways[way_id].nodes} - set(nodes)

    for node in osmium.FileProcessor(relative(SUPPLEMENT_PATH), osmium.osm.NODE):
        if node.id in needed:
            nodes[node.id] = osmium.osm.mutable.Node(
                id=node.id,
                location=(node.location.lon, node.location.lat),
                tags=tags_of(node),
            )

    if not needed <= set(nodes):
        raise ValueError(f"Nodes not in the supplement: {needed - set(nodes)}")

    with osmium.SimpleWriter(relative(FILTERED_PATH), overwrite=True) as writer:
        for node_id in sorted(nodes):
            writer.add_node(nodes[node_id])

        for way_id in sorted(ways):
            writer.add_way(ways[way_id])

        for relation_id in sorted(relations):
            writer.add_relation(relations[relation_id])

    for way_id in sorted(missing):
        print(f"  Copied way {way_id} ({len(ways[way_id].nodes)} nodes) from {SUPPLEMENT_PATH.name}")

    print(f"Added {len(needed)} nodes")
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
    repair_relations()
    build_polygons()

    print_heading("PROCESSING SUMMARY")
    print(f"Total elapsed: {time.perf_counter() - started:,.1f} s")


if __name__ == "__main__":
    main()
