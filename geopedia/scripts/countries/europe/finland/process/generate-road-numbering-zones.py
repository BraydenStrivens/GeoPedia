"""
Build Finland's road numbering zones from the selected unit candidate.

Selected candidate (inspect/road-zone-candidates.py): SELECTED_CANDIDATE.

Steps:
    1. Read each postal-area unit's zone (first digit of the 3- and 4-digit
       roads) from the selected candidate.
    2. Clean fragments: a zone component that is not the zone's main one
       (most road length of its own zone, then largest area) and carries
       less than MAX_FRAGMENT_ROAD_KM of its own roads moves to the
       neighbouring zone it shares the longest border with, counting only
       neighbours that are not fragments themselves. All moves of a pass are
       applied together, and passes repeat until nothing moves.
       Components without a land neighbour (islands) are kept.
    3. Dissolve units into zones, which keeps the admin coastline and
       municipal borders.

Åland has its own road numbering and is not part of any zone.

Inputs:
    data/intermediate/countries/finland/road-numbering/
        road-units.geojson
        road-zone-candidates.csv
        unit-road-km.csv

Outputs:
    public/data/countries/finland/geojson/
        road-zones.geojson

    data/intermediate/countries/finland/road-numbering/
        unit-road-zones.csv
        previews/road-zones.png

Usage:
    python scripts/countries/europe/finland/process/generate-road-numbering-zones.py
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

DATA_DIR = ROOT / "data/intermediate/countries/finland/road-numbering"

UNITS_PATH = DATA_DIR / "road-units.geojson"
CANDIDATES_PATH = DATA_DIR / "road-zone-candidates.csv"
ROAD_KM_PATH = DATA_DIR / "unit-road-km.csv"
ASSIGNMENT_PATH = DATA_DIR / "unit-road-zones.csv"

OUTPUT_DIR = ROOT / "public/data/countries/finland/geojson"
OUTPUT_FILENAME = "road-zones.geojson"
PREVIEW_DIR = DATA_DIR / "previews"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SCRIPTS_DIR = Path(__file__).resolve().parents[1]

distribution = load_module("road_distribution", SCRIPTS_DIR / "inspect/road-distribution.py")

TO_METRIC = distribution.TO_METRIC
ZONES = distribution.ZONES

UNIT_COUNT = 2986

GRID_SIZE = 1e-6

SELECTED_CANDIDATE = "S2"

MAX_FRAGMENT_ROAD_KM = 10.0

MAX_CLEANING_PASSES = 50

EXPECTED_REASSIGNED = 3

MIN_AGREEMENT = 92.0

TITLE = "Finland - Road numbering zones (3- and 4-digit roads)"


def print_heading(title):
    distribution.print_heading(title)


def zone_sort_key(zone):
    return int(zone)


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def load_units():
    data = json.loads(UNITS_PATH.read_text(encoding="utf-8"))

    units = []

    for feature in data["features"]:
        geometry = shape(feature["geometry"])

        units.append({
            "name": feature["properties"]["unit"],
            "municipality": feature["properties"]["municipality"],
            "geometry": geometry,
            "metric": transform(TO_METRIC.transform, geometry),
        })

    if len(units) != UNIT_COUNT:
        raise ValueError(f"Expected {UNIT_COUNT} units, found {len(units)}.")

    print(f"Units: {len(units):,}")

    return units


def load_candidates(units):
    with CANDIDATES_PATH.open(encoding="utf-8", newline="") as file:
        rows = {row["unit"]: row for row in csv.DictReader(file)}

    if len(rows) != len(units):
        raise ValueError("Candidate file does not match the units.")

    return [rows[unit["name"]][SELECTED_CANDIDATE] for unit in units]


def load_road_km(units):
    index = {unit["name"]: unit for unit in units}

    for unit in units:
        unit["road_km"] = defaultdict(float)

    with ROAD_KM_PATH.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            index[row["unit"]]["road_km"][row["zone"]] += float(row["km"])


def build_adjacency(units):
    tree = STRtree([unit["metric"] for unit in units])

    adjacency = defaultdict(dict)

    for index, unit in enumerate(units):
        for other in tree.query(unit["metric"], predicate="intersects"):
            other = int(other)

            if other <= index:
                continue

            length = unit["metric"].boundary.intersection(
                units[other]["metric"].boundary
            ).length

            if length > 0:
                adjacency[index][other] = length
                adjacency[other][index] = length

    return adjacency


# ---------------------------------------------------------------------------
# Cleaning
# ---------------------------------------------------------------------------

def components(zones, adjacency):
    """Connected groups of units with the same zone (None is skipped)."""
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


def own_road_km(members, zone, units):
    return sum(units[index]["road_km"][zone] for index in members)


def clean_fragments(zones, units, adjacency):
    print_heading("CLEANING FRAGMENTS")

    reassigned = 0
    passes = 0

    while True:
        passes += 1

        if passes > MAX_CLEANING_PASSES:
            raise ValueError("Fragment cleaning did not settle.")

        fragments = []

        for zone, groups in components(zones, adjacency).items():
            if len(groups) < 2:
                continue

            main = max(
                groups,
                key=lambda members: (
                    own_road_km(members, zone, units),
                    sum(units[index]["metric"].area for index in members),
                ),
            )

            for members in groups:
                if members is main:
                    continue

                if own_road_km(members, zone, units) >= MAX_FRAGMENT_ROAD_KM:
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
    print(f"Reassigned units: {reassigned}")

    print("\nZones with several parts (own road km, km² per part):")

    for zone, groups in sorted(components(zones, adjacency).items(), key=lambda item: zone_sort_key(item[0])):
        if len(groups) < 2:
            continue

        parts = sorted(
            groups,
            key=lambda members: own_road_km(members, zone, units),
            reverse=True,
        )
        description = ", ".join(
            f"{own_road_km(members, zone, units):.0f} km / "
            f"{sum(units[index]['metric'].area for index in members) / 1e6:,.0f} km² "
            f"({units[members[0]]['municipality']})"
            for members in parts
        )
        print(f"  {zone}: {description}")

    if EXPECTED_REASSIGNED is not None and reassigned != EXPECTED_REASSIGNED:
        raise ValueError(f"Expected {EXPECTED_REASSIGNED} reassigned units, found {reassigned}.")

    return reassigned


def road_agreement(zones, units):
    total = 0.0
    agreeing = 0.0

    for unit, zone in zip(units, zones):
        for road_zone, km in unit["road_km"].items():
            total += km

            if road_zone == zone:
                agreeing += km

    agreement = agreeing / total * 100

    print(f"Road length inside its own zone: {agreement:.2f}%")

    if agreement < MIN_AGREEMENT:
        raise ValueError(f"Agreement {agreement:.2f}% is below {MIN_AGREEMENT}%.")

    return agreement


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def dissolve(zones, units):
    groups = defaultdict(list)

    for unit, zone in zip(units, zones):
        if zone is not None:
            groups[zone].append(unit["geometry"])

    return {
        # A coverage union of the grid-snapped units can leave rings that
        # touch themselves; an overlay union on the same grid is valid.
        zone: shapely.union_all(groups[zone], grid_size=GRID_SIZE)
        for zone in sorted(groups, key=zone_sort_key)
    }


def create_features(dissolved):
    if list(dissolved) != ZONES:
        raise ValueError(f"Expected zones {ZONES}, found {list(dissolved)}.")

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
        raise ValueError("Invalid zone coverage.")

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


def write_assignments(units, zones):
    with ASSIGNMENT_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["unit", "municipality", "zone"])

        for unit, zone in sorted(zip(units, zones), key=lambda item: item[0]["name"]):
            writer.writerow([unit["name"], unit["municipality"], zone])

    print(f"Assignments: {ASSIGNMENT_PATH.relative_to(ROOT)}")


def polygon_patch(polygon, color):
    """Polygon with real holes, so zones inside another zone's hole stay visible."""
    rings = [polygon.exterior, *polygon.interiors]
    path = MplPath.make_compound_path(*(MplPath(np.asarray(ring.coords)) for ring in rings))

    return PathPatch(path, facecolor=color, edgecolor="#333333", linewidth=0.15)


def save_preview(dissolved):
    colors = distribution.zone_colors()
    filename = OUTPUT_FILENAME.replace(".geojson", ".png")

    fig, ax = plt.subplots(figsize=(8, 14), dpi=200)

    for zone, geometry in dissolved.items():
        metric = transform(TO_METRIC.transform, geometry)

        for polygon in shapely.get_parts(metric):
            ax.add_patch(polygon_patch(polygon, colors[zone]))

        point = max(shapely.get_parts(metric), key=lambda part: part.area).representative_point()
        ax.text(point.x, point.y, zone, fontsize=14, ha="center", va="center", weight="bold",
                bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.75, "pad": 2})

    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(f"{TITLE}\n{len(dissolved)} zones", fontsize=14)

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

    print_heading("FINLAND ROAD NUMBERING ZONES")

    units = load_units()
    zones = load_candidates(units)
    load_road_km(units)
    adjacency = build_adjacency(units)

    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    reassigned = clean_fragments(zones, units, adjacency)
    agreement = road_agreement(zones, units)

    print_heading("OUTPUT")

    dissolved = dissolve(zones, units)
    features = create_features(dissolved)
    write_geojson(features, OUTPUT_FILENAME)
    save_preview(dissolved)
    write_assignments(units, zones)

    print_heading("PROCESSING SUMMARY")

    print(
        f"Candidate {SELECTED_CANDIDATE}: {len(features)} zones, "
        f"{reassigned} reassigned units, {agreement:.2f}% road agreement"
    )
    print("Geometry: dissolved from road-units.geojson (no further simplification)")
    print(f"Elapsed: {time.perf_counter() - started:.1f} s")


if __name__ == "__main__":
    main()
