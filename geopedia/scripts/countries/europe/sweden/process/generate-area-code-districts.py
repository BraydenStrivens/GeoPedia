"""
Build Sweden's area code zones from whole districts (distrikt).

Swedish area codes come from old telephone exchange areas that largely
follow parish borders, and the districts are the 1999 parishes. Assigning
whole districts gives more realistic borders than Voronoi lines between
sparse points, and matched the Helloquiz reference better at every level
(full codes 79.7% vs 77.0% of land, 3-digit 91.1% vs 87.8%, 2-digit
98.0% vs 97.0%).

Steps:
1. Each district takes the code most of its filtered locations (OSM
   numbers and town anchors, filter SELECTED_FILTER) have.
2. Districts without locations take the code that covers most of them in
   the Voronoi regions (process/generate-area-code-regions.py).
3. A code left without districts takes its anchor town's district. If
   that is another code's only district, it takes a district its Voronoi
   region covers, preferring the fewest locations, then the largest
   covered share.
4. Detached groups of districts with at most MAX_FRAGMENT_VOTES locations
   move to the neighbouring code they share the longest border with,
   repeated until nothing moves. Groups without neighbours (islands) and
   anchor-assigned districts are kept.
5. Districts are dissolved into the full codes and the 3- and 2-digit
   prefix zones, so all levels share the admin maps' borders.

Codes keep the trunk 0 ("08", "0910"). The Helloquiz GeoJSON is used only
as a reference for comparison.

Inputs:
    public/data/countries/sweden/geojson/districts.geojson

    data/intermediate/countries/sweden/area-codes/
        spatial-filter-candidates.csv
        initial-area-codes.geojson

Outputs:
    public/data/countries/sweden/geojson/
        area-codes.geojson
        area-codes-3-digit.geojson
        area-codes-2-digit.geojson

    data/intermediate/countries/sweden/area-codes/
        district-area-codes.csv
        previews/area-codes.png
        previews/area-codes-3-digit.png
        previews/area-codes-2-digit.png

Usage:
    python scripts/countries/europe/sweden/process/generate-area-code-districts.py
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
import numpy as np
import shapely

from shapely.geometry import Point, mapping, shape
from shapely.ops import transform
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/sweden/area-codes"

DISTRICTS_PATH = ROOT / "public/data/countries/sweden/geojson/districts.geojson"

CANDIDATES_PATH = DATA_DIR / "spatial-filter-candidates.csv"
VORONOI_PATH = DATA_DIR / "initial-area-codes.geojson"

ASSIGNMENT_PATH = DATA_DIR / "district-area-codes.csv"

OUTPUT_DIR = ROOT / "public/data/countries/sweden/geojson"
PREVIEW_DIR = DATA_DIR / "previews"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SCRIPTS_DIR = Path(__file__).resolve().parents[1]

inspection = load_module("phone_observations", SCRIPTS_DIR / "inspect/phone-observations.py")
regions = load_module("area_code_regions", SCRIPTS_DIR / "process/generate-area-code-regions.py")

print_heading = inspection.print_heading

SELECTED_FILTER = regions.SELECTED_FILTER

AREA_CODE_COUNT = 264
PREFIX3_COUNT = 68
PREFIX2_COUNT = 8
DISTRICT_COUNT = 2523

MAX_FRAGMENT_VOTES = 2

# Lowest accepted share of OSM locations inside the zone of their code.
MIN_OBSERVATION_AGREEMENT = 95.0

EXPECTED_ANCHOR_ASSIGNMENTS = 3
EXPECTED_REASSIGNED_DISTRICTS = 24

DATASETS = [
    {
        "filename": "area-codes.geojson",
        "preview": "area-codes.png",
        "title": "Sweden - Area Codes",
        "key": lambda code: code,
        "properties": lambda code: {"code": code, "prefix3": code[:3], "prefix2": code[:2]},
        "expected_count": AREA_CODE_COUNT,
    },
    {
        "filename": "area-codes-3-digit.geojson",
        "preview": "area-codes-3-digit.png",
        "title": "Sweden - Area Codes (3-Digit Prefixes)",
        "key": lambda code: code[:3],
        "properties": lambda code: {"code": code, "prefix2": code[:2]},
        "expected_count": PREFIX3_COUNT,
    },
    {
        "filename": "area-codes-2-digit.geojson",
        "preview": "area-codes-2-digit.png",
        "title": "Sweden - Area Codes (2-Digit Prefixes)",
        "key": lambda code: code[:2],
        "properties": lambda code: {"code": code},
        "expected_count": PREFIX2_COUNT,
    },
]

TO_METRIC = inspection.TO_METRIC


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
            "geometry": geometry,
            "metric": transform(TO_METRIC.transform, geometry),
        })

    if len(districts) != DISTRICT_COUNT:
        raise ValueError(f"Expected {DISTRICT_COUNT} districts, found {len(districts)}.")

    print(f"Districts: {len(districts):,}")

    return districts


def load_locations():
    locations = []

    with CANDIDATES_PATH.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            if row[SELECTED_FILTER] != "1":
                continue

            locations.append({
                "area_code": row["area_code"],
                "source": row["source"],
                "point": Point(float(row["x"]), float(row["y"])),
            })

    print(f"Filtered locations ({SELECTED_FILTER}): {len(locations):,}")

    return locations


def load_voronoi():
    data = json.loads(VORONOI_PATH.read_text(encoding="utf-8"))

    return {
        feature["properties"]["code"]: transform(TO_METRIC.transform, shape(feature["geometry"]))
        for feature in data["features"]
    }


# ---------------------------------------------------------------------------
# Assignment
# ---------------------------------------------------------------------------

def locate(locations, districts):
    tree = STRtree([district["metric"] for district in districts])

    outside = 0

    for location in locations:
        indices = tree.query(location["point"], predicate="intersects")

        if len(indices):
            location["district"] = int(indices[0])
            continue

        # Points on quays and bridges can sit just off the coastline.
        location["district"] = int(tree.nearest(location["point"]))
        outside += 1

    print(f"Locations snapped to the nearest district: {outside:,}")


def assign_codes(districts, locations, voronoi):
    print_heading("ASSIGNING DISTRICTS")

    votes = defaultdict(Counter)

    for location in locations:
        votes[location["district"]][location["area_code"]] += 1

    codes = list(voronoi)
    voronoi_tree = STRtree([voronoi[code] for code in codes])

    voted = 0
    tied = 0

    for index, district in enumerate(districts):
        district["votes"] = sum(votes[index].values())
        district["anchored"] = False

        if votes[index]:
            ranked = votes[index].most_common()

            if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
                tied += 1

                # Break ties with the Voronoi regions.
                tied_codes = {code for code, count in ranked if count == ranked[0][1]}

                district["code"] = max(
                    tied_codes,
                    key=lambda code: district["metric"].intersection(voronoi[code]).area,
                )
            else:
                district["code"] = ranked[0][0]

            district["source"] = "votes"
            voted += 1
            continue

        overlaps = [
            (district["metric"].intersection(voronoi[codes[int(i)]]).area, codes[int(i)])
            for i in voronoi_tree.query(district["metric"], predicate="intersects")
        ]

        district["code"] = max(overlaps)[1]
        district["source"] = "voronoi"

    print(f"Districts assigned by votes: {voted:,} ({tied} ties)")
    print(f"Districts assigned by Voronoi regions: {len(districts) - voted:,}")

    # Codes without districts take the district of one of their anchor
    # towns. If none is free, they take a district their Voronoi region
    # covers, preferring districts with the fewest locations of their own,
    # then the largest share covered. Another code's only district is never
    # taken: two codes can share a parish (0925 Lakaträsk and 0928 Harads
    # are both in Edefors).
    anchor_districts = defaultdict(list)

    for location in locations:
        if location["source"] == "anchor":
            anchor_districts[location["area_code"]].append(location["district"])

    anchor_assignments = []

    district_tree = STRtree([district["metric"] for district in districts])

    for code in sorted(set(voronoi) - {district["code"] for district in districts}):
        sizes = Counter(district["code"] for district in districts)

        def available(district):
            return sizes[district["code"]] > 1 and not district["anchored"]

        anchored = [
            index
            for index in anchor_districts[code]
            if available(districts[index])
        ]

        if anchored:
            index = anchored[0]

        else:
            candidates = []

            for i in district_tree.query(voronoi[code], predicate="intersects"):
                district = districts[int(i)]

                share = district["metric"].intersection(voronoi[code]).area / district["metric"].area

                if share > 0 and available(district):
                    candidates.append((district["votes"], -share, int(i)))

            if not candidates:
                raise ValueError(f"{code}: No district available.")

            index = min(candidates)[2]

        district = districts[index]

        anchor_assignments.append((code, district["name"], district["code"]))

        district["code"] = code
        district["source"] = "anchor"
        district["anchored"] = True

    print(f"\nCodes given their anchor district: {len(anchor_assignments)}")

    for code, name, previous in anchor_assignments:
        print(f"  {code}: {name} (was {previous})")

    if (
        EXPECTED_ANCHOR_ASSIGNMENTS is not None
        and len(anchor_assignments) != EXPECTED_ANCHOR_ASSIGNMENTS
    ):
        raise ValueError(
            f"Expected {EXPECTED_ANCHOR_ASSIGNMENTS} anchor assignments, "
            f"found {len(anchor_assignments)}."
        )

    return len(anchor_assignments)


# ---------------------------------------------------------------------------
# Cleaning
# ---------------------------------------------------------------------------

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


def components(districts, adjacency):
    """Connected groups of districts with the same code."""
    seen = set()
    groups = defaultdict(list)

    for start in range(len(districts)):
        if start in seen:
            continue

        code = districts[start]["code"]
        stack = [start]
        members = []

        seen.add(start)

        while stack:
            index = stack.pop()
            members.append(index)

            for neighbor in adjacency[index]:
                if neighbor not in seen and districts[neighbor]["code"] == code:
                    seen.add(neighbor)
                    stack.append(neighbor)

        groups[code].append(members)

    return groups


def clean_fragments(districts, adjacency):
    print_heading("CLEANING FRAGMENTS")

    reassigned = 0
    passes = 0

    while True:
        passes += 1

        moves = []

        for code, groups in components(districts, adjacency).items():
            if len(groups) < 2:
                continue

            # The main group has the most votes, then the largest area.
            main = max(
                groups,
                key=lambda members: (
                    sum(districts[index]["votes"] for index in members),
                    sum(districts[index]["metric"].area for index in members),
                ),
            )

            for members in groups:
                if members is main:
                    continue

                if any(districts[index]["anchored"] for index in members):
                    continue

                if sum(districts[index]["votes"] for index in members) > MAX_FRAGMENT_VOTES:
                    continue

                borders = Counter()

                for index in members:
                    for neighbor, length in adjacency[index].items():
                        if districts[neighbor]["code"] != code:
                            borders[districts[neighbor]["code"]] += length

                if not borders:
                    continue

                moves.append((members, borders.most_common(1)[0][0]))

        if not moves:
            break

        for members, target in moves:
            for index in members:
                districts[index]["code"] = target
                districts[index]["source"] = "cleaned"

            reassigned += len(members)

    groups = components(districts, adjacency)

    multipart = {code: len(parts) for code, parts in groups.items() if len(parts) > 1}

    print(f"Passes: {passes}")
    print(f"Reassigned districts: {reassigned}")
    print(f"Codes with several parts: {len(multipart)}")

    for code, count in sorted(multipart.items()):
        print(f"  {code}: {count} parts")

    if (
        EXPECTED_REASSIGNED_DISTRICTS is not None
        and reassigned != EXPECTED_REASSIGNED_DISTRICTS
    ):
        raise ValueError(
            f"Expected {EXPECTED_REASSIGNED_DISTRICTS} reassigned districts, "
            f"found {reassigned}."
        )

    return reassigned


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def observation_agreement(districts, locations):
    osm = [location for location in locations if location["source"] == "osm"]

    agreeing = sum(
        districts[location["district"]]["code"] == location["area_code"]
        for location in osm
    )

    agreement = agreeing / len(osm) * 100

    print(f"OSM locations inside the zone of their code: {agreement:.2f}%")

    if agreement < MIN_OBSERVATION_AGREEMENT:
        raise ValueError(
            f"Observation agreement {agreement:.2f}% is below {MIN_OBSERVATION_AGREEMENT}%."
        )

    return agreement


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def dissolve(districts, key):
    groups = defaultdict(list)

    for district in districts:
        groups[key(district["code"])].append(district["geometry"])

    return {
        code: shapely.coverage_union_all(np.array(geometries, dtype=object))
        for code, geometries in sorted(groups.items())
    }


def create_features(zones, dataset):
    features = []

    for code, geometry in zones.items():
        if geometry.geom_type not in ("Polygon", "MultiPolygon") or not geometry.is_valid:
            raise ValueError(f"{code}: Invalid zone geometry.")

        features.append({
            "type": "Feature",
            "id": code,
            "properties": dataset["properties"](code),
            "geometry": mapping(geometry),
        })

    if len(features) != dataset["expected_count"]:
        raise ValueError(
            f"{dataset['filename']}: Expected {dataset['expected_count']} zones, "
            f"found {len(features)}."
        )

    for feature in features:
        if feature["id"] != feature["properties"]["code"]:
            raise ValueError(f"{feature['id']}: Feature ID does not match code.")

    valid = shapely.coverage_is_valid(
        np.array([shape(feature["geometry"]) for feature in features], dtype=object)
    )

    if not valid:
        raise ValueError(f"{dataset['filename']}: Invalid coverage.")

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


def write_assignments(districts):
    with ASSIGNMENT_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=["district", "area_code", "source", "votes"])
        writer.writeheader()

        for district in sorted(districts, key=lambda item: item["name"].casefold()):
            writer.writerow({
                "district": district["name"],
                "area_code": district["code"],
                "source": district["source"],
                "votes": district["votes"],
            })

    print(f"Assignments: {ASSIGNMENT_PATH.relative_to(ROOT)}")


def save_preview(zones, filename, title, label):
    codes = list(zones)

    rng = np.random.default_rng(42)

    palette = plt.get_cmap("turbo")(np.linspace(0.03, 0.97, len(codes)))
    palette = palette[rng.permutation(len(palette))]

    fig, ax = plt.subplots(figsize=(8, 14), dpi=200)

    for code, color in zip(codes, palette):
        geometry = transform(TO_METRIC.transform, zones[code])

        for polygon in shapely.get_parts(geometry):
            x, y = polygon.exterior.xy
            ax.fill(x, y, color=color, linewidth=0)

            for interior in polygon.interiors:
                x, y = interior.xy
                ax.fill(x, y, color="white", linewidth=0)

            x, y = polygon.exterior.xy
            ax.plot(x, y, color="#333333", linewidth=0.15)

        if label:
            point = max(shapely.get_parts(geometry), key=lambda part: part.area).representative_point()

            ax.text(point.x, point.y, code, fontsize=5 if len(codes) > 20 else 9,
                    ha="center", va="center", weight="bold")

    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(f"{title}\n{len(codes)} zones", fontsize=14)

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

    print_heading("SWEDEN AREA CODE DISTRICTS")

    districts = load_districts()
    locations = load_locations()
    voronoi = load_voronoi()

    if len(voronoi) != AREA_CODE_COUNT:
        raise ValueError(f"Expected {AREA_CODE_COUNT} Voronoi regions, found {len(voronoi)}.")

    locate(locations, districts)

    anchor_assignments = assign_codes(districts, locations, voronoi)

    adjacency = build_adjacency(districts)

    reassigned = clean_fragments(districts, adjacency)

    print_heading("VALIDATION")

    codes = {district["code"] for district in districts}

    if len(codes) != AREA_CODE_COUNT:
        raise ValueError(
            f"Expected {AREA_CODE_COUNT} codes, found {len(codes)}: "
            f"missing {sorted(set(voronoi) - codes)}"
        )

    print(f"Area codes with districts: {len(codes)}")

    agreement = observation_agreement(districts, locations)

    print_heading("REFERENCE COMPARISON")

    reference = regions.load_reference()

    full_zones = {
        code: transform(TO_METRIC.transform, geometry)
        for code, geometry in dissolve(districts, lambda code: code).items()
    }

    for dataset in DATASETS:
        regions.compare_reference(full_zones, reference, dataset["title"], dataset["key"])

    print_heading("EXPORTING")

    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    for index, dataset in enumerate(DATASETS):
        zones = dissolve(districts, dataset["key"])

        write_geojson(create_features(zones, dataset), dataset["filename"])

        save_preview(zones, dataset["preview"], dataset["title"], label=True)

    write_assignments(districts)

    print_heading("PROCESSING SUMMARY")

    print(f"Area codes: {AREA_CODE_COUNT}")
    print(f"3-digit prefixes: {PREFIX3_COUNT}")
    print(f"2-digit prefixes: {PREFIX2_COUNT}")
    print(f"Filter: {SELECTED_FILTER}")
    print(f"Anchor district assignments: {anchor_assignments}")
    print(f"Reassigned fragment districts: {reassigned}")
    print(f"Observation agreement: {agreement:.2f}%")
    print("Geometry: dissolved from the published districts (25 m simplification)")
    print(f"Elapsed: {time.perf_counter() - started:.2f}s")

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()
