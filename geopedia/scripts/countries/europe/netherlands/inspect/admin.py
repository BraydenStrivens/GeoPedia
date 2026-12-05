"""
Inspect the Netherlands' administrative boundary datasets.

Reports feature counts, geometry statistics, property coverage,
duplicate names, identifiers, and geographic bounds.

Inputs:
    data/raw/countries/netherlands/geoBoundaries-NLD-ADM1.geojson
    data/raw/countries/netherlands/geoBoundaries-NLD-ADM2.geojson

Usage:
    python scripts/countries/europe/netherlands/inspect/admin.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import json

import ijson

from shapely import get_num_coordinates
from shapely.geometry import shape
from shapely.validation import explain_validity


ROOT = Path(__file__).resolve().parents[5]

INPUT_DIR = ROOT / "data/raw/countries/netherlands"

DATASETS = {
    1: "geoBoundaries-NLD-ADM1.geojson",
    2: "geoBoundaries-NLD-ADM2.geojson",
}


def inspect_dataset(level, filename):
    path = INPUT_DIR / filename

    feature_count = 0
    coordinate_count = 0
    invalid_count = 0
    empty_count = 0

    geometry_types = Counter()
    property_counts = Counter()
    missing_counts = Counter()
    property_values = defaultdict(Counter)
    feature_ids = Counter()

    names = defaultdict(list)
    invalid_geometries = []
    bounds = []

    sample_properties = None

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            feature_count += 1

            properties = feature.get("properties") or {}

            if sample_properties is None:
                sample_properties = properties

            feature_id = feature.get("id")

            if feature_id is not None:
                feature_ids[str(feature_id)] += 1

            for key, value in properties.items():
                property_counts[key] += 1

                if value in (None, "", [], {}):
                    missing_counts[key] += 1
                    continue

                serialized = json.dumps(
                    value,
                    ensure_ascii=False,
                    sort_keys=True,
                )

                property_values[key][serialized] += 1

            name = properties.get("shapeName")
            shape_id = properties.get("shapeID")

            if isinstance(name, str):
                names[name.strip().casefold()].append({
                    "name": name,
                    "id": shape_id,
                    "iso": properties.get("shapeISO"),
                })

            geometry_data = feature.get("geometry")

            if geometry_data is None:
                empty_count += 1
                continue

            geometry = shape(geometry_data)

            geometry_types[geometry.geom_type] += 1

            coordinate_count += get_num_coordinates(
                geometry
            )

            if geometry.is_empty:
                empty_count += 1
            else:
                bounds.append(geometry.bounds)

            if not geometry.is_valid:
                invalid_count += 1

                invalid_geometries.append({
                    "name": name,
                    "id": shape_id,
                    "reason": explain_validity(geometry),
                })

    print(f"\nADM{level}: {filename}")
    print("=" * 65)

    print(f"Features: {feature_count:,}")

    print(
        f"Size: "
        f"{path.stat().st_size / 1_000_000:.2f} MB"
    )

    print(f"Coordinates: {coordinate_count:,}")
    print(f"Geometry types: {dict(geometry_types)}")
    print(f"Invalid geometries: {invalid_count}")
    print(f"Empty geometries: {empty_count}")
    print(f"Unique top-level IDs: {len(feature_ids)}")

    if bounds:
        print(
            "Bounds: "
            f"({min(b[0] for b in bounds):.5f}, "
            f"{min(b[1] for b in bounds):.5f}, "
            f"{max(b[2] for b in bounds):.5f}, "
            f"{max(b[3] for b in bounds):.5f})"
        )

    print("\nSAMPLE PROPERTIES")
    print("-" * 65)

    if sample_properties:
        for key, value in sample_properties.items():
            print(f"  {key}: {value!r}")

    print("\nPROPERTY COVERAGE")
    print("-" * 65)

    for key in sorted(property_counts):
        missing = (
            feature_count
            - property_counts[key]
            + missing_counts[key]
        )

        print(
            f"  {key}: "
            f"{len(property_values[key]):,} distinct, "
            f"{missing:,} missing"
        )

    print("\nPROPERTY VALUES")
    print("-" * 65)

    for key in sorted(property_values):
        values = property_values[key]

        if len(values) > 30:
            continue

        print(f"\n  {key}:")

        for value, count in sorted(values.items()):
            print(f"    {value}: {count}")

    print("\nDUPLICATE NAMES")
    print("-" * 65)

    duplicate_names = {
        name: records
        for name, records in names.items()
        if len(records) > 1
    }

    print(
        f"Duplicate name groups: "
        f"{len(duplicate_names)}"
    )

    for records in duplicate_names.values():
        for record in records:
            print(
                f"  {record['name']} | "
                f"{record['id']} | "
                f"{record['iso']}"
            )

    print("\nINVALID GEOMETRIES")
    print("-" * 65)

    if not invalid_geometries:
        print("  None")

    for record in invalid_geometries:
        print(
            f"  {record['name']} | "
            f"{record['id']} | "
            f"{record['reason']}"
        )

    if level == 1:
        print("\nPROVINCE NAMES")
        print("-" * 65)

        for records in sorted(
            names.values(),
            key=lambda records: records[0]["name"].casefold(),
        ):
            for record in records:
                print(
                    f"  {record['name']} | "
                    f"{record['iso']} | "
                    f"{record['id']}"
                )


def main():
    print("NETHERLANDS ADMINISTRATIVE DATA INSPECTION")

    for level, filename in DATASETS.items():
        inspect_dataset(level, filename)

    print("\nInspection complete.")


if __name__ == "__main__":
    main()