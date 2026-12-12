"""
Evaluate topology-preserving simplification tolerances
for Germany's repaired postal code coverage.

Inspects:
    - Shared-edge topology
    - Individual geometry validity
    - Coordinate reduction
    - Geographic changes
    - Estimated production GeoJSON size

Does not modify or write any datasets.
"""

import json
import re
import sys

from pathlib import Path
from time import perf_counter

import ijson
import numpy as np
import shapely

from pyproj import Transformer
from shapely.geometry import shape, mapping
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/intermediate/countries/germany/postal-codes"
    / "repaired-postal-codes.geojson"
)

EXPECTED_COUNT = 8175

SIMPLIFICATION_TOLERANCES = ()

PROTECTED_TOLERANCES = (
    40,
    45,
    50,
    60,
    75,
    100,
)

BASELINE_TOLERANCE = 15

MAX_PROTECTION_ITERATIONS = 20

COORDINATE_PRECISION = 6

MAX_WEIGHTED_CHANGE = 0.5
MAX_PERCENTILE_CHANGE = 1.0
MAX_INDIVIDUAL_CHANGE = 5.0

TO_WGS84 = Transformer.from_crs(
    "EPSG:3035",
    "EPSG:4326",
    always_xy=True,
)


def print_section(title):
    print(f"\n{'=' * 70}")
    print(title)
    print("=" * 70)


def load_postal_codes():
    print_section("LOAD REPAIRED POSTAL CODE COVERAGE")

    codes = []
    geometries = []

    with INPUT_PATH.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            code = feature["properties"]["code"]

            if (
                not isinstance(code, str)
                or not re.fullmatch(r"[0-9]{5}", code)
            ):
                raise RuntimeError(
                    f"Invalid postal code: {code!r}"
                )

            if feature.get("id") != code:
                raise RuntimeError(
                    f"Feature ID mismatch: {code}"
                )

            geometry = shape(
                feature["geometry"]
            )

            codes.append(code)
            geometries.append(geometry)

    geometries = np.asarray(
        geometries,
        dtype=object,
    )

    print(f"Input: {INPUT_PATH}")
    print("Coordinate system: EPSG:3035")

    print(
        f"File size: "
        f"{INPUT_PATH.stat().st_size / 1_000_000:.4f} MB"
    )

    print(f"Features: {len(codes):,}")
    print(f"Unique codes: {len(set(codes)):,}")

    if (
        len(codes) != EXPECTED_COUNT
        or len(set(codes)) != EXPECTED_COUNT
    ):
        raise RuntimeError(
            "Unexpected postal code count."
        )

    return codes, geometries


def inspect_original(codes, geometries):
    print_section("ORIGINAL COVERAGE")

    invalid_count = int(
        np.count_nonzero(
            ~shapely.is_valid(geometries)
        )
    )

    empty_count = int(
        np.count_nonzero(
            shapely.is_empty(geometries)
        )
    )

    unsupported_count = sum(
        geometry.geom_type not in (
            "Polygon",
            "MultiPolygon",
        )
        for geometry in geometries
    )

    coverage_valid = bool(
        shapely.coverage_is_valid(geometries)
    )

    coordinates = (
        shapely.get_num_coordinates(geometries).sum()
    )

    areas = shapely.area(geometries)

    print(f"Invalid geometries: {invalid_count:,}")
    print(f"Empty geometries: {empty_count:,}")
    print(f"Unsupported geometries: {unsupported_count:,}")
    print(f"Valid coverage: {coverage_valid}")

    print(
        f"Coordinates: "
        f"{coordinates:,}"
    )

    print(
        f"Mean coordinates per feature: "
        f"{coordinates / len(codes):,.2f}"
    )

    print(
        f"Total area: "
        f"{areas.sum() / 1_000_000:,.6f} km2"
    )

    print(
        f"Mean postal code area: "
        f"{areas.mean() / 1_000_000:,.6f} km2"
    )

    print(
        f"Median postal code area: "
        f"{np.median(areas) / 1_000_000:,.6f} km2"
    )

    print("\nSmallest postal code areas:")

    for index in np.argsort(areas)[:20]:
        print(
            f"  {codes[index]}: "
            f"{areas[index]:,.6f} m2"
        )

    print("\nPostal code area thresholds:")

    for threshold in (
        10000,
        25000,
        50000,
        100000,
        250000,
        500000,
        1000000,
    ):
        count = int(
            np.count_nonzero(
                areas < threshold
            )
        )

        print(
            f"  Below {threshold:,} m2: "
            f"{count:,}"
        )

    if (
        invalid_count
        or empty_count
        or unsupported_count
        or not coverage_valid
        or np.any(areas <= 0)
    ):
        raise RuntimeError(
            "Original coverage validation failed."
        )


def round_coordinates(value):
    if isinstance(value, (tuple, list)):
        return [
            round_coordinates(item)
            for item in value
        ]

    if isinstance(value, float):
        return round(
            value,
            COORDINATE_PRECISION,
        )

    return value


def estimate_geojson_size(codes, geometries):
    """
    Estimate compact production GeoJSON size.

    Includes feature IDs, code properties, state
    grouping, and all four prefix properties.

    Uses a placeholder state name for estimation.
    """

    size = len(
        '{"type":"FeatureCollection","features":[]}'
        .encode("utf-8")
    )

    for index, (code, geometry) in enumerate(
        zip(codes, geometries)
    ):
        geographic = transform(
            TO_WGS84.transform,
            geometry,
        )

        geometry_data = mapping(geographic)

        geometry_data["coordinates"] = (
            round_coordinates(
                geometry_data["coordinates"]
            )
        )

        feature = {
            "type": "Feature",
            "id": code,
            "properties": {
                "code": code,
                "state": "Niedersachsen",
                "prefix1": code[:1],
                "prefix2": code[:2],
                "prefix3": code[:3],
                "prefix4": code[:4],
            },
            "geometry": geometry_data,
        }

        serialized = json.dumps(
            feature,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

        size += len(
            serialized.encode("utf-8")
        )

        if index:
            size += 1

    return size / 1_000_000


def inspect_simplification(
    codes,
    original,
    original_areas,
    original_coordinates,
    tolerance,
    protected=False,
):
    start = perf_counter()

    if protected:
        print_section(
            f"PROTECTED SIMPLIFICATION: {tolerance} m"
        )

        simplified = simplify_protected(
            original,
            original_areas,
            tolerance,
        )

        print()

    else:
        print_section(
            f"SIMPLIFICATION TOLERANCE: {tolerance} m"
        )

        simplified = shapely.coverage_simplify(
            original,
            tolerance=tolerance,
            simplify_boundary=True,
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

    unsupported_count = sum(
        geometry.geom_type not in (
            "Polygon",
            "MultiPolygon",
        )
        for geometry in simplified
    )

    coverage_valid = bool(
        shapely.coverage_is_valid(simplified)
    )

    coordinates = (
        shapely.get_num_coordinates(simplified).sum()
    )

    reduction = (
        1 - coordinates / original_coordinates
    ) * 100

    print(f"Features: {len(simplified):,}")
    print(f"Invalid geometries: {invalid_count:,}")
    print(f"Empty geometries: {empty_count:,}")
    print(f"Unsupported geometries: {unsupported_count:,}")
    print(f"Valid coverage: {coverage_valid}")

    print(f"Coordinates: {coordinates:,}")

    print(
        f"Coordinate reduction: "
        f"{reduction:.4f}%"
    )

    if (
        len(simplified) != EXPECTED_COUNT
        or invalid_count
        or empty_count
        or unsupported_count
        or not coverage_valid
    ):
        print("\nAccepted: False")
        print("Reason: Coverage validation failed.")

        return None

    # Ensure comparisons are not affected by
    # a fixed precision model.
    comparison = shapely.set_precision(
        simplified,
        grid_size=0,
    )

    changed_areas = shapely.area(
        shapely.symmetric_difference(
            original,
            comparison,
        )
    )

    relative_changes = (
        changed_areas / original_areas * 100
    )

    weighted_change = (
        changed_areas.sum()
        / original_areas.sum()
        * 100
    )

    mean_change = relative_changes.mean()

    percentile_change = np.percentile(
        relative_changes,
        95,
    )

    maximum_change = relative_changes.max()

    worst_index = int(
        np.argmax(relative_changes)
    )

    print(
        f"\nArea-weighted geographic change: "
        f"{weighted_change:.8f}%"
    )

    print(
        f"Mean geographic change: "
        f"{mean_change:.8f}%"
    )

    print(
        f"95th percentile geographic change: "
        f"{percentile_change:.8f}%"
    )

    print(
        f"Maximum geographic change: "
        f"{maximum_change:.8f}% "
        f"({codes[worst_index]})"
    )

    print("\nGeographic change thresholds:")

    for threshold in (
        0.5,
        1,
        2,
        5,
        10,
        25,
    ):
        count = int(
            np.count_nonzero(
                relative_changes > threshold
            )
        )

        print(
            f"  Above {threshold}%: "
            f"{count:,}"
        )

    print("\nLargest individual geographic changes:")

    ranked = np.argsort(
        relative_changes
    )[::-1]

    for index in ranked[:10]:
        print(
            f"  {codes[index]}: "
            f"{relative_changes[index]:.8f}% "
            f"({changed_areas[index]:,.6f} m2)"
        )

    estimated_size = estimate_geojson_size(
        codes,
        simplified,
    )

    print(
        f"\nEstimated production GeoJSON size: "
        f"{estimated_size:.4f} MB"
    )

    failures = []

    if weighted_change > MAX_WEIGHTED_CHANGE:
        failures.append(
            "Area-weighted geographic change"
        )

    if percentile_change > MAX_PERCENTILE_CHANGE:
        failures.append(
            "95th percentile geographic change"
        )

    if maximum_change > MAX_INDIVIDUAL_CHANGE:
        failures.append(
            "Maximum individual geographic change"
        )

    accepted = not failures

    print(f"\nAccepted: {accepted}")

    if failures:
        print("Failed thresholds:")

        for failure in failures:
            print(f"  {failure}")

    print(
        f"\nTime: "
        f"{perf_counter() - start:.2f} seconds"
    )

    return {
        "tolerance": (
            f"Protected {tolerance}m"
            if protected
            else tolerance
        ),
        "coordinates": coordinates,
        "reduction": reduction,
        "estimated_size": estimated_size,
        "weighted_change": weighted_change,
        "percentile_change": percentile_change,
        "maximum_change": maximum_change,
        "accepted": accepted,
    }
    

def simplify_protected(
    original,
    original_areas,
    tolerance,
):
    """
    Simplify the coverage while protecting features
    that exceed the individual geographic change limit.

    Protected features retain their original geometry.
    Shared boundaries with protected features remain
    unchanged during subsequent simplification passes.
    """
    
    baseline = shapely.coverage_simplify(
        original,
        tolerance=BASELINE_TOLERANCE,
        simplify_boundary=True,
    )

    if not shapely.coverage_is_valid(baseline):
        raise RuntimeError(
            "Baseline simplification produced invalid coverage."
        )

    baseline_coordinates = (
        shapely.get_num_coordinates(baseline).sum()
    )

    print(
        f"Baseline tolerance: "
        f"{BASELINE_TOLERANCE} m"
    )

    print(
        f"Baseline coordinates: "
        f"{baseline_coordinates:,}"
    )

    protected = np.zeros(
        len(original),
        dtype=bool,
    )

    for iteration in range(
        MAX_PROTECTION_ITERATIONS
    ):
        simplified = baseline.copy()

        active_indices = np.flatnonzero(
            ~protected
        )

        protected_count = int(
            np.count_nonzero(protected)
        )

        if len(active_indices):
            simplified[active_indices] = (
                shapely.coverage_simplify(
                    baseline[active_indices],
                    tolerance=tolerance,
                    simplify_boundary=(
                        protected_count == 0
                    ),
                )
            )

        if not shapely.coverage_is_valid(
            simplified
        ):
            raise RuntimeError(
                "Protected simplification produced "
                "invalid coverage."
            )

        comparison = shapely.set_precision(
            simplified,
            grid_size=0,
        )

        changed_areas = shapely.area(
            shapely.symmetric_difference(
                original,
                comparison,
            )
        )

        relative_changes = (
            changed_areas / original_areas * 100
        )

        failing = (
            relative_changes
            > MAX_INDIVIDUAL_CHANGE
        )

        percentile_change = np.percentile(
            relative_changes,
            95,
        )

        if percentile_change > MAX_PERCENTILE_CHANGE:
            above_percentile_limit = np.flatnonzero(
                (relative_changes > MAX_PERCENTILE_CHANGE)
                & ~protected
                & ~failing
            )

            excess_count = max(
                0,
                int(
                    np.count_nonzero(
                        relative_changes > MAX_PERCENTILE_CHANGE
                    )
                )
                - int(len(original) * 0.05)
                - int(np.count_nonzero(failing & ~protected))
            )

            ranked = above_percentile_limit[
                np.argsort(
                    relative_changes[above_percentile_limit]
                )[::-1]
            ]

            failing[ranked[:excess_count]] = True

        new_protected = (
            failing & ~protected
        )

        new_protected_count = int(
            np.count_nonzero(new_protected)
        )

        coordinates = (
            shapely.get_num_coordinates(
                simplified
            ).sum()
        )

        weighted_change = (
            changed_areas.sum()
            / original_areas.sum()
            * 100
        )

        percentile_change = np.percentile(
            relative_changes,
            95,
        )

        print(
            f"\nIteration {iteration + 1}:"
        )

        print(
            f"  Protected features: "
            f"{protected_count:,}"
        )

        print(
            f"  Simplified features: "
            f"{len(active_indices):,}"
        )

        print(
            f"  Newly failing features: "
            f"{new_protected_count:,}"
        )

        print(
            f"  Coordinates: "
            f"{coordinates:,}"
        )

        print(
            f"  Weighted change: "
            f"{weighted_change:.8f}%"
        )

        print(
            f"  95th percentile change: "
            f"{percentile_change:.8f}%"
        )

        print(
            f"  Maximum change: "
            f"{relative_changes.max():.8f}%"
        )

        if (
            relative_changes.max() <= MAX_INDIVIDUAL_CHANGE
            and percentile_change <= MAX_PERCENTILE_CHANGE
        ):
            print(
                "\nIndividual and percentile geographic "
                "change requirements satisfied."
            )

            print(
                f"Total protected features: "
                f"{protected_count:,}"
            )

            return simplified

        if not new_protected_count:
            raise RuntimeError(
                "Protection iterations stopped "
                "making progress."
            )

        protected |= new_protected

    raise RuntimeError(
        "Maximum protection iterations exceeded."
    )


def print_summary(results):
    print_section("SIMPLIFICATION SUMMARY")

    print(
        f"{'Method':>16}"
        f"{'Coordinates':>14}"
        f"{'Reduction':>12}"
        f"{'Size (MB)':>12}"
        f"{'Weighted':>12}"
        f"{'95th':>12}"
        f"{'Maximum':>12}"
        f"{'Accepted':>10}"
    )

    print("-" * 100)

    for result in results:
        tolerance = result["tolerance"]

        method = (
            f"{tolerance}m"
            if isinstance(tolerance, (int, float))
            else tolerance
        )

        print(
            f"{method:>16}"
            f"{result['coordinates']:>14,}"
            f"{result['reduction']:>11.2f}%"
            f"{result['estimated_size']:>12.4f}"
            f"{result['weighted_change']:>11.4f}%"
            f"{result['percentile_change']:>11.4f}%"
            f"{result['maximum_change']:>11.4f}%"
            f"{str(result['accepted']):>10}"
        )

    print("\nAcceptance thresholds:")

    print(
        f"  Maximum weighted change: "
        f"{MAX_WEIGHTED_CHANGE}%"
    )

    print(
        f"  Maximum 95th percentile change: "
        f"{MAX_PERCENTILE_CHANGE}%"
    )

    print(
        f"  Maximum individual change: "
        f"{MAX_INDIVIDUAL_CHANGE}%"
    )

    accepted = [
        result
        for result in results
        if result["accepted"]
    ]

    if not accepted:
        print(
            "\nNo tested methods satisfy "
            "all acceptance thresholds."
        )

        return

    best = min(
        accepted,
        key=lambda result: result["estimated_size"],
    )

    print("\nSmallest accepted dataset:")

    print(
        f"  Method: "
        f"{best['tolerance']}"
    )

    print(
        f"  Coordinates: "
        f"{best['coordinates']:,}"
    )

    print(
        f"  Coordinate reduction: "
        f"{best['reduction']:.4f}%"
    )

    print(
        f"  Estimated size: "
        f"{best['estimated_size']:.4f} MB"
    )

    print(
        f"  Weighted change: "
        f"{best['weighted_change']:.8f}%"
    )

    print(
        f"  95th percentile change: "
        f"{best['percentile_change']:.8f}%"
    )

    print(
        f"  Maximum change: "
        f"{best['maximum_change']:.8f}%"
    )


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    start = perf_counter()

    print("Inspecting postal code simplification...")
    print(f"Shapely version: {shapely.__version__}")
    print(f"GEOS version: {shapely.geos_version_string}")

    codes, geometries = load_postal_codes()

    inspect_original(
        codes,
        geometries,
    )

    original = shapely.set_precision(
        geometries,
        grid_size=0,
    )

    original_areas = shapely.area(original)

    original_coordinates = (
        shapely.get_num_coordinates(original).sum()
    )

    results = []

    for tolerance in SIMPLIFICATION_TOLERANCES:
        try:
            result = inspect_simplification(
                codes,
                original,
                original_areas,
                original_coordinates,
                tolerance,
            )

            if result is not None:
                results.append(result)

        except shapely.errors.GEOSException as error:
            print(
                f"\nSimplification experiment failed: "
                f"{error}"
            )
            
    for tolerance in PROTECTED_TOLERANCES:
        try:
            result = inspect_simplification(
                codes,
                original,
                original_areas,
                original_coordinates,
                tolerance,
                protected=True,
            )

            if result is not None:
                results.append(result)

        except (
            shapely.errors.GEOSException,
            RuntimeError,
        ) as error:
            print(
                f"\nProtected simplification failed: "
                f"{error}"
            )

    print_summary(results)

    print_section("INSPECTION COMPLETE")

    print(
        f"Total time: "
        f"{perf_counter() - start:.2f} seconds"
    )


if __name__ == "__main__":
    main()