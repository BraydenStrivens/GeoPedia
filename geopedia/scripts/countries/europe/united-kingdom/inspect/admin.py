"""
Inspect ONS administrative boundary datasets for the United Kingdom.

Uses streaming JSON parsing to support large datasets,
particularly the full-resolution ward boundaries.

Reports:
    - Feature counts
    - Property names and completeness
    - Geographic identifiers and names
    - Duplicate identifiers and names
    - Geometry types and validity
    - Coordinate counts
    - Geographic bounds
    - Sample properties

Inputs:
    data/raw/countries/united-kingdom/geoportal/*.geojson

Usage:
    python scripts/countries/europe/united-kingdom/inspect/admin.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import json

import ijson

from shapely import get_num_coordinates
from shapely.geometry import shape
from shapely.validation import explain_validity


ROOT = Path(__file__).resolve().parents[5]

INPUT_DIR = (
    ROOT / "data/raw/countries/united-kingdom/geoportal"
)

DATASETS = [
    {
        "label": "Countries",
        "pattern": "Countries_December_2025*.geojson",
        "code_prefix": "CTRY",
        "print_features": True,
    },
    {
        "label": "Counties and Unitary Authorities",
        "pattern": (
            "Counties_and_Unitary_Authorities_December_2025*.geojson"
        ),
        "code_prefix": "CTYUA",
        "print_features": True,
    },
    {
        "label": "Local Authority Districts",
        "pattern": (
            "Local_Authority_Districts_DEC_2025*.geojson"
        ),
        "code_prefix": "LAD",
        "print_features": True,
    },
    {
        "label": "Wards",
        "pattern": "WD_DEC_2026_UK_BFC.geojson",
        "code_prefix": "WD",
        "print_features": False,
    },
]

MAX_ISSUE_EXAMPLES = 20

MAX_DUPLICATE_EXAMPLES = 20

PROGRESS_INTERVAL = 1000


# ---------------------------------------------------------------------
# File discovery
# ---------------------------------------------------------------------

def find_dataset(pattern):
    """Find exactly one file matching the dataset pattern."""

    matches = sorted(INPUT_DIR.glob(pattern))

    if len(matches) != 1:
        raise ValueError(
            f"Expected one file matching {pattern!r}, "
            f"found {len(matches)}: {matches}"
        )

    return matches[0]


# ---------------------------------------------------------------------
# Property discovery
# ---------------------------------------------------------------------

def find_property(properties, prefix, suffix):
    """Find an ONS property using its geography prefix and suffix."""

    matches = [
        key
        for key in properties
        if (
            key.upper().startswith(prefix.upper())
            and key.upper().endswith(suffix.upper())
        )
    ]

    if len(matches) == 1:
        return matches[0]

    return None


# ---------------------------------------------------------------------
# Duplicate reporting
# ---------------------------------------------------------------------

def print_duplicates(label, counts):
    """Report duplicate values without excessive console output."""

    duplicates = {
        value: count
        for value, count in counts.items()
        if count > 1
    }

    print(
        f"  {label}: "
        f"{len(duplicates):,} duplicate groups"
    )

    ordered = sorted(
        duplicates.items(),
        key=lambda item: (-item[1], item[0]),
    )

    for value, count in ordered[:MAX_DUPLICATE_EXAMPLES]:
        print(f"    {value!r}: {count:,}")

    remaining = len(ordered) - MAX_DUPLICATE_EXAMPLES

    if remaining > 0:
        print(f"    ... {remaining:,} additional groups")


# ---------------------------------------------------------------------
# Dataset inspection
# ---------------------------------------------------------------------

def inspect_dataset(dataset):
    """Inspect a dataset without retaining its geometries in memory."""

    label = dataset["label"]

    path = find_dataset(dataset["pattern"])

    print("\n" + "=" * 65)
    print(label.upper())
    print("=" * 65)

    print(f"File: {path.name}")

    print(
        f"Size: "
        f"{path.stat().st_size / 1_000_000:.2f} MB"
    )

    feature_count = 0

    property_counts = Counter()

    property_values = defaultdict(Counter)

    geometry_types = Counter()

    codes = Counter()

    names = Counter()

    code_prefixes = Counter()

    top_level_ids = Counter()

    coordinate_count = 0

    invalid_count = 0

    empty_count = 0

    missing_code_count = 0

    missing_name_count = 0

    geometry_error_count = 0

    invalid_examples = []

    empty_examples = []

    geometry_error_examples = []

    sample_properties = []

    smallest_feature = None

    largest_feature = None

    min_x = float("inf")
    min_y = float("inf")
    max_x = float("-inf")
    max_y = float("-inf")

    code_property = None

    name_property = None

    welsh_name_property = None

    print("\nFEATURES")
    print("-" * 65)

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            feature_count += 1

            properties = feature.get("properties") or {}

            if feature_count == 1:
                code_property = find_property(
                    properties,
                    dataset["code_prefix"],
                    "CD",
                )

                name_property = find_property(
                    properties,
                    dataset["code_prefix"],
                    "NM",
                )

                welsh_name_property = find_property(
                    properties,
                    dataset["code_prefix"],
                    "NMW",
                )

                print(
                    f"  Code property: {code_property}"
                )

                print(
                    f"  Name property: {name_property}"
                )

                print(
                    f"  Welsh name property: "
                    f"{welsh_name_property}"
                )

                print()

            if len(sample_properties) < 3:
                sample_properties.append(properties)

            for key, value in properties.items():
                property_counts[key] += 1

                if value is not None and value != "":
                    property_values[key][str(value)] += 1

            code = properties.get(code_property)

            name = properties.get(name_property)

            if code:
                code = str(code)

                codes[code] += 1

                code_prefixes[code[:3]] += 1
            else:
                missing_code_count += 1

            if name:
                name = str(name)

                names[name] += 1
            else:
                missing_name_count += 1

            feature_label = (
                name or code or f"Feature {feature_count}"
            )

            top_level_id = feature.get("id")

            if top_level_id is not None:
                top_level_ids[str(top_level_id)] += 1

            geometry_data = feature.get("geometry")

            if geometry_data is None:
                empty_count += 1

                if len(empty_examples) < MAX_ISSUE_EXAMPLES:
                    empty_examples.append(feature_label)

                continue

            try:
                geometry = shape(geometry_data)
            except Exception as error:
                geometry_error_count += 1

                if len(geometry_error_examples) < MAX_ISSUE_EXAMPLES:
                    geometry_error_examples.append((
                        feature_label,
                        str(error),
                    ))

                continue

            geometry_types[geometry.geom_type] += 1

            coordinates = get_num_coordinates(geometry)

            coordinate_count += coordinates

            if (
                smallest_feature is None
                or coordinates < smallest_feature[1]
            ):
                smallest_feature = (
                    feature_label,
                    coordinates,
                )

            if (
                largest_feature is None
                or coordinates > largest_feature[1]
            ):
                largest_feature = (
                    feature_label,
                    coordinates,
                )

            if geometry.is_empty:
                empty_count += 1

                if len(empty_examples) < MAX_ISSUE_EXAMPLES:
                    empty_examples.append(feature_label)
            else:
                bounds = geometry.bounds

                min_x = min(min_x, bounds[0])
                min_y = min(min_y, bounds[1])
                max_x = max(max_x, bounds[2])
                max_y = max(max_y, bounds[3])

            if not geometry.is_valid:
                invalid_count += 1

                if len(invalid_examples) < MAX_ISSUE_EXAMPLES:
                    invalid_examples.append((
                        feature_label,
                        explain_validity(geometry),
                    ))

            if dataset["print_features"]:
                print(
                    f"  {feature_count:4} | "
                    f"{name!r} | "
                    f"code={code!r} | "
                    f"{geometry.geom_type} | "
                    f"coordinates={coordinates:,}"
                )

            elif feature_count % PROGRESS_INTERVAL == 0:
                print(
                    f"  Inspected {feature_count:,} features "
                    f"({coordinate_count:,} coordinates)...",
                    flush=True,
                )

    # -----------------------------------------------------------------
    # Property summary
    # -----------------------------------------------------------------

    print("\nPROPERTY SUMMARY")
    print("-" * 65)

    for key in sorted(property_counts):
        values = property_values[key]

        populated = sum(values.values())

        missing = feature_count - populated

        print(
            f"  {key}: "
            f"{len(values):,} distinct values, "
            f"{populated:,} populated, "
            f"{missing:,} missing or empty"
        )

        if len(values) <= 15:
            for value, count in sorted(values.items()):
                print(f"    {value!r}: {count:,}")

    # -----------------------------------------------------------------
    # Identifier summary
    # -----------------------------------------------------------------

    print("\nIDENTIFIER SUMMARY")
    print("-" * 65)

    print(f"  Features: {feature_count:,}")

    print(f"  Code property: {code_property}")

    print(f"  Name property: {name_property}")

    print(f"  Welsh name property: {welsh_name_property}")

    print(f"  Unique codes: {len(codes):,}")

    print(f"  Unique names: {len(names):,}")

    print(f"  Missing codes: {missing_code_count:,}")

    print(f"  Missing names: {missing_name_count:,}")

    print(
        f"  Features with top-level IDs: "
        f"{sum(top_level_ids.values()):,}"
    )

    print("\nGEOGRAPHIC CODE PREFIXES")
    print("-" * 65)

    for prefix, count in sorted(code_prefixes.items()):
        print(f"  {prefix}: {count:,}")

    print("\nDUPLICATES")
    print("-" * 65)

    print_duplicates("Codes", codes)

    print_duplicates("Names", names)

    print_duplicates("Top-level IDs", top_level_ids)

    # -----------------------------------------------------------------
    # Geometry summary
    # -----------------------------------------------------------------

    print("\nGEOMETRY SUMMARY")
    print("-" * 65)

    print(f"  Geometry types: {dict(geometry_types)}")

    print(f"  Total coordinates: {coordinate_count:,}")

    if feature_count:
        print(
            f"  Average coordinates per feature: "
            f"{coordinate_count / feature_count:,.1f}"
        )

    if smallest_feature:
        print(
            f"  Smallest feature: "
            f"{smallest_feature[0]} "
            f"({smallest_feature[1]:,} coordinates)"
        )

    if largest_feature:
        print(
            f"  Largest feature: "
            f"{largest_feature[0]} "
            f"({largest_feature[1]:,} coordinates)"
        )

    print(f"  Invalid geometries: {invalid_count:,}")

    print(f"  Empty geometries: {empty_count:,}")

    print(
        f"  Geometry parsing errors: "
        f"{geometry_error_count:,}"
    )

    if min_x != float("inf"):
        print(
            f"  Bounds: "
            f"({min_x:.5f}, {min_y:.5f}, "
            f"{max_x:.5f}, {max_y:.5f})"
        )

    print("\nGEOMETRY ISSUES")
    print("-" * 65)

    if not (
        invalid_count
        or empty_count
        or geometry_error_count
    ):
        print("  None")

    for name, reason in invalid_examples:
        print(f"  Invalid: {name!r} | {reason}")

    for name in empty_examples:
        print(f"  Empty: {name!r}")

    for name, reason in geometry_error_examples:
        print(f"  Parsing error: {name!r} | {reason}")

    # -----------------------------------------------------------------
    # Sample properties
    # -----------------------------------------------------------------

    print("\nSAMPLE PROPERTIES")
    print("-" * 65)

    for properties in sample_properties:
        print(
            json.dumps(
                properties,
                ensure_ascii=False,
                indent=2,
            )
        )

    return {
        "label": label,
        "features": feature_count,
        "coordinates": coordinate_count,
        "invalid": invalid_count,
        "empty": empty_count,
        "size": path.stat().st_size,
    }


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main():
    print("UNITED KINGDOM ONS ADMINISTRATIVE DATA INSPECTION")

    summaries = []

    for dataset in DATASETS:
        summaries.append(
            inspect_dataset(dataset)
        )

    print("\n" + "=" * 65)
    print("FINAL SUMMARY")
    print("=" * 65)

    for summary in summaries:
        print(f"\n{summary['label']}")

        print(
            f"  Features: "
            f"{summary['features']:,}"
        )

        print(
            f"  Coordinates: "
            f"{summary['coordinates']:,}"
        )

        print(
            f"  Invalid geometries: "
            f"{summary['invalid']:,}"
        )

        print(
            f"  Empty geometries: "
            f"{summary['empty']:,}"
        )

        print(
            f"  Size: "
            f"{summary['size'] / 1_000_000:.2f} MB"
        )

    print("\nTOTALS")
    print("-" * 65)

    print(
        f"  Features: "
        f"{sum(s['features'] for s in summaries):,}"
    )

    print(
        f"  Coordinates: "
        f"{sum(s['coordinates'] for s in summaries):,}"
    )

    print(
        f"  Size: "
        f"{sum(s['size'] for s in summaries) / 1_000_000:.2f} MB"
    )

    print("\nInspection complete.")


if __name__ == "__main__":
    main()