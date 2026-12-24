"""
Inspect the geoBoundaries administrative datasets for Kazakhstan (not used:
the ADM2 names are outdated and there are no Cyrillic names; see admin.py).

ADM1: Regions (oblystar) and cities of republican significance
ADM2: Districts (audandar) and cities of regional significance

Besides the standard property, name and geometry summaries, this reports:

- Which names contain non-Latin characters. Quiz labels need both Kazakh
  Latin and Cyrillic, so this shows what the source provides and what must
  come from a name table.
- Common name endings (-skiy, -sky, ...), which show the romanization
  scheme geoBoundaries used.
- ADM2 names duplicated across regions.
- Whether every ADM2 parent (ADM1_NAME / ADM1_ID) matches an ADM1 feature,
  and how many districts each region has.
"""

import json
import re
import sys

from collections import Counter, defaultdict
from pathlib import Path

from shapely.geometry import shape
from shapely.validation import explain_validity


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/kazakhstan/geoboundaries"

DATASETS = [
    {
        "level": "ADM1",
        "filename": "geoBoundaries-KAZ-ADM1.geojson",
        "expected_count": 20,
    },
    {
        "level": "ADM2",
        "filename": "geoBoundaries-KAZ-ADM2.geojson",
        "expected_count": 174,
    },
]


def count_coordinates(coordinates):
    if not coordinates:
        return 0

    if isinstance(coordinates[0], (int, float)):
        return 1

    return sum(
        count_coordinates(item)
        for item in coordinates
    )


def inspect_dataset(dataset):
    path = RAW_DIR / dataset["filename"]

    print("\n" + "=" * 80)
    print(f"INSPECTING {dataset['level']}")
    print("=" * 80)

    print(f"File: {path}")
    print(f"File size: {path.stat().st_size:,} bytes")
    print(f"File size: {path.stat().st_size / 1_000_000:.4f} MB")

    data = json.loads(
        path.read_text(encoding="utf-8")
    )

    features = data["features"]

    print(f"\nGeoJSON type: {data.get('type')}")
    print(f"Feature count: {len(features)}")
    print(f"Expected count: {dataset['expected_count']}")

    # Inspect properties.

    property_counts = Counter()
    property_types = defaultdict(Counter)
    property_values = defaultdict(set)

    for feature in features:
        properties = feature.get("properties") or {}

        for key, value in properties.items():
            property_counts[key] += 1
            property_types[key][type(value).__name__] += 1

            property_values[key].add(
                json.dumps(value, ensure_ascii=False)
            )

    print("\nPROPERTY SUMMARY")

    for key in sorted(property_counts):
        print(f"\n  Property: {key}")
        print(f"    Present: {property_counts[key]}/{len(features)}")
        print(f"    Types: {dict(property_types[key])}")
        print(f"    Unique values: {len(property_values[key])}")

        examples = sorted(property_values[key])[:5]

        print(f"    Examples: {', '.join(examples)}")

    # Inspect names.

    names = [
        (feature.get("properties") or {}).get("shapeName")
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

    print("\nNAME SUMMARY")

    print(f"Valid names: {len(valid_names)}")
    print(f"Unique names: {len(name_counts)}")
    print(f"Missing or invalid names: {len(names) - len(valid_names)}")
    print(f"Duplicate name groups: {len(duplicates)}")

    if duplicates:
        print("\nDuplicate names:")

        for name, count in sorted(duplicates.items()):
            print(f"  {name}: {count}")

    print("\nAll names:")

    for index, name in enumerate(
        sorted(name_counts, key=str.casefold),
        start=1,
    ):
        print(f"  {index:3}. {name}")

    print("\nNON-LATIN NAMES")

    non_latin = [
        name
        for name in sorted(name_counts, key=str.casefold)
        if re.search(r"[^\x00-\x7f]", name)
    ]

    print(f"Names with non-ASCII characters: {len(non_latin)}")

    for name in non_latin:
        print(f"  {name}")

    print("\nCOMMON NAME ENDINGS")

    endings = Counter(
        name.split()[-1][-4:].casefold()
        for name in valid_names
    )

    for ending, count in endings.most_common(15):
        print(f"  -{ending}: {count}")

    # Inspect geometries.

    geometry_types = Counter()

    total_coordinates = 0
    polygon_components = 0
    interior_rings = 0

    missing_geometries = []
    empty_geometries = []
    invalid_geometries = []
    unsupported_geometries = []
    geometry_errors = []

    bounds = []

    for index, feature in enumerate(features):
        properties = feature.get("properties") or {}

        name = properties.get("shapeName") or f"Feature {index}"

        geometry_data = feature.get("geometry")

        if geometry_data is None:
            missing_geometries.append(name)
            continue

        geometry_type = geometry_data.get("type")

        geometry_types[geometry_type] += 1

        if geometry_type not in ("Polygon", "MultiPolygon"):
            unsupported_geometries.append(
                (name, geometry_type)
            )
            continue

        total_coordinates += count_coordinates(
            geometry_data.get("coordinates", [])
        )

        try:
            geometry = shape(geometry_data)

        except Exception as error:
            geometry_errors.append(
                (name, str(error))
            )
            continue

        if geometry.is_empty:
            empty_geometries.append(name)
            continue

        if not geometry.is_valid:
            invalid_geometries.append(
                (name, explain_validity(geometry))
            )

        bounds.append(geometry.bounds)

        if geometry.geom_type == "Polygon":
            polygon_components += 1
            interior_rings += len(geometry.interiors)

        elif geometry.geom_type == "MultiPolygon":
            polygon_components += len(geometry.geoms)

            interior_rings += sum(
                len(polygon.interiors)
                for polygon in geometry.geoms
            )

    print("\nGEOMETRY SUMMARY")

    for geometry_type, count in sorted(
        geometry_types.items()
    ):
        print(f"  {geometry_type}: {count}")

    print(f"\nTotal coordinates: {total_coordinates:,}")
    print(f"Polygon components: {polygon_components:,}")
    print(f"Interior rings: {interior_rings:,}")

    print(f"\nMissing geometries: {len(missing_geometries)}")
    print(f"Empty geometries: {len(empty_geometries)}")
    print(f"Invalid geometries: {len(invalid_geometries)}")
    print(f"Unsupported geometries: {len(unsupported_geometries)}")
    print(f"Geometry parsing errors: {len(geometry_errors)}")

    if missing_geometries:
        print("\nMissing geometry details:")

        for name in missing_geometries:
            print(f"  {name}")

    if empty_geometries:
        print("\nEmpty geometry details:")

        for name in empty_geometries:
            print(f"  {name}")

    if invalid_geometries:
        print("\nInvalid geometry details:")

        for name, reason in invalid_geometries:
            print(f"  {name}: {reason}")

    if unsupported_geometries:
        print("\nUnsupported geometry details:")

        for name, geometry_type in unsupported_geometries:
            print(f"  {name}: {geometry_type}")

    if geometry_errors:
        print("\nGeometry parsing error details:")

        for name, error in geometry_errors:
            print(f"  {name}: {error}")

    if bounds:
        west = min(item[0] for item in bounds)
        south = min(item[1] for item in bounds)
        east = max(item[2] for item in bounds)
        north = max(item[3] for item in bounds)

        print("\nGEOGRAPHIC BOUNDS")

        print(f"  West:  {west:.6f}")
        print(f"  South: {south:.6f}")
        print(f"  East:  {east:.6f}")
        print(f"  North: {north:.6f}")

    print("\nSAMPLE FEATURE PROPERTIES")

    for feature in features[:3]:
        print(
            json.dumps(
                feature.get("properties"),
                ensure_ascii=False,
                indent=2,
            )
        )

    return {
        "level": dataset["level"],
        "features": len(features),
        "unique_names": len(name_counts),
        "coordinates": total_coordinates,
        "invalid_geometries": len(invalid_geometries),
    }


def inspect_parents(adm1_path, adm2_path):
    adm1 = json.loads(adm1_path.read_text(encoding="utf-8"))["features"]
    adm2 = json.loads(adm2_path.read_text(encoding="utf-8"))["features"]

    print("\n" + "=" * 80)
    print("ADM2 PARENTS")
    print("=" * 80)

    adm1_names = {f["properties"]["shapeName"] for f in adm1}
    adm1_ids = {f["properties"]["shapeID"] for f in adm1}

    children = Counter()
    unmatched_names = Counter()
    unmatched_ids = Counter()
    districts_by_name = defaultdict(list)

    for feature in adm2:
        properties = feature["properties"]
        parent = properties.get("ADM1_NAME")

        children[parent] += 1

        if parent not in adm1_names:
            unmatched_names[parent] += 1

        if properties.get("ADM1_ID") not in adm1_ids:
            unmatched_ids[properties.get("ADM1_ID")] += 1

        districts_by_name[properties["shapeName"]].append(parent)

    print(f"ADM2 parent names not in ADM1: {sum(unmatched_names.values())}")

    for parent, count in sorted(unmatched_names.items(), key=str):
        print(f"  {parent}: {count}")

    print(f"ADM2 parent IDs not in ADM1: {sum(unmatched_ids.values())}")

    print("\nDistricts per region:")

    for name in sorted(adm1_names | set(children), key=lambda n: str(n).casefold()):
        print(f"  {name}: {children.get(name, 0)}")

    shared = {
        name: parents
        for name, parents in districts_by_name.items()
        if len(parents) > 1
    }

    print(f"\nADM2 names used more than once: {len(shared)}")

    for name, parents in sorted(shared.items()):
        print(f"  {name}: {', '.join(sorted(map(str, parents)))}")

    return {
        "unmatched_parents": sum(unmatched_names.values()),
        "regions_without_districts": sorted(adm1_names - set(children)),
        "duplicate_district_names": len(shared),
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print("Inspecting Kazakhstan administrative boundaries...")

    results = [
        inspect_dataset(dataset)
        for dataset in DATASETS
    ]

    print("\n" + "=" * 80)
    print("INSPECTION SUMMARY")
    print("=" * 80)

    for result in results:
        print(f"\n{result['level']}")

        print(f"  Features: {result['features']}")
        print(f"  Unique names: {result['unique_names']}")
        print(f"  Coordinates: {result['coordinates']:,}")
        print(f"  Invalid geometries: {result['invalid_geometries']}")

    parents = inspect_parents(
        RAW_DIR / DATASETS[0]["filename"],
        RAW_DIR / DATASETS[1]["filename"],
    )

    print("\nParents")
    print(f"  Unmatched ADM2 parents: {parents['unmatched_parents']}")
    print(f"  Regions without districts: {parents['regions_without_districts']}")
    print(f"  Duplicate district names: {parents['duplicate_district_names']}")

    print("\nInspection complete.")


if __name__ == "__main__":
    main()