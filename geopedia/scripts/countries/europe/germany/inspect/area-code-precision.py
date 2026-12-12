"""
Evaluate whether precision adjustment can repair Germany's
telephone area code coverage topology.

No source data is modified and no production files are created.
"""

import json
from collections import defaultdict
from pathlib import Path
from time import perf_counter

import numpy as np
import shapely

from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform, unary_union


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT / "data/raw/countries/germany/onb.geojson"
)

PRECISION_GRIDS = (
    0.01,
    0.1,
    0.5,
    1,
    5,
    10,
)

TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
)


def print_section(title):
    print(f"\n{'=' * 70}")
    print(title)
    print("=" * 70)


def load_geometries():
    with INPUT_PATH.open(
        "r",
        encoding="utf-8-sig",
    ) as file:
        data = json.load(file)

    groups = defaultdict(list)

    for feature in data["features"]:
        code = feature["properties"]["ONB_NUMMER"]

        groups[code].append(
            shape(feature["geometry"])
        )

    codes = []
    geometries = []

    for code, parts in sorted(groups.items()):
        geometry = (
            parts[0]
            if len(parts) == 1
            else unary_union(parts)
        )

        codes.append(code)
        geometries.append(geometry)

    return codes, np.asarray(
        geometries,
        dtype=object,
    )


def inspect_coverage(geometries):
    invalid_edges = shapely.coverage_invalid_edges(
        geometries
    )

    invalid_count = int(
        np.count_nonzero(
            ~shapely.is_empty(invalid_edges)
        )
    )

    invalid_length = float(
        shapely.length(invalid_edges).sum()
    )

    return {
        "valid": bool(
            shapely.coverage_is_valid(geometries)
        ),
        "invalid_count": invalid_count,
        "invalid_length": invalid_length,
    }


def inspect_original_coverage(geometries):
    print_section("ORIGINAL WGS84 COVERAGE")

    result = inspect_coverage(geometries)

    print(f"Valid coverage: {result['valid']}")

    print(
        f"Features with invalid edges: "
        f"{result['invalid_count']:,}"
    )

    print(
        f"Invalid individual geometries: "
        f"{np.count_nonzero(~shapely.is_valid(geometries)):,}"
    )

    print(
        f"Coordinates: "
        f"{shapely.get_num_coordinates(geometries).sum():,}"
    )


def project_geometries(geometries):
    return np.asarray([
        transform(
            TRANSFORMER.transform,
            geometry,
        )
        for geometry in geometries
    ], dtype=object)


def inspect_projected_coverage(geometries):
    print_section("PROJECTED EPSG:3035 COVERAGE")

    result = inspect_coverage(geometries)

    print(f"Valid coverage: {result['valid']}")

    print(
        f"Features with invalid edges: "
        f"{result['invalid_count']:,}"
    )

    print(
        f"Invalid edge length: "
        f"{result['invalid_length']:,.3f} m"
    )

    print(
        f"Invalid individual geometries: "
        f"{np.count_nonzero(~shapely.is_valid(geometries)):,}"
    )


def inspect_precision(codes, geometries):
    print_section("PRECISION GRID EXPERIMENTS")

    original_areas = shapely.area(geometries)
    original_total_area = original_areas.sum()

    original_coordinates = int(
        shapely.get_num_coordinates(
            geometries
        ).sum()
    )

    for grid_size in PRECISION_GRIDS:
        start = perf_counter()

        print(f"\nPrecision grid: {grid_size} m")

        try:
            adjusted = shapely.set_precision(
                geometries,
                grid_size=grid_size,
                mode="valid_output",
            )

            invalid_count = int(
                np.count_nonzero(
                    ~shapely.is_valid(adjusted)
                )
            )

            empty_count = int(
                np.count_nonzero(
                    shapely.is_empty(adjusted)
                )
            )

            coordinates = int(
                shapely.get_num_coordinates(
                    adjusted
                ).sum()
            )

            coverage = inspect_coverage(adjusted)

            adjusted_areas = shapely.area(adjusted)

            area_change = (
                adjusted_areas.sum()
                - original_total_area
            ) / original_total_area * 100

            individual_changes = (
                np.abs(
                    adjusted_areas - original_areas
                ) / original_areas * 100
            )

            worst_index = int(
                np.argmax(individual_changes)
            )

            # Remove the precision model before comparison
            # so that the original geometry is not snapped
            # to the experimental grid during the overlay.
            comparison_geometries = shapely.set_precision(
                adjusted,
                grid_size=0,
            )

            changed_areas = shapely.area(
                shapely.symmetric_difference(
                    geometries,
                    comparison_geometries,
                )
            )

            geographic_change = (
                changed_areas.sum()
                / original_total_area
                * 100
            )

            print(
                f"  Valid coverage: "
                f"{coverage['valid']}"
            )

            print(
                f"  Features with invalid edges: "
                f"{coverage['invalid_count']:,}"
            )

            print(
                f"  Invalid edge length: "
                f"{coverage['invalid_length']:,.3f} m"
            )

            print(
                f"  Invalid geometries: "
                f"{invalid_count:,}"
            )

            print(
                f"  Empty geometries: "
                f"{empty_count:,}"
            )

            print(
                f"  Coordinates: "
                f"{coordinates:,}"
            )

            print(
                f"  Coordinate reduction: "
                f"{(1 - coordinates / original_coordinates):.4%}"
            )

            print(
                f"  Total area change: "
                f"{area_change:+.8f}%"
            )

            print(
                f"  Mean individual area change: "
                f"{individual_changes.mean():.8f}%"
            )

            print(
                f"  Maximum individual area change: "
                f"{individual_changes[worst_index]:.8f}% "
                f"({codes[worst_index]})"
            )

            print(
                f"  Area-weighted geographic change: "
                f"{geographic_change:.8f}%"
            )

        except shapely.errors.GEOSException as error:
            print(f"  GEOS error: {error}")

        print(
            f"  Time: "
            f"{perf_counter() - start:.2f} seconds"
        )


def main():
    print("Inspecting Germany's area code precision...")

    print(f"Shapely version: {shapely.__version__}")
    print(f"GEOS version: {shapely.geos_version_string}")

    codes, geographic_geometries = load_geometries()

    print(f"Loaded area codes: {len(codes):,}")

    inspect_original_coverage(
        geographic_geometries
    )

    projected_geometries = project_geometries(
        geographic_geometries
    )

    inspect_projected_coverage(
        projected_geometries
    )

    inspect_precision(
        codes,
        projected_geometries,
    )

    print_section("INSPECTION COMPLETE")


if __name__ == "__main__":
    main()