"""
Inspect the structure and attributes of Iceland's HumData
administrative boundary datasets.

Inputs:
    data/raw/countries/iceland/humdata/isl_admin0.geojson
    data/raw/countries/iceland/humdata/isl_admin1.geojson
    data/raw/countries/iceland/humdata/isl_admin2.geojson

Outputs:
    Console inspection report.

Usage:
    python scripts/countries/europe/iceland/inspect/humdata-admin.py
"""

import json
import time
from collections import Counter
from pathlib import Path

from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/iceland/humdata"

DATASETS = {
    "ADM0": RAW_DIR / "isl_admin0.geojson",
    "ADM1": RAW_DIR / "isl_admin1.geojson",
    "ADM2": RAW_DIR / "isl_admin2.geojson",
}


def print_heading(title):
    print()
    print("=" * 80)
    print(title)
    print("=" * 80)


def iter_polygons(geometry):
    if geometry.is_empty:
        return

    if geometry.geom_type == "Polygon":
        yield geometry

    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from iter_polygons(part)


def serialize_value(value):
    if isinstance(value, (dict, list)):
        return json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
        )

    return str(value)


def inspect_properties(features):
    property_names = sorted({
        key
        for feature in features
        for key in (feature.get("properties") or {})
    })

    for property_name in property_names:
        values = [
            feature["properties"][property_name]
            for feature in features
            if property_name in (
                feature.get("properties") or {}
            )
        ]

        unique_values = sorted({
            serialize_value(value)
            for value in values
            if value is not None
        })

        types = Counter(
            type(value).__name__
            for value in values
        )

        print(f"\n{property_name}")
        print(f"  Present: {len(values):,}")
        print(f"  Missing: {len(features) - len(values):,}")
        print(f"  Null: {sum(v is None for v in values):,}")
        print(f"  Unique values: {len(unique_values):,}")
        print(f"  Types: {dict(types)}")

        if len(unique_values) <= 10:
            print(f"  Values: {unique_values}")
        else:
            print(f"  Samples: {unique_values[:10]}")


def inspect_geometries(features):
    geometry_types = Counter()

    polygon_count = 0
    coordinate_count = 0

    invalid_features = []
    missing_geometries = 0
    empty_geometries = 0

    bounds = []

    for index, feature in enumerate(features):
        raw_geometry = feature.get("geometry")

        if raw_geometry is None:
            missing_geometries += 1
            continue

        geometry = shape(raw_geometry)

        geometry_types[geometry.geom_type] += 1

        if geometry.is_empty:
            empty_geometries += 1
            continue

        if not geometry.is_valid:
            invalid_features.append({
                "index": index,
                "properties": feature.get("properties"),
            })

        bounds.append(geometry.bounds)

        for polygon in iter_polygons(geometry):
            polygon_count += 1

            coordinate_count += len(
                polygon.exterior.coords
            )

            coordinate_count += sum(
                len(ring.coords)
                for ring in polygon.interiors
            )

    print(f"Geometry types: {dict(geometry_types)}")
    print(f"Polygons: {polygon_count:,}")
    print(f"Coordinates: {coordinate_count:,}")
    print(f"Invalid geometries: {len(invalid_features):,}")
    print(f"Missing geometries: {missing_geometries:,}")
    print(f"Empty geometries: {empty_geometries:,}")

    if bounds:
        combined_bounds = [
            min(bound[0] for bound in bounds),
            min(bound[1] for bound in bounds),
            max(bound[2] for bound in bounds),
            max(bound[3] for bound in bounds),
        ]

        print(
            "Raw bounds:",
            [round(value, 6) for value in combined_bounds],
        )

    if invalid_features:
        print("\nInvalid features:")

        for feature in invalid_features[:10]:
            print(
                f"  Feature {feature['index']}: "
                f"{feature['properties']}"
            )


def inspect_names_and_codes(features):
    property_names = sorted({
        key
        for feature in features
        for key in (feature.get("properties") or {})
    })

    selected_properties = [
        key
        for key in property_names
        if any(
            term in key.casefold()
            for term in (
                "name",
                "pcode",
                "code",
                "date",
                "year",
                "version",
                "valid",
            )
        )
    ]

    if not selected_properties:
        print("No recognizable name or code properties.")
        return

    for index, feature in enumerate(features):
        properties = feature.get("properties") or {}

        values = {
            key: properties.get(key)
            for key in selected_properties
        }

        print(
            f"  {index + 1:>3}: "
            + json.dumps(values, ensure_ascii=False)
        )


def inspect_dataset(level, path):
    print_heading(f"{level} - DATASET INFORMATION")

    with path.open("r", encoding="utf-8-sig") as file:
        data = json.load(file)

    if data.get("type") != "FeatureCollection":
        raise ValueError(
            f"Unexpected GeoJSON type: {data.get('type')}"
        )

    features = data["features"]

    print(f"File: {path.relative_to(ROOT)}")
    print(f"Size: {path.stat().st_size / 1e6:.4f} MB")
    print(f"Top-level keys: {list(data.keys())}")
    print(f"Type: {data.get('type')}")
    print(f"CRS: {data.get('crs')}")
    print(f"Declared bounds: {data.get('bbox')}")
    print(f"Features: {len(features):,}")

    metadata = {
        key: value
        for key, value in data.items()
        if key not in ("features", "type", "crs", "bbox")
    }

    if metadata:
        print("\nAdditional metadata:")
        print(
            json.dumps(
                metadata,
                ensure_ascii=False,
                indent=2,
            )
        )

    print_heading(f"{level} - SAMPLE PROPERTIES")

    for feature in features[:3]:
        print(
            json.dumps(
                feature.get("properties"),
                ensure_ascii=False,
                indent=2,
            )
        )

    print_heading(f"{level} - PROPERTY INSPECTION")

    inspect_properties(features)

    print_heading(f"{level} - GEOMETRY INSPECTION")

    inspect_geometries(features)

    print_heading(f"{level} - ADMINISTRATIVE NAMES AND CODES")

    inspect_names_and_codes(features)

    return len(features)


def main():
    start_time = time.perf_counter()

    counts = {}

    for level, path in DATASETS.items():
        counts[level] = inspect_dataset(level, path)

    print_heading("INSPECTION COMPLETE")

    for level, count in counts.items():
        print(f"{level} features: {count:,}")

    print("No geometries were modified.")
    print("No files were written.")
    print(f"Elapsed: {time.perf_counter() - start_time:.2f}s")


if __name__ == "__main__":
    main()