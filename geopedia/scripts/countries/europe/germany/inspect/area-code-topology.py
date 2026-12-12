"""
Inspect Germany's telephone area code coverage topology
and evaluate potential simplification tolerances.

This script does not modify the source data or generate
production GeoJSON files.
"""

import json
from collections import defaultdict
from pathlib import Path
from time import perf_counter

import numpy as np
import shapely

from pyproj import Transformer
from shapely.geometry import shape, mapping
from shapely.ops import transform, unary_union


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/intermediate/countries/germany/area-codes"
    / "repaired-area-codes.geojson"
)

SIMPLIFICATION_TOLERANCES = (
    10,
    25,
    50,
    75,
    100,
    150,
    200,
    300,
    500,
)

TO_METRES = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
)

TO_WGS84 = Transformer.from_crs(
    "EPSG:3035",
    "EPSG:4326",
    always_xy=True,
)


def print_section(title):
    print(f"\n{'=' * 70}")
    print(title)
    print("=" * 70)


def load_area_codes():
    with INPUT_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    records = sorted(
        data["features"],
        key=lambda feature: feature["properties"]["code"],
    )

    codes = []
    geometries = []

    for feature in records:
        code = feature["properties"]["code"]
        geometry = shape(feature["geometry"])

        codes.append(code)
        geometries.append(geometry)

    if len(codes) != 5200:
        raise RuntimeError(
            f"Expected 5,200 area codes, found {len(codes):,}."
        )

    if len(set(codes)) != len(codes):
        raise RuntimeError("Duplicate area codes detected.")

    return codes, np.asarray(
        geometries,
        dtype=object,
    )


def inspect_coverage(codes, geometries):
    print_section("COVERAGE TOPOLOGY")

    valid = bool(
        shapely.coverage_is_valid(geometries)
    )

    print(f"Valid coverage: {valid}")

    invalid_edges = shapely.coverage_invalid_edges(
        geometries
    )

    invalid_indices = np.flatnonzero(
        ~shapely.is_empty(invalid_edges)
    )

    total_invalid_length = float(
        np.sum(shapely.length(invalid_edges))
    )

    print(
        f"Features with invalid edges: "
        f"{len(invalid_indices):,}"
    )

    print(
        f"Total invalid edge length: "
        f"{total_invalid_length:,.3f} m"
    )

    if len(invalid_indices):
        ranked_indices = sorted(
            invalid_indices,
            key=lambda index: invalid_edges[index].length,
            reverse=True,
        )

        print("\nLargest invalid edge lengths:")

        for index in ranked_indices[:20]:
            print(
                f"  {codes[index]}: "
                f"{invalid_edges[index].length:,.3f} m"
            )

    return valid


def estimate_geojson_size(codes, geometries):
    features = []

    for code, geometry in zip(codes, geometries):
        geographic_geometry = transform(
            TO_WGS84.transform,
            geometry,
        )

        features.append({
            "type": "Feature",
            "id": code,
            "properties": {
                "code": code,
                "prefix1": code[:1],
                "prefix2": code[:2],
                "prefix3": code[:3],
                "prefix4": code[:4],
            },
            "geometry": mapping(geographic_geometry),
        })

    serialized = json.dumps(
        {
            "type": "FeatureCollection",
            "features": features,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return len(serialized.encode("utf-8"))


def inspect_simplification(codes, geometries):
    print_section("SIMPLIFICATION EXPERIMENTS")

    original_coordinates = int(
        shapely.get_num_coordinates(geometries).sum()
    )

    original_areas = shapely.area(geometries)

    original_total_area = float(
        original_areas.sum()
    )

    print(
        f"Original coordinates: "
        f"{original_coordinates:,}"
    )

    print(
        f"Original total area: "
        f"{original_total_area / 1_000_000:,.6f} km²"
    )

    for tolerance in SIMPLIFICATION_TOLERANCES:
        start = perf_counter()

        simplified = shapely.coverage_simplify(
            geometries,
            tolerance=tolerance,
            simplify_boundary=True,
        )

        coordinates = int(
            shapely.get_num_coordinates(
                simplified
            ).sum()
        )

        coordinate_reduction = (
            1 - coordinates / original_coordinates
        ) * 100

        simplified_areas = shapely.area(simplified)

        total_area_change = (
            simplified_areas.sum()
            - original_total_area
        ) / original_total_area * 100

        individual_area_changes = (
            np.abs(
                simplified_areas - original_areas
            ) / original_areas * 100
        )

        # Measure geographic changes even when the
        # original and simplified areas are similar.
        changed_areas = shapely.area(
            shapely.symmetric_difference(
                geometries,
                simplified,
            )
        )

        relative_changes = (
            changed_areas / original_areas * 100
        )

        invalid_count = int(
            np.count_nonzero(
                ~shapely.is_valid(simplified)
            )
        )

        empty_count = int(
            np.count_nonzero(
                shapely.is_empty(simplified)
            )
        )

        coverage_valid = bool(
            shapely.coverage_is_valid(simplified)
        )

        size = estimate_geojson_size(
            codes,
            simplified,
        )

        worst_index = int(
            np.argmax(relative_changes)
        )

        elapsed = perf_counter() - start

        print(f"\nTolerance: {tolerance} m")

        print(f"  Coordinates: {coordinates:,}")

        print(
            f"  Coordinate reduction: "
            f"{coordinate_reduction:.2f}%"
        )

        print(
            f"  Estimated GeoJSON size: "
            f"{size / 1_000_000:.4f} MB"
        )

        print(
            f"  Total area change: "
            f"{total_area_change:+.6f}%"
        )

        print(
            f"  Mean individual area change: "
            f"{individual_area_changes.mean():.6f}%"
        )

        print(
            f"  Maximum individual area change: "
            f"{individual_area_changes.max():.6f}%"
        )

        print(
            f"  Mean geographic change: "
            f"{relative_changes.mean():.6f}%"
        )

        print(
            f"  95th percentile geographic change: "
            f"{np.percentile(relative_changes, 95):.6f}%"
        )

        print(
            f"  Area-weighted geographic change: "
            f"{changed_areas.sum() / original_total_area:.6%}"
        )

        print(
            f"  Maximum geographic change: "
            f"{relative_changes[worst_index]:.6f}% "
            f"({codes[worst_index]})"
        )

        print(
            f"  Invalid geometries: {invalid_count}"
        )

        print(
            f"  Empty geometries: {empty_count}"
        )

        print(
            f"  Valid coverage: {coverage_valid}"
        )

        print(f"  Time: {elapsed:.2f} seconds")


def main():
    print("Inspecting Germany's area code topology...")

    print(f"Shapely version: {shapely.__version__}")
    print(f"GEOS version: {shapely.geos_version_string}")

    if not hasattr(shapely, "coverage_is_valid"):
        raise RuntimeError(
            "Shapely 2.1 or newer is required."
        )

    codes, geometries = load_area_codes()

    print(f"Loaded unique area codes: {len(codes):,}")

    valid_count = int(
        np.count_nonzero(
            shapely.is_valid(geometries)
        )
    )

    print(f"Valid geometries: {valid_count:,}")

    print(
        f"Coordinates: "
        f"{shapely.get_num_coordinates(geometries).sum():,}"
    )

    if valid_count != len(geometries):
        raise RuntimeError(
            "Invalid individual geometries detected."
        )

    coverage_valid = inspect_coverage(
        codes,
        geometries,
    )

    if coverage_valid:
        inspect_simplification(
            codes,
            geometries,
        )

    else:
        print_section("SIMPLIFICATION SKIPPED")

        print(
            "The coverage contains invalid shared edges."
        )

        print(
            "Topology must be repaired before "
            "coverage simplification can be evaluated."
        )

    print_section("INSPECTION COMPLETE")


if __name__ == "__main__":
    main()