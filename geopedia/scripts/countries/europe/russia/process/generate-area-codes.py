"""
Build Russia's telephone area code zones from whole districts.

Russia's geographic ABC codes mostly cover one federal subject each, with
a few cities inside a subject on their own code (Sochi 862, Tolyatti 848,
Naberezhnye Chelny 855, Cherepovets 820, the Caucasian Mineral Waters
879). The zones are built from the 2,297 districts of the admin quiz, so
they follow the admin maps' borders.

Steps:
1. Validate OSM numbers with inspect/phone-observations.py. Numbers seen
   over more than MAX_NUMBER_SPREAD_METERS (bounding-box diagonal: chains
   and head offices) are dropped.
2. Each district takes the zone of most of the distinct numbers inside it.
3. Districts without numbers take the zone they share the longest border
   with, repeated until all are assigned; islands take the nearest zone.
4. Detached groups of districts with at most MAX_FRAGMENT_VOTES numbers
   move to the neighbouring zone they share the longest border with.
5. Districts are dissolved into the zones and the 2-digit and 1-digit
   prefixes, so all levels share borders.

Moscow's codes are mixed everywhere: 495 and 499 are both used in every
okrug of the city and in the towns next to it, and 498 is a minority code
in that same inner ring. They form one zone that accepts all three codes
(CODE_GROUPS). Every other zone has one code.

Inputs:
    data/intermediate/countries/russia/area-codes/raw-phone-observations.csv
    public/data/countries/russia/geojson/districts.geojson

Outputs:
    public/data/countries/russia/geojson/
        area-codes.geojson
        area-codes-2-digit.geojson
        area-codes-1-digit.geojson

    data/intermediate/countries/russia/area-codes/
        district-area-codes.csv
        previews/area-codes.png
        previews/area-codes-2-digit.png
        previews/area-codes-1-digit.png

Usage:
    python scripts/countries/europe/russia/process/generate-area-codes.py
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
from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.geometry.polygon import orient


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/russia/area-codes"

INPUT_PATH = DATA_DIR / "raw-phone-observations.csv"

DISTRICTS_PATH = ROOT / "public/data/countries/russia/geojson/districts.geojson"

ASSIGNMENT_PATH = DATA_DIR / "district-area-codes.csv"

OUTPUT_DIR = ROOT / "public/data/countries/russia/geojson"
PREVIEW_DIR = DATA_DIR / "previews"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


SCRIPTS_DIR = Path(__file__).resolve().parents[1]

inspection = load_module("phone_observations", SCRIPTS_DIR / "inspect/phone-observations.py")

print_heading = inspection.print_heading

TO_METRIC = Transformer.from_crs(
    "EPSG:4326",
    "+proj=aea +lat_1=52 +lat_2=64 +lon_0=105 +datum=WGS84 +units=m",
    always_xy=True,
)

DISTRICT_COUNT = 2297

# Codes that share one zone because they are mixed everywhere they are used.
CODE_GROUPS = [
    ("495", "498", "499"),
]

AREA_CODE_COUNT = len(inspection.AREA_CODES)
ZONE_COUNT = AREA_CODE_COUNT - sum(len(group) - 1 for group in CODE_GROUPS)
PREFIX2_COUNT = 18
PREFIX1_COUNT = 3

# Codes are allocated per federal subject (inspect/phone-observations.py),
# so a district only takes a zone of its own subject. Numbers with other
# codes (businesses using a neighbouring city's number) are ignored. These
# subjects also use a code of another subject:
EXTRA_ZONES = {
    # Towns next to Moscow use the Moscow codes.
    "Moscow Oblast": {"495/498/499"},
    # Suburbs of Saint Petersburg use 812.
    "Leningrad Oblast": {"812"},
    # The Nenets Autonomous Okrug shares 818 with Arkhangelsk Oblast.
    "Nenets Autonomous Okrug": {"818"},
}

# A district only takes one of its EXTRA_ZONES with a clear majority;
# closer votes (outer suburbs) keep the subject's own code.
EXTRA_ZONE_MIN_SHARE = 2 / 3

MAX_NUMBER_SPREAD_METERS = 50_000

MAX_FRAGMENT_VOTES = 3

# Lowest accepted share of distinct numbers inside the zone of their code.
MIN_OBSERVATION_AGREEMENT = 97.0

EXPECTED_FILLED_DISTRICTS = 271
EXPECTED_REASSIGNED_DISTRICTS = 0

GRID_SIZE = 1e-5

DATASETS = [
    {
        "filename": "area-codes.geojson",
        "preview": "area-codes.png",
        "title": "Russia - Area Codes",
        "key": lambda zone: zone,
        "properties": lambda zone: {
            "id": zone,
            "area_codes": zone.split("/"),
            "name": " / ".join(zone.split("/")),
            "prefix2": zone[:2],
            "prefix1": zone[:1],
        },
        "id_property": "id",
        "expected_count": ZONE_COUNT,
    },
    {
        "filename": "area-codes-2-digit.geojson",
        "preview": "area-codes-2-digit.png",
        "title": "Russia - Area Codes (2-Digit Prefixes)",
        "key": lambda zone: zone[:2],
        "properties": lambda code: {"code": code, "prefix1": code[:1]},
        "id_property": "code",
        "expected_count": PREFIX2_COUNT,
    },
    {
        "filename": "area-codes-1-digit.geojson",
        "preview": "area-codes-1-digit.png",
        "title": "Russia - Area Codes (1-Digit Prefixes)",
        "key": lambda zone: zone[:1],
        "properties": lambda code: {"code": code},
        "id_property": "code",
        "expected_count": PREFIX1_COUNT,
    },
]


def to_metric(geometry):
    return shapely.transform(
        geometry,
        lambda coords: np.column_stack(TO_METRIC.transform(coords[:, 0], coords[:, 1])),
    )


def allowed_zones():
    allowed = defaultdict(set)

    for code, subject in inspection.AREA_CODES.items():
        allowed[subject].add(zone_of(code))

    for subject, zones in EXTRA_ZONES.items():
        allowed[subject] |= zones

    return allowed


def zone_of(code):
    for group in CODE_GROUPS:
        if code in group:
            return "/".join(group)

    return code


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def load_districts():
    features = json.loads(DISTRICTS_PATH.read_text(encoding="utf-8"))["features"]

    if len(features) != DISTRICT_COUNT:
        raise ValueError(f"Expected {DISTRICT_COUNT} districts, found {len(features)}.")

    allowed = allowed_zones()

    districts = []

    for feature in features:
        geometry = shape(feature["geometry"])
        subject = feature["properties"]["subject"]

        if subject not in allowed:
            raise ValueError(f"{subject}: No area code.")

        districts.append({
            "name": feature["properties"]["name"],
            "subject": subject,
            "allowed": allowed[subject],
            "geometry": geometry,
            "metric": to_metric(geometry),
            "zone": None,
            "source": None,
            "votes": 0,
            "share": 0.0,
        })

    return districts


def load_numbers(districts):
    """Distinct valid numbers with the district they were seen in."""
    tree = shapely.STRtree([district["geometry"] for district in districts])

    locations = defaultdict(list)
    statistics = Counter()

    with INPUT_PATH.open("r", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            longitude = float(row["longitude"])

            # Chukotka is stored past the antimeridian.
            if longitude < 0:
                longitude += 360

            for raw_number in inspection.iter_numbers(row):
                number, _ = inspection.normalize_number(raw_number)

                if number is None:
                    continue

                code, _ = inspection.match_area_code(number)

                if code is None:
                    continue

                statistics["valid_observations"] += 1
                locations[number].append((longitude, float(row["latitude"])))

    numbers = []

    for number, points in locations.items():
        points = np.array(points)

        if len(points) > 1:
            x, y = TO_METRIC.transform(points[:, 0], points[:, 1])

            if np.hypot(x.max() - x.min(), y.max() - y.min()) > MAX_NUMBER_SPREAD_METERS:
                statistics["dispersed_numbers"] += 1
                continue

        hits = tree.query(shapely.Point(points.mean(axis=0)), predicate="intersects")

        if not len(hits):
            statistics["outside_districts"] += 1
            continue

        numbers.append({
            "number": number,
            "zone": zone_of(number[:3]),
            "district": int(hits[0]),
        })

    statistics["distinct_numbers"] = len(numbers)

    for key, count in statistics.items():
        print(f"  {key:<30} {count:>8,}")

    return numbers


# ---------------------------------------------------------------------------
# Assignment
# ---------------------------------------------------------------------------

def build_adjacency(districts):
    tree = shapely.STRtree([district["metric"] for district in districts])

    adjacency = defaultdict(dict)

    for index, district in enumerate(districts):
        for other in tree.query(district["metric"], predicate="intersects"):
            other = int(other)

            if other <= index:
                continue

            length = shapely.length(
                shapely.intersection(district["metric"].boundary, districts[other]["metric"].boundary)
            )

            if length > 0:
                adjacency[index][other] = length
                adjacency[other][index] = length

    return adjacency


def assign_by_votes(districts, numbers):
    print_heading("ASSIGNING BY OSM NUMBERS")

    votes = defaultdict(Counter)
    ignored = 0

    for number in numbers:
        district = districts[number["district"]]

        if number["zone"] not in district["allowed"]:
            ignored += 1
            continue

        votes[number["district"]][number["zone"]] += 1

    print(f"Numbers with a code of another subject (ignored): {ignored:,}")

    mixed = []

    kept_own = []

    for index, counter in votes.items():
        zone, count = counter.most_common(1)[0]

        district = districts[index]
        extra = EXTRA_ZONES.get(district["subject"], set())

        if zone in extra and count / sum(counter.values()) < EXTRA_ZONE_MIN_SHARE:
            own = Counter({key: value for key, value in counter.items() if key not in extra})

            if not own:
                continue

            kept_own.append(f"{district['name']}: {dict(counter.most_common(2))}")
            zone, count = own.most_common(1)[0]

        district["zone"] = zone
        district["source"] = "votes"
        district["votes"] = sum(counter.values())
        district["share"] = count / district["votes"] * 100

        if district["votes"] >= 10 and district["share"] < 70:
            mixed.append((district["name"], counter))

    print(f"Districts with numbers: {len(votes):,}/{len(districts):,}")

    print(f"\nKept their subject's own code (no clear city majority): {len(kept_own)}")

    for item in sorted(kept_own):
        print(f"  {item}")

    print(f"\nMixed districts (>= 10 numbers, < 70% one zone): {len(mixed)}")

    for name, counter in sorted(mixed):
        print(f"  {name}: {dict(counter.most_common(3))}")


def fill_unassigned(districts, adjacency):
    print_heading("FILLING DISTRICTS WITHOUT NUMBERS")

    filled = []

    while True:
        moves = []

        for index, district in enumerate(districts):
            if district["zone"] is not None:
                continue

            borders = Counter()

            for neighbor, length in adjacency[index].items():
                zone = districts[neighbor]["zone"]

                if zone is not None and zone in district["allowed"]:
                    borders[zone] += length

            if borders:
                moves.append((index, borders.most_common(1)[0][0]))

        if not moves:
            # Islands without a shared border take the nearest allowed zone.
            for index, district in enumerate(districts):
                if district["zone"] is not None:
                    continue

                nearest = min(
                    (
                        other
                        for other in districts
                        if other["zone"] is not None and other["zone"] in district["allowed"]
                    ),
                    key=lambda other: other["metric"].distance(district["metric"]),
                )

                moves.append((index, nearest["zone"]))

        if not moves:
            break

        for index, zone in moves:
            districts[index]["zone"] = zone
            districts[index]["source"] = "neighbors"
            filled.append(districts[index]["name"])

    print(f"Filled from neighbours: {len(filled)}")

    if EXPECTED_FILLED_DISTRICTS is not None and len(filled) != EXPECTED_FILLED_DISTRICTS:
        raise ValueError(
            f"Expected {EXPECTED_FILLED_DISTRICTS} filled districts, found {len(filled)}."
        )


def components(districts, adjacency):
    """Connected groups of districts with the same zone."""
    seen = set()
    groups = defaultdict(list)

    for start in range(len(districts)):
        if start in seen:
            continue

        zone = districts[start]["zone"]
        stack = [start]
        members = []

        seen.add(start)

        while stack:
            index = stack.pop()
            members.append(index)

            for neighbor in adjacency[index]:
                if neighbor not in seen and districts[neighbor]["zone"] == zone:
                    seen.add(neighbor)
                    stack.append(neighbor)

        groups[zone].append(members)

    return groups


def clean_fragments(districts, adjacency):
    print_heading("CLEANING FRAGMENTS")

    reassigned = []
    passes = 0

    while True:
        passes += 1

        moves = []

        for zone, groups in components(districts, adjacency).items():
            if len(groups) < 2:
                continue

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

                if sum(districts[index]["votes"] for index in members) > MAX_FRAGMENT_VOTES:
                    continue

                borders = Counter()

                allowed = set.intersection(*(districts[index]["allowed"] for index in members))

                for index in members:
                    for neighbor, length in adjacency[index].items():
                        target = districts[neighbor]["zone"]

                        if target != zone and target in allowed:
                            borders[target] += length

                if not borders:
                    continue

                moves.append((members, borders.most_common(1)[0][0]))

        if not moves:
            break

        for members, target in moves:
            for index in members:
                districts[index]["zone"] = target
                districts[index]["source"] = "cleaned"
                reassigned.append(f"{districts[index]['name']} -> {target}")

    groups = components(districts, adjacency)

    multipart = {zone: len(parts) for zone, parts in groups.items() if len(parts) > 1}

    print(f"Passes: {passes}")
    print(f"Reassigned districts: {len(reassigned)}")

    for item in reassigned:
        print(f"  {item}")

    print(f"Zones with several parts: {len(multipart)}")

    for zone, count in sorted(multipart.items()):
        parts = ", ".join(
            "+".join(districts[index]["name"] for index in members)
            for members in sorted(groups[zone], key=len)[:-1]
        )

        print(f"  {zone}: {count} parts (minor: {parts})")

    if EXPECTED_REASSIGNED_DISTRICTS is not None and len(reassigned) != EXPECTED_REASSIGNED_DISTRICTS:
        raise ValueError(
            f"Expected {EXPECTED_REASSIGNED_DISTRICTS} reassigned districts, "
            f"found {len(reassigned)}."
        )


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def observation_agreement(districts, numbers):
    agreeing = sum(districts[number["district"]]["zone"] == number["zone"] for number in numbers)

    agreement = agreeing / len(numbers) * 100

    print(f"Distinct numbers inside the zone of their code: {agreement:.2f}%")

    by_zone = defaultdict(Counter)

    for number in numbers:
        by_zone[number["zone"]][districts[number["district"]]["zone"] == number["zone"]] += 1

    low = []

    for zone in sorted(by_zone):
        counter = by_zone[zone]
        total = counter[True] + counter[False]
        share = counter[True] / total * 100

        if share < 95:
            low.append(f"{zone} {share:.1f}% of {total:,}")

    print(f"Zones below 95%: {low or 'none'}")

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
        groups[key(district["zone"])].append(district["geometry"])

    zones = {}

    for code, geometries in sorted(groups.items()):
        geometry = shapely.union_all(geometries, grid_size=GRID_SIZE)
        parts = [
            part
            for part in shapely.get_parts(geometry)
            if part.geom_type == "Polygon" and not part.is_empty
        ]

        zones[code] = parts[0] if len(parts) == 1 else shapely.MultiPolygon(parts)

    return zones


def create_features(zones, dataset):
    features = []

    for code, geometry in zones.items():
        if geometry.geom_type not in ("Polygon", "MultiPolygon") or not geometry.is_valid:
            raise ValueError(f"{code}: Invalid zone geometry.")

        if geometry.is_empty or geometry.area <= 0:
            raise ValueError(f"{code}: Empty zone geometry.")

        properties = dataset["properties"](code)

        features.append({
            "type": "Feature",
            "id": properties[dataset["id_property"]],
            "properties": properties,
            "geometry": mapping(geometry),
        })

    if len(features) != dataset["expected_count"]:
        raise ValueError(
            f"{dataset['filename']}: Expected {dataset['expected_count']} zones, "
            f"found {len(features)}."
        )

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
        writer = csv.DictWriter(
            file,
            fieldnames=["district", "subject", "zone", "source", "votes", "share"],
        )
        writer.writeheader()

        for district in sorted(districts, key=lambda item: item["name"].casefold()):
            writer.writerow({
                "district": district["name"],
                "subject": district["subject"],
                "zone": district["zone"],
                "source": district["source"],
                "votes": district["votes"],
                "share": f"{district['share']:.1f}",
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

    fig, ax = plt.subplots(figsize=(20, 11), dpi=200)

    patches = []
    colors = []

    for code, color in zip(codes, palette):
        parts = list(shapely.get_parts(to_metric(zones[code])))

        for polygon in parts:
            patches.append(polygon_to_patch(polygon))
            colors.append(color)

        point = max(parts, key=lambda part: part.area).representative_point()

        ax.text(point.x, point.y, code.replace("/", "\n"), fontsize=7, ha="center",
                va="center", weight="bold",
                bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.75, "pad": 1})

    ax.add_collection(
        PatchCollection(patches, facecolors=colors, edgecolors="#333333", linewidths=0.3)
    )

    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(f"{title}\n{len(codes)} zones", fontsize=16)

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

    print_heading("RUSSIA AREA CODE ZONES")

    districts = load_districts()

    print("\nLoading OSM numbers...")

    numbers = load_numbers(districts)

    adjacency = build_adjacency(districts)

    assign_by_votes(districts, numbers)

    fill_unassigned(districts, adjacency)

    clean_fragments(districts, adjacency)

    print_heading("VALIDATING")

    agreement = observation_agreement(districts, numbers)

    expected_zones = {zone_of(code) for code in inspection.AREA_CODES}
    zones = {district["zone"] for district in districts}

    if zones != expected_zones:
        raise ValueError(
            f"Missing zones: {sorted(expected_zones - zones)}; "
            f"unexpected: {sorted(zones - expected_zones)}"
        )

    print(f"All {len(zones)} zones present")

    print_heading("EXPORTING")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    write_assignments(districts)

    for dataset in DATASETS:
        dissolved = dissolve(districts, dataset["key"])

        features = create_features(dissolved, dataset)

        write_geojson(features, dataset["filename"])

        save_preview(dissolved, dataset["preview"], dataset["title"])

    print_heading("PROCESSING SUMMARY")

    sources = Counter(district["source"] for district in districts)

    print(f"Area codes: {AREA_CODE_COUNT} in {ZONE_COUNT} zones")
    print(f"2-digit prefixes: {PREFIX2_COUNT}")
    print(f"1-digit prefixes: {PREFIX1_COUNT}")
    print(f"Districts by source: {dict(sources)}")
    print(f"Observation agreement: {agreement:.2f}%")
    print("Geometry: dissolved from whole districts (no other changes)")
    print(f"Processing time: {time.perf_counter() - started:.2f} seconds")

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()
