"""
Inspect Ireland's CSO Eircode area dataset.

Input:
    data/raw/countries/ireland/cso/eircode_area.json

Usage:
    python scripts/countries/europe/ireland/inspect/eircode-areas.py
"""

import json
import re
import time

from collections import Counter, defaultdict
from pathlib import Path

from shapely import get_num_coordinates
from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/raw/countries/ireland/cso/eircode_area.json"
)

ROUTING_KEY_PATTERN = re.compile(
    r"^(?:[AC-FHKNPRTVWXY]\d{2}|D6W)$"
)


def print_heading(title):
    print()
    print("=" * 80)
    print(title)
    print("=" * 80)


def main():
    started = time.perf_counter()

    with INPUT_PATH.open("r", encoding="utf-8-sig") as file:
        data = json.load(file)

    print_heading("DATASET INFORMATION")

    print(f"File: {INPUT_PATH.relative_to(ROOT)}")
    print(f"Size: {INPUT_PATH.stat().st_size / 1e6:.4f} MB")
    print(f"Top-level keys: {list(data.keys())}")
    print(f"Type: {data.get('type')}")
    print(f"CRS: {json.dumps(data.get('crs'))}")
    print(f"Declared bounds: {data.get('bbox')}")

    if data.get("type") != "FeatureCollection":
        print("Unexpected dataset structure.")

        print(
            json.dumps(
                data,
                ensure_ascii=False,
                indent=2,
            )[:3000]
        )

        return

    features = data["features"]

    print(f"Features: {len(features):,}")

    if not features:
        raise ValueError("Dataset contains no features")

    print_heading("SAMPLE PROPERTIES")

    for feature in features[:5]:
        print(
            json.dumps(
                feature.get("properties", {}),
                ensure_ascii=False,
                indent=2,
            )
        )

    print_heading("PROPERTY INSPECTION")

    property_values = defaultdict(list)
    property_presence = Counter()

    for feature in features:
        properties = feature.get("properties") or {}

        for key, value in properties.items():
            property_presence[key] += 1
            property_values[key].append(value)

    routing_key_candidates = []

    for key, values in sorted(property_values.items()):
        non_null_values = [
            value
            for value in values
            if value is not None
        ]

        unique_values = sorted({
            str(value)
            for value in non_null_values
        })

        value_types = Counter(
            type(value).__name__
            for value in values
        )

        matching_codes = [
            value.strip().upper()
            for value in non_null_values
            if isinstance(value, str)
            and ROUTING_KEY_PATTERN.fullmatch(
                value.strip().upper()
            )
        ]

        print(f"\n{key}")
        print(f"  Present: {property_presence[key]:,}")
        print(f"  Missing: {len(features) - property_presence[key]:,}")
        print(f"  Null: {len(values) - len(non_null_values):,}")
        print(f"  Unique values: {len(unique_values):,}")
        print(f"  Types: {dict(value_types)}")
        print(f"  Samples: {unique_values[:10]}")

        if matching_codes:
            print(
                f"  Routing key matches: "
                f"{len(matching_codes):,}"
            )

            routing_key_candidates.append(
                (key, matching_codes)
            )

    print_heading("ROUTING KEY INSPECTION")

    if not routing_key_candidates:
        print("No routing key property identified.")

    for key, codes in routing_key_candidates:
        counts = Counter(codes)

        duplicates = {
            code: count
            for code, count in counts.items()
            if count > 1
        }

        print(f"\nProperty: {key}")
        print(f"Matching features: {len(codes):,}")
        print(f"Unique routing keys: {len(counts):,}")
        print(f"Duplicate routing keys: {len(duplicates):,}")
        print(f"Expected unique routing keys: 139")

        print("\nRouting keys:")

        sorted_codes = sorted(counts)

        for index in range(0, len(sorted_codes), 15):
            print("  " + ", ".join(
                sorted_codes[index:index + 15]
            ))

        if duplicates:
            print("\nDuplicates:")

            for code, count in sorted(duplicates.items()):
                print(f"  {code}: {count}")

        print("\nFirst-character distribution:")

        prefixes = Counter(
            code[0]
            for code in counts
        )

        for prefix, count in sorted(prefixes.items()):
            print(f"  {prefix}: {count}")

    print_heading("GEOMETRY INSPECTION")

    geometry_types = Counter()

    invalid_features = []
    empty_features = []
    missing_geometries = []
    unreadable_geometries = []

    polygon_count = 0
    coordinate_count = 0

    min_x = float("inf")
    min_y = float("inf")
    max_x = float("-inf")
    max_y = float("-inf")

    for index, feature in enumerate(features):
        properties = feature.get("properties") or {}
        raw_geometry = feature.get("geometry")

        if raw_geometry is None:
            missing_geometries.append(index)
            continue

        try:
            geometry = shape(raw_geometry)

        except Exception as error:
            unreadable_geometries.append(
                (index, str(error))
            )
            continue

        geometry_types[geometry.geom_type] += 1

        if geometry.is_empty:
            empty_features.append(index)
            continue

        if not geometry.is_valid:
            invalid_features.append(
                (index, properties)
            )

        if geometry.geom_type == "Polygon":
            polygon_count += 1

        elif geometry.geom_type == "MultiPolygon":
            polygon_count += len(geometry.geoms)

        coordinate_count += get_num_coordinates(
            geometry
        )

        bounds = geometry.bounds

        min_x = min(min_x, bounds[0])
        min_y = min(min_y, bounds[1])
        max_x = max(max_x, bounds[2])
        max_y = max(max_y, bounds[3])

    print(f"Geometry types: {dict(geometry_types)}")
    print(f"Polygons: {polygon_count:,}")
    print(f"Coordinates: {coordinate_count:,}")
    print(f"Invalid geometries: {len(invalid_features):,}")
    print(f"Empty geometries: {len(empty_features):,}")
    print(f"Missing geometries: {len(missing_geometries):,}")
    print(f"Unreadable geometries: {len(unreadable_geometries):,}")

    print(
        "Raw bounds: "
        f"[{min_x:.6f}, {min_y:.6f}, "
        f"{max_x:.6f}, {max_y:.6f}]"
    )

    if invalid_features:
        print("\nInvalid features:")

        for index, properties in invalid_features[:20]:
            print(f"  Feature {index}: {properties}")

    if unreadable_geometries:
        print("\nUnreadable geometries:")

        for index, error in unreadable_geometries[:20]:
            print(f"  Feature {index}: {error}")

    print_heading("INSPECTION COMPLETE")

    print(f"Elapsed: {time.perf_counter() - started:.2f}s")


if __name__ == "__main__":
    main()