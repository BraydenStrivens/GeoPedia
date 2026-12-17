"""
Inspect Finland's raw administrative boundary datasets.

ADM1: Regions (maakunnat / landskap)
ADM2: Sub-regions (seutukunnat / ekonomiska regioner)
ADM3: Municipalities (kunnat / kommuner)

All three come from Statistics Finland's WFS service
(geo.stat.fi, layers tilastointialueet:*1000k_2026), downloaded as GeoJSON in
EPSG:4326. Each feature has a code, a Finnish name (nimi), a Swedish name
(namn) and an English name (name).

Does not modify or export any geometries.
"""

import json
import sys
import time

from collections import Counter, defaultdict
from pathlib import Path

import shapely

from shapely.geometry import shape
from shapely.validation import explain_validity


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/finland/statfi"

DATASETS = [
    {
        "level": "ADM1",
        "label": "Regions",
        "path": RAW_DIR / "regions.geojson",
        "name_property": "nimi",
        "swedish_name_property": "namn",
        "code_property": "maakunta",
        "crs": "EPSG:4326",
        "expected_count": 19,
    },
    {
        "level": "ADM2",
        "label": "Sub-regions",
        "path": RAW_DIR / "sub-regions.geojson",
        "name_property": "nimi",
        "swedish_name_property": "namn",
        "code_property": "seutukunta",
        "crs": "EPSG:4326",
        "expected_count": 69,
    },
    {
        "level": "ADM3",
        "label": "Municipalities",
        "path": RAW_DIR / "municipalities.geojson",
        "name_property": "nimi",
        "swedish_name_property": "namn",
        "code_property": "kunta",
        "crs": "EPSG:4326",
        "expected_count": 308,
    },
]

MAX_NAME_SAMPLES = 30
MAX_PROPERTY_SAMPLES = 5
MAX_ERROR_SAMPLES = 30


def load_geojson(dataset):
    data = json.loads(
        dataset["path"].read_text(encoding="utf-8")
    )

    features = [
        {
            "properties": feature["properties"],
            "geometry_data": feature.get("geometry"),
        }
        for feature in data["features"]
    ]

    metadata = {
        key: value
        for key, value in data.items()
        if key not in ("type", "features")
    }

    return features, metadata


def get_name(feature, dataset, index):
    name = feature["properties"].get(dataset["name_property"])

    if isinstance(name, str) and name.strip():
        return name

    return f"Feature {index}"


def inspect_properties(features):
    property_counts = Counter()
    property_types = defaultdict(Counter)
    property_values = defaultdict(set)

    for feature in features:
        for key, value in feature["properties"].items():
            property_counts[key] += 1
            property_types[key][type(value).__name__] += 1

            property_values[key].add(
                json.dumps(value, ensure_ascii=False)
            )

    print("\nPROPERTY SUMMARY")

    for key in sorted(property_counts):
        print(f"\n  Property: {key}")

        print(
            f"    Present: "
            f"{property_counts[key]}/{len(features)}"
        )

        print(f"    Types: {dict(property_types[key])}")

        print(
            f"    Unique values: "
            f"{len(property_values[key]):,}"
        )

        examples = sorted(
            property_values[key]
        )[:MAX_PROPERTY_SAMPLES]

        print(f"    Examples: {', '.join(examples)}")


def inspect_names(features, dataset):
    name_property = dataset["name_property"]
    code_property = dataset["code_property"]

    names = [
        feature["properties"].get(name_property)
        for feature in features
    ]

    valid_names = [
        name
        for name in names
        if isinstance(name, str) and name.strip()
    ]

    name_counts = Counter(valid_names)

    duplicates = {
        name: count
        for name, count in name_counts.items()
        if count > 1
    }

    codes = [
        feature["properties"].get(code_property)
        for feature in features
    ]

    suspicious = sorted({
        name
        for name in valid_names
        if any(
            marker in name
            for marker in ("Ã", "Â", "â", "�")
        )
    })

    print("\nNAME SUMMARY")

    print(f"Name property: {name_property}")
    print(f"Valid names: {len(valid_names):,}")
    print(f"Unique names: {len(name_counts):,}")

    print(
        f"Missing or invalid names: "
        f"{len(names) - len(valid_names):,}"
    )

    print(f"Suspicious encodings: {len(suspicious):,}")

    print(f"Duplicate name groups: {len(duplicates):,}")

    print(
        f"Features with duplicate names: "
        f"{sum(duplicates.values()):,}"
    )

    print(
        f"Additional features from duplicate names: "
        f"{sum(count - 1 for count in duplicates.values()):,}"
    )

    print(f"\nCode property: {code_property}")
    print(f"Unique codes: {len(set(codes)):,}")

    print(
        f"Missing codes: "
        f"{sum(code is None for code in codes):,}"
    )

    for name in suspicious:
        print(f"  Suspicious: {name}")

    if duplicates:
        print("\nDuplicate names:")

        for name, count in sorted(
            duplicates.items(),
            key=lambda item: item[0].casefold(),
        ):
            matching_codes = sorted(
                str(feature["properties"].get(code_property))
                for feature in features
                if feature["properties"].get(name_property) == name
            )

            print(
                f"  {name}: {count} "
                f"({', '.join(matching_codes)})"
            )

    sorted_names = sorted(
        name_counts,
        key=str.casefold,
    )

    if len(sorted_names) <= MAX_NAME_SAMPLES * 10:
        print("\nAll names:")

        for index, name in enumerate(sorted_names, start=1):
            print(f"  {index:4}. {name}")

    else:
        print("\nFirst name samples:")

        for index, name in enumerate(
            sorted_names[:MAX_NAME_SAMPLES],
            start=1,
        ):
            print(f"  {index:4}. {name}")

        print("\nLast name samples:")

        start = len(sorted_names) - MAX_NAME_SAMPLES + 1

        for index, name in enumerate(
            sorted_names[-MAX_NAME_SAMPLES:],
            start=start,
        ):
            print(f"  {index:4}. {name}")

    return {
        "unique_names": len(name_counts),
        "duplicate_groups": len(duplicates),
        "missing_names": len(names) - len(valid_names),
        "suspicious_names": len(suspicious),
        "unique_codes": len(set(codes)),
    }


def print_error_samples(label, errors):
    if not errors:
        return

    print(f"\n{label}:")

    for error in errors[:MAX_ERROR_SAMPLES]:
        print(f"  {error}")

    remaining = len(errors) - MAX_ERROR_SAMPLES

    if remaining > 0:
        print(f"  ... {remaining:,} additional entries")


def inspect_bilingual_names(features, dataset):
    name_property = dataset["name_property"]
    swedish_property = dataset["swedish_name_property"]

    pairs = [
        (
            feature["properties"].get(name_property),
            feature["properties"].get(swedish_property),
        )
        for feature in features
    ]

    missing = [
        finnish
        for finnish, swedish in pairs
        if not (isinstance(swedish, str) and swedish.strip())
    ]

    different = sorted(
        (
            (finnish, swedish)
            for finnish, swedish in pairs
            if isinstance(swedish, str)
            and swedish.strip()
            and swedish != finnish
        ),
        key=lambda pair: pair[0].casefold(),
    )

    swedish_counts = Counter(
        swedish
        for _, swedish in pairs
        if isinstance(swedish, str) and swedish.strip()
    )

    swedish_duplicates = {
        name: count
        for name, count in swedish_counts.items()
        if count > 1
    }

    labels = [
        finnish if swedish in (None, "", finnish)
        else f"{finnish} / {swedish}"
        for finnish, swedish in pairs
    ]

    label_duplicates = {
        label: count
        for label, count in Counter(labels).items()
        if count > 1
    }

    print("\nBILINGUAL NAME SUMMARY")

    print(f"Swedish name property: {swedish_property}")
    print(f"Missing Swedish names: {len(missing):,}")
    print(f"Swedish name same as Finnish: {len(pairs) - len(missing) - len(different):,}")
    print(f"Swedish name differs from Finnish: {len(different):,}")
    print(f"Duplicate Swedish names: {len(swedish_duplicates):,}")
    print(f"Duplicate combined labels: {len(label_duplicates):,}")

    print_error_samples("Missing Swedish name details", missing)

    for name, count in sorted(swedish_duplicates.items()):
        print(f"  Duplicate Swedish: {name}: {count}")

    for label, count in sorted(label_duplicates.items()):
        print(f"  Duplicate label: {label}: {count}")

    if different:
        print("\nFinnish / Swedish pairs that differ:")

        for index, (finnish, swedish) in enumerate(different, start=1):
            print(f"  {index:4}. {finnish} / {swedish}")

    return {
        "missing_swedish": len(missing),
        "different_swedish": len(different),
        "duplicate_labels": len(label_duplicates),
    }


def build_geometry(feature):
    if feature["geometry_data"] is None:
        return None

    return shape(feature["geometry_data"])


def inspect_geometries(features, dataset):
    geometry_types = Counter()

    total_coordinates = 0
    polygon_components = 0
    interior_rings = 0

    coordinate_counts = []

    missing_geometries = []
    empty_geometries = []
    invalid_geometries = []
    unsupported_geometries = []
    nonpositive_geometries = []
    geometry_errors = []

    bounds = []

    for index, feature in enumerate(features):
        name = get_name(feature, dataset, index)

        try:
            geometry = build_geometry(feature)

        except Exception as error:
            geometry_errors.append(f"{name}: {error}")
            continue

        if geometry is None:
            missing_geometries.append(name)
            continue

        geometry_types[geometry.geom_type] += 1

        if geometry.geom_type not in ("Polygon", "MultiPolygon"):
            unsupported_geometries.append(
                f"{name}: {geometry.geom_type}"
            )
            continue

        if geometry.is_empty:
            empty_geometries.append(name)
            continue

        coordinate_count = shapely.get_num_coordinates(geometry)

        total_coordinates += coordinate_count

        coordinate_counts.append((name, coordinate_count))

        if not geometry.is_valid:
            invalid_geometries.append(
                f"{name}: {explain_validity(geometry)}"
            )

        if geometry.area <= 0:
            nonpositive_geometries.append(name)

        bounds.append(geometry.bounds)

        polygons = (
            [geometry]
            if geometry.geom_type == "Polygon"
            else list(geometry.geoms)
        )

        polygon_components += len(polygons)

        interior_rings += sum(
            len(polygon.interiors)
            for polygon in polygons
        )

    print("\nGEOMETRY SUMMARY")

    for geometry_type, count in sorted(geometry_types.items()):
        print(f"  {geometry_type}: {count:,}")

    print(f"\nTotal coordinates: {total_coordinates:,}")
    print(f"Polygon components: {polygon_components:,}")
    print(f"Interior rings: {interior_rings:,}")

    if coordinate_counts:
        counts = [count for _, count in coordinate_counts]

        print("\nCoordinates per feature:")

        print(f"  Minimum: {min(counts):,}")
        print(f"  Maximum: {max(counts):,}")
        print(f"  Mean: {sum(counts) / len(counts):,.2f}")

        print("\n10 most detailed features:")

        for name, count in sorted(
            coordinate_counts,
            key=lambda item: item[1],
            reverse=True,
        )[:10]:
            print(f"  {name}: {count:,}")

    print(f"\nMissing geometries: {len(missing_geometries):,}")
    print(f"Empty geometries: {len(empty_geometries):,}")
    print(f"Invalid geometries: {len(invalid_geometries):,}")
    print(f"Unsupported geometries: {len(unsupported_geometries):,}")
    print(f"Non-positive geometries: {len(nonpositive_geometries):,}")
    print(f"Geometry parsing errors: {len(geometry_errors):,}")

    print_error_samples("Missing geometry details", missing_geometries)
    print_error_samples("Empty geometry details", empty_geometries)
    print_error_samples("Invalid geometry details", invalid_geometries)

    print_error_samples(
        "Unsupported geometry details",
        unsupported_geometries,
    )

    print_error_samples(
        "Non-positive geometry details",
        nonpositive_geometries,
    )

    print_error_samples(
        "Geometry parsing error details",
        geometry_errors,
    )

    if bounds:
        west = min(item[0] for item in bounds)
        south = min(item[1] for item in bounds)
        east = max(item[2] for item in bounds)
        north = max(item[3] for item in bounds)

        print(f"\nBOUNDS ({dataset['crs']})")

        print(f"  West:  {west:,.6f}")
        print(f"  South: {south:,.6f}")
        print(f"  East:  {east:,.6f}")
        print(f"  North: {north:,.6f}")

    return {
        "coordinates": total_coordinates,
        "polygon_components": polygon_components,
        "interior_rings": interior_rings,
        "invalid_geometries": len(invalid_geometries),
        "missing_geometries": len(missing_geometries),
        "empty_geometries": len(empty_geometries),
        "unsupported_geometries": len(unsupported_geometries),
        "nonpositive_geometries": len(nonpositive_geometries),
        "geometry_errors": len(geometry_errors),
    }


def inspect_dataset(dataset):
    start = time.perf_counter()

    path = dataset["path"]

    print("\n" + "=" * 70)
    print(f"INSPECTING {dataset['level']}: {dataset['label']}")
    print("=" * 70)

    file_size = path.stat().st_size

    print(f"File: {path}")
    print(f"File size: {file_size / 1_000_000:.4f} MB")
    print(f"CRS: {dataset['crs']}")

    features, metadata = load_geojson(dataset)

    print(f"\nFeature count: {len(features):,}")
    print(f"Expected count: {dataset['expected_count']:,}")

    print("\nMETADATA")

    print(
        json.dumps(
            metadata,
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    )

    inspect_properties(features)

    name_results = inspect_names(features, dataset)

    bilingual_results = inspect_bilingual_names(features, dataset)

    geometry_results = inspect_geometries(features, dataset)

    print("\nSAMPLE FEATURE PROPERTIES")

    for feature in features[:3]:
        print(
            json.dumps(
                feature["properties"],
                ensure_ascii=False,
                indent=2,
            )
        )

    print(
        f"\nInspection time: "
        f"{time.perf_counter() - start:.2f} seconds"
    )

    return {
        "level": dataset["level"],
        "label": dataset["label"],
        "features": len(features),
        "expected_count": dataset["expected_count"],
        "file_size": file_size,
        **name_results,
        **bilingual_results,
        **geometry_results,
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    start = time.perf_counter()

    print("Inspecting Finland administrative boundaries...")

    results = [
        inspect_dataset(dataset)
        for dataset in DATASETS
    ]

    print("\n" + "=" * 70)
    print("INSPECTION SUMMARY")
    print("=" * 70)

    for result in results:
        print(f"\n{result['level']}: {result['label']}")

        print(
            f"  Features: {result['features']:,} "
            f"(expected {result['expected_count']:,})"
        )

        print(f"  Unique names: {result['unique_names']:,}")
        print(f"  Duplicate groups: {result['duplicate_groups']:,}")
        print(f"  Missing names: {result['missing_names']:,}")
        print(f"  Suspicious names: {result['suspicious_names']:,}")
        print(f"  Unique codes: {result['unique_codes']:,}")
        print(f"  Missing Swedish names: {result['missing_swedish']:,}")
        print(f"  Swedish names that differ: {result['different_swedish']:,}")
        print(f"  Duplicate combined labels: {result['duplicate_labels']:,}")
        print(f"  Coordinates: {result['coordinates']:,}")
        print(f"  Polygon components: {result['polygon_components']:,}")
        print(f"  Interior rings: {result['interior_rings']:,}")
        print(f"  Invalid geometries: {result['invalid_geometries']:,}")
        print(f"  Missing geometries: {result['missing_geometries']:,}")
        print(f"  Empty geometries: {result['empty_geometries']:,}")
        print(f"  Unsupported geometries: {result['unsupported_geometries']:,}")
        print(f"  Non-positive geometries: {result['nonpositive_geometries']:,}")
        print(f"  Geometry parsing errors: {result['geometry_errors']:,}")

    print(
        f"\nTotal inspection time: "
        f"{time.perf_counter() - start:.2f} seconds"
    )

    print("\nInspection complete.")


if __name__ == "__main__":
    main()
