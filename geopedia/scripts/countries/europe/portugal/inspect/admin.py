
"""
Inspect Portugal's administrative boundary datasets.

Examines ADM1, ADM2, and ADM3 GeoJSON files to determine:

    - Feature counts
    - Property schemas
    - Administrative names and IDs
    - Duplicate names and IDs
    - Geometry types and validity
    - Geographic bounds
    - Geometry complexity and coordinate counts

Complete administrative name lists are written to a separate
inspection report.

Input:
    data/raw/countries/portugal/geoBoundaries-PRT-ADM1.geojson
    data/raw/countries/portugal/geoBoundaries-PRT-ADM2.geojson
    data/raw/countries/portugal/geoBoundaries-PRT-ADM3.geojson

Output:
    data/raw/countries/portugal/admin-inspection.txt

Usage:
    python scripts/countries/europe/portugal/inspect/admin.py
"""

import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median

import ijson
from shapely import get_num_coordinates
from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/portugal"

INPUT_FILES = {
    1: RAW_DIR / "geoBoundaries-PRT-ADM1.geojson",
    2: RAW_DIR / "geoBoundaries-PRT-ADM2.geojson",
    3: RAW_DIR / "geoBoundaries-PRT-ADM3.geojson",
}

REPORT_PATH = RAW_DIR / "admin-inspection.txt"

EXPECTED_COUNTS = {
    1: 20,
    2: 308,
    3: 3259,
}

MAX_TERMINAL_NAMES = 50
MAX_TERMINAL_DUPLICATES = 50


def is_empty(value):
    """Determine whether a property value is null or empty."""

    return value is None or (
        isinstance(value, str) and not value.strip()
    )


def inspect_dataset(level, path, report):
    """Inspect an administrative GeoJSON dataset."""

    def emit(message="", terminal=True):
        report.write(message + "\n")

        if terminal:
            print(message)

    emit("\n" + "=" * 70)
    emit(f"ADM{level}: {path.name}")
    emit("=" * 70)

    emit(
        f"File size: "
        f"{path.stat().st_size / 1_000_000:.2f} MB"
    )

    feature_count = 0

    name_counts = Counter()
    id_counts = Counter()
    iso_counts = Counter()

    geometry_types = Counter()
    shape_types = Counter()
    shape_groups = Counter()

    property_presence = Counter()
    property_empty = Counter()
    property_types = defaultdict(Counter)

    missing_names = 0
    missing_ids = 0

    invalid_geometries = 0
    empty_geometries = 0
    missing_geometries = 0

    invalid_geometry_names = []

    coordinate_counts = []
    geometry_complexity = []

    min_lon = float("inf")
    min_lat = float("inf")
    max_lon = float("-inf")
    max_lat = float("-inf")

    examples = []

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            feature_count += 1

            props = feature.get("properties") or {}

            name = props.get("shapeName")
            admin_id = props.get("shapeID")
            iso_code = props.get("shapeISO")

            if is_empty(name):
                missing_names += 1
                display_name = f"Feature {feature_count}"
            else:
                name_counts[name] += 1
                display_name = name

            if is_empty(admin_id):
                missing_ids += 1
            else:
                id_counts[admin_id] += 1

            if not is_empty(iso_code):
                iso_counts[iso_code] += 1

            shape_types[
                str(props.get("shapeType"))
            ] += 1

            shape_groups[
                str(props.get("shapeGroup"))
            ] += 1

            for key, value in props.items():
                property_presence[key] += 1

                property_types[key][
                    type(value).__name__
                ] += 1

                if is_empty(value):
                    property_empty[key] += 1

            if len(examples) < 3:
                examples.append(props)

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
                invalid_geometries += 1

                invalid_geometry_names.append(
                    display_name
                )

            coordinate_count = int(
                get_num_coordinates(geometry)
            )

            coordinate_counts.append(
                coordinate_count
            )

            geometry_complexity.append((
                display_name,
                coordinate_count,
            ))

            west, south, east, north = geometry.bounds

            min_lon = min(min_lon, west)
            min_lat = min(min_lat, south)
            max_lon = max(max_lon, east)
            max_lat = max(max_lat, north)

    emit("\n---------- FEATURE SUMMARY ----------")

    emit(f"Total features: {feature_count}")
    emit(f"Expected features: {EXPECTED_COUNTS[level]}")

    emit(
        f"Count difference: "
        f"{feature_count - EXPECTED_COUNTS[level]:+d}"
    )

    emit(f"Unique names: {len(name_counts)}")
    emit(f"Unique IDs: {len(id_counts)}")
    emit(f"Unique ISO codes: {len(iso_counts)}")

    emit(f"Missing names: {missing_names}")
    emit(f"Missing IDs: {missing_ids}")

    emit(f"Invalid geometries: {invalid_geometries}")
    emit(f"Empty geometries: {empty_geometries}")
    emit(f"Missing geometries: {missing_geometries}")

    emit("\n---------- GEOMETRY TYPES ----------")

    for geometry_type, count in sorted(
        geometry_types.items()
    ):
        emit(f"  {geometry_type}: {count}")

    emit("\n---------- GEOGRAPHIC BOUNDS ----------")

    if coordinate_counts:
        emit(f"  Min longitude: {min_lon:.8f}")
        emit(f"  Min latitude:  {min_lat:.8f}")
        emit(f"  Max longitude: {max_lon:.8f}")
        emit(f"  Max latitude:  {max_lat:.8f}")
    else:
        emit("  No non-empty geometries.")

    emit("\n---------- GEOMETRY COMPLEXITY ----------")

    if coordinate_counts:
        total_coordinates = sum(coordinate_counts)

        emit(
            f"  Total coordinates: "
            f"{total_coordinates:,}"
        )

        emit(
            f"  Average per feature: "
            f"{total_coordinates / len(coordinate_counts):,.2f}"
        )

        emit(
            f"  Median per feature: "
            f"{median(coordinate_counts):,.2f}"
        )

        emit(
            f"  Minimum per feature: "
            f"{min(coordinate_counts):,}"
        )

        emit(
            f"  Maximum per feature: "
            f"{max(coordinate_counts):,}"
        )

        sorted_complexity = sorted(
            geometry_complexity,
            key=lambda item: item[1],
        )

        emit("\n  Five least detailed features:")

        for name, count in sorted_complexity[:5]:
            emit(f"    {name}: {count:,} coordinates")

        emit("\n  Five most detailed features:")

        for name, count in reversed(
            sorted_complexity[-5:]
        ):
            emit(f"    {name}: {count:,} coordinates")

    emit("\n---------- PROPERTY SCHEMA ----------")

    for key in sorted(property_presence):
        present = property_presence[key]
        absent = feature_count - present
        empty = property_empty[key]

        types = ", ".join(
            f"{name}: {count}"
            for name, count in sorted(
                property_types[key].items()
            )
        )

        emit(f"\n  {key}")
        emit(f"    Present: {present}/{feature_count}")
        emit(f"    Absent: {absent}")
        emit(f"    Null or empty: {empty}")
        emit(f"    Types: {types}")

    emit("\n---------- SHAPE TYPES ----------")

    for name, count in sorted(shape_types.items()):
        emit(f"  {name}: {count}")

    emit("\n---------- SHAPE GROUPS ----------")

    for name, count in sorted(shape_groups.items()):
        emit(f"  {name}: {count}")

    emit("\n---------- EXAMPLE PROPERTIES ----------")

    for index, props in enumerate(examples, start=1):
        emit(f"\nExample {index}:")

        emit(
            json.dumps(
                props,
                ensure_ascii=False,
                indent=2,
            )
        )

    emit("\n---------- DUPLICATE NAMES ----------")

    duplicate_names = sorted(
        (
            (name, count)
            for name, count in name_counts.items()
            if count > 1
        ),
        key=lambda item: item[0].casefold(),
    )

    if duplicate_names:
        emit(
            f"  Duplicate name groups: "
            f"{len(duplicate_names)}"
        )

        emit(
            f"  Features with duplicate names: "
            f"{sum(count for _, count in duplicate_names)}"
        )

        for index, (name, count) in enumerate(
            duplicate_names
        ):
            emit(
                f"  {name}: {count}",
                terminal=index < MAX_TERMINAL_DUPLICATES,
            )

        if len(duplicate_names) > MAX_TERMINAL_DUPLICATES:
            print("  Remaining duplicates saved to report.")
    else:
        emit("  None")

    emit("\n---------- DUPLICATE IDS ----------")

    duplicate_ids = {
        admin_id: count
        for admin_id, count in id_counts.items()
        if count > 1
    }

    if duplicate_ids:
        for admin_id, count in sorted(
            duplicate_ids.items()
        ):
            emit(f"  {admin_id}: {count}")
    else:
        emit("  None")

    emit("\n---------- INVALID GEOMETRIES ----------")

    if invalid_geometry_names:
        for name in sorted(
            invalid_geometry_names,
            key=str.casefold,
        ):
            emit(f"  {name}")
    else:
        emit("  None")

    emit("\n---------- ALL ADMINISTRATIVE NAMES ----------")

    sorted_names = sorted(
        name_counts.items(),
        key=lambda item: item[0].casefold(),
    )

    for index, (name, count) in enumerate(
        sorted_names,
        start=1,
    ):
        suffix = (
            f" ({count} features)"
            if count > 1
            else ""
        )

        emit(
            f"  {index}. {name}{suffix}",
            terminal=index <= MAX_TERMINAL_NAMES,
        )

    if len(sorted_names) > MAX_TERMINAL_NAMES:
        print(
            f"  ... {len(sorted_names) - MAX_TERMINAL_NAMES} "
            f"additional names saved to report."
        )


def main():
    with REPORT_PATH.open("w", encoding="utf-8") as report:
        for level, path in INPUT_FILES.items():
            inspect_dataset(level, path, report)

    print("\n" + "=" * 70)
    print("Inspection complete.")
    print(f"Report: {REPORT_PATH.relative_to(ROOT)}")
    print("=" * 70)


if __name__ == "__main__":
    main()
