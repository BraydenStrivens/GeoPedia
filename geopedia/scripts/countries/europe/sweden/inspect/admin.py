"""
Inspect Sweden's raw administrative boundary datasets.

ADM1: Counties (län), GISCO NUTS 2024 level 3
ADM2: Municipalities (kommuner), GISCO LAU 2024
ADM3: Districts (distrikt), Lantmäteriet

The GISCO files cover all of Europe and are filtered to CNTR_CODE == "SE".
The Lantmäteriet districts are a GeoPackage in SWEREF 99 TM (EPSG:3006).

Does not modify or export any geometries.
"""

import json
import sqlite3
import sys
import time

from collections import Counter, defaultdict
from pathlib import Path

import shapely

from shapely.geometry import shape
from shapely.validation import explain_validity


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/sweden"

GISCO_DIR = RAW_DIR / "gisco"
LANTMATERIET_DIR = RAW_DIR / "lantmateriet"

COUNTRY_CODE = "SE"

DATASETS = [
    {
        "level": "ADM1",
        "label": "Counties",
        "path": GISCO_DIR
        / "ref-nuts-2024-01m.geojson/NUTS_RG_01M_2024_4326_LEVL_3.geojson",
        "format": "gisco",
        "name_property": "NUTS_NAME",
        "code_property": "NUTS_ID",
        "crs": "EPSG:4326",
        "expected_count": 21,
    },
    {
        "level": "ADM2",
        "label": "Municipalities",
        "path": GISCO_DIR
        / "ref-lau-2024-01m.geojson/LAU_RG_01M_2024_4326.geojson",
        "format": "gisco",
        "name_property": "LAU_NAME",
        "code_property": "GISCO_ID",
        "crs": "EPSG:4326",
        "expected_count": 290,
    },
    {
        "level": "ADM3",
        "label": "Districts",
        "path": LANTMATERIET_DIR / "distrikt.gpkg",
        "format": "gpkg",
        "table": "distrikt",
        "name_property": "distriktsnamn",
        "code_property": "distriktskod",
        "crs": "EPSG:3006",
        "expected_count": 2523,
    },
]

MAX_NAME_SAMPLES = 30
MAX_PROPERTY_SAMPLES = 5
MAX_ERROR_SAMPLES = 30

# GeoPackage geometry header: 8 bytes, then an envelope whose size
# depends on bits 1-3 of the flags byte.
GPKG_ENVELOPE_SIZES = {
    0: 0,
    1: 32,
    2: 48,
    3: 48,
    4: 64,
}


def parse_gpkg_geometry(blob):
    if blob[:2] != b"GP":
        raise ValueError("Not a GeoPackage geometry blob")

    envelope = (blob[3] >> 1) & 0b111

    if envelope not in GPKG_ENVELOPE_SIZES:
        raise ValueError(f"Unknown envelope indicator: {envelope}")

    return shapely.from_wkb(
        blob[8 + GPKG_ENVELOPE_SIZES[envelope]:]
    )


def load_gisco(dataset):
    data = json.loads(
        dataset["path"].read_text(encoding="utf-8")
    )

    all_features = data["features"]

    features = [
        {
            "properties": feature["properties"],
            "geometry_data": feature.get("geometry"),
        }
        for feature in all_features
        if feature["properties"].get("CNTR_CODE") == COUNTRY_CODE
    ]

    countries = Counter(
        feature["properties"].get("CNTR_CODE")
        for feature in all_features
    )

    metadata = {
        key: value
        for key, value in data.items()
        if key not in ("type", "features")
    }

    metadata["source_feature_count"] = len(all_features)
    metadata["source_country_count"] = len(countries)

    return features, metadata


def load_gpkg(dataset):
    connection = sqlite3.connect(
        f"file:{dataset['path'].as_posix()}?mode=ro",
        uri=True,
    )

    try:
        table = dataset["table"]

        contents = connection.execute(
            "SELECT table_name, data_type, srs_id "
            "FROM gpkg_contents"
        ).fetchall()

        geometry_column, geometry_type = connection.execute(
            "SELECT column_name, geometry_type_name "
            "FROM gpkg_geometry_columns WHERE table_name = ?",
            (table,),
        ).fetchone()

        columns = [
            row[1]
            for row in connection.execute(
                f'PRAGMA table_info("{table}")'
            )
        ]

        property_columns = [
            column
            for column in columns
            if column != geometry_column
        ]

        selected = ", ".join(
            f'"{column}"'
            for column in [*property_columns, geometry_column]
        )

        rows = connection.execute(
            f'SELECT {selected} FROM "{table}"'
        ).fetchall()

    finally:
        connection.close()

    features = [
        {
            "properties": dict(zip(property_columns, row[:-1])),
            "geometry_blob": row[-1],
        }
        for row in rows
    ]

    metadata = {
        "gpkg_contents": contents,
        "geometry_column": geometry_column,
        "geometry_type": geometry_type,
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


def build_geometry(feature):
    if "geometry_blob" in feature:
        if feature["geometry_blob"] is None:
            return None

        return parse_gpkg_geometry(feature["geometry_blob"])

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

    if dataset["format"] == "gisco":
        features, metadata = load_gisco(dataset)
    else:
        features, metadata = load_gpkg(dataset)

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
        **geometry_results,
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    start = time.perf_counter()

    print("Inspecting Sweden administrative boundaries...")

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
