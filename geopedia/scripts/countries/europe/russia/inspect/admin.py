"""
Inspect Russia's OSM administrative boundaries.

ADM0.5: Federal districts (OSM admin_level 3)
ADM1: Federal subjects (admin_level 4)
ADM1.5: Moscow and Saint Petersburg divisions, among others (admin_level 5)
ADM2: Municipal units (admin_level 6)

Reads the GeoJSON files written by process/extract-osm-admin.py and reports,
for each level: a property summary, a name summary, a geometry summary and
sample properties. For level 6 it also reports the unit types
(official_status) and how many names would repeat once the unit type is
left out.

Usage:
    python scripts/countries/europe/russia/inspect/admin.py
"""

import json
import sys

from collections import Counter
from pathlib import Path

import shapely

from shapely.geometry import shape

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "process"))

from romanization import split_unit  # noqa: E402


ROOT = Path(__file__).resolve().parents[5]

ADMIN_DIR = ROOT / "data/intermediate/countries/russia/admin"

DATASETS = [
    {"level": 3, "label": "Federal districts"},
    {"level": 4, "label": "Federal subjects"},
    {"level": 5, "label": "Level-5 divisions"},
    {"level": 6, "label": "Municipal units"},
]

# Subjects that are not part of the 83 internationally recognised ones.
EXCLUDED_SUBJECTS = {
    "Республика Крым",
    "Автономна Республіка Крим",
    "Севастополь",
}

MAX_LISTED_NAMES = 120


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def load(level):
    path = ADMIN_DIR / f"osm-admin-level-{level}.geojson"

    return json.loads(path.read_text(encoding="utf-8"))["features"]


def property_summary(features):
    keys = sorted({key for feature in features for key in feature["properties"]})

    for key in keys:
        values = [feature["properties"].get(key) for feature in features]
        present = [value for value in values if value not in (None, "")]
        unique = set(map(str, present))
        examples = ", ".join(sorted(unique)[:3])

        print(
            f"  {key}: {len(present):,}/{len(features):,} present, "
            f"{len(unique):,} unique | {examples[:90]}"
        )


def name_summary(features):
    names = [feature["properties"].get("name") for feature in features]
    valid = [name for name in names if isinstance(name, str) and name.strip()]
    counts = Counter(valid)
    duplicates = sorted(name for name, count in counts.items() if count > 1)

    print(f"  Valid names: {len(valid):,}/{len(names):,}")
    print(f"  Unique names: {len(counts):,}")
    print(f"  Duplicate names: {len(duplicates)}")

    for name in duplicates[:20]:
        print(f"    {name} x{counts[name]}")

    print(f"  English names (name:en): "
          f"{sum(1 for feature in features if feature['properties'].get('name:en')):,}")

    if len(counts) <= MAX_LISTED_NAMES:
        print("  Names:")

        for name in sorted(counts, key=str.casefold):
            print(f"    {name}")


def geometry_summary(features):
    geometries = [shape(feature["geometry"]) for feature in features]
    types = Counter(geometry.geom_type for geometry in geometries)
    invalid = sum(1 for geometry in geometries if not geometry.is_valid)
    empty = sum(1 for geometry in geometries if geometry.is_empty)
    coordinates = sum(int(shapely.get_num_coordinates(geometry)) for geometry in geometries)
    bounds = shapely.total_bounds(geometries)

    print(f"  Types: {dict(types)}")
    print(f"  Invalid: {invalid} | Empty: {empty}")
    print(f"  Coordinates: {coordinates:,}")
    print(f"  Bounds: {tuple(round(value, 4) for value in bounds)}")

    return invalid


def unit_type_summary(features):
    statuses = Counter(feature["properties"].get("official_status") for feature in features)

    print("  official_status:")

    for status, count in statuses.most_common():
        print(f"    {status}: {count:,}")

    places = Counter()
    unparsed = []

    for feature in features:
        try:
            places[split_unit(feature["properties"]["name"])[0]] += 1
        except ValueError:
            unparsed.append(feature["properties"]["name"])

    print(f"  Names without a unit type pattern: {len(unparsed)}")

    for name in unparsed:
        print(f"    {name}")

    print(f"  Place names used more than once (type left out): "
          f"{sum(1 for count in places.values() if count > 1)}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("RUSSIA OSM ADMIN INSPECTION")

    results = []

    for dataset in DATASETS:
        features = load(dataset["level"])

        print_heading(f"LEVEL {dataset['level']}: {dataset['label'].upper()}")
        print(f"Features: {len(features):,}")

        print("\nProperty summary:")
        property_summary(features)

        print("\nName summary:")
        name_summary(features)

        print("\nGeometry summary:")
        invalid = geometry_summary(features)

        if dataset["level"] == 4:
            kept = [f for f in features if f["properties"]["name"] not in EXCLUDED_SUBJECTS]
            print(f"\nSubjects without Crimea and Sevastopol: {len(kept)}")

        if dataset["level"] == 6:
            print("\nUnit types:")
            unit_type_summary(features)

        print("\nSample properties:")
        print(f"  {json.dumps(features[0]['properties'], ensure_ascii=False)}")

        results.append((dataset, len(features), invalid))

    print_heading("INSPECTION SUMMARY")

    for dataset, count, invalid in results:
        print(f"Level {dataset['level']} ({dataset['label']}): {count:,} features, {invalid} invalid")


if __name__ == "__main__":
    main()
