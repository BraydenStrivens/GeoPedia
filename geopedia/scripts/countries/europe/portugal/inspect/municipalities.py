
"""
Inspect Portugal's alternative municipality boundary dataset.

Examines:
    - Feature counts and property schemas
    - Geometry validity and complexity
    - Geographic bounds
    - Duplicate municipality names
    - Potential administrative code properties
    - Compatibility with ADM3 municipality code prefixes

Input:
    data/raw/countries/portugal/municipalities-portugal.geojson
    data/raw/countries/portugal/geoBoundaries-PRT-ADM3.geojson

Usage:
    python scripts/countries/europe/portugal/inspect/municipalities.py
"""

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

import ijson
from shapely import get_num_coordinates
from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/portugal"

MUNICIPALITIES_PATH = RAW_DIR / "municipalities-portugal.geojson"
PARISHES_PATH = RAW_DIR / "geoBoundaries-PRT-ADM3.geojson"


def read_parish_codes():
    """Extract municipality prefixes from civil parish codes."""

    parish_codes = Counter()
    municipality_codes = Counter()
    invalid_codes = []

    with PARISHES_PATH.open("rb") as file:
        for props in ijson.items(
            file,
            "features.item.properties",
            use_float=True,
        ):
            code = props.get("shapeISO")

            if (
                not isinstance(code, str)
                or not re.fullmatch(r"[0-9]{4}[0-9A-Z]{2}", code)
            ):
                invalid_codes.append(
                    (props.get("shapeName"), code)
                )
                continue

            parish_codes[code] += 1
            municipality_codes[code[:4]] += 1

    print("\n========== ADM3 CODE SUMMARY ==========")

    print(f"  Valid parish features: {sum(parish_codes.values())}")
    print(f"  Unique parish codes: {len(parish_codes)}")
    print(f"  Unique municipality codes: {len(municipality_codes)}")
    print(f"  Invalid codes: {len(invalid_codes)}")

    for name, code in invalid_codes:
        print(f"    {name}: {code!r}")

    duplicate_codes = {
        code: count
        for code, count in parish_codes.items()
        if count > 1
    }

    print(f"  Duplicate parish codes: {duplicate_codes or 'None'}")

    return municipality_codes


def normalize_municipality_code(value):
    """Normalize possible municipality codes for comparison."""

    if isinstance(value, bool):
        return None

    if not isinstance(value, (str, int)):
        return None

    value = str(value).strip()

    if not re.fullmatch(r"[0-9]{3,4}", value):
        return None

    return value.zfill(4)


def inspect_municipalities(parish_municipality_codes):
    """Inspect the alternative municipality dataset."""

    properties = []

    property_presence = Counter()
    property_types = defaultdict(Counter)
    property_values = defaultdict(Counter)
    property_empty = Counter()

    geometry_types = Counter()
    coordinate_counts = []

    invalid_geometries = []
    empty_geometries = []
    missing_geometries = []

    min_lon = float("inf")
    min_lat = float("inf")
    max_lon = float("-inf")
    max_lat = float("-inf")

    print("\n========== READING MUNICIPALITIES ==========")

    print(f"  File: {MUNICIPALITIES_PATH.name}")
    print(
        f"  Size: "
        f"{MUNICIPALITIES_PATH.stat().st_size / 1_000_000:.2f} MB"
    )

    with MUNICIPALITIES_PATH.open("rb") as file:
        for index, feature in enumerate(
            ijson.items(
                file,
                "features.item",
                use_float=True,
            ),
            start=1,
        ):
            props = feature.get("properties") or {}

            properties.append(props)

            for key, value in props.items():
                property_presence[key] += 1
                property_types[key][type(value).__name__] += 1

                if value is None or (
                    isinstance(value, str)
                    and not value.strip()
                ):
                    property_empty[key] += 1

                if isinstance(value, (str, int, float)):
                    property_values[key][str(value)] += 1

            raw_geometry = feature.get("geometry")

            if raw_geometry is None:
                missing_geometries.append(index)
                continue

            geometry = shape(raw_geometry)

            geometry_types[geometry.geom_type] += 1

            if geometry.is_empty:
                empty_geometries.append(index)
                continue

            if not geometry.is_valid:
                invalid_geometries.append(index)

            coordinate_counts.append(
                int(get_num_coordinates(geometry))
            )

            west, south, east, north = geometry.bounds

            min_lon = min(min_lon, west)
            min_lat = min(min_lat, south)
            max_lon = max(max_lon, east)
            max_lat = max(max_lat, north)

    feature_count = len(properties)

    print("\n========== FEATURE SUMMARY ==========")

    print(f"  Features: {feature_count}")
    print(f"  Invalid geometries: {len(invalid_geometries)}")
    print(f"  Empty geometries: {len(empty_geometries)}")
    print(f"  Missing geometries: {len(missing_geometries)}")

    if invalid_geometries:
        print(f"  Invalid feature indices: {invalid_geometries}")

    print("\n========== GEOMETRY TYPES ==========")

    for geometry_type, count in sorted(geometry_types.items()):
        print(f"  {geometry_type}: {count}")

    print("\n========== GEOGRAPHIC BOUNDS ==========")

    if coordinate_counts:
        print(f"  Min longitude: {min_lon:.8f}")
        print(f"  Min latitude:  {min_lat:.8f}")
        print(f"  Max longitude: {max_lon:.8f}")
        print(f"  Max latitude:  {max_lat:.8f}")

    print("\n========== GEOMETRY COMPLEXITY ==========")

    if coordinate_counts:
        total_coordinates = sum(coordinate_counts)

        print(f"  Total coordinates: {total_coordinates:,}")

        print(
            f"  Average per feature: "
            f"{total_coordinates / len(coordinate_counts):,.2f}"
        )

        print(f"  Median per feature: {median(coordinate_counts):,.2f}")
        print(f"  Minimum per feature: {min(coordinate_counts):,}")
        print(f"  Maximum per feature: {max(coordinate_counts):,}")

    print("\n========== PROPERTY SCHEMA ==========")

    for key in sorted(property_presence):
        print(f"\n  {key}:")
        print(f"    Present: {property_presence[key]}/{feature_count}")
        print(f"    Null or empty: {property_empty[key]}")
        print(f"    Types: {dict(property_types[key])}")
        print(f"    Unique scalar values: {len(property_values[key])}")

        examples = list(property_values[key])[:5]

        print(f"    Examples: {examples}")

    print("\n========== EXAMPLE PROPERTIES ==========")

    for index, props in enumerate(properties[:5], start=1):
        print(f"\nExample {index}:")

        print(
            json.dumps(
                props,
                ensure_ascii=False,
                indent=2,
            )
        )

    print("\n========== MUNICIPALITY CODE MATCHING ==========")

    expected_codes = set(parish_municipality_codes)
    matching_properties = []

    for key in sorted(property_presence):
        normalized_codes = Counter()

        for props in properties:
            code = normalize_municipality_code(
                props.get(key)
            )

            if code is not None:
                normalized_codes[code] += 1

        if not normalized_codes:
            continue

        actual_codes = set(normalized_codes)

        matched = actual_codes & expected_codes
        missing = expected_codes - actual_codes
        unexpected = actual_codes - expected_codes

        duplicate_codes = {
            code: count
            for code, count in normalized_codes.items()
            if count > 1
        }

        print(f"\n  Property: {key}")
        print(f"    Normalized features: {sum(normalized_codes.values())}")
        print(f"    Unique codes: {len(actual_codes)}")
        print(f"    Matching ADM3 prefixes: {len(matched)}")
        print(f"    Missing ADM3 prefixes: {len(missing)}")
        print(f"    Unexpected codes: {len(unexpected)}")
        print(f"    Duplicate codes: {len(duplicate_codes)}")

        if missing:
            print(f"    Missing examples: {sorted(missing)[:20]}")

        if unexpected:
            print(f"    Unexpected examples: {sorted(unexpected)[:20]}")

        if duplicate_codes:
            print(f"    Duplicate examples: {list(duplicate_codes.items())[:20]}")

        if (
            actual_codes == expected_codes
            and not duplicate_codes
            and sum(normalized_codes.values()) == feature_count
        ):
            matching_properties.append(key)

            print("    EXACT ONE-TO-ONE CODE MATCH")

    print("\n========== CODE MATCH SUMMARY ==========")

    if matching_properties:
        for key in matching_properties:
            print(f"  Exact matching property: {key}")
    else:
        print("  No exact matching code properties found.")

    print("\n========== POTENTIAL NAME PROPERTIES ==========")

    for key in sorted(property_presence):
        values = [
            props.get(key)
            for props in properties
        ]

        if not all(
            isinstance(value, str) and value.strip()
            for value in values
        ):
            continue

        if not any(
            any(character.isalpha() for character in value)
            for value in values
        ):
            continue

        name_counts = Counter(values)

        # Skip properties unlikely to represent municipality names.
        if len(name_counts) < feature_count * 0.5:
            continue

        duplicates = {
            name: count
            for name, count in name_counts.items()
            if count > 1
        }

        print(f"\n  Property: {key}")
        print(f"    Unique values: {len(name_counts)}")
        print(f"    Duplicate groups: {len(duplicates)}")

        for name, count in sorted(
            duplicates.items(),
            key=lambda item: item[0].casefold(),
        ):
            print(f"      {name}: {count}")

        print("    First 20 alphabetical values:")

        for name in sorted(name_counts, key=str.casefold)[:20]:
            print(f"      {name}")

    print("\n========== INSPECTION COMPLETE ==========")


def main():
    parish_municipality_codes = read_parish_codes()

    inspect_municipalities(
        parish_municipality_codes
    )


if __name__ == "__main__":
    main()
