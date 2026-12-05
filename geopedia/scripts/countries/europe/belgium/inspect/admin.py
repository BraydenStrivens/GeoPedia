"""
Inspect Belgium's GeoRef administrative boundary datasets.

Reports feature counts, property samples, property coverage,
potential identifiers, and geometry statistics.

Usage:
    python scripts/countries/europe/belgium/inspect/admin.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import json

import ijson

from shapely import get_num_coordinates
from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/belgium"

DATASETS = {
    "Regions": "georef-belgium-region.geojson",
    "Provinces": "georef-belgium-province.geojson",
    "Arrondissements": "georef-belgium-arrondissement.geojson",
    "Municipalities": "georef-belgium-municipality.geojson",
}


def inspect_dataset(label, filename):
    path = RAW_DIR / filename

    count = 0
    coordinates = 0
    invalid = 0
    empty = 0

    geometry_types = Counter()
    property_values = defaultdict(Counter)
    property_counts = Counter()
    missing_counts = Counter()
    feature_ids = Counter()

    sample = None

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            count += 1

            properties = feature.get("properties") or {}

            if sample is None:
                sample = properties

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

            geometry_data = feature.get("geometry")

            if geometry_data is None:
                empty += 1
                continue

            geometry = shape(geometry_data)

            geometry_types[geometry.geom_type] += 1

            coordinates += get_num_coordinates(geometry)

            if geometry.is_empty:
                empty += 1

            if not geometry.is_valid:
                invalid += 1

    print(f"\n{'=' * 65}")
    print(label.upper())
    print("=" * 65)

    print(
        f"Features: {count:,} | "
        f"Size: {path.stat().st_size / 1_000_000:.2f} MB | "
        f"Coordinates: {coordinates:,}"
    )

    print(
        f"Invalid: {invalid} | "
        f"Empty: {empty} | "
        f"Geometry: {dict(geometry_types)}"
    )

    print(f"Unique top-level IDs: {len(feature_ids)}")

    print("\nSample properties:")

    for key, value in (sample or {}).items():
        print(f"  {key}: {value}")

    print("\nProperty coverage:")

    for key in sorted(property_counts):
        unique = len(property_values[key])

        missing = (
            count
            - property_counts[key]
            + missing_counts[key]
        )

        identifier = (
            " [unique]"
            if unique == count and missing == 0
            else ""
        )

        print(
            f"  {key}: "
            f"{unique} distinct, "
            f"{missing} missing"
            f"{identifier}"
        )

    return count


def main():
    print("BELGIUM ADMINISTRATIVE DATA INSPECTION")

    counts = {}

    for label, filename in DATASETS.items():
        counts[label] = inspect_dataset(label, filename)

    print(f"\n{'=' * 65}")
    print("FINAL SUMMARY")
    print("=" * 65)

    for label, count in counts.items():
        print(f"  {label}: {count:,}")

    print(f"  Total: {sum(counts.values()):,}")


if __name__ == "__main__":
    main()