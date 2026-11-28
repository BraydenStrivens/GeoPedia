"""
Inspect New Zealand's raw administrative boundary datasets.

Examines ADM1, ADM2, and ADM3 GeoJSON files from geoBoundaries
without loading entire files into memory.

Reports feature counts, geometry types, property schemas,
administrative names, identifiers, duplicate values,
missing properties, and geographic bounds.

Input:
    data/raw/countries/new-zealand/geoBoundaries-NZL-ADM1.geojson
    data/raw/countries/new-zealand/geoBoundaries-NZL-ADM2.geojson
    data/raw/countries/new-zealand/geoBoundaries-NZL-ADM3.geojson

Usage:
    python scripts/countries/oceania/new-zealand/inspect/admin.py
"""

import json
from collections import Counter, defaultdict
from pathlib import Path

import ijson
from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/new-zealand"

INPUT_FILES = {
    "ADM1": RAW_DIR / "geoBoundaries-NZL-ADM1.geojson",
    "ADM2": RAW_DIR / "geoBoundaries-NZL-ADM2.geojson",
    "ADM3": RAW_DIR / "geoBoundaries-NZL-ADM3.geojson",
}

MAX_EXAMPLES = 3


def inspect_dataset(level, path):
    """Inspect a single administrative boundary dataset."""

    print("\n" + "=" * 70)
    print(f"{level}: {path.name}")
    print("=" * 70)

    if not path.exists():
        raise FileNotFoundError(path)

    print(f"File size: {path.stat().st_size / 1_000_000:.2f} MB")

    feature_count = 0

    geometry_types = Counter()
    property_counts = Counter()
    property_types = defaultdict(Counter)
    missing_values = Counter()

    names = Counter()
    ids = Counter()
    shape_types = Counter()
    shape_groups = Counter()

    examples = []

    invalid_geometry_count = 0
    empty_geometry_count = 0
    missing_geometry_count = 0

    min_x = float("inf")
    min_y = float("inf")
    max_x = float("-inf")
    max_y = float("-inf")

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            feature_count += 1

            props = feature.get("properties") or {}

            if len(examples) < MAX_EXAMPLES:
                examples.append(props)

            for key, value in props.items():
                property_counts[key] += 1
                property_types[key][type(value).__name__] += 1

                if value is None or (
                    isinstance(value, str)
                    and not value.strip()
                ):
                    missing_values[key] += 1

            name = props.get("shapeName")
            shape_id = props.get("shapeID")
            shape_type = props.get("shapeType")
            shape_group = props.get("shapeGroup")

            if name is not None:
                names[str(name)] += 1

            if shape_id is not None:
                ids[str(shape_id)] += 1

            if shape_type is not None:
                shape_types[str(shape_type)] += 1

            if shape_group is not None:
                shape_groups[str(shape_group)] += 1

            raw_geometry = feature.get("geometry")

            if raw_geometry is None:
                missing_geometry_count += 1
                continue

            geometry_types[raw_geometry["type"]] += 1

            geometry = shape(raw_geometry)

            if geometry.is_empty:
                empty_geometry_count += 1
                continue

            if not geometry.is_valid:
                invalid_geometry_count += 1

            bounds = geometry.bounds

            min_x = min(min_x, bounds[0])
            min_y = min(min_y, bounds[1])
            max_x = max(max_x, bounds[2])
            max_y = max(max_y, bounds[3])

    print("\n---------- FEATURE SUMMARY ----------")

    print(f"Total features: {feature_count}")
    print(f"Unique names: {len(names)}")
    print(f"Unique IDs: {len(ids)}")
    print(f"Invalid geometries: {invalid_geometry_count}")
    print(f"Empty geometries: {empty_geometry_count}")
    print(f"Missing geometries: {missing_geometry_count}")

    print("\n---------- GEOMETRY TYPES ----------")

    for geometry_type, count in geometry_types.most_common():
        print(f"  {geometry_type}: {count}")

    print("\n---------- GEOGRAPHIC BOUNDS ----------")

    if min_x != float("inf"):
        print(f"  Min longitude: {min_x:.8f}")
        print(f"  Min latitude:  {min_y:.8f}")
        print(f"  Max longitude: {max_x:.8f}")
        print(f"  Max latitude:  {max_y:.8f}")
    else:
        print("  No non-empty geometries")

    print("\n---------- PROPERTY SCHEMA ----------")

    for key in sorted(property_counts):
        present = property_counts[key]
        absent = feature_count - present
        null_or_empty = missing_values[key]

        types = ", ".join(
            f"{name}: {count}"
            for name, count in property_types[key].items()
        )

        print(f"\n  {key}")
        print(f"    Present: {present}/{feature_count}")
        print(f"    Absent: {absent}")
        print(f"    Null or empty: {null_or_empty}")
        print(f"    Types: {types}")

    print("\n---------- SHAPE TYPES ----------")

    for value, count in shape_types.most_common():
        print(f"  {value}: {count}")

    print("\n---------- SHAPE GROUPS ----------")

    for value, count in shape_groups.most_common():
        print(f"  {value}: {count}")

    print("\n---------- EXAMPLE PROPERTIES ----------")

    for index, props in enumerate(examples, 1):
        print(f"\nExample {index}:")

        print(
            json.dumps(
                props,
                ensure_ascii=False,
                indent=2,
            )
        )

    print("\n---------- DUPLICATE NAMES ----------")

    duplicate_names = {
        name: count
        for name, count in names.items()
        if count > 1
    }

    if duplicate_names:
        for name, count in sorted(duplicate_names.items()):
            print(f"  {name}: {count}")
    else:
        print("  None")

    print("\n---------- DUPLICATE IDS ----------")

    duplicate_ids = {
        shape_id: count
        for shape_id, count in ids.items()
        if count > 1
    }

    if duplicate_ids:
        for shape_id, count in sorted(duplicate_ids.items()):
            print(f"  {shape_id}: {count}")
    else:
        print("  None")

    print("\n---------- ALL ADMINISTRATIVE NAMES ----------")

    for index, name in enumerate(
        sorted(names, key=str.casefold),
        1,
    ):
        count = names[name]

        suffix = f" ({count} features)" if count > 1 else ""

        print(f"  {index}. {name}{suffix}")


def main():
    for level, path in INPUT_FILES.items():
        inspect_dataset(level, path)

    print("\n" + "=" * 70)
    print("Inspection complete.")
    print("=" * 70)


if __name__ == "__main__":
    main()