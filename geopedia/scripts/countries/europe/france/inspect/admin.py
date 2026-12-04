"""
Inspect France's raw administrative boundary datasets.

Examines ADM1, ADM2, ADM3, and ADM5 without modifying
the source files.

Uses streaming JSON parsing to minimize memory usage
when inspecting large administrative datasets.

Inputs:
    data/raw/countries/france/geoBoundaries-FRA-ADM1.geojson
    data/raw/countries/france/geoBoundaries-FRA-ADM2.geojson
    data/raw/countries/france/geoBoundaries-FRA-ADM3.geojson
    data/raw/countries/france/geoBoundaries-FRA-ADM5.geojson

Usage:
    python scripts/countries/europe/france/inspect/admin.py
"""

from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean, median
import json

import ijson

from shapely import get_num_coordinates
from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/france"

ADMIN_LEVELS = {
    1: "Regions",
    2: "Departments",
    3: "Arrondissements",
    5: "Communes",
}

SAMPLE_COUNT = 3

MAX_DUPLICATE_GROUPS = 15

MAX_LISTED_NAMES = 110

IDENTIFIER_PROPERTIES = {
    "shapeID",
    "shapeISO",
    "shapeGroup",
    "shapeType",
}

# Approximate geographic bounds used only to identify
# features potentially located outside metropolitan France.
METROPOLITAN_BOUNDS = (
    -6.0,
    41.0,
    10.0,
    52.0,
)


def is_missing(value):
    """Determine whether a property value is missing."""

    return value is None or (
        isinstance(value, str) and not value.strip()
    )


def is_outside_metropolitan_france(bounds):
    """Check whether geometry bounds extend outside mainland
    France and Corsica.
    """

    min_x, min_y, max_x, max_y = bounds

    west, south, east, north = METROPOLITAN_BOUNDS

    return (
        min_x < west
        or min_y < south
        or max_x > east
        or max_y > north
    )


def inspect_dataset(level, label):
    """Inspect a single administrative boundary dataset."""

    path = RAW_DIR / f"geoBoundaries-FRA-ADM{level}.geojson"

    print("\n" + "=" * 70)
    print(f"ADM{level} — {label}")
    print("=" * 70)

    if not path.exists():
        print(f"Missing file: {path}")
        return

    print(f"Source: {path.relative_to(ROOT)}")
    print(f"File size: {path.stat().st_size / 1_000_000:.2f} MB")

    feature_count = 0

    property_types = defaultdict(Counter)
    property_presence = Counter()
    property_missing = Counter()

    identifier_values = defaultdict(Counter)

    name_groups = defaultdict(list)

    geometry_types = Counter()
    coordinate_counts = []

    valid_count = 0
    invalid_count = 0
    empty_count = 0
    missing_geometry_count = 0

    invalid_features = []

    samples = []

    overseas_features = []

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

            properties = feature.get("properties") or {}

            name = properties.get("shapeName")
            admin_id = properties.get("shapeID")

            if not is_missing(name):
                name_groups[name].append(admin_id)

            for key, value in properties.items():
                property_presence[key] += 1

                if is_missing(value):
                    property_missing[key] += 1
                    continue

                property_types[key][
                    type(value).__name__
                ] += 1

                if key in IDENTIFIER_PROPERTIES:
                    identifier_values[key][str(value)] += 1

            if len(samples) < SAMPLE_COUNT:
                samples.append(properties)

            geometry_data = feature.get("geometry")

            if geometry_data is None:
                missing_geometry_count += 1
                continue

            geometry = shape(geometry_data)

            geometry_types[geometry.geom_type] += 1

            if geometry.is_empty:
                empty_count += 1
                continue

            if geometry.is_valid:
                valid_count += 1
            else:
                invalid_count += 1

                if len(invalid_features) < 10:
                    invalid_features.append({
                        "name": name,
                        "id": admin_id,
                    })

            coordinate_counts.append(
                get_num_coordinates(geometry)
            )

            bounds = geometry.bounds

            min_x = min(min_x, bounds[0])
            min_y = min(min_y, bounds[1])
            max_x = max(max_x, bounds[2])
            max_y = max(max_y, bounds[3])

            if is_outside_metropolitan_france(bounds):
                overseas_features.append({
                    "name": name,
                    "id": admin_id,
                    "bounds": bounds,
                })

    print(f"Features: {feature_count:,}")

    # Property schema

    print("\nPROPERTY SCHEMA")
    print("-" * 60)

    for key in sorted(property_presence):
        absent = feature_count - property_presence[key]

        missing = property_missing[key] + absent

        print(
            f"  {key}: "
            f"types={dict(property_types[key])}, "
            f"missing={missing:,}"
        )

    # Identifiers

    print("\nIDENTIFIERS")
    print("-" * 60)

    for key in sorted(identifier_values):
        values = identifier_values[key]

        nonempty = sum(values.values())

        duplicates = {
            value: count
            for value, count in values.items()
            if count > 1
        }

        print(f"\n  {key}")
        print(f"    Nonempty: {nonempty:,}")
        print(f"    Unique: {len(values):,}")
        print(f"    Missing: {feature_count - nonempty:,}")
        print(f"    Duplicate values: {len(duplicates):,}")

        if len(values) <= 25:
            for value, count in sorted(values.items()):
                print(f"      {value}: {count:,}")

        elif key in {"shapeID", "shapeISO"}:
            for value, count in values.most_common(5):
                print(f"      {value}: {count:,}")

    # Names

    print("\nADMINISTRATIVE NAMES")
    print("-" * 60)

    named_features = sum(
        len(ids) for ids in name_groups.values()
    )

    duplicate_groups = {
        name: ids
        for name, ids in name_groups.items()
        if len(ids) > 1
    }

    duplicate_feature_count = sum(
        len(ids) for ids in duplicate_groups.values()
    )

    print(f"  Unique names: {len(name_groups):,}")
    print(f"  Missing names: {feature_count - named_features:,}")
    print(f"  Duplicate name groups: {len(duplicate_groups):,}")
    print(f"  Features with duplicate names: {duplicate_feature_count:,}")

    if duplicate_groups:
        print("\n  Largest duplicate name groups:")

        sorted_duplicates = sorted(
            duplicate_groups.items(),
            key=lambda item: (
                -len(item[1]),
                item[0].casefold(),
            ),
        )

        for name, ids in sorted_duplicates[:MAX_DUPLICATE_GROUPS]:
            print(f"    {name}: {len(ids)} features")

    # Geometry statistics

    print("\nGEOMETRY STATISTICS")
    print("-" * 60)

    print(f"  Geometry types: {dict(geometry_types)}")
    print(f"  Valid geometries: {valid_count:,}")
    print(f"  Invalid geometries: {invalid_count:,}")
    print(f"  Empty geometries: {empty_count:,}")
    print(f"  Missing geometries: {missing_geometry_count:,}")

    if coordinate_counts:
        print(f"  Total coordinates: {sum(coordinate_counts):,}")
        print(f"  Minimum coordinates: {min(coordinate_counts):,}")
        print(f"  Maximum coordinates: {max(coordinate_counts):,}")
        print(f"  Mean coordinates: {mean(coordinate_counts):,.2f}")
        print(f"  Median coordinates: {median(coordinate_counts):,.2f}")

        print(
            f"  Bounds: "
            f"({min_x:.7f}, {min_y:.7f}, "
            f"{max_x:.7f}, {max_y:.7f})"
        )

    if invalid_features:
        print("\n  Sample invalid geometries:")

        for feature in invalid_features:
            print(f"    {feature['name']} | {feature['id']}")

    # Overseas geographic coverage

    print("\nPOTENTIAL OVERSEAS DIVISIONS")
    print("-" * 60)

    print(
        f"  Features extending outside metropolitan bounds: "
        f"{len(overseas_features):,}"
    )

    if overseas_features:
        limit = len(overseas_features) if level == 1 else 15

        for feature in overseas_features[:limit]:
            bounds = tuple(
                round(value, 4)
                for value in feature["bounds"]
            )

            print(
                f"    {feature['name']} | "
                f"bounds={bounds}"
            )

        remaining = len(overseas_features) - limit

        if remaining > 0:
            print(f"    ... and {remaining:,} more")

    # Sample properties

    print("\nSAMPLE PROPERTIES")
    print("-" * 60)

    for properties in samples:
        print(
            json.dumps(
                properties,
                ensure_ascii=False,
                indent=2,
            )
        )

    # List names only for smaller administrative levels.

    if len(name_groups) <= MAX_LISTED_NAMES:
        print("\nCOMPLETE NAME LIST")
        print("-" * 60)

        for name, ids in sorted(
            name_groups.items(),
            key=lambda item: item[0].casefold(),
        ):
            count = len(ids)

            suffix = f" ({count} features)" if count > 1 else ""

            print(f"  {name}{suffix}")

    print("\nInspection complete.")


def main():
    print("FRANCE ADMINISTRATIVE DATASET INSPECTION")

    for level, label in ADMIN_LEVELS.items():
        inspect_dataset(level, label)

    print("\n" + "=" * 70)
    print("ALL INSPECTIONS COMPLETE")
    print("=" * 70)


if __name__ == "__main__":
    main()