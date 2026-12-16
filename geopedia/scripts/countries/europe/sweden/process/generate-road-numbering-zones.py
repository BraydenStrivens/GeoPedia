"""
Build Sweden's road numbering zones from the selected district candidates.

Selected candidates (inspect/road-zone-candidates.py):
    national: S3, sigma 40 km (2-digit national roads)
    regional: S2, sigma 20 km (3-digit primary county roads)

Steps:
    1. Read each district's zone from the selected candidate. Gotland has no
       national roads, so its districts are left out of the national zones.
    2. Clean fragments: a zone component that is not the zone's main one
       (most road length of its own zone, then largest area) and carries
       less than MAX_FRAGMENT_ROAD_KM of its own roads moves to the
       neighbouring zone it shares the longest border with, counting only
       neighbours that are not fragments themselves. All moves of a pass are
       applied together, and passes repeat until nothing moves.
       Components without a land neighbour (islands) are kept.
    3. Dissolve districts into zones, which keeps the admin borders and
       coastline exactly.

Inputs:
    data/intermediate/countries/sweden/road-numbering/
        road-zone-candidates.csv
        district-road-km.csv

    public/data/countries/sweden/geojson/
        districts.geojson

Outputs:
    public/data/countries/sweden/geojson/
        national-road-zones.geojson
        regional-road-zones.geojson

    data/intermediate/countries/sweden/road-numbering/
        district-road-zones.csv
        previews/national-road-zones.png
        previews/regional-road-zones.png

Usage:
    python scripts/countries/europe/sweden/process/generate-road-numbering-zones.py
"""

import csv
import importlib.util
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.patches import PathPatch
from matplotlib.path import Path as MplPath
import numpy as np
import shapely
from shapely.geometry import mapping, shape
from shapely.ops import transform
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/sweden/road-numbering"

CANDIDATES_PATH = DATA_DIR / "road-zone-candidates.csv"
ROAD_KM_PATH = DATA_DIR / "district-road-km.csv"
ASSIGNMENT_PATH = DATA_DIR / "district-road-zones.csv"

DISTRICTS_PATH = ROOT / "public/data/countries/sweden/geojson/districts.geojson"

OUTPUT_DIR = ROOT / "public/data/countries/sweden/geojson"
PREVIEW_DIR = DATA_DIR / "previews"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SCRIPTS_DIR = Path(__file__).resolve().parents[1]

distribution = load_module("road_distribution", SCRIPTS_DIR / "inspect/road-distribution.py")

TO_METRIC = distribution.TO_METRIC

DISTRICT_COUNT = 2523

SELECTED_CANDIDATES = {
    "national": "S3",
    "regional": "S2",
}

EXCLUDED_COUNTIES = {
    "national": {"Gotlands län"},
    "regional": set(),
}

MAX_FRAGMENT_ROAD_KM = 10.0

MAX_CLEANING_PASSES = 50

DATASETS = {
    "national": {
        "filename": "national-road-zones.geojson",
        "title": "National road zones (riksvägar)",
        "excluded_districts": 92,
        "expected_reassigned": 1,
        "min_agreement": 75.0,
    },
    "regional": {
        "filename": "regional-road-zones.geojson",
        "title": "Regional road zones (primära länsvägar)",
        "excluded_districts": 0,
        "expected_reassigned": 2,
        "min_agreement": 92.0,
    },
}


def print_heading(title):
    distribution.print_heading(title)


def zone_sort_key(zone):
    return int(zone.split("-")[0])


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def load_districts():
    data = json.loads(DISTRICTS_PATH.read_text(encoding="utf-8"))

    districts = []

    for feature in data["features"]:
        geometry = shape(feature["geometry"])

        districts.append({
            "name": feature["properties"]["name"],
            "county": feature["properties"]["county"],
            "geometry": geometry,
            "metric": transform(TO_METRIC.transform, geometry),
        })

    if len(districts) != DISTRICT_COUNT:
        raise ValueError(f"Expected {DISTRICT_COUNT} districts, found {len(districts)}.")

    print(f"Districts: {len(districts):,}")

    return districts


def load_candidates(districts):
    with CANDIDATES_PATH.open(encoding="utf-8", newline="") as file:
        rows = {row["district"]: row for row in csv.DictReader(file)}

    if len(rows) != len(districts):
        raise ValueError("Candidate file does not match the districts.")

    for district in districts:
        row = rows[district["name"]]
        district["candidates"] = {
            zone_set: row[f"{zone_set}_{candidate}"]
            for zone_set, candidate in SELECTED_CANDIDATES.items()
        }


def load_road_km(districts):
    index = {district["name"]: district for district in districts}

    for district in districts:
        district["road_km"] = defaultdict(float)

    with ROAD_KM_PATH.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            index[row["district"]]["road_km"][(row["zone_set"], row["zone"])] += float(row["km"])


def build_adjacency(districts):
    tree = STRtree([district["metric"] for district in districts])

    adjacency = defaultdict(dict)

    for index, district in enumerate(districts):
        for other in tree.query(district["metric"], predicate="intersects"):
            other = int(other)

            if other <= index:
                continue

            length = district["metric"].boundary.intersection(
                districts[other]["metric"].boundary
            ).length

            if length > 0:
                adjacency[index][other] = length
                adjacency[other][index] = length

    return adjacency


# ---------------------------------------------------------------------------
# Cleaning
# ---------------------------------------------------------------------------

def components(zones, adjacency):
    """Connected groups of districts with the same zone (None is skipped)."""
    seen = set()
    groups = defaultdict(list)

    for start, zone in enumerate(zones):
        if start in seen or zone is None:
            continue

        stack = [start]
        members = []
        seen.add(start)

        while stack:
            index = stack.pop()
            members.append(index)

            for neighbor in adjacency[index]:
                if neighbor not in seen and zones[neighbor] == zone:
                    seen.add(neighbor)
                    stack.append(neighbor)

        groups[zone].append(members)

    return groups


def own_road_km(members, zone_set, zone, districts):
    return sum(districts[index]["road_km"][(zone_set, zone)] for index in members)


def clean_fragments(zone_set, zones, districts, adjacency):
    print_heading(f"CLEANING FRAGMENTS: {zone_set.upper()}")

    reassigned = 0
    passes = 0

    while True:
        passes += 1

        if passes > MAX_CLEANING_PASSES:
            raise ValueError(f"{zone_set}: Fragment cleaning did not settle.")

        fragments = []

        for zone, groups in components(zones, adjacency).items():
            if len(groups) < 2:
                continue

            main = max(
                groups,
                key=lambda members: (
                    own_road_km(members, zone_set, zone, districts),
                    sum(districts[index]["metric"].area for index in members),
                ),
            )

            for members in groups:
                if members is main:
                    continue

                if own_road_km(members, zone_set, zone, districts) >= MAX_FRAGMENT_ROAD_KM:
                    continue

                fragments.append((zone, members))

        # Fragments only merge into neighbours that stay put this pass, so two
        # bordering fragments can't swap zones back and forth.
        moving = {index for _, members in fragments for index in members}
        moves = []

        for zone, members in fragments:
            borders = Counter()

            for index in members:
                for neighbor, length in adjacency[index].items():
                    if neighbor in moving or zones[neighbor] in (zone, None):
                        continue

                    borders[zones[neighbor]] += length

            if borders:
                moves.append((members, borders.most_common(1)[0][0]))

        if not moves:
            break

        for members, target in moves:
            for index in members:
                zones[index] = target

            reassigned += len(members)

    print(f"Passes: {passes}")
    print(f"Reassigned districts: {reassigned}")

    print("\nZones with several parts (own road km, km² per part):")

    for zone, groups in sorted(components(zones, adjacency).items(), key=lambda item: zone_sort_key(item[0])):
        if len(groups) < 2:
            continue

        parts = sorted(
            groups,
            key=lambda members: own_road_km(members, zone_set, zone, districts),
            reverse=True,
        )
        description = ", ".join(
            f"{own_road_km(members, zone_set, zone, districts):.0f} km / "
            f"{sum(districts[index]['metric'].area for index in members) / 1e6:,.0f} km² "
            f"({districts[members[0]]['name']})"
            for members in parts
        )
        print(f"  {zone}: {description}")

    expected = DATASETS[zone_set]["expected_reassigned"]

    if expected is not None and reassigned != expected:
        raise ValueError(f"{zone_set}: Expected {expected} reassigned districts, found {reassigned}.")

    return reassigned


def road_agreement(zone_set, zones, districts):
    total = 0.0
    agreeing = 0.0

    for district, zone in zip(districts, zones):
        for (road_set, road_zone), km in district["road_km"].items():
            if road_set != zone_set:
                continue

            total += km

            if road_zone == zone:
                agreeing += km

    agreement = agreeing / total * 100
    minimum = DATASETS[zone_set]["min_agreement"]

    print(f"Road length inside its own zone: {agreement:.2f}%")

    if agreement < minimum:
        raise ValueError(f"{zone_set}: Agreement {agreement:.2f}% is below {minimum}%.")

    return agreement


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def dissolve(zones, districts):
    groups = defaultdict(list)

    for district, zone in zip(districts, zones):
        if zone is not None:
            groups[zone].append(district["geometry"])

    return {
        zone: shapely.coverage_union_all(np.array(groups[zone], dtype=object))
        for zone in sorted(groups, key=zone_sort_key)
    }


def create_features(zone_set, dissolved):
    expected = distribution.zone_labels(zone_set)

    if list(dissolved) != expected:
        raise ValueError(f"{zone_set}: Expected zones {expected}, found {list(dissolved)}.")

    features = []

    for zone, geometry in dissolved.items():
        if geometry.geom_type not in ("Polygon", "MultiPolygon") or not geometry.is_valid:
            raise ValueError(f"{zone}: Invalid zone geometry.")

        if geometry.is_empty or geometry.area <= 0:
            raise ValueError(f"{zone}: Empty zone geometry.")

        features.append({
            "type": "Feature",
            "id": zone,
            "properties": {"zone": zone},
            "geometry": mapping(geometry),
        })

    for feature in features:
        if feature["id"] != feature["properties"]["zone"]:
            raise ValueError(f"{feature['id']}: Feature ID does not match zone.")

    valid = shapely.coverage_is_valid(
        np.array([shape(feature["geometry"]) for feature in features], dtype=object)
    )

    if not valid:
        raise ValueError(f"{zone_set}: Invalid coverage.")

    return features


def write_geojson(features, filename):
    path = OUTPUT_DIR / filename

    path.write_text(
        json.dumps(
            {"type": "FeatureCollection", "features": features},
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    coordinates = sum(
        int(shapely.get_num_coordinates(shape(feature["geometry"])))
        for feature in features
    )

    print(f"\nExported: {path.name}")
    print(f"  Features: {len(features)}")
    print(f"  Coordinates: {coordinates:,}")
    print(f"  File size: {path.stat().st_size / 1_000_000:.4f} MB")


def write_assignments(districts, results):
    with ASSIGNMENT_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["district", *(f"{zone_set}_zone" for zone_set in results)])

        order = sorted(range(len(districts)), key=lambda index: districts[index]["name"].casefold())

        for index in order:
            writer.writerow([
                districts[index]["name"],
                *(results[zone_set][index] or "" for zone_set in results),
            ])

    print(f"Assignments: {ASSIGNMENT_PATH.relative_to(ROOT)}")


def polygon_patch(polygon, color):
    """Polygon with real holes, so zones inside another zone's hole stay visible."""
    rings = [polygon.exterior, *polygon.interiors]
    path = MplPath.make_compound_path(*(MplPath(np.asarray(ring.coords)) for ring in rings))

    return PathPatch(path, facecolor=color, edgecolor="#333333", linewidth=0.15)


def save_preview(zone_set, dissolved, districts):
    colors = distribution.zone_colors(zone_set)
    filename = DATASETS[zone_set]["filename"].replace(".geojson", ".png")

    fig, ax = plt.subplots(figsize=(8, 14), dpi=200)

    # Land outside every zone (Gotland in the national set) stays grey.
    for district in districts:
        for polygon in shapely.get_parts(district["metric"]):
            x, y = polygon.exterior.xy
            ax.fill(x, y, color="#DDDDDD", linewidth=0)

    for zone, geometry in dissolved.items():
        metric = transform(TO_METRIC.transform, geometry)

        for polygon in shapely.get_parts(metric):
            ax.add_patch(polygon_patch(polygon, colors[zone]))

        point = max(shapely.get_parts(metric), key=lambda part: part.area).representative_point()
        ax.text(point.x, point.y, zone, fontsize=9, ha="center", va="center", weight="bold")

    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(f"{DATASETS[zone_set]['title']}\n{len(dissolved)} zones", fontsize=14)

    fig.tight_layout()
    fig.savefig(PREVIEW_DIR / filename, dpi=200, facecolor="white")
    plt.close(fig)

    print(f"Generated preview: {filename}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    sys.stdout.reconfigure(encoding="utf-8")

    started = time.perf_counter()

    print_heading("SWEDEN ROAD NUMBERING ZONES")

    districts = load_districts()
    load_candidates(districts)
    load_road_km(districts)
    adjacency = build_adjacency(districts)

    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    results = {}
    summary = {}

    for zone_set, dataset in DATASETS.items():
        zones = [
            None if district["county"] in EXCLUDED_COUNTIES[zone_set] else district["candidates"][zone_set]
            for district in districts
        ]

        excluded = sum(zone is None for zone in zones)

        if excluded != dataset["excluded_districts"]:
            raise ValueError(
                f"{zone_set}: Expected {dataset['excluded_districts']} excluded districts, found {excluded}."
            )

        reassigned = clean_fragments(zone_set, zones, districts, adjacency)
        agreement = road_agreement(zone_set, zones, districts)

        print_heading(f"OUTPUT: {zone_set.upper()}")

        dissolved = dissolve(zones, districts)
        features = create_features(zone_set, dissolved)
        write_geojson(features, dataset["filename"])
        save_preview(zone_set, dissolved, districts)

        results[zone_set] = zones
        summary[zone_set] = (len(features), excluded, reassigned, agreement)

    write_assignments(districts, results)

    print_heading("PROCESSING SUMMARY")

    for zone_set, (count, excluded, reassigned, agreement) in summary.items():
        print(
            f"{zone_set} ({SELECTED_CANDIDATES[zone_set]}): {count} zones, "
            f"{excluded} excluded districts, {reassigned} reassigned, "
            f"{agreement:.2f}% road agreement"
        )

    print("Geometry: dissolved from districts.geojson (no further simplification)")
    print(f"Elapsed: {time.perf_counter() - started:.1f} s")


if __name__ == "__main__":
    main()
