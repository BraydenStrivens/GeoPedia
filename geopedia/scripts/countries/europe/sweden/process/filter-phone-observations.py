"""
Normalize and spatially filter Swedish telephone observations.

Keeps landline numbers with a known area code (inspect/phone-observations.py),
removes geographically dispersed numbers, deduplicates locations and
evaluates nearest-neighbor filtering strategies.

Many rural area codes have only a few OSM numbers, and some have none.
Each code is therefore also anchored at the towns its official name
refers to ("Hede–Funäsdalen" → Hede and Funäsdalen), using OSM place
nodes. Anchors are always kept by the spatial filters. When a town name
is ambiguous, the place nearest the code's own numbers is used, or the
numbers sharing its 3-digit prefix when the code has none.

Codes are written with the trunk 0 ("08", "0910").

Inputs:
    data/intermediate/countries/sweden/area-codes/
        raw-phone-observations.csv
        places.csv

    public/data/countries/sweden/geojson/
        counties.geojson

Outputs:
    data/intermediate/countries/sweden/area-codes/
        validated-phone-observations.csv
        town-anchors.csv
        spatial-filter-candidates.csv
        phone-observations-comparison.png

Usage:
    python scripts/countries/europe/sweden/process/filter-phone-observations.py
"""

import csv
import importlib.util
import sys
import time

from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from scipy.spatial import cKDTree
from scipy.spatial.distance import pdist
from shapely.geometry import Point
from shapely.prepared import prep


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/sweden/area-codes"

PLACES_PATH = DATA_DIR / "places.csv"

VALIDATED_PATH = DATA_DIR / "validated-phone-observations.csv"
ANCHORS_PATH = DATA_DIR / "town-anchors.csv"
CANDIDATES_PATH = DATA_DIR / "spatial-filter-candidates.csv"
VISUALIZATION_PATH = DATA_DIR / "phone-observations-comparison.png"

MAX_NUMBER_SPREAD_METERS = 50_000

NEIGHBOR_COUNT = 10

# Anchors further than this from the code's own numbers are reported.
ANCHOR_WARNING_DISTANCE_M = 40_000

PLACE_RANK = {
    "city": 0,
    "town": 1,
    "village": 2,
    "suburb": 3,
    "hamlet": 4,
    "locality": 5,
    "island": 6,
}

# Area-name parts that are regions rather than towns, or that OSM names
# differently. Each maps to the place name(s) used as anchors.
ANCHOR_NAME_OVERRIDES = {
    "Öland": ["Borgholm", "Färjestaden"],
    "Gotland": ["Visby", "Hemse", "Slite"],
    "Vikbolandet": ["Östra Husby"],
    "Orust": ["Henån"],
    "Tjörn": ["Skärhamn"],
    "Hamrånge": ["Hamrångefjärden"],
}


# ---------------------------------------------------------------------------
# Reuse the inspection utilities
# ---------------------------------------------------------------------------

spec = importlib.util.spec_from_file_location(
    "phone_observations",
    Path(__file__).resolve().parents[1] / "inspect/phone-observations.py",
)

inspection = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inspection)

print_heading = inspection.print_heading

AREA_CODES = inspection.AREA_CODES
TO_METRIC = inspection.TO_METRIC


def with_trunk(code):
    return f"0{code}"


def prefix3(code):
    return with_trunk(code)[:3]


# ---------------------------------------------------------------------------
# Telephone validation
# ---------------------------------------------------------------------------

def load_validated_observations(boundary):
    print_heading("TELEPHONE NUMBER VALIDATION")

    statistics = Counter()
    records = []

    with inspection.INPUT_PATH.open("r", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            statistics["raw_rows"] += 1

            longitude = float(row["longitude"])
            latitude = float(row["latitude"])

            x, y = TO_METRIC.transform(longitude, latitude)

            if not boundary.contains(Point(x, y)):
                statistics["outside_sweden"] += 1
                continue

            for raw_number in inspection.iter_numbers(row):
                statistics["number_candidates"] += 1

                number, result = inspection.normalize_number(raw_number)

                if number is None:
                    statistics[result] += 1
                    continue

                code, reason = inspection.match_area_code(number)

                if code is None:
                    statistics[reason] += 1
                    continue

                records.append({
                    "area_code": with_trunk(code),
                    "number": number,
                    "longitude": longitude,
                    "latitude": latitude,
                    "x": x,
                    "y": y,
                })

                statistics["valid"] += 1

    for key, count in statistics.most_common():
        print(f"  {key:<40} {count:>8,}")

    return records


# ---------------------------------------------------------------------------
# Repeated telephone number filtering
# ---------------------------------------------------------------------------

def filter_dispersed_numbers(records):
    print_heading("REPEATED NUMBER FILTERING")

    by_number = defaultdict(list)

    for record in records:
        by_number[record["number"]].append(record)

    rejected_numbers = set()
    rejected_by_code = Counter()

    for number, observations in by_number.items():
        coordinates = np.unique(
            np.array([(record["x"], record["y"]) for record in observations]),
            axis=0,
        )

        if len(coordinates) < 2:
            continue

        if float(pdist(coordinates).max()) > MAX_NUMBER_SPREAD_METERS:
            rejected_numbers.add(number)
            rejected_by_code[observations[0]["area_code"]] += len(observations)

    retained = [
        record
        for record in records
        if record["number"] not in rejected_numbers
    ]

    print(f"Maximum allowed number spread: {MAX_NUMBER_SPREAD_METERS / 1000:.0f} km")
    print(f"Unique telephone numbers: {len(by_number):,}")
    print(f"Rejected numbers: {len(rejected_numbers):,}")
    print(f"Rejected observations: {len(records) - len(retained):,}")
    print(f"Retained observations: {len(retained):,}")

    if rejected_by_code:
        print("\nRejected observations by area code:")

        for code, count in rejected_by_code.most_common():
            print(f"  {code:<8} {count:>6,}")

    return retained


# ---------------------------------------------------------------------------
# Spatial deduplication
# ---------------------------------------------------------------------------

def deduplicate_locations(records):
    print_heading("SPATIAL DEDUPLICATION")

    by_location = defaultdict(list)

    for record in records:
        by_location[(record["longitude"], record["latitude"])].append(record)

    locations = []
    conflicting = 0
    tied = 0

    for observations in by_location.values():
        numbers_by_code = defaultdict(set)

        for record in observations:
            numbers_by_code[record["area_code"]].add(record["number"])

        counts = {
            code: len(numbers)
            for code, numbers in numbers_by_code.items()
        }

        if len(counts) > 1:
            conflicting += 1

        maximum = max(counts.values())

        winners = [code for code, count in counts.items() if count == maximum]

        # Do not arbitrarily assign a location when competing area codes
        # have equal support.
        if len(winners) != 1:
            tied += 1
            continue

        representative = next(
            record
            for record in observations
            if record["area_code"] == winners[0]
        )

        locations.append({
            "area_code": winners[0],
            "longitude": representative["longitude"],
            "latitude": representative["latitude"],
            "x": representative["x"],
            "y": representative["y"],
            "number_count": maximum,
            "source": "osm",
            "anchor": "",
        })

    print(f"Input observations: {len(records):,}")
    print(f"Unique coordinate locations: {len(by_location):,}")
    print(f"Conflicting locations: {conflicting:,}")
    print(f"Unresolved tied locations: {tied:,}")
    print(f"Retained locations: {len(locations):,}")

    return locations


# ---------------------------------------------------------------------------
# Town anchors
# ---------------------------------------------------------------------------

def load_places(boundary):
    places = defaultdict(list)

    with PLACES_PATH.open("r", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            longitude = float(row["longitude"])
            latitude = float(row["latitude"])

            x, y = TO_METRIC.transform(longitude, latitude)

            if not boundary.contains(Point(x, y)):
                continue

            places[row["name"]].append({
                "name": row["name"],
                "place": row["place"],
                "longitude": longitude,
                "latitude": latitude,
                "x": x,
                "y": y,
            })

    return places


def anchor_names(area_name):
    names = []

    for part in area_name.split("–"):
        part = part.strip()

        names.extend(ANCHOR_NAME_OVERRIDES.get(part, [part]))

    return names


def build_anchors(locations, places):
    print_heading("TOWN ANCHORS")

    by_code = defaultdict(list)
    by_prefix = defaultdict(list)

    for record in locations:
        point = (record["x"], record["y"])

        by_code[record["area_code"]].append(point)
        by_prefix[record["area_code"][:3]].append(point)

    used_overrides = set()

    anchors = []
    unmatched = []
    warnings = []

    for code, area_name in AREA_CODES.items():
        area_code = with_trunk(code)

        for part in area_name.split("–"):
            if part.strip() in ANCHOR_NAME_OVERRIDES:
                used_overrides.add(part.strip())

        own_points = by_code.get(area_code)

        reference_points = own_points or by_prefix.get(prefix3(code))

        if not reference_points:
            raise ValueError(f"{area_code}: No numbers to place anchors near.")

        reference = np.array(reference_points).mean(axis=0)

        for name in anchor_names(area_name):
            candidates = places.get(name, [])

            if not candidates:
                unmatched.append((area_code, name))
                continue

            # Ambiguous names: the nearest place to the code's numbers,
            # preferring larger place types at similar distances.
            place = min(
                candidates,
                key=lambda item: (
                    np.hypot(item["x"] - reference[0], item["y"] - reference[1])
                    + PLACE_RANK[item["place"]] * 1_000,
                ),
            )

            if own_points:
                distance = float(
                    np.min(
                        np.hypot(
                            np.array(own_points)[:, 0] - place["x"],
                            np.array(own_points)[:, 1] - place["y"],
                        )
                    )
                )

                if distance > ANCHOR_WARNING_DISTANCE_M:
                    warnings.append((area_code, name, distance))

            anchors.append({
                "area_code": area_code,
                "longitude": place["longitude"],
                "latitude": place["latitude"],
                "x": place["x"],
                "y": place["y"],
                "number_count": 0,
                "source": "anchor",
                "anchor": f"{name} ({place['place']}, {len(candidates)} candidates)",
            })

    unused = set(ANCHOR_NAME_OVERRIDES) - used_overrides

    if unused:
        raise ValueError(f"Unused anchor overrides: {sorted(unused)}")

    anchored_codes = {anchor["area_code"] for anchor in anchors}

    missing = sorted(
        with_trunk(code)
        for code in AREA_CODES
        if with_trunk(code) not in anchored_codes
    )

    print(f"Anchors: {len(anchors):,}")
    print(f"Area codes with anchors: {len(anchored_codes)}/{len(AREA_CODES)}")
    print(f"Area codes without OSM numbers: {len(AREA_CODES) - len(by_code)}")

    print(f"\nUnmatched anchor names: {len(unmatched)}")

    for area_code, name in unmatched:
        print(f"  {area_code}: {name}")

    print(f"\nAnchors over {ANCHOR_WARNING_DISTANCE_M / 1000:.0f} km from the code's numbers: {len(warnings)}")

    for area_code, name, distance in warnings:
        print(f"  {area_code}: {name} {distance / 1000:.1f} km")

    if missing:
        raise ValueError(f"Area codes without anchors: {missing}")

    return anchors


# ---------------------------------------------------------------------------
# Nearest-neighbor analysis
# ---------------------------------------------------------------------------

def calculate_spatial_metrics(records):
    print_heading("NEAREST-NEIGHBOR ANALYSIS")

    coordinates = np.array([(record["x"], record["y"]) for record in records])
    codes = np.array([record["area_code"] for record in records])

    tree = cKDTree(coordinates)

    _, indices = tree.query(coordinates, k=NEIGHBOR_COUNT + 1)

    neighbor_indices = np.array([
        row[row != index][:NEIGHBOR_COUNT]
        for index, row in enumerate(indices)
    ])

    agreement = (codes[neighbor_indices] == codes[:, None]).mean(axis=1)

    same_distance = np.full(len(records), np.inf)
    competing_distance = np.full(len(records), np.inf)

    for code in sorted(set(codes)):
        own = np.flatnonzero(codes == code)
        other = np.flatnonzero(codes != code)

        if len(own) > 1:
            distances, _ = cKDTree(coordinates[own]).query(coordinates[own], k=2)
            same_distance[own] = distances[:, 1]

        if len(other):
            distances, _ = cKDTree(coordinates[other]).query(coordinates[own], k=1)
            competing_distance[own] = distances

    print(f"Neighbors evaluated: {NEIGHBOR_COUNT}")
    print(f"Mean neighbor agreement: {agreement.mean() * 100:.3f}%")

    return coordinates, codes, agreement, same_distance, competing_distance


# ---------------------------------------------------------------------------
# Filtering strategies
# ---------------------------------------------------------------------------

def evaluate_filters(records, codes, agreement, same_distance, competing_distance):
    print_heading("SPATIAL FILTER COMPARISON")

    is_anchor = np.array([record["source"] == "anchor" for record in records])

    has_same_code = np.isfinite(same_distance)

    def ratio(multiplier):
        return (agreement >= 0.6) | (
            has_same_code & (same_distance <= competing_distance * multiplier)
        )

    filters = {
        "F1": agreement >= 0.6,
        "F2": ratio(1),
        "F3": ratio(2),
        "F4": ratio(3),
        "F5": ratio(5),
    }

    filters = {
        name: mask | is_anchor
        for name, mask in filters.items()
    }

    print(
        f"{'Filter':<10}{'Retained':>12}{'Removed':>12}"
        f"{'Retention':>12}{'Codes':>10}"
    )

    print("-" * 56)

    for name, mask in filters.items():
        retained = int(mask.sum())

        print(
            f"{name:<10}{retained:>12,}{len(codes) - retained:>12,}"
            f"{retained / len(codes) * 100:>11.3f}%"
            f"{len(set(codes[mask])):>10}"
        )

    print_heading("REMOVED OSM LOCATIONS BY AREA CODE")

    print(f"{'Code':<8}{'OSM':>8}" + "".join(f"{name:>7}" for name in filters))

    print("-" * 51)

    for code in sorted(set(codes)):
        osm_mask = (codes == code) & ~is_anchor

        removed = [int((osm_mask & ~mask).sum()) for mask in filters.values()]

        if not any(removed):
            continue

        print(
            f"{code:<8}{int(osm_mask.sum()):>8,}"
            + "".join(f"{count:>7,}" for count in removed)
        )

    return filters


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def write_csv(path, records):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)

    print(f"{path.relative_to(ROOT)} ({path.stat().st_size / 1e6:.4f} MB)")


def write_filter_candidates(records, agreement, same_distance, competing_distance, filters):
    write_csv(
        CANDIDATES_PATH,
        [
            {
                **record,
                "agreement_10": round(float(agreement[index]), 4),
                "same_code_distance": round(float(same_distance[index]), 3),
                "competing_code_distance": round(float(competing_distance[index]), 3),
                **{name: int(mask[index]) for name, mask in filters.items()},
            }
            for index, record in enumerate(records)
        ],
    )


# ---------------------------------------------------------------------------
# Visualization
# ---------------------------------------------------------------------------

def iter_polygons(geometry):
    if geometry.geom_type == "Polygon":
        yield geometry

    elif hasattr(geometry, "geoms"):
        for child in geometry.geoms:
            yield from iter_polygons(child)


def save_visualization(boundary, records, coordinates, codes, filters):
    print_heading("SAVING VISUALIZATION")

    is_anchor = np.array([record["source"] == "anchor" for record in records])

    unique_codes = sorted(set(codes))

    rng = np.random.default_rng(42)

    palette = plt.get_cmap("turbo")(np.linspace(0.03, 0.97, len(unique_codes)))
    palette = palette[rng.permutation(len(palette))]

    code_colors = dict(zip(unique_codes, palette))

    fig, axes = plt.subplots(1, 4, figsize=(28, 16))

    panels = [
        ("All validated locations + anchors", np.ones(len(codes), dtype=bool), "code"),
        ("F2 - Distance ratio 1", filters["F2"], "code"),
        ("F5 - Distance ratio 5", filters["F5"], "code"),
        ("F5 - 2-digit prefix", filters["F5"], "prefix"),
    ]

    for ax, (title, mask, coloring) in zip(axes.flat, panels):
        for polygon in iter_polygons(boundary):
            x, y = polygon.exterior.xy

            ax.fill(x, y, facecolor="#eeeeee", edgecolor="#999999", linewidth=0.25)

        for code in unique_codes:
            color = (
                inspection.FIRST_DIGIT_COLORS[code[1]]
                if coloring == "prefix"
                else code_colors[code]
            )

            selected = mask & (codes == code) & ~is_anchor

            ax.scatter(
                coordinates[selected, 0],
                coordinates[selected, 1],
                s=3,
                color=color,
                linewidths=0,
                alpha=0.85,
            )

            anchored = mask & (codes == code) & is_anchor

            ax.scatter(
                coordinates[anchored, 0],
                coordinates[anchored, 1],
                s=14,
                color=color,
                marker="^",
                edgecolors="black",
                linewidths=0.3,
            )

        ax.set_title(f"{title}\n{int(mask.sum()):,} locations")
        ax.set_aspect("equal")
        ax.axis("off")

    fig.tight_layout()
    fig.savefig(VISUALIZATION_PATH, dpi=150, bbox_inches="tight")
    plt.close(fig)

    print(f"Output: {VISUALIZATION_PATH.relative_to(ROOT)}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    sys.stdout.reconfigure(encoding="utf-8")

    started = time.perf_counter()

    inspection.validate_area_codes()

    _, national = inspection.load_counties()

    boundary = prep(national.buffer(inspection.BOUNDARY_BUFFER_M))

    validated = load_validated_observations(boundary)

    retained = filter_dispersed_numbers(validated)

    locations = deduplicate_locations(retained)

    anchors = build_anchors(locations, load_places(boundary))

    records = locations + anchors

    coordinates, codes, agreement, same_distance, competing_distance = (
        calculate_spatial_metrics(records)
    )

    filters = evaluate_filters(records, codes, agreement, same_distance, competing_distance)

    print_heading("WRITING INTERMEDIATE DATA")

    write_csv(VALIDATED_PATH, locations)
    write_csv(ANCHORS_PATH, anchors)

    write_filter_candidates(records, agreement, same_distance, competing_distance, filters)

    save_visualization(national, records, coordinates, codes, filters)

    print_heading("PROCESSING SUMMARY")

    print(f"Area codes: {len(AREA_CODES)}")
    print(f"OSM locations: {len(locations):,}")
    print(f"Town anchors: {len(anchors):,}")
    print("No final filtering strategy has been selected.")
    print("No files were written to the public directory.")
    print(f"Elapsed: {time.perf_counter() - started:.2f}s")


if __name__ == "__main__":
    main()
