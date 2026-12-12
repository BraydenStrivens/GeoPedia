"""
Inspect Germany's postal code GeoJSON dataset.

Decompresses the original Brotli file if necessary and
inspects properties, postal codes, prefix distributions,
geometry complexity, validity, and geographic bounds.

Does not modify the original compressed dataset.
"""

import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter

import brotli
import shapely

from shapely.geometry import shape
from shapely.validation import explain_validity


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/germany"

COMPRESSED_PATH = RAW_DIR / "postleitzahlen.geojson.br"
INPUT_PATH = RAW_DIR / "postleitzahlen.geojson"

MAX_EXAMPLES = 20


def print_section(title):
    print(f"\n{'=' * 70}")
    print(title)
    print("=" * 70)


def decompress_file():
    print_section("DECOMPRESSION")

    if INPUT_PATH.exists():
        print("Decompressed file already exists.")
        print(f"Input: {INPUT_PATH}")
        print(
            f"File size: "
            f"{INPUT_PATH.stat().st_size / 1_000_000:.4f} MB"
        )
        return

    if not COMPRESSED_PATH.exists():
        raise FileNotFoundError(COMPRESSED_PATH)

    start = perf_counter()

    compressed = COMPRESSED_PATH.read_bytes()
    decompressed = brotli.decompress(compressed)

    # Confirm that decompression produced valid JSON
    # before writing the decompressed file.
    json.loads(decompressed)

    INPUT_PATH.write_bytes(decompressed)

    print(f"Compressed file: {COMPRESSED_PATH}")
    print(f"Decompressed file: {INPUT_PATH}")

    print(
        f"Compressed size: "
        f"{len(compressed) / 1_000_000:.4f} MB"
    )

    print(
        f"Decompressed size: "
        f"{len(decompressed) / 1_000_000:.4f} MB"
    )

    print(
        f"Compression ratio: "
        f"{len(decompressed) / len(compressed):.2f}x"
    )

    print(
        f"Decompression time: "
        f"{perf_counter() - start:.2f} seconds"
    )


def load_dataset():
    print_section("DATASET OVERVIEW")

    with INPUT_PATH.open(
        "r",
        encoding="utf-8-sig",
    ) as file:
        data = json.load(file)

    if data.get("type") != "FeatureCollection":
        raise RuntimeError(
            "Expected a GeoJSON FeatureCollection."
        )

    features = data["features"]

    print(f"Input: {INPUT_PATH}")
    print(f"Features: {len(features):,}")

    print(
        f"File size: "
        f"{INPUT_PATH.stat().st_size / 1_000_000:.4f} MB"
    )

    print(f"Top-level keys: {list(data.keys())}")
    print(f"Name: {data.get('name')}")
    print(f"CRS: {data.get('crs')}")

    return features


def inspect_sample_features(features):
    print_section("SAMPLE FEATURES")

    for index, feature in enumerate(
        features[:5],
        start=1,
    ):
        print(f"\nFeature {index}:")
        print(f"  ID: {feature.get('id')}")

        geometry = feature.get("geometry")

        print(
            f"  Geometry type: "
            f"{geometry.get('type') if geometry else None}"
        )

        print("  Properties:")

        for key, value in (
            feature.get("properties") or {}
        ).items():
            print(f"    {key}: {value!r}")


def inspect_properties(features):
    print_section("PROPERTY INSPECTION")

    property_values = defaultdict(list)

    for feature in features:
        properties = feature.get("properties") or {}

        for key, value in properties.items():
            property_values[key].append(value)

    print(f"Unique property names: {len(property_values)}")

    for key, values in sorted(
        property_values.items()
    ):
        non_null = [
            value
            for value in values
            if value is not None
        ]

        serialized = [
            json.dumps(
                value,
                ensure_ascii=False,
                sort_keys=True,
            )
            for value in non_null
        ]

        counts = Counter(serialized)

        types = Counter(
            type(value).__name__
            for value in values
        )

        print(f"\nProperty: {key}")
        print(f"  Present: {len(values):,}")

        print(
            f"  Missing: "
            f"{len(features) - len(values):,}"
        )

        print(
            f"  Null values: "
            f"{len(values) - len(non_null):,}"
        )

        print(f"  Types: {dict(types)}")
        print(f"  Unique values: {len(counts):,}")

        print("  Sample values:")

        for value, count in counts.most_common(
            MAX_EXAMPLES
        ):
            print(f"    {value}: {count:,}")

    return property_values


def inspect_postal_code_candidates(
    property_values,
    feature_count,
):
    print_section("POSTAL CODE PROPERTY CANDIDATES")

    candidates_found = 0

    for key, values in sorted(
        property_values.items()
    ):
        numeric_values = []

        for value in values:
            if isinstance(value, bool):
                continue

            if not isinstance(value, (str, int)):
                continue

            text = str(value).strip()

            if re.fullmatch(r"[0-9]{1,5}", text):
                numeric_values.append(text)

        numeric_ratio = (
            len(numeric_values) / feature_count
            if feature_count
            else 0
        )

        if numeric_ratio < 0.5:
            continue

        candidates_found += 1

        print(f"\nCandidate property: {key}")

        print(
            f"  Numeric values: "
            f"{len(numeric_values):,}"
        )

        print(
            f"  Numeric coverage: "
            f"{numeric_ratio:.4%}"
        )

        print(
            f"  Original value lengths: "
            f"{dict(sorted(Counter(map(len, numeric_values)).items()))}"
        )

        leading_zero_count = sum(
            value.startswith("0")
            for value in numeric_values
        )

        print(
            f"  Values with leading zeros: "
            f"{leading_zero_count:,}"
        )

        # Diagnostic normalization only.
        # Production normalization will be decided
        # after inspecting the original properties.
        normalized = [
            value.zfill(5)
            for value in numeric_values
        ]

        counts = Counter(normalized)
        unique_codes = sorted(counts)

        print(
            f"  Unique normalized codes: "
            f"{len(unique_codes):,}"
        )

        print(
            f"  Values requiring zero-padding: "
            f"{sum(len(value) < 5 for value in numeric_values):,}"
        )

        if unique_codes:
            print(f"  Minimum code: {unique_codes[0]}")
            print(f"  Maximum code: {unique_codes[-1]}")

        print("\n  Prefix question counts:")

        for length in range(1, 6):
            prefixes = {
                code[:length]
                for code in unique_codes
            }

            print(
                f"    {length}-digit: "
                f"{len(prefixes):,}"
            )

        for length in (1, 2):
            prefix_counts = Counter(
                code[:length]
                for code in unique_codes
            )

            print(
                f"\n  {length}-digit prefix distribution:"
            )

            for prefix, count in sorted(
                prefix_counts.items()
            ):
                print(f"    {prefix}: {count:,}")

        duplicate_codes = {
            code: count
            for code, count in counts.items()
            if count > 1
        }

        print(
            f"\n  Duplicate normalized codes: "
            f"{len(duplicate_codes):,}"
        )

        print(
            f"  Excess features from duplicates: "
            f"{sum(count - 1 for count in duplicate_codes.values()):,}"
        )

        if duplicate_codes:
            print("  Duplicate examples:")

            ranked = sorted(
                duplicate_codes.items(),
                key=lambda item: (-item[1], item[0]),
            )

            for code, count in ranked[:MAX_EXAMPLES]:
                print(f"    {code}: {count:,}")

    if not candidates_found:
        print("No likely postal code properties found.")


def inspect_geometries(features):
    print_section("GEOMETRY INSPECTION")

    geometry_types = Counter()

    polygon_components = 0
    interior_rings = 0
    coordinate_count = 0

    missing_count = 0
    empty_count = 0
    invalid_count = 0
    unsupported_count = 0
    parsing_error_count = 0

    invalid_examples = []
    parsing_errors = []

    min_x = float("inf")
    min_y = float("inf")
    max_x = float("-inf")
    max_y = float("-inf")

    for index, feature in enumerate(features):
        geometry_data = feature.get("geometry")

        if geometry_data is None:
            missing_count += 1
            continue

        try:
            geometry = shape(geometry_data)

        except Exception as error:
            parsing_error_count += 1

            if len(parsing_errors) < MAX_EXAMPLES:
                parsing_errors.append(
                    (index, str(error))
                )

            continue

        geometry_types[geometry.geom_type] += 1

        if geometry.is_empty:
            empty_count += 1
            continue

        coordinate_count += (
            shapely.get_num_coordinates(geometry)
        )

        if not geometry.is_valid:
            invalid_count += 1

            if len(invalid_examples) < MAX_EXAMPLES:
                invalid_examples.append({
                    "index": index,
                    "properties": feature.get("properties"),
                    "reason": explain_validity(geometry),
                })

        if geometry.geom_type == "Polygon":
            polygons = [geometry]

        elif geometry.geom_type == "MultiPolygon":
            polygons = list(geometry.geoms)

        else:
            unsupported_count += 1
            polygons = []

        polygon_components += len(polygons)

        interior_rings += sum(
            len(polygon.interiors)
            for polygon in polygons
        )

        west, south, east, north = geometry.bounds

        min_x = min(min_x, west)
        min_y = min(min_y, south)
        max_x = max(max_x, east)
        max_y = max(max_y, north)

    print("Geometry types:")

    for geometry_type, count in sorted(
        geometry_types.items()
    ):
        print(f"  {geometry_type}: {count:,}")

    print(f"\nPolygon components: {polygon_components:,}")
    print(f"Interior rings: {interior_rings:,}")
    print(f"Coordinates: {coordinate_count:,}")

    print(f"\nMissing geometries: {missing_count:,}")
    print(f"Empty geometries: {empty_count:,}")
    print(f"Invalid geometries: {invalid_count:,}")
    print(f"Unsupported geometries: {unsupported_count:,}")
    print(f"Geometry parsing errors: {parsing_error_count:,}")

    print("\nDataset bounds:")
    print(f"  West:  {min_x:.6f}")
    print(f"  South: {min_y:.6f}")
    print(f"  East:  {max_x:.6f}")
    print(f"  North: {max_y:.6f}")

    if invalid_examples:
        print("\nInvalid geometry examples:")

        for example in invalid_examples:
            print(f"  {example}")

    if parsing_errors:
        print("\nGeometry parsing error examples:")

        for index, error in parsing_errors:
            print(f"  Feature {index}: {error}")


def inspect_feature_ids(features):
    print_section("FEATURE ID INSPECTION")

    ids = [
        feature["id"]
        for feature in features
        if feature.get("id") is not None
    ]

    counts = Counter(
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
        )
        for value in ids
    )

    duplicates = {
        value: count
        for value, count in counts.items()
        if count > 1
    }

    print(f"Features with IDs: {len(ids):,}")

    print(
        f"Features without IDs: "
        f"{len(features) - len(ids):,}"
    )

    print(f"Unique IDs: {len(counts):,}")
    print(f"Duplicate IDs: {len(duplicates):,}")

    if duplicates:
        print("\nDuplicate ID examples:")

        for value, count in list(
            duplicates.items()
        )[:MAX_EXAMPLES]:
            print(f"  {value}: {count:,}")


def main():
    start = perf_counter()

    print("Inspecting Germany's postal codes...")
    print(f"Shapely version: {shapely.__version__}")
    print(f"GEOS version: {shapely.geos_version_string}")

    decompress_file()

    features = load_dataset()

    inspect_sample_features(features)

    property_values = inspect_properties(features)

    inspect_postal_code_candidates(
        property_values,
        len(features),
    )

    inspect_geometries(features)
    inspect_feature_ids(features)

    print_section("INSPECTION COMPLETE")

    print(
        f"Total time: "
        f"{perf_counter() - start:.2f} seconds"
    )


if __name__ == "__main__":
    main()