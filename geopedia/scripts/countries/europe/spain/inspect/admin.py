"""
Inspect Spain's administrative boundary datasets.

Reports feature counts, property coverage, administrative
identifiers, duplicate names, geometry types, validity,
coordinate counts, and geographic bounds.

Inputs:
    data/raw/countries/spain/geoBoundaries-ESP-ADM1.geojson
    data/raw/countries/spain/geoBoundaries-ESP-ADM2.geojson
    data/raw/countries/spain/geoBoundaries-ESP-ADM3.geojson

Output:
    data/raw/countries/spain/admin-inspection.txt

Usage:
    python scripts/countries/europe/spain/inspect/admin.py
"""

from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
import json

import ijson
from shapely import get_num_coordinates
from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/spain"
REPORT_PATH = RAW_DIR / "admin-inspection.txt"

ADMIN_PATHS = {
    level: RAW_DIR / f"geoBoundaries-ESP-ADM{level}.geojson"
    for level in (1, 2, 3)
}

SAMPLE_COUNT = 10
MAX_DUPLICATE_GROUPS = 30
MAX_PROPERTY_VALUES = 30


def read_features(path):
    """Stream features without loading the entire dataset."""

    with path.open("rb") as file:
        yield from ijson.items(
            file,
            "features.item",
            use_float=True,
        )


def format_value(value):
    """Format a property value for the inspection report."""

    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
    )


def inspect_dataset(level, path):
    """Inspect one administrative boundary dataset."""

    lines = []

    def report(message=""):
        lines.append(str(message))

    report("=" * 80)
    report(f"SPAIN ADM{level}")
    report("=" * 80)
    report(f"File: {path.name}")
    report(f"File size: {path.stat().st_size:,} bytes")
    report()

    feature_count = 0

    property_counts = Counter()
    populated_counts = Counter()
    property_types = defaultdict(Counter)
    property_values = defaultdict(Counter)

    geometry_types = Counter()
    coordinate_counts = []

    name_groups = defaultdict(list)
    id_groups = defaultdict(list)
    iso_groups = defaultdict(list)

    invalid_geometries = []
    empty_geometries = []
    missing_geometries = []

    samples = []

    min_lon = float("inf")
    min_lat = float("inf")
    max_lon = float("-inf")
    max_lat = float("-inf")

    for feature in read_features(path):
        feature_count += 1

        properties = feature.get("properties") or {}

        name = properties.get("shapeName")
        admin_id = properties.get("shapeID")
        iso_code = properties.get("shapeISO")

        if name:
            name_groups[name].append(admin_id)

        if admin_id:
            id_groups[admin_id].append(name)

        if iso_code:
            iso_groups[iso_code].append(name)

        for key, value in properties.items():
            property_counts[key] += 1
            property_types[key][type(value).__name__] += 1

            if value is not None and value != "":
                populated_counts[key] += 1

                property_values[key][
                    format_value(value)
                ] += 1

        if len(samples) < SAMPLE_COUNT:
            samples.append(properties)

        geometry_data = feature.get("geometry")

        if geometry_data is None:
            missing_geometries.append((admin_id, name))
            continue

        geometry = shape(geometry_data)

        geometry_types[geometry.geom_type] += 1

        if geometry.is_empty:
            empty_geometries.append((admin_id, name))
            continue

        if not geometry.is_valid:
            invalid_geometries.append((admin_id, name))

        coordinate_counts.append(
            int(get_num_coordinates(geometry))
        )

        bounds = geometry.bounds

        min_lon = min(min_lon, bounds[0])
        min_lat = min(min_lat, bounds[1])
        max_lon = max(max_lon, bounds[2])
        max_lat = max(max_lat, bounds[3])

        if feature_count % 500 == 0:
            print(
                f"  ADM{level}: "
                f"{feature_count:,} features inspected"
            )

    report("FEATURE SUMMARY")
    report("-" * 80)
    report(f"Features: {feature_count:,}")
    report(f"Unique names: {len(name_groups):,}")
    report(f"Unique shape IDs: {len(id_groups):,}")
    report(f"Unique ISO codes: {len(iso_groups):,}")
    report()

    report("PROPERTY SUMMARY")
    report("-" * 80)

    for key in sorted(property_counts):
        report(f"Property: {key}")
        report(
            f"  Present: "
            f"{property_counts[key]:,}/{feature_count:,}"
        )
        report(
            f"  Populated: "
            f"{populated_counts[key]:,}/{feature_count:,}"
        )
        report(
            f"  Unique populated values: "
            f"{len(property_values[key]):,}"
        )
        report(
            f"  Types: {dict(property_types[key])}"
        )

        if len(property_values[key]) <= MAX_PROPERTY_VALUES:
            values = sorted(property_values[key].items())
        else:
            values = property_values[key].most_common(10)

        report("  Values:")

        for value, count in values:
            report(f"    {value}: {count:,}")

        report()

    report("GEOMETRY SUMMARY")
    report("-" * 80)

    for geometry_type, count in sorted(
        geometry_types.items()
    ):
        report(f"{geometry_type}: {count:,}")

    report(f"Invalid geometries: {len(invalid_geometries):,}")
    report(f"Empty geometries: {len(empty_geometries):,}")
    report(f"Missing geometries: {len(missing_geometries):,}")

    if coordinate_counts:
        report(
            f"Total coordinates: "
            f"{sum(coordinate_counts):,}"
        )
        report(
            f"Average coordinates: "
            f"{sum(coordinate_counts) / len(coordinate_counts):,.2f}"
        )
        report(
            f"Median coordinates: "
            f"{median(coordinate_counts):,}"
        )
        report(
            f"Minimum coordinates: "
            f"{min(coordinate_counts):,}"
        )
        report(
            f"Maximum coordinates: "
            f"{max(coordinate_counts):,}"
        )

        report()
        report("Geographic bounds:")
        report(f"  Minimum longitude: {min_lon:.8f}")
        report(f"  Minimum latitude:  {min_lat:.8f}")
        report(f"  Maximum longitude: {max_lon:.8f}")
        report(f"  Maximum latitude:  {max_lat:.8f}")

    report()

    report("GEOMETRY ISSUES")
    report("-" * 80)

    for label, issues in (
        ("Invalid", invalid_geometries),
        ("Empty", empty_geometries),
        ("Missing", missing_geometries),
    ):
        report(f"{label}: {len(issues):,}")

        for admin_id, name in issues[:30]:
            report(f"  {admin_id} | {name}")

    report()

    report("DUPLICATE NAMES")
    report("-" * 80)

    duplicate_names = {
        name: ids
        for name, ids in name_groups.items()
        if len(ids) > 1
    }

    report(f"Duplicate name groups: {len(duplicate_names):,}")
    report(
        f"Affected features: "
        f"{sum(len(ids) for ids in duplicate_names.values()):,}"
    )

    for name, ids in sorted(
        duplicate_names.items(),
        key=lambda item: (-len(item[1]), item[0]),
    )[:MAX_DUPLICATE_GROUPS]:
        report(f"  {name} ({len(ids)} features)")

        for admin_id in ids:
            report(f"    {admin_id}")

    report()

    report("DUPLICATE SHAPE IDS")
    report("-" * 80)

    duplicate_ids = {
        admin_id: names
        for admin_id, names in id_groups.items()
        if len(names) > 1
    }

    report(f"Duplicate ID groups: {len(duplicate_ids):,}")

    for admin_id, names in sorted(
        duplicate_ids.items()
    )[:MAX_DUPLICATE_GROUPS]:
        report(f"  {admin_id}: {names}")

    report()

    report("DUPLICATE ISO CODES")
    report("-" * 80)

    duplicate_iso_codes = {
        code: names
        for code, names in iso_groups.items()
        if len(names) > 1
    }

    report(
        f"Duplicate ISO code groups: "
        f"{len(duplicate_iso_codes):,}"
    )

    for code, names in sorted(
        duplicate_iso_codes.items(),
        key=lambda item: (-len(item[1]), item[0]),
    )[:MAX_DUPLICATE_GROUPS]:
        report(f"  {code}: {len(names):,} features")

        for name in names[:10]:
            report(f"    {name}")

    report()

    report("SAMPLE FEATURE PROPERTIES")
    report("-" * 80)

    for index, properties in enumerate(samples, start=1):
        report(f"Sample {index}:")

        report(
            json.dumps(
                properties,
                ensure_ascii=False,
                indent=2,
            )
        )

        report()

    if level in (1, 2):
        report("ALL ADMINISTRATIVE DIVISIONS")
        report("-" * 80)

        for name, ids in sorted(
            name_groups.items(),
            key=lambda item: item[0].casefold(),
        ):
            for admin_id in ids:
                report(f"  {name} | {admin_id}")

        report()

    print(
        f"  ADM{level} complete: "
        f"{feature_count:,} features"
    )

    return "\n".join(lines)


def main():
    print("Inspecting Spain's administrative datasets...")

    sections = [
        "SPAIN ADMINISTRATIVE BOUNDARY INSPECTION",
        "",
    ]

    for level, path in ADMIN_PATHS.items():
        if not path.exists():
            raise FileNotFoundError(path)

        print(f"\nInspecting ADM{level}...")

        sections.append(
            inspect_dataset(level, path)
        )

    REPORT_PATH.write_text(
        "\n\n".join(sections) + "\n",
        encoding="utf-8",
    )

    print("\nInspection complete.")
    print(f"Report: {REPORT_PATH}")
    print(
        f"Report size: "
        f"{REPORT_PATH.stat().st_size / 1000:.2f} KB"
    )


if __name__ == "__main__":
    main()