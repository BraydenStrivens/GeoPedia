"""
Inspect overlapping and identical postal code geometries.

Determines whether multiple postal codes share geographic
areas and whether multi-answer quizzes are necessary.

Reuses the loading and repair functions from
postal-code-alignment.py.
"""

import importlib.util

from pathlib import Path
from time import perf_counter

import numpy as np
import shapely

from shapely.strtree import STRtree


SCRIPT_DIR = Path(__file__).resolve().parent

ALIGNMENT_SCRIPT = (
    SCRIPT_DIR / "postal-code-alignment.py"
)

MIN_REPORT_AREA = 0.000001

PRECISION_GRID = 0.1

LOW_ALIGNMENT_CODES = (
    "87568",
    "87569",
    "87567",
    "87491",
)

MAX_EXAMPLES = 50


def load_alignment_module():
    spec = importlib.util.spec_from_file_location(
        "postal_code_alignment",
        ALIGNMENT_SCRIPT,
    )

    module = importlib.util.module_from_spec(spec)

    spec.loader.exec_module(module)

    return module


def print_section(title):
    print(f"\n{'=' * 70}")
    print(title)
    print("=" * 70)


def inspect_overlaps(codes, geometries):
    print_section("POSTAL CODE OVERLAPS")

    tree = STRtree(geometries)

    areas = shapely.area(geometries)

    pairs = tree.query(
        geometries,
        predicate="intersects",
    )

    # Inspect each pair only once.
    mask = pairs[0] < pairs[1]

    left_indices = pairs[0][mask]
    right_indices = pairs[1][mask]

    print(
        f"Intersecting feature pairs: "
        f"{len(left_indices):,}"
    )

    overlaps = []
    identical_pairs = []

    for left, right in zip(
        left_indices,
        right_indices,
    ):
        left = int(left)
        right = int(right)

        first = geometries[left]
        second = geometries[right]

        if first.equals(second):
            identical_pairs.append((
                codes[left],
                codes[right],
                areas[left],
            ))

        overlap = shapely.intersection(
            first,
            second,
        ).area

        if overlap <= MIN_REPORT_AREA:
            continue

        left_percentage = (
            overlap / areas[left] * 100
        )

        right_percentage = (
            overlap / areas[right] * 100
        )

        overlaps.append({
            "left": codes[left],
            "right": codes[right],
            "area": overlap,
            "left_percentage": left_percentage,
            "right_percentage": right_percentage,
        })

    print(
        f"Identical geometry pairs: "
        f"{len(identical_pairs):,}"
    )

    print(
        f"Positive-area overlapping pairs: "
        f"{len(overlaps):,}"
    )

    total_overlap = sum(
        item["area"] for item in overlaps
    )

    print(
        f"Total pairwise overlap area: "
        f"{total_overlap:,.6f} m2"
    )

    if identical_pairs:
        print("\nIdentical geometry pairs:")

        for first, second, area in identical_pairs:
            print(
                f"  {first} / {second}: "
                f"{area:,.6f} m2"
            )

    print("\nOverlap area thresholds:")

    for threshold in (
        0.01,
        1,
        10,
        100,
        1000,
        10000,
        100000,
    ):
        count = sum(
            item["area"] >= threshold
            for item in overlaps
        )

        print(
            f"  >= {threshold:,} m2: "
            f"{count:,}"
        )

    print("\nOverlap percentage thresholds:")
    print("Based on the smaller feature.")

    for threshold in (
        0.1,
        1,
        5,
        10,
        25,
        50,
        90,
        99,
        99.99,
    ):
        count = sum(
            max(
                item["left_percentage"],
                item["right_percentage"],
            ) >= threshold
            for item in overlaps
        )

        print(
            f"  >= {threshold}%: "
            f"{count:,}"
        )

    print("\nLargest overlaps by area:")

    ranked = sorted(
        overlaps,
        key=lambda item: item["area"],
        reverse=True,
    )

    for item in ranked[:MAX_EXAMPLES]:
        print(
            f"  {item['left']} / {item['right']}: "
            f"{item['area']:,.6f} m2 "
            f"({item['left_percentage']:.8f}% / "
            f"{item['right_percentage']:.8f}%)"
        )

    print("\nLargest overlaps by percentage:")

    ranked = sorted(
        overlaps,
        key=lambda item: max(
            item["left_percentage"],
            item["right_percentage"],
        ),
        reverse=True,
    )

    for item in ranked[:MAX_EXAMPLES]:
        print(
            f"  {item['left']} / {item['right']}: "
            f"{item['area']:,.6f} m2 "
            f"({item['left_percentage']:.8f}% / "
            f"{item['right_percentage']:.8f}%)"
        )


def inspect_precision_topology(codes, geometries):
    print_section("TOPOLOGY AFTER PRECISION ADJUSTMENT")

    adjusted = shapely.set_precision(
        geometries,
        grid_size=PRECISION_GRID,
        mode="valid_output",
    )

    invalid_edges = shapely.coverage_invalid_edges(
        adjusted
    )

    invalid_indices = np.flatnonzero(
        ~shapely.is_empty(invalid_edges)
    )

    print(f"Precision grid: {PRECISION_GRID} m")

    print(
        f"Valid coverage: "
        f"{shapely.coverage_is_valid(adjusted)}"
    )

    print(
        f"Features with invalid edges: "
        f"{len(invalid_indices):,}"
    )

    tree = STRtree(adjusted)

    repair_indices = set()

    for index in invalid_indices:
        index = int(index)

        geometry = adjusted[index]
        edges = invalid_edges[index]

        neighbors = tree.query(
            geometry,
            predicate="intersects",
        )

        repair_indices.add(index)

        repair_indices.update(
            int(neighbor)
            for neighbor in neighbors
        )

        neighbor_codes = sorted(
            codes[int(neighbor)]
            for neighbor in neighbors
            if int(neighbor) != index
        )

        print(f"\nPostal code: {codes[index]}")

        print(
            f"  Invalid edge length: "
            f"{edges.length:,.6f} m"
        )

        print(
            f"  Area: "
            f"{geometry.area / 1_000_000:.8f} km2"
        )

        print(
            f"  Neighboring postal codes: "
            f"{', '.join(neighbor_codes)}"
        )

    print(
        f"\nPotential localized repair features: "
        f"{len(repair_indices):,}"
    )

    print(
        f"Repair candidates: "
        f"{', '.join(sorted(codes[i] for i in repair_indices))}"
    )


def inspect_low_alignment_codes(codes, geometries):
    print_section("LOW STATE ALIGNMENT POSTAL CODES")

    from pyproj import Transformer

    to_wgs84 = Transformer.from_crs(
        "EPSG:3035",
        "EPSG:4326",
        always_xy=True,
    )

    index_by_code = {
        code: index
        for index, code in enumerate(codes)
    }

    for code in LOW_ALIGNMENT_CODES:
        index = index_by_code[code]

        geometry = geometries[index]

        point = geometry.representative_point()

        longitude, latitude = to_wgs84.transform(
            point.x,
            point.y,
        )

        print(f"\nPostal code: {code}")

        print(
            f"  Area: "
            f"{geometry.area / 1_000_000:.8f} km2"
        )

        print(f"  Longitude: {longitude:.6f}")
        print(f"  Latitude: {latitude:.6f}")


def main():
    start = perf_counter()

    alignment = load_alignment_module()

    groups = alignment.load_postal_codes()

    codes, geometries = (
        alignment.dissolve_duplicates(groups)
    )

    del groups

    inspect_overlaps(
        codes,
        geometries,
    )

    inspect_precision_topology(
        codes,
        geometries,
    )

    inspect_low_alignment_codes(
        codes,
        geometries,
    )

    print_section("INSPECTION COMPLETE")

    print(
        f"Total time: "
        f"{perf_counter() - start:.2f} seconds"
    )


if __name__ == "__main__":
    main()