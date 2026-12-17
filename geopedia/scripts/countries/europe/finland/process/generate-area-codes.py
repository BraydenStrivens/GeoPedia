"""
Build Finland's telephone area code zones from whole municipalities.

Finland has only 13 geographic area codes, and inspect/phone-observations.py
shows each one sitting almost entirely inside one region or a few whole
regions (013 = Pohjois-Karjala, 02 = Varsinais-Suomi + Satakunta, ...). The
old telephone areas follow municipal borders, so whole municipalities are
assigned to codes. This keeps the zones on the admin maps' borders.

Steps:
1. Validate OSM numbers with inspect/phone-observations.py. Numbers seen
   more than MAX_NUMBER_SPREAD_METERS apart (chains, head offices) are
   dropped.
2. Each municipality takes the code of most of the distinct numbers inside
   it.
3. Municipalities without numbers take the code they share the longest
   border with, repeated until all are assigned.
4. Detached groups of municipalities with at most MAX_FRAGMENT_VOTES
   numbers move to the neighbouring code they share the longest border
   with. Islands without neighbours are kept.
5. Municipalities are dissolved into the full codes and the 2-digit
   prefixes (01, 02, ... with the trunk 0), so both levels share borders.

Codes keep the trunk 0 ("09", "013").

Inputs:
    data/intermediate/countries/finland/area-codes/raw-phone-observations.csv
    public/data/countries/finland/geojson/municipalities.geojson

Outputs:
    public/data/countries/finland/geojson/
        area-codes.geojson
        area-codes-2-digit.geojson

    data/intermediate/countries/finland/area-codes/
        municipality-area-codes.csv
        previews/area-codes.png
        previews/area-codes-2-digit.png

Usage:
    python scripts/countries/europe/finland/process/generate-area-codes.py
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

from matplotlib.collections import PatchCollection
from matplotlib.patches import PathPatch
from matplotlib.path import Path as MplPath
from shapely.geometry import Point, mapping, shape
from shapely.geometry.polygon import orient
from shapely.ops import transform
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/finland/area-codes"

INPUT_PATH = DATA_DIR / "raw-phone-observations.csv"

MUNICIPALITIES_PATH = ROOT / "public/data/countries/finland/geojson/municipalities.geojson"

ASSIGNMENT_PATH = DATA_DIR / "municipality-area-codes.csv"

OUTPUT_DIR = ROOT / "public/data/countries/finland/geojson"
PREVIEW_DIR = DATA_DIR / "previews"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SCRIPTS_DIR = Path(__file__).resolve().parents[1]

inspection = load_module("phone_observations", SCRIPTS_DIR / "inspect/phone-observations.py")

print_heading = inspection.print_heading

TO_METRIC = inspection.TO_METRIC

AREA_CODE_COUNT = 13
PREFIX2_COUNT = 7
MUNICIPALITY_COUNT = 308

MAX_NUMBER_SPREAD_METERS = 50_000

MAX_FRAGMENT_VOTES = 2

# Lowest accepted share of distinct numbers inside the zone of their code.
MIN_OBSERVATION_AGREEMENT = 97.0

EXPECTED_FILLED_MUNICIPALITIES = 22
EXPECTED_REASSIGNED_MUNICIPALITIES = 0

DATASETS = [
    {
        "filename": "area-codes.geojson",
        "preview": "area-codes.png",
        "title": "Finland - Area Codes",
        "key": lambda code: code,
        "properties": lambda code: {"code": code, "prefix2": code[:2]},
        "expected_count": AREA_CODE_COUNT,
    },
    {
        "filename": "area-codes-2-digit.geojson",
        "preview": "area-codes-2-digit.png",
        "title": "Finland - Area Codes (2-Digit Prefixes)",
        "key": lambda code: code[:2],
        "properties": lambda code: {"code": code},
        "expected_count": PREFIX2_COUNT,
    },
]


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def load_municipalities():
    data = json.loads(MUNICIPALITIES_PATH.read_text(encoding="utf-8"))

    municipalities = []

    for feature in data["features"]:
        geometry = shape(feature["geometry"])

        municipalities.append({
            "name": feature["properties"]["name"],
            "geometry": geometry,
            "metric": transform(TO_METRIC.transform, geometry),
            "code": None,
            "source": None,
            "votes": 0,
            "share": 0.0,
        })

    if len(municipalities) != MUNICIPALITY_COUNT:
        raise ValueError(
            f"Expected {MUNICIPALITY_COUNT} municipalities, found {len(municipalities)}."
        )

    return municipalities


def load_numbers(municipalities):
    """Distinct valid numbers with the municipalities they were seen in."""
    tree = STRtree([municipality["metric"] for municipality in municipalities])

    locations = defaultdict(list)
    statistics = Counter()

    with INPUT_PATH.open("r", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            x, y = TO_METRIC.transform(float(row["longitude"]), float(row["latitude"]))
            point = Point(x, y)

            for raw_number in inspection.iter_numbers(row):
                number, _ = inspection.normalize_number(raw_number)

                if number is None:
                    continue

                code, _ = inspection.match_area_code(number)

                if code is None:
                    continue

                statistics["valid_observations"] += 1

                locations[number].append(point)

    numbers = []

    for number, points in locations.items():
        coordinates = np.array([(point.x, point.y) for point in points])

        if len(points) > 1:
            spread = np.max(
                np.linalg.norm(coordinates[:, None] - coordinates[None, :], axis=2)
            )

            if spread > MAX_NUMBER_SPREAD_METERS:
                statistics["dispersed_numbers"] += 1
                continue

        point = Point(coordinates.mean(axis=0))

        hits = tree.query(point, predicate="intersects")

        if not len(hits):
            nearest = tree.query_nearest(point, max_distance=inspection.BOUNDARY_BUFFER_M)

            if not len(nearest):
                statistics["outside_finland"] += 1
                continue

            hits = nearest

        code, _ = inspection.match_area_code(number)

        numbers.append({
            "number": number,
            "code": "0" + code,
            "municipality": int(hits[0]),
        })

    statistics["distinct_numbers"] = len(numbers)

    for key, count in statistics.items():
        print(f"  {key:<30} {count:>8,}")

    return numbers


# ---------------------------------------------------------------------------
# Assignment
# ---------------------------------------------------------------------------

def build_adjacency(municipalities):
    tree = STRtree([municipality["metric"] for municipality in municipalities])

    adjacency = defaultdict(dict)

    for index, municipality in enumerate(municipalities):
        for other in tree.query(municipality["metric"], predicate="intersects"):
            other = int(other)

            if other <= index:
                continue

            length = municipality["metric"].boundary.intersection(
                municipalities[other]["metric"].boundary
            ).length

            if length > 0:
                adjacency[index][other] = length
                adjacency[other][index] = length

    return adjacency


def assign_by_votes(municipalities, numbers):
    print_heading("ASSIGNING BY OSM NUMBERS")

    votes = defaultdict(Counter)

    for number in numbers:
        votes[number["municipality"]][number["code"]] += 1

    mixed = []

    for index, counter in votes.items():
        code, count = counter.most_common(1)[0]

        municipality = municipalities[index]

        municipality["code"] = code
        municipality["source"] = "votes"
        municipality["votes"] = sum(counter.values())
        municipality["share"] = count / municipality["votes"] * 100

        if municipality["votes"] >= 5 and municipality["share"] < 80:
            mixed.append((municipality["name"], counter))

    print(f"Municipalities with numbers: {len(votes)}/{len(municipalities)}")

    print(f"\nMixed municipalities (>= 5 numbers, < 80% one code): {len(mixed)}")

    for name, counter in sorted(mixed):
        print(f"  {name}: {dict(counter.most_common())}")


def fill_unassigned(municipalities, adjacency):
    print_heading("FILLING MUNICIPALITIES WITHOUT NUMBERS")

    filled = []

    while True:
        moves = []

        for index, municipality in enumerate(municipalities):
            if municipality["code"] is not None:
                continue

            borders = Counter()

            for neighbor, length in adjacency[index].items():
                code = municipalities[neighbor]["code"]

                if code is not None:
                    borders[code] += length

            if borders:
                moves.append((index, borders.most_common(1)[0][0]))

        if not moves:
            # Islands without a shared border (Hailuoto) take the code of
            # the nearest assigned municipality.
            for index, municipality in enumerate(municipalities):
                if municipality["code"] is not None:
                    continue

                nearest = min(
                    (other for other in municipalities if other["code"] is not None),
                    key=lambda other: other["metric"].distance(municipality["metric"]),
                )

                moves.append((index, nearest["code"]))

        if not moves:
            break

        for index, code in moves:
            municipalities[index]["code"] = code
            municipalities[index]["source"] = "neighbors"
            filled.append(municipalities[index]["name"])

    unassigned = [m["name"] for m in municipalities if m["code"] is None]

    if unassigned:
        raise ValueError(f"Municipalities left without a code: {unassigned}")

    print(f"Filled from neighbours: {len(filled)}")
    print("  " + ", ".join(sorted(filled, key=str.casefold)))

    if (
        EXPECTED_FILLED_MUNICIPALITIES is not None
        and len(filled) != EXPECTED_FILLED_MUNICIPALITIES
    ):
        raise ValueError(
            f"Expected {EXPECTED_FILLED_MUNICIPALITIES} filled municipalities, "
            f"found {len(filled)}."
        )


def components(municipalities, adjacency):
    """Connected groups of municipalities with the same code."""
    seen = set()
    groups = defaultdict(list)

    for start in range(len(municipalities)):
        if start in seen:
            continue

        code = municipalities[start]["code"]
        stack = [start]
        members = []

        seen.add(start)

        while stack:
            index = stack.pop()
            members.append(index)

            for neighbor in adjacency[index]:
                if neighbor not in seen and municipalities[neighbor]["code"] == code:
                    seen.add(neighbor)
                    stack.append(neighbor)

        groups[code].append(members)

    return groups


def clean_fragments(municipalities, adjacency):
    print_heading("CLEANING FRAGMENTS")

    reassigned = []
    passes = 0

    while True:
        passes += 1

        moves = []

        for code, groups in components(municipalities, adjacency).items():
            if len(groups) < 2:
                continue

            main = max(
                groups,
                key=lambda members: (
                    sum(municipalities[index]["votes"] for index in members),
                    sum(municipalities[index]["metric"].area for index in members),
                ),
            )

            for members in groups:
                if members is main:
                    continue

                if sum(municipalities[index]["votes"] for index in members) > MAX_FRAGMENT_VOTES:
                    continue

                borders = Counter()

                for index in members:
                    for neighbor, length in adjacency[index].items():
                        if municipalities[neighbor]["code"] != code:
                            borders[municipalities[neighbor]["code"]] += length

                if not borders:
                    continue

                moves.append((members, borders.most_common(1)[0][0]))

        if not moves:
            break

        for members, target in moves:
            for index in members:
                municipalities[index]["code"] = target
                municipalities[index]["source"] = "cleaned"
                reassigned.append(f"{municipalities[index]['name']} -> {target}")

    groups = components(municipalities, adjacency)

    multipart = {code: len(parts) for code, parts in groups.items() if len(parts) > 1}

    print(f"Passes: {passes}")
    print(f"Reassigned municipalities: {len(reassigned)}")

    for item in reassigned:
        print(f"  {item}")

    print(f"Codes with several parts: {len(multipart)}")

    for code, count in sorted(multipart.items()):
        parts = ", ".join(
            "+".join(municipalities[index]["name"] for index in members)
            for members in sorted(groups[code], key=len)[:-1]
        )

        print(f"  {code}: {count} parts (minor: {parts})")

    if (
        EXPECTED_REASSIGNED_MUNICIPALITIES is not None
        and len(reassigned) != EXPECTED_REASSIGNED_MUNICIPALITIES
    ):
        raise ValueError(
            f"Expected {EXPECTED_REASSIGNED_MUNICIPALITIES} reassigned municipalities, "
            f"found {len(reassigned)}."
        )


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def observation_agreement(municipalities, numbers):
    agreeing = sum(
        municipalities[number["municipality"]]["code"] == number["code"]
        for number in numbers
    )

    agreement = agreeing / len(numbers) * 100

    print(f"Distinct numbers inside the zone of their code: {agreement:.2f}%")

    by_code = defaultdict(Counter)

    for number in numbers:
        by_code[number["code"]][
            municipalities[number["municipality"]]["code"] == number["code"]
        ] += 1

    for code in sorted(by_code):
        counter = by_code[code]
        total = counter[True] + counter[False]
        print(f"  {code:<4} {counter[True] / total * 100:6.2f}% of {total:,}")

    if agreement < MIN_OBSERVATION_AGREEMENT:
        raise ValueError(
            f"Observation agreement {agreement:.2f}% is below {MIN_OBSERVATION_AGREEMENT}%."
        )

    return agreement


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def dissolve(municipalities, key):
    groups = defaultdict(list)

    for municipality in municipalities:
        groups[key(municipality["code"])].append(municipality["geometry"])

    return {
        code: shapely.coverage_union_all(np.array(geometries, dtype=object))
        for code, geometries in sorted(groups.items())
    }


def create_features(zones, dataset):
    features = []

    for code, geometry in zones.items():
        if geometry.geom_type not in ("Polygon", "MultiPolygon") or not geometry.is_valid:
            raise ValueError(f"{code}: Invalid zone geometry.")

        if geometry.is_empty or geometry.area <= 0:
            raise ValueError(f"{code}: Empty zone geometry.")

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


def write_assignments(municipalities):
    with ASSIGNMENT_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=["municipality", "area_code", "source", "votes", "share"],
        )
        writer.writeheader()

        for municipality in sorted(municipalities, key=lambda item: item["name"].casefold()):
            writer.writerow({
                "municipality": municipality["name"],
                "area_code": municipality["code"],
                "source": municipality["source"],
                "votes": municipality["votes"],
                "share": f"{municipality['share']:.1f}",
            })

    print(f"Assignments: {ASSIGNMENT_PATH.relative_to(ROOT)}")


def polygon_to_patch(polygon):
    polygon = orient(polygon, sign=1.0)

    vertices = []
    codes = []

    for ring in (polygon.exterior, *polygon.interiors):
        coordinates = list(ring.coords)

        vertices.extend(coordinates)

        codes.extend(
            [MplPath.MOVETO]
            + [MplPath.LINETO] * (len(coordinates) - 2)
            + [MplPath.CLOSEPOLY]
        )

    return PathPatch(MplPath(vertices, codes))


def save_preview(zones, filename, title):
    codes = list(zones)

    rng = np.random.default_rng(42)

    palette = plt.get_cmap("turbo")(np.linspace(0.03, 0.97, len(codes)))
    palette = palette[rng.permutation(len(palette))]

    fig, ax = plt.subplots(figsize=(8, 14), dpi=200)

    patches = []
    colors = []

    for code, color in zip(codes, palette):
        geometry = transform(TO_METRIC.transform, zones[code])

        parts = list(shapely.get_parts(geometry))

        for polygon in parts:
            patches.append(polygon_to_patch(polygon))
            colors.append(color)

        point = max(parts, key=lambda part: part.area).representative_point()

        ax.text(point.x, point.y, code, fontsize=11, ha="center", va="center",
                weight="bold", bbox={"facecolor": "white", "edgecolor": "none",
                                     "alpha": 0.75, "pad": 2})

    ax.add_collection(
        PatchCollection(patches, facecolors=colors, edgecolors="#333333", linewidths=0.3)
    )

    ax.autoscale_view()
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

    print_heading("FINLAND AREA CODE ZONES")

    municipalities = load_municipalities()

    print("\nLoading OSM numbers...")

    numbers = load_numbers(municipalities)

    adjacency = build_adjacency(municipalities)

    assign_by_votes(municipalities, numbers)

    fill_unassigned(municipalities, adjacency)

    clean_fragments(municipalities, adjacency)

    print_heading("VALIDATING")

    agreement = observation_agreement(municipalities, numbers)

    codes = {municipality["code"] for municipality in municipalities}

    if len(codes) != AREA_CODE_COUNT:
        raise ValueError(f"Expected {AREA_CODE_COUNT} codes, found {sorted(codes)}.")

    print_heading("EXPORTING")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    write_assignments(municipalities)

    for dataset in DATASETS:
        zones = dissolve(municipalities, dataset["key"])

        features = create_features(zones, dataset)

        write_geojson(features, dataset["filename"])

        save_preview(zones, dataset["preview"], dataset["title"])

    print_heading("PROCESSING SUMMARY")

    sources = Counter(municipality["source"] for municipality in municipalities)

    print(f"Area codes: {AREA_CODE_COUNT}")
    print(f"2-digit prefixes: {PREFIX2_COUNT}")
    print(f"Municipalities by source: {dict(sources)}")
    print(f"Observation agreement: {agreement:.2f}%")
    print("Geometry: dissolved from whole municipalities (no other changes)")
    print(f"Processing time: {time.perf_counter() - started:.2f} seconds")

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()
