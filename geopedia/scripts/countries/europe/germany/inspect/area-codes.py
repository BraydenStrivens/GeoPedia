"""
Inspect Germany's telephone area code boundary dataset.

This script examines the raw Ortsnetzbereiche GeoJSON
without modifying the source data.
"""

import json
from collections import Counter
from pathlib import Path

from shapely.geometry import shape
from shapely.validation import explain_validity


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT / "data/raw/countries/germany/onb.geojson"
)

MAX_SAMPLE_VALUES = 20


def print_section(title):
    print(f"\n{'=' * 70}")
    print(title)
    print("=" * 70)


def serialize(value):
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
    )


def inspect_properties(features):
    print_section("PROPERTY INSPECTION")

    property_counts = Counter()
    property_types = {}
    property_values = {}

    for feature in features:
        properties = feature.get("properties") or {}

        for key, value in properties.items():
            property_counts[key] += 1

            property_types.setdefault(
                key, Counter()
            )[type(value).__name__] += 1

            property_values.setdefault(
                key, Counter()
            )[serialize(value)] += 1

    for key in sorted(property_counts):
        values = property_values[key]

        print(f"\nProperty: {key}")
        print(f"  Present: {property_counts[key]:,}")
        print(
            f"  Missing: "
            f"{len(features) - property_counts[key]:,}"
        )
        print(f"  Types: {dict(property_types[key])}")
        print(f"  Unique values: {len(values):,}")
        print(f"  Null values: {values.get('null', 0):,}")

        print("  Sample values:")

        for value, count in values.most_common(
            MAX_SAMPLE_VALUES
        ):
            print(f"    {value}: {count:,}")

        duplicates = {
            value: count
            for value, count in values.items()
            if count > 1
        }

        print(
            f"  Repeated values: {len(duplicates):,}"
        )

    return property_values


def inspect_potential_code_properties(property_values):
    print_section("POTENTIAL AREA CODE PROPERTIES")

    for key, values in property_values.items():
        numeric_values = []

        for serialized_value, count in values.items():
            value = json.loads(serialized_value)

            if isinstance(value, bool):
                continue

            if not isinstance(value, (str, int)):
                continue

            text = str(value).strip()

            if text.isdigit():
                numeric_values.append((text, count))

        numeric_count = sum(
            count for _, count in numeric_values
        )

        total_count = sum(values.values())

        if not total_count:
            continue

        numeric_ratio = numeric_count / total_count

        if numeric_ratio < 0.5:
            continue

        print(f"\nProperty: {key}")
        print(
            f"  Numeric values: {numeric_count:,} "
            f"({numeric_ratio:.2%})"
        )

        lengths = Counter()
        leading_digits = Counter()
        leading_zero_count = 0

        for value, count in numeric_values:
            lengths[len(value)] += count
            leading_digits[value[0]] += count

            if value.startswith("0"):
                leading_zero_count += count

        print("  Value lengths:")

        for length, count in sorted(lengths.items()):
            print(f"    {length} digits: {count:,}")

        print("  Leading digits:")

        for digit, count in sorted(
            leading_digits.items()
        ):
            print(f"    {digit}: {count:,}")

        print(
            f"  Values beginning with zero: "
            f"{leading_zero_count:,}"
        )

        # Diagnostic only:
        # Remove one possible domestic dialing prefix.
        normalized_codes = Counter()

        for value, count in numeric_values:
            normalized = (
                value[1:]
                if value.startswith("0")
                else value
            )

            if normalized:
                normalized_codes[normalized] += count

        one_digit_prefixes = Counter()
        two_digit_prefixes = Counter()

        for code, count in normalized_codes.items():
            one_digit_prefixes[code[:1]] += count

            if len(code) >= 2:
                two_digit_prefixes[code[:2]] += count

        print(
            f"  Unique normalized values: "
            f"{len(normalized_codes):,}"
        )

        print(
            f"  Potential 1-digit prefixes: "
            f"{len(one_digit_prefixes)}"
        )

        for prefix, count in sorted(
            one_digit_prefixes.items()
        ):
            print(f"    {prefix}-: {count:,}")

        print(
            f"  Potential 2-digit prefixes: "
            f"{len(two_digit_prefixes)}"
        )

        for prefix, count in sorted(
            two_digit_prefixes.items()
        ):
            print(f"    {prefix}: {count:,}")

        print("  Repeated normalized codes:")

        duplicates = [
            (code, count)
            for code, count in normalized_codes.items()
            if count > 1
        ]

        if duplicates:
            for code, count in sorted(duplicates):
                print(f"    {code}: {count:,}")
        else:
            print("    None")


def inspect_geometries(features):
    print_section("GEOMETRY INSPECTION")

    geometry_types = Counter()

    polygon_count = 0
    hole_count = 0
    coordinate_count = 0

    invalid_features = []
    empty_features = []
    missing_geometries = []
    unsupported_geometries = []

    west = float("inf")
    south = float("inf")
    east = float("-inf")
    north = float("-inf")

    for index, feature in enumerate(features):
        raw_geometry = feature.get("geometry")

        if raw_geometry is None:
            missing_geometries.append(index)
            continue

        geometry = shape(raw_geometry)

        geometry_types[geometry.geom_type] += 1

        if geometry.is_empty:
            empty_features.append(index)
            continue

        if not geometry.is_valid:
            invalid_features.append({
                "index": index,
                "id": feature.get("id"),
                "reason": explain_validity(geometry),
                "properties": feature.get("properties"),
            })

        min_x, min_y, max_x, max_y = geometry.bounds

        west = min(west, min_x)
        south = min(south, min_y)
        east = max(east, max_x)
        north = max(north, max_y)

        if geometry.geom_type == "Polygon":
            polygons = [geometry]

        elif geometry.geom_type == "MultiPolygon":
            polygons = geometry.geoms

        else:
            unsupported_geometries.append(index)
            continue

        for polygon in polygons:
            polygon_count += 1

            coordinate_count += len(
                polygon.exterior.coords
            )

            hole_count += len(polygon.interiors)

            for interior in polygon.interiors:
                coordinate_count += len(interior.coords)

    print("Geometry types:")

    for geometry_type, count in sorted(
        geometry_types.items()
    ):
        print(f"  {geometry_type}: {count:,}")

    print(f"\nPolygon components: {polygon_count:,}")
    print(f"Interior holes: {hole_count:,}")
    print(f"Coordinates: {coordinate_count:,}")

    print(f"\nInvalid features: {len(invalid_features):,}")
    print(f"Empty features: {len(empty_features):,}")
    print(f"Missing geometries: {len(missing_geometries):,}")

    print(
        f"Unsupported geometries: "
        f"{len(unsupported_geometries):,}"
    )

    if invalid_features:
        print("\nInvalid geometry details:")

        for feature in invalid_features:
            print(
                json.dumps(
                    feature,
                    ensure_ascii=False,
                    indent=2,
                )
            )

    if empty_features:
        print(f"\nEmpty feature indices: {empty_features}")

    if missing_geometries:
        print(
            f"\nMissing geometry indices: "
            f"{missing_geometries}"
        )

    if unsupported_geometries:
        print(
            f"\nUnsupported geometry indices: "
            f"{unsupported_geometries}"
        )

    if west != float("inf"):
        print("\nGeographic bounds:")
        print(f"  West:  {west:.6f}")
        print(f"  South: {south:.6f}")
        print(f"  East:  {east:.6f}")
        print(f"  North: {north:.6f}")


def inspect_feature_ids(features):
    print_section("FEATURE ID INSPECTION")

    ids = Counter(
        serialize(feature["id"])
        for feature in features
        if feature.get("id") is not None
    )

    present_count = sum(ids.values())

    print(f"Features with IDs: {present_count:,}")
    print(
        f"Features without IDs: "
        f"{len(features) - present_count:,}"
    )
    print(f"Unique IDs: {len(ids):,}")

    duplicates = {
        feature_id: count
        for feature_id, count in ids.items()
        if count > 1
    }

    print(f"Duplicate IDs: {len(duplicates):,}")

    for feature_id, count in sorted(duplicates.items()):
        print(f"  {feature_id}: {count:,}")


def main():
    print("Inspecting Germany's telephone area codes...")

    if not INPUT_PATH.exists():
        raise FileNotFoundError(INPUT_PATH)

    with INPUT_PATH.open("r", encoding="utf-8-sig") as file:
        data = json.load(file)

    if data.get("type") != "FeatureCollection":
        raise ValueError(
            "Expected a GeoJSON FeatureCollection"
        )

    features = data["features"]

    if not features:
        raise ValueError("Dataset contains no features")

    print_section("DATASET OVERVIEW")

    print(f"File: {INPUT_PATH.name}")
    print(
        f"File size: "
        f"{INPUT_PATH.stat().st_size / 1_000_000:.4f} MB"
    )
    print(f"Features: {len(features):,}")
    print(f"Top-level keys: {list(data.keys())}")

    if "crs" in data:
        print(f"CRS: {serialize(data['crs'])}")

    print_section("FIRST FIVE FEATURE PROPERTIES")

    for index, feature in enumerate(features[:5]):
        print(f"\nFeature {index + 1}:")
        print(f"  ID: {feature.get('id')}")

        print(
            json.dumps(
                feature.get("properties"),
                ensure_ascii=False,
                indent=2,
            )
        )

    property_values = inspect_properties(features)

    inspect_potential_code_properties(property_values)
    inspect_geometries(features)
    inspect_feature_ids(features)

    print_section("INSPECTION COMPLETE")


if __name__ == "__main__":
    main()