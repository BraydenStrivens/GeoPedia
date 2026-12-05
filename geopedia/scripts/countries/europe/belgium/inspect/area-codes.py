"""
Inspect Belgium's HelloQuiz telephone area code dataset.

Reports feature counts, property coverage, area code values,
geometry statistics, and potential duplicate identifiers.

Input:
    data/raw/countries/belgium/helloquiz-2-digit-area-codes.geojson

Usage:
    python scripts/countries/europe/belgium/inspect/area-codes.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import json

from shapely import get_num_coordinates
from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/raw/countries/belgium"
    / "helloquiz-2-digit-area-codes.geojson"
)


def main():
    print("BELGIUM AREA CODE DATA INSPECTION")

    with INPUT_PATH.open("r", encoding="utf-8") as file:
        collection = json.load(file)

    features = collection["features"]

    property_values = defaultdict(Counter)

    property_counts = Counter()

    missing_counts = Counter()

    geometry_types = Counter()

    feature_ids = Counter()

    coordinates = 0

    invalid = 0

    empty = 0

    bounds = []

    for feature in features:
        properties = feature.get("properties") or {}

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
        else:
            bounds.append(geometry.bounds)

        if not geometry.is_valid:
            invalid += 1

    print("\nDATASET SUMMARY")
    print("-" * 65)

    print(f"Features: {len(features):,}")
    print(f"Size: {INPUT_PATH.stat().st_size / 1_000_000:.2f} MB")
    print(f"Coordinates: {coordinates:,}")
    print(f"Geometry types: {dict(geometry_types)}")
    print(f"Invalid geometries: {invalid}")
    print(f"Empty geometries: {empty}")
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

    if features:
        for key, value in features[0]["properties"].items():
            print(f"  {key}: {value!r}")

    print("\nPROPERTY COVERAGE")
    print("-" * 65)

    for key in sorted(property_counts):
        unique = len(property_values[key])

        missing = (
            len(features)
            - property_counts[key]
            + missing_counts[key]
        )

        print(
            f"  {key}: "
            f"{unique} distinct, "
            f"{missing} missing"
        )

    print("\nPROPERTY VALUES")
    print("-" * 65)

    for key in sorted(property_values):
        values = property_values[key]

        # Avoid printing large sets of unrelated metadata.
        if len(values) > 60:
            continue

        print(f"\n{key}:")

        print(
            "  "
            + ", ".join(
                f"{value} ({count})"
                for value, count in sorted(values.items())
            )
        )

    print("\nFEATURE PROPERTIES")
    print("-" * 65)

    for index, feature in enumerate(features, start=1):
        properties = feature.get("properties") or {}

        print(
            f"  {index:02d} | "
            + " | ".join(
                f"{key}={value}"
                for key, value in properties.items()
            )
        )


if __name__ == "__main__":
    main()