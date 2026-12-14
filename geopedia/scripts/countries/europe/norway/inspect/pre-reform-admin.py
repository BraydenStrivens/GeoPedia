"""
Inspect Norway's raw pre-reform (2020-2023) administrative
boundary datasets.

ADM1: Counties (fylker)
ADM2: Municipalities (kommuner)
"""

import json
import sys

from collections import Counter, defaultdict
from pathlib import Path

from shapely.geometry import shape
from shapely.validation import explain_validity


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/norway/geoboundaries"

DATASETS = [
    {
        "level": "ADM1",
        "filename": "geoBoundaries-NOR-ADM1.geojson",
        "expected_count": 11,
    },
    {
        "level": "ADM2",
        "filename": "geoBoundaries-NOR-ADM2.geojson",
        "expected_count": 356,
    },
]


def count_coordinates(coordinates):
    if not coordinates:
        return 0

    if isinstance(coordinates[0], (int, float)):
        return 1

    return sum(
        count_coordinates(item)
        for item in coordinates
    )


def coordinate_decimals(coordinates, counter):
    if not coordinates:
        return

    if isinstance(coordinates[0], (int, float)):
        for value in coordinates[:2]:
            text = repr(float(value))

            decimals = (
                len(text.split(".")[1])
                if "." in text and "e" not in text
                else 0
            )

            counter[decimals] += 1

        return

    for item in coordinates:
        coordinate_decimals(item, counter)


def inspect_dataset(dataset):
    path = RAW_DIR / dataset["filename"]

    print("\n" + "=" * 80)
    print(f"INSPECTING {dataset['level']}")
    print("=" * 80)

    print(f"File: {path}")
    print(f"File size: {path.stat().st_size:,} bytes")
    print(f"File size: {path.stat().st_size / 1_000_000:.4f} MB")

    data = json.loads(
        path.read_text(encoding="utf-8")
    )

    features = data["features"]

    print(f"\nGeoJSON type: {data.get('type')}")
    print(f"Feature count: {len(features)}")
    print(f"Expected count: {dataset['expected_count']}")

    # Inspect properties.

    property_counts = Counter()
    property_types = defaultdict(Counter)
    property_values = defaultdict(set)

    for feature in features:
        properties = feature.get("properties") or {}

        for key, value in properties.items():
            property_counts[key] += 1
            property_types[key][type(value).__name__] += 1

            property_values[key].add(
                json.dumps(value, ensure_ascii=False)
            )

    print("\nPROPERTY SUMMARY")

    for key in sorted(property_counts):
        print(f"\n  Property: {key}")
        print(f"    Present: {property_counts[key]}/{len(features)}")
        print(f"    Types: {dict(property_types[key])}")
        print(f"    Unique values: {len(property_values[key])}")

        examples = sorted(property_values[key])[:5]

        print(f"    Examples: {', '.join(examples)}")

    # Inspect names.

    names = [
        (feature.get("properties") or {}).get("shapeName")
        for feature in features
    ]

    valid_names = [
        name
        for name in names
        if isinstance(name, str) and name.strip()
    ]

    name_counts = Counter(valid_names)

    duplicates = {
        name: count
        for name, count in name_counts.items()
        if count > 1
    }

    print("\nNAME SUMMARY")

    print(f"Valid names: {len(valid_names)}")
    print(f"Unique names: {len(name_counts)}")
    print(f"Missing or invalid names: {len(names) - len(valid_names)}")
    print(f"Duplicate name groups: {len(duplicates)}")

    if duplicates:
        print("\nDuplicate names:")

        for name, count in sorted(duplicates.items()):
            print(f"  {name}: {count}")

    print("\nAll names:")

    for index, name in enumerate(
        sorted(name_counts, key=str.casefold),
        start=1,
    ):
        print(f"  {index:3}. {name}")

    # Inspect geometries.

    geometry_types = Counter()

    total_coordinates = 0
    polygon_components = 0
    interior_rings = 0

    missing_geometries = []
    empty_geometries = []
    invalid_geometries = []
    unsupported_geometries = []
    geometry_errors = []

    bounds = []

    for index, feature in enumerate(features):
        properties = feature.get("properties") or {}

        name = properties.get("shapeName") or f"Feature {index}"

        geometry_data = feature.get("geometry")

        if geometry_data is None:
            missing_geometries.append(name)
            continue

        geometry_type = geometry_data.get("type")

        geometry_types[geometry_type] += 1

        if geometry_type not in ("Polygon", "MultiPolygon"):
            unsupported_geometries.append(
                (name, geometry_type)
            )
            continue

        total_coordinates += count_coordinates(
            geometry_data.get("coordinates", [])
        )

        try:
            geometry = shape(geometry_data)

        except Exception as error:
            geometry_errors.append(
                (name, str(error))
            )
            continue

        if geometry.is_empty:
            empty_geometries.append(name)
            continue

        if not geometry.is_valid:
            invalid_geometries.append(
                (name, explain_validity(geometry))
            )

        bounds.append(geometry.bounds)

        if geometry.geom_type == "Polygon":
            polygon_components += 1
            interior_rings += len(geometry.interiors)

        elif geometry.geom_type == "MultiPolygon":
            polygon_components += len(geometry.geoms)

            interior_rings += sum(
                len(polygon.interiors)
                for polygon in geometry.geoms
            )

    print("\nGEOMETRY SUMMARY")

    for geometry_type, count in sorted(
        geometry_types.items()
    ):
        print(f"  {geometry_type}: {count}")

    print(f"\nTotal coordinates: {total_coordinates:,}")

    decimal_counts = Counter()

    for feature in features:
        geometry_data = feature.get("geometry") or {}

        coordinate_decimals(
            geometry_data.get("coordinates", []),
            decimal_counts,
        )

    print("Coordinate decimal places:")

    for decimals, count in sorted(decimal_counts.items()):
        print(f"  {decimals}: {count:,}")
    print(f"Polygon components: {polygon_components:,}")
    print(f"Interior rings: {interior_rings:,}")

    print(f"\nMissing geometries: {len(missing_geometries)}")
    print(f"Empty geometries: {len(empty_geometries)}")
    print(f"Invalid geometries: {len(invalid_geometries)}")
    print(f"Unsupported geometries: {len(unsupported_geometries)}")
    print(f"Geometry parsing errors: {len(geometry_errors)}")

    if missing_geometries:
        print("\nMissing geometry details:")

        for name in missing_geometries:
            print(f"  {name}")

    if empty_geometries:
        print("\nEmpty geometry details:")

        for name in empty_geometries:
            print(f"  {name}")

    if invalid_geometries:
        print("\nInvalid geometry details:")

        for name, reason in invalid_geometries:
            print(f"  {name}: {reason}")

    if unsupported_geometries:
        print("\nUnsupported geometry details:")

        for name, geometry_type in unsupported_geometries:
            print(f"  {name}: {geometry_type}")

    if geometry_errors:
        print("\nGeometry parsing error details:")

        for name, error in geometry_errors:
            print(f"  {name}: {error}")

    if bounds:
        west = min(item[0] for item in bounds)
        south = min(item[1] for item in bounds)
        east = max(item[2] for item in bounds)
        north = max(item[3] for item in bounds)

        print("\nGEOGRAPHIC BOUNDS")

        print(f"  West:  {west:.6f}")
        print(f"  South: {south:.6f}")
        print(f"  East:  {east:.6f}")
        print(f"  North: {north:.6f}")

    print("\nSAMPLE FEATURE PROPERTIES")

    for feature in features[:3]:
        print(
            json.dumps(
                feature.get("properties"),
                ensure_ascii=False,
                indent=2,
            )
        )

    return {
        "level": dataset["level"],
        "features": len(features),
        "unique_names": len(name_counts),
        "coordinates": total_coordinates,
        "invalid_geometries": len(invalid_geometries),
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print("Inspecting Norway administrative boundaries...")

    results = [
        inspect_dataset(dataset)
        for dataset in DATASETS
    ]

    print("\n" + "=" * 80)
    print("INSPECTION SUMMARY")
    print("=" * 80)

    for result in results:
        print(f"\n{result['level']}")

        print(f"  Features: {result['features']}")
        print(f"  Unique names: {result['unique_names']}")
        print(f"  Coordinates: {result['coordinates']:,}")
        print(f"  Invalid geometries: {result['invalid_geometries']}")

    print("\nInspection complete.")


if __name__ == "__main__":
    main()