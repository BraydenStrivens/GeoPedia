"""
Process Belgium's geographic telephone area code boundaries.

Uses the HelloQuiz source geometries directly and dissolves
individual area code regions into one-digit prefix regions.

Processing:
    - Validates all 40 geographic area codes.
    - Repairs invalid polygonal geometries.
    - Adds the national trunk prefix (0).
    - Dissolves geometries by their first significant digit.
    - Preserves source geometry detail without simplification.
    - Validates geographic coverage and reports overlaps.

Input:
    data/raw/countries/belgium/helloquiz-2-digit-area-codes.geojson

Outputs:
    public/data/countries/belgium/geojson/area-codes.geojson
    public/data/countries/belgium/geojson/area-code-prefixes.geojson

Usage:
    python scripts/countries/europe/belgium/process/area-codes.py
"""

from collections import Counter, defaultdict
from pathlib import Path
from itertools import combinations
import json

from shapely import get_num_coordinates, make_valid
from shapely.geometry import shape, mapping
from shapely.ops import unary_union
from shapely.validation import explain_validity


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/raw/countries/belgium"
    / "helloquiz-2-digit-area-codes.geojson"
)

OUTPUT_DIR = (
    ROOT
    / "public/data/countries/belgium/geojson"
)

EXPECTED_SOURCE_CODES = {
    "10", "11", "12", "13",
    "14", "15", "16", "19",

    "2",
    "3",
    "4",

    "50", "51", "52", "53", "54",
    "55", "56", "57", "58", "59",

    "60", "61", "63", "64",
    "65", "67", "68", "69",

    "71",

    "80", "81", "82", "83", "84",
    "85", "86", "87", "89",

    "9",
}

EXPECTED_PREFIXES = {
    f"0{digit}"
    for digit in range(1, 10)
}

EXPECTED_PREFIX_COUNTS = {
    "01": 8,
    "02": 1,
    "03": 1,
    "04": 1,
    "05": 10,
    "06": 8,
    "07": 1,
    "08": 9,
    "09": 1,
}

STANDALONE_CODES = {
    "02",
    "03",
    "04",
    "09",
}

AREA_EPSILON = 1e-10


# ---------------------------------------------------------------------
# Geometry utilities
# ---------------------------------------------------------------------

def polygon_parts(geometry):
    """Recursively extract polygonal components."""

    if geometry.is_empty:
        return []

    if geometry.geom_type == "Polygon":
        return [geometry]

    if hasattr(geometry, "geoms"):
        parts = []

        for component in geometry.geoms:
            parts.extend(polygon_parts(component))

        return parts

    return []


def validate_geometry(geometry, label):
    """Validate a nonempty polygonal geometry."""

    if geometry.is_empty:
        raise ValueError(
            f"Empty geometry: {label}"
        )

    if geometry.geom_type not in {
        "Polygon",
        "MultiPolygon",
    }:
        raise ValueError(
            f"Unexpected geometry type for {label}: "
            f"{geometry.geom_type}"
        )

    if not geometry.is_valid:
        raise ValueError(
            f"Invalid geometry for {label}: "
            f"{explain_validity(geometry)}"
        )

    if geometry.area <= 0:
        raise ValueError(
            f"Nonpositive geometry area: {label}"
        )


def prepare_geometry(geometry, label):
    """Repair invalid geometries and retain polygonal components."""

    if geometry.is_empty:
        raise ValueError(
            f"Empty source geometry: {label}"
        )

    if (
        geometry.is_valid
        and geometry.geom_type in {
            "Polygon",
            "MultiPolygon",
        }
    ):
        validate_geometry(geometry, label)

        return geometry

    print(f"\nRepairing geometry: {label}")

    print(
        f"  Reason: "
        f"{explain_validity(geometry)}"
    )

    original_area = geometry.area

    original_coordinates = get_num_coordinates(
        geometry
    )

    repaired = make_valid(geometry)

    parts = polygon_parts(repaired)

    if not parts:
        raise ValueError(
            f"No polygonal components after repair: {label}"
        )

    repaired = unary_union(parts)

    validate_geometry(repaired, label)

    repaired_coordinates = get_num_coordinates(
        repaired
    )

    area_change = abs(
        repaired.area - original_area
    )

    print(
        f"  Coordinates: "
        f"{original_coordinates:,} -> "
        f"{repaired_coordinates:,}"
    )

    print(
        f"  Area change: "
        f"{area_change:.12f} deg²"
    )

    if original_area > 0:
        print(
            f"  Relative area change: "
            f"{100 * area_change / original_area:.6f}%"
        )

    print("  Repair successful")

    return repaired


# ---------------------------------------------------------------------
# Source loading
# ---------------------------------------------------------------------

def load_area_codes():
    """Load, validate, and repair source area code geometries."""

    with INPUT_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        collection = json.load(file)

    if collection.get("type") != "FeatureCollection":
        raise ValueError(
            "Expected a GeoJSON FeatureCollection"
        )

    features = collection["features"]

    if len(features) != len(EXPECTED_SOURCE_CODES):
        raise ValueError(
            f"Expected {len(EXPECTED_SOURCE_CODES)} features, "
            f"got {len(features)}"
        )

    area_codes = {}

    repaired_count = 0

    source_coordinates = 0

    for feature in features:
        properties = feature.get("properties") or {}

        raw_code = properties.get("AreaCode")

        if not isinstance(raw_code, str):
            raise ValueError(
                f"Invalid source area code: {raw_code!r}"
            )

        raw_code = raw_code.strip()

        if raw_code not in EXPECTED_SOURCE_CODES:
            raise ValueError(
                f"Unexpected source area code: {raw_code}"
            )

        area_code = f"0{raw_code}"

        if area_code in area_codes:
            raise ValueError(
                f"Duplicate area code: {area_code}"
            )

        geometry_data = feature.get("geometry")

        if geometry_data is None:
            raise ValueError(
                f"Missing geometry: {area_code}"
            )

        geometry = shape(geometry_data)

        source_coordinates += get_num_coordinates(
            geometry
        )

        if not geometry.is_valid:
            repaired_count += 1

        geometry = prepare_geometry(
            geometry,
            area_code,
        )

        area_codes[area_code] = geometry

    expected_codes = {
        f"0{code}"
        for code in EXPECTED_SOURCE_CODES
    }

    if set(area_codes) != expected_codes:
        raise ValueError(
            "Unexpected area code coverage: "
            f"missing={expected_codes - set(area_codes)}, "
            f"unexpected={set(area_codes) - expected_codes}"
        )

    actual_standalone_codes = {
        code
        for code in area_codes
        if len(code) == 2
    }

    if actual_standalone_codes != STANDALONE_CODES:
        raise ValueError(
            f"Unexpected standalone codes: "
            f"{actual_standalone_codes}"
        )

    print("\nSOURCE SUMMARY")
    print("-" * 65)

    print(f"  Area codes: {len(area_codes)}")

    print(
        f"  Original coordinates: "
        f"{source_coordinates:,}"
    )

    print(
        f"  Repaired geometries: "
        f"{repaired_count}"
    )

    return area_codes


# ---------------------------------------------------------------------
# Prefix processing
# ---------------------------------------------------------------------

def dissolve_prefixes(area_codes):
    """Dissolve full area code geometries by prefix."""

    grouped = defaultdict(list)

    for area_code, geometry in area_codes.items():
        prefix = area_code[:2]

        grouped[prefix].append(geometry)

    if set(grouped) != EXPECTED_PREFIXES:
        raise ValueError(
            f"Unexpected prefix coverage: "
            f"{set(grouped)}"
        )

    counts = {
        prefix: len(geometries)
        for prefix, geometries in grouped.items()
    }

    if counts != EXPECTED_PREFIX_COUNTS:
        raise ValueError(
            f"Unexpected area code counts by prefix: "
            f"{counts}"
        )

    prefixes = {}

    for prefix, geometries in sorted(grouped.items()):
        if len(geometries) == 1:
            geometry = geometries[0]
        else:
            geometry = unary_union(geometries)

        geometry = prepare_geometry(
            geometry,
            f"prefix {prefix}",
        )

        prefixes[prefix] = geometry

    return prefixes


# ---------------------------------------------------------------------
# Geographic validation
# ---------------------------------------------------------------------

def validate_coverage(area_codes, prefixes):
    """Verify that prefix dissolution preserves source coverage."""

    full_union = unary_union(
        list(area_codes.values())
    )

    prefix_union = unary_union(
        list(prefixes.values())
    )

    validate_geometry(
        full_union,
        "full area code coverage",
    )

    validate_geometry(
        prefix_union,
        "prefix coverage",
    )

    difference = full_union.symmetric_difference(
        prefix_union
    ).area

    relative_difference = (
        100 * difference / full_union.area
    )

    print("\nGEOGRAPHIC COVERAGE")
    print("-" * 65)

    print(
        f"  Full area: "
        f"{full_union.area:.10f} deg²"
    )

    print(
        f"  Prefix area: "
        f"{prefix_union.area:.10f} deg²"
    )

    print(
        f"  Symmetric difference: "
        f"{difference:.12f} deg²"
    )

    print(
        f"  Relative difference: "
        f"{relative_difference:.10f}%"
    )

    if difference > AREA_EPSILON:
        raise ValueError(
            "Prefix dissolution changed geographic coverage"
        )

    print("  Coverage validation: passed")


def report_overlaps(geometries, label):
    """Report positive-area overlaps between distinct features."""

    overlaps = []

    for (
        (first_id, first_geometry),
        (second_id, second_geometry),
    ) in combinations(
        sorted(geometries.items()),
        2,
    ):
        if not first_geometry.intersects(second_geometry):
            continue

        overlap_area = first_geometry.intersection(
            second_geometry
        ).area

        if overlap_area > AREA_EPSILON:
            overlaps.append((
                first_id,
                second_id,
                overlap_area,
            ))

    total_overlap = sum(
        area
        for _, _, area in overlaps
    )

    print(f"\n{label}")

    print(
        f"  Overlapping pairs: "
        f"{len(overlaps)}"
    )

    print(
        f"  Total pairwise overlap: "
        f"{total_overlap:.12f} deg²"
    )

    if overlaps:
        print("  Largest overlaps:")

        for first, second, area in sorted(
            overlaps,
            key=lambda item: item[2],
            reverse=True,
        )[:5]:
            print(
                f"    {first} / {second}: "
                f"{area:.12f} deg²"
            )


# ---------------------------------------------------------------------
# GeoJSON generation
# ---------------------------------------------------------------------

def create_area_code_features(area_codes):
    """Create individual area code GeoJSON features."""

    features = []

    for area_code, geometry in sorted(
        area_codes.items()
    ):
        features.append({
            "type": "Feature",
            "id": area_code,
            "properties": {
                "area_code": area_code,
                "prefix": area_code[:2],
            },
            "geometry": mapping(geometry),
        })

    return features


def create_prefix_features(prefixes):
    """Create dissolved area code prefix GeoJSON features."""

    features = []

    for prefix, geometry in sorted(
        prefixes.items()
    ):
        features.append({
            "type": "Feature",
            "id": prefix,
            "properties": {
                "area_code": prefix,
            },
            "geometry": mapping(geometry),
        })

    return features


def write_geojson(filename, features):
    """Write a compact GeoJSON FeatureCollection."""

    path = OUTPUT_DIR / filename

    temporary_path = path.with_suffix(
        ".geojson.tmp"
    )

    collection = {
        "type": "FeatureCollection",
        "features": features,
    }

    with temporary_path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            collection,
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    temporary_path.replace(path)

    return path.stat().st_size


# ---------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------

def print_prefix_summary(area_codes):
    """Print full area codes grouped by prefix."""

    grouped = defaultdict(list)

    for area_code in sorted(area_codes):
        grouped[area_code[:2]].append(
            area_code
        )

    print("\nAREA CODES BY PREFIX")
    print("-" * 65)

    for prefix, codes in sorted(grouped.items()):
        print(
            f"  {prefix}: "
            f"{', '.join(codes)} "
            f"({len(codes)})"
        )


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main():
    print("BELGIUM AREA CODE PROCESSING")

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    area_codes = load_area_codes()

    prefixes = dissolve_prefixes(
        area_codes
    )

    validate_coverage(
        area_codes,
        prefixes,
    )

    print("\nOVERLAP VALIDATION")
    print("-" * 65)

    report_overlaps(
        area_codes,
        "Full area codes",
    )

    report_overlaps(
        prefixes,
        "Area code prefixes",
    )

    print_prefix_summary(
        area_codes
    )

    area_code_features = create_area_code_features(
        area_codes
    )

    prefix_features = create_prefix_features(
        prefixes
    )

    datasets = [
        (
            "area-codes.geojson",
            area_code_features,
            area_codes,
        ),
        (
            "area-code-prefixes.geojson",
            prefix_features,
            prefixes,
        ),
    ]

    print("\nOUTPUT DATASETS")
    print("-" * 65)

    total_size = 0

    for filename, features, geometries in datasets:
        size = write_geojson(
            filename,
            features,
        )

        coordinates = sum(
            get_num_coordinates(geometry)
            for geometry in geometries.values()
        )

        total_size += size

        print(f"\n{filename}")

        print(
            f"  Features: "
            f"{len(features)}"
        )

        print(
            f"  Coordinates: "
            f"{coordinates:,}"
        )

        print(
            f"  Size: "
            f"{size / 1_000_000:.2f} MB"
        )

    print("\nFINAL SUMMARY")
    print("=" * 65)

    print(
        f"  Full area codes: "
        f"{len(area_codes)}"
    )

    print(
        f"  Area code prefixes: "
        f"{len(prefixes)}"
    )

    print(
        f"  Total questions: "
        f"{len(area_codes) + len(prefixes)}"
    )

    print(
        f"  Total size: "
        f"{total_size / 1_000_000:.2f} MB"
    )

    print("  Structural and coverage validations passed.")


if __name__ == "__main__":
    main()