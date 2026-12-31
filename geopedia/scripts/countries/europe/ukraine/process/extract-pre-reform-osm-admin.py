"""
Extract Ukraine's administrative boundaries as OpenStreetMap had them
before the July 2020 raion reform, from the Geofabrik full-history file.

OSM admin levels in Ukraine in 2020:
    2: Country (kept for the national outline)
    4: Oblasts, Crimea, Kyiv and Sevastopol
    5-6: The 490 old raions and the cities of oblast significance

Each object's version that was current at SNAPSHOT is used, in three
passes over the history file (an object is dropped if that version was a
deletion):
    1. Relations: boundary=administrative relations of these levels.
    2. Ways: the member ways of those relations.
    3. Nodes: the nodes of those ways.
The snapshot objects are written to a small PBF, and their polygons are
assembled into one GeoJSON per level, with all of their tags except
boundary and type.

Input:
    data/raw/countries/ukraine/osm/ukraine-internal.osh.pbf

Outputs:
    data/intermediate/countries/ukraine/admin/pre-reform/
        admin-boundaries.osm.pbf
        osm-admin-level-2.geojson ... osm-admin-level-8.geojson

Usage (without -I: osmium is in the user site-packages):
    python scripts/countries/europe/ukraine/process/extract-pre-reform-osm-admin.py
"""

import json
import os
import sys
import time

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import osmium
import shapely


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = ROOT / "data/raw/countries/ukraine/osm/ukraine-internal.osh.pbf"

OUTPUT_DIR = ROOT / "data/intermediate/countries/ukraine/admin/pre-reform"

FILTERED_PATH = OUTPUT_DIR / "admin-boundaries.osm.pbf"

# Two weeks before parliament adopted the new raions (17 July 2020).
SNAPSHOT = datetime(2020, 7, 1, tzinfo=timezone.utc)

ADMIN_LEVELS = ("4", "5", "6", "7", "8")

COUNTRY_ISO = "UA"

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


def tags_of(obj):
    return {tag.k: tag.v for tag in obj.tags}


def snapshot_versions(entity, wanted=None, keep=None):
    """Yield the version of each object current at SNAPSHOT.

    History files hold every version of an object in a row, sorted by id
    and version, so the last version not newer than SNAPSHOT is kept.
    Only versions passing keep are copied; others count as absent.
    """
    current = None
    current_id = None

    for obj in osmium.FileProcessor(relative(INPUT_PATH), entity):
        if wanted is not None and obj.id not in wanted:
            continue

        if obj.id != current_id:
            if current is not None:
                yield current

            current = None
            current_id = obj.id

        if obj.timestamp <= SNAPSHOT:
            current = copy(obj) if obj.visible and (keep is None or keep(obj)) else None

    if current is not None:
        yield current


def copy(obj):
    # Objects are copied out, as osmium invalidates them after each step.
    if obj.is_node():
        return osmium.osm.mutable.Node(
            id=obj.id,
            location=(obj.location.lon, obj.location.lat),
            tags=tags_of(obj),
        )

    if obj.is_way():
        return osmium.osm.mutable.Way(
            id=obj.id,
            nodes=[node.ref for node in obj.nodes],
            tags=tags_of(obj),
        )

    return osmium.osm.mutable.Relation(
        id=obj.id,
        members=[(member.type, member.ref, member.role) for member in obj.members],
        tags=tags_of(obj),
    )


def is_wanted_relation(relation):
    tags = relation.tags

    if tags.get("boundary") != "administrative":
        return False

    level = tags.get("admin_level")

    return level in ADMIN_LEVELS or (level == "2" and tags.get("ISO3166-1") == COUNTRY_ISO)


def build_snapshot():
    print_heading(f"PASS 1: SNAPSHOT AT {SNAPSHOT:%Y-%m-%d}")

    started = time.perf_counter()

    relations = {
        relation.id: relation
        for relation in snapshot_versions(osmium.osm.RELATION, keep=is_wanted_relation)
    }

    counts = Counter(relation.tags["admin_level"] for relation in relations.values())

    for level, count in sorted(counts.items()):
        print(f"  admin_level {level}: {count:,} relations")

    way_ids = {
        ref
        for relation in relations.values()
        for member_type, ref, _ in relation.members
        if member_type == "w"
    }

    print(f"Relations: {len(relations):,} ({time.perf_counter() - started:,.0f} s)")

    ways = {way.id: way for way in snapshot_versions(osmium.osm.WAY, way_ids)}

    node_ids = {ref for way in ways.values() for ref in way.nodes}

    print(f"Ways: {len(ways):,} of {len(way_ids):,} members ({time.perf_counter() - started:,.0f} s)")

    nodes = {node.id: node for node in snapshot_versions(osmium.osm.NODE, node_ids)}

    print(f"Nodes: {len(nodes):,} of {len(node_ids):,} ({time.perf_counter() - started:,.0f} s)")

    with osmium.SimpleWriter(relative(FILTERED_PATH), overwrite=True) as writer:
        for node_id in sorted(nodes):
            writer.add_node(nodes[node_id])

        for way_id in sorted(ways):
            writer.add_way(ways[way_id])

        for relation_id in sorted(relations):
            writer.add_relation(relations[relation_id])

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

    build_snapshot()
    build_polygons()

    print_heading("PROCESSING SUMMARY")
    print(f"Snapshot: {SNAPSHOT:%Y-%m-%d}")
    print(f"Total elapsed: {time.perf_counter() - started:,.1f} s")


if __name__ == "__main__":
    main()
