"""
Normalize and spatially filter Irish telephone observations.

Validates geographic area codes and subscriber number lengths,
removes geographically dispersed telephone numbers, and evaluates
nearest-neighbor filtering strategies.

Inputs:
    data/intermediate/countries/ireland/area-codes/
        raw-phone-observations.csv

    public/data/countries/ireland/geojson/
        counties.geojson

Outputs:
    data/intermediate/countries/ireland/area-codes/
        validated-phone-observations.csv
        spatial-filter-candidates.csv
        phone-observations-comparison.png

Usage:
    python scripts/countries/europe/ireland/process/filter-phone-observations.py
"""

import csv
import importlib.util
import time

from collections import Counter, defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from pyproj import Transformer
from scipy.spatial import cKDTree
from scipy.spatial.distance import pdist
from shapely import intersects_xy
from shapely.ops import transform


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = (
    ROOT
    / "data/intermediate/countries/ireland/area-codes"
)

INPUT_PATH = DATA_DIR / "raw-phone-observations.csv"

VALIDATED_PATH = (
    DATA_DIR / "validated-phone-observations.csv"
)

CANDIDATES_PATH = (
    DATA_DIR / "spatial-filter-candidates.csv"
)

VISUALIZATION_PATH = (
    DATA_DIR / "phone-observations-comparison.png"
)

EXPECTED_AREA_CODES = 49

MAX_NUMBER_SPREAD_METERS = 50_000

NEIGHBOR_COUNT = 10

SUBSCRIBER_LENGTH_GROUPS = {
    5: (
        "022", "024", "025", "026", "027", "028", "029",
        "0402", "0404", "047", "0504", "0505", "058",
        "062", "063", "067", "068", "069", "093",
        "095", "096", "097", "098", "099",
    ),
    6: (
        "045", "051", "061", "091",
    ),
    7: (
        "01", "021", "023", "041", "042", "043", "044",
        "046", "049", "052", "053", "056", "057",
        "059", "064", "065", "066", "071", "074",
        "090", "094",
    ),
}

SUBSCRIBER_LENGTHS = {
    code: length
    for length, codes in SUBSCRIBER_LENGTH_GROUPS.items()
    for code in codes
}

AREA_CODES = sorted(
    SUBSCRIBER_LENGTHS,
    key=lambda code: (-len(code), code),
)

TO_METRIC = Transformer.from_crs(
    4326,
    2157,
    always_xy=True,
)


# ---------------------------------------------------------------------------
# Reuse existing inspection utilities
# ---------------------------------------------------------------------------

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "inspect/phone-observations.py"
)

spec = importlib.util.spec_from_file_location(
    "phone_observations",
    MODULE_PATH,
)

inspection = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inspection)

print_heading = inspection.print_heading


# ---------------------------------------------------------------------------
# Telephone validation
# ---------------------------------------------------------------------------

def validate_number(number):
    for code in AREA_CODES:
        if not number.startswith(code):
            continue

        subscriber = number[len(code):]

        if len(subscriber) != SUBSCRIBER_LENGTHS[code]:
            return None, "invalid_subscriber_length"

        return code, "valid"

    return None, "non_geographic_or_unknown"


def load_validated_observations(boundary):
    print_heading("TELEPHONE NUMBER VALIDATION")

    statistics = Counter()
    rejected_lengths = Counter()

    records = []

    with INPUT_PATH.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            statistics["raw_rows"] += 1

            longitude = float(row["longitude"])
            latitude = float(row["latitude"])

            if not intersects_xy(
                boundary,
                longitude,
                latitude,
            ):
                statistics["outside_republic"] += 1
                continue

            statistics["inside_republic"] += 1

            raw_numbers = [
                value.strip()
                for value in inspection.NUMBER_SEPARATOR.split(
                    row["value"]
                )
                if value.strip()
            ]

            for raw_number in raw_numbers:
                statistics["number_candidates"] += 1

                number, reason = (
                    inspection.normalize_number(raw_number)
                )

                if number is None:
                    statistics[reason] += 1
                    continue

                area_code, reason = validate_number(number)

                if area_code is None:
                    statistics[reason] += 1

                    if reason == "invalid_subscriber_length":
                        for code in AREA_CODES:
                            if number.startswith(code):
                                rejected_lengths[code] += 1
                                break

                    continue

                x, y = TO_METRIC.transform(
                    longitude,
                    latitude,
                )

                records.append({
                    "area_code": area_code,
                    "number": number,
                    "longitude": longitude,
                    "latitude": latitude,
                    "x": x,
                    "y": y,
                })

                statistics["valid"] += 1

    for key, count in statistics.items():
        print(f"  {key:<35} {count:>8,}")

    print("\nInvalid subscriber lengths by area code:")

    for code, count in sorted(rejected_lengths.items()):
        print(f"  {code:<8} {count:>6,}")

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
        coordinates = np.array([
            (record["x"], record["y"])
            for record in observations
        ])

        coordinates = np.unique(
            coordinates,
            axis=0,
        )

        if len(coordinates) < 2:
            continue

        max_distance = float(
            pdist(coordinates).max()
        )

        if max_distance > MAX_NUMBER_SPREAD_METERS:
            rejected_numbers.add(number)

            rejected_by_code[
                observations[0]["area_code"]
            ] += len(observations)

    retained = [
        record
        for record in records
        if record["number"] not in rejected_numbers
    ]

    print(
        f"Maximum allowed number spread: "
        f"{MAX_NUMBER_SPREAD_METERS / 1000:.0f} km"
    )

    print(f"Unique telephone numbers: {len(by_number):,}")
    print(f"Rejected numbers: {len(rejected_numbers):,}")
    print(f"Rejected observations: {len(records) - len(retained):,}")
    print(f"Retained observations: {len(retained):,}")

    print("\nRejected observations by area code:")

    for code, count in sorted(rejected_by_code.items()):
        print(f"  {code:<8} {count:>6,}")

    return retained


# ---------------------------------------------------------------------------
# Spatial deduplication
# ---------------------------------------------------------------------------

def deduplicate_locations(records):
    print_heading("SPATIAL DEDUPLICATION")

    by_location = defaultdict(list)

    for record in records:
        key = (
            record["longitude"],
            record["latitude"],
        )

        by_location[key].append(record)

    locations = []
    conflicting_locations = 0
    tied_locations = 0

    for observations in by_location.values():
        numbers_by_code = defaultdict(set)

        for record in observations:
            numbers_by_code[
                record["area_code"]
            ].add(record["number"])

        counts = {
            code: len(numbers)
            for code, numbers in numbers_by_code.items()
        }

        if len(counts) > 1:
            conflicting_locations += 1

        maximum_count = max(counts.values())

        winners = [
            code
            for code, count in counts.items()
            if count == maximum_count
        ]

        # Do not arbitrarily assign a location when
        # competing area codes have equal support.
        if len(winners) != 1:
            tied_locations += 1
            continue

        area_code = winners[0]

        representative = next(
            record
            for record in observations
            if record["area_code"] == area_code
        )

        locations.append({
            "area_code": area_code,
            "longitude": representative["longitude"],
            "latitude": representative["latitude"],
            "x": representative["x"],
            "y": representative["y"],
            "number_count": maximum_count,
        })

    locations.sort(
        key=lambda record: (
            record["area_code"],
            record["longitude"],
            record["latitude"],
        )
    )

    print(f"Input observations: {len(records):,}")
    print(f"Unique coordinate locations: {len(by_location):,}")
    print(f"Conflicting locations: {conflicting_locations:,}")
    print(f"Unresolved tied locations: {tied_locations:,}")
    print(f"Retained locations: {len(locations):,}")

    return locations


# ---------------------------------------------------------------------------
# Nearest-neighbor analysis
# ---------------------------------------------------------------------------

def calculate_spatial_metrics(records):
    print_heading("NEAREST-NEIGHBOR ANALYSIS")

    coordinates = np.array([
        (record["x"], record["y"])
        for record in records
    ])

    codes = np.array([
        record["area_code"]
        for record in records
    ])

    if len(records) <= NEIGHBOR_COUNT:
        raise ValueError("Insufficient observations")

    tree = cKDTree(coordinates)

    _, indices = tree.query(
        coordinates,
        k=NEIGHBOR_COUNT + 1,
    )

    neighbor_indices = np.array([
        row[row != index][:NEIGHBOR_COUNT]
        for index, row in enumerate(indices)
    ])

    agreement = (
        codes[neighbor_indices]
        == codes[:, None]
    ).mean(axis=1)

    same_code_distance = np.full(
        len(records),
        np.inf,
    )

    competing_code_distance = np.full(
        len(records),
        np.inf,
    )

    for code in sorted(set(codes)):
        own_indices = np.flatnonzero(codes == code)
        other_indices = np.flatnonzero(codes != code)

        if len(own_indices) > 1:
            own_tree = cKDTree(
                coordinates[own_indices]
            )

            distances, _ = own_tree.query(
                coordinates[own_indices],
                k=2,
            )

            same_code_distance[own_indices] = (
                distances[:, 1]
            )

        if len(other_indices):
            other_tree = cKDTree(
                coordinates[other_indices]
            )

            distances, _ = other_tree.query(
                coordinates[own_indices],
                k=1,
            )

            competing_code_distance[own_indices] = (
                distances
            )

    print(f"Neighbors evaluated: {NEIGHBOR_COUNT}")

    print(
        f"Mean neighbor agreement: "
        f"{agreement.mean() * 100:.3f}%"
    )

    print("\nNeighbor agreement distribution:")

    for value, count in sorted(
        Counter(agreement).items()
    ):
        print(f"  {value * 100:>5.0f}%: {count:>8,}")

    return (
        coordinates,
        codes,
        agreement,
        same_code_distance,
        competing_code_distance,
    )


# ---------------------------------------------------------------------------
# Filtering strategies
# ---------------------------------------------------------------------------

def evaluate_filters(
    codes,
    agreement,
    same_distance,
    competing_distance,
):
    print_heading("SPATIAL FILTER COMPARISON")

    has_same_code = np.isfinite(same_distance)

    filters = {
        "F1": agreement >= 0.6,

        "F2": (
            (agreement >= 0.6)
            | (
                has_same_code
                & (same_distance <= competing_distance)
            )
        ),

        "F3": (
            (agreement >= 0.6)
            | (
                has_same_code
                & (same_distance <= competing_distance * 2)
            )
        ),

        "F4": (
            (agreement >= 0.6)
            | (
                has_same_code
                & (same_distance <= competing_distance * 3)
            )
        ),

        "F5": (
            (agreement >= 0.6)
            | (
                has_same_code
                & (same_distance <= competing_distance * 5)
            )
        ),
    }

    print(
        f"{'Filter':<10}"
        f"{'Retained':>12}"
        f"{'Removed':>12}"
        f"{'Retention':>12}"
        f"{'Codes':>10}"
    )

    print("-" * 60)

    for name, mask in filters.items():
        retained = int(mask.sum())

        print(
            f"{name:<10}"
            f"{retained:>12,}"
            f"{len(codes) - retained:>12,}"
            f"{retained / len(codes) * 100:>11.3f}%"
            f"{len(set(codes[mask])):>10}"
        )

    print_heading("RETENTION BY AREA CODE")

    print(
        f"{'Code':<8}"
        f"{'Original':>10}"
        + "".join(
            f"{name:>8}"
            for name in filters
        )
    )

    print("-" * 65)

    for code in sorted(set(codes)):
        code_mask = codes == code

        counts = [
            int((code_mask & mask).sum())
            for mask in filters.values()
        ]

        print(
            f"{code:<8}"
            f"{int(code_mask.sum()):>10,}"
            + "".join(
                f"{count:>8,}"
                for count in counts
            )
        )

    return filters


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def write_csv(path, records):
    if not records:
        raise ValueError(
            f"No records available for {path.name}"
        )

    with path.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(records[0]),
        )

        writer.writeheader()
        writer.writerows(records)

    print(
        f"{path.relative_to(ROOT)} "
        f"({path.stat().st_size / 1e6:.4f} MB)"
    )


def write_filter_candidates(
    records,
    agreement,
    same_distance,
    competing_distance,
    filters,
):
    output = []

    for index, record in enumerate(records):
        output.append({
            **record,

            "agreement_10": round(
                float(agreement[index]),
                4,
            ),

            "same_code_distance": round(
                float(same_distance[index]),
                3,
            ),

            "competing_code_distance": round(
                float(competing_distance[index]),
                3,
            ),

            **{
                name: int(mask[index])
                for name, mask in filters.items()
            },
        })

    write_csv(
        CANDIDATES_PATH,
        output,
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


def save_visualization(
    boundary,
    coordinates,
    codes,
    filters,
):
    print_heading("SAVING VISUALIZATION")

    metric_boundary = transform(
        TO_METRIC.transform,
        boundary,
    )

    prefix_colors = {
        "01": "#946b32",
        "02": "#7777e8",
        "04": "#a5ad19",
        "05": "#8749ad",
        "06": "#75ad45",
        "07": "#246a39",
        "09": "#bd4135",
    }

    unique_codes = sorted(set(codes))

    rng = np.random.default_rng(42)

    palette = plt.get_cmap("turbo")(
        np.linspace(0.03, 0.97, len(unique_codes))
    )

    palette = palette[
        rng.permutation(len(palette))
    ]

    code_colors = dict(
        zip(unique_codes, palette)
    )

    fig, axes = plt.subplots(
        2,
        3,
        figsize=(18, 14),
    )

    panels = [
        (
            "All validated locations",
            np.ones(len(codes), dtype=bool),
            False,
        ),
        (
            "F1 - Neighbor agreement",
            filters["F1"],
            False,
        ),
        (
            "F2 - Distance ratio 1",
            filters["F2"],
            False,
        ),
        (
            "F3 - Distance ratio 2",
            filters["F3"],
            False,
        ),
        (
            "F5 - Distance ratio 5",
            filters["F5"],
            False,
        ),
        (
            "F5 - Area code prefixes",
            filters["F5"],
            True,
        ),
    ]

    for ax, (title, mask, use_prefix) in zip(
        axes.flat,
        panels,
    ):
        for polygon in iter_polygons(metric_boundary):
            x, y = polygon.exterior.xy

            ax.fill(
                x,
                y,
                facecolor="#eeeeee",
                edgecolor="#999999",
                linewidth=0.25,
            )

        for code in unique_codes:
            selected = mask & (codes == code)

            if not selected.any():
                continue

            color = (
                prefix_colors[code[:2]]
                if use_prefix
                else code_colors[code]
            )

            ax.scatter(
                coordinates[selected, 0],
                coordinates[selected, 1],
                s=4,
                color=color,
                linewidths=0,
                alpha=0.85,
            )

        ax.set_title(
            f"{title}\n{int(mask.sum()):,} locations"
        )

        ax.set_aspect("equal")
        ax.axis("off")

    fig.tight_layout()

    fig.savefig(
        VISUALIZATION_PATH,
        dpi=180,
        bbox_inches="tight",
    )

    plt.close(fig)

    print(
        f"Output: "
        f"{VISUALIZATION_PATH.relative_to(ROOT)}"
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    started = time.perf_counter()

    if len(SUBSCRIBER_LENGTHS) != EXPECTED_AREA_CODES:
        raise ValueError(
            "Unexpected configured area code count"
        )

    boundary = inspection.load_national_boundary()

    validated = load_validated_observations(
        boundary
    )

    retained = filter_dispersed_numbers(
        validated
    )

    records = deduplicate_locations(
        retained
    )

    represented = {
        record["area_code"]
        for record in records
    }

    missing = (
        set(AREA_CODES) - represented
    )

    print(f"\nRepresented area codes: {len(represented)}")

    if missing:
        print(
            "Missing area codes: "
            + ", ".join(sorted(missing))
        )

    (
        coordinates,
        codes,
        agreement,
        same_distance,
        competing_distance,
    ) = calculate_spatial_metrics(records)

    filters = evaluate_filters(
        codes,
        agreement,
        same_distance,
        competing_distance,
    )

    print_heading("WRITING INTERMEDIATE DATA")

    write_csv(
        VALIDATED_PATH,
        records,
    )

    write_filter_candidates(
        records,
        agreement,
        same_distance,
        competing_distance,
        filters,
    )

    save_visualization(
        boundary,
        coordinates,
        codes,
        filters,
    )

    print_heading("PROCESSING COMPLETE")

    print(
        "No final filtering strategy has been selected."
    )

    print(
        "No files were written to the public directory."
    )

    print(
        f"Elapsed: "
        f"{time.perf_counter() - started:.2f}s"
    )


if __name__ == "__main__":
    main()