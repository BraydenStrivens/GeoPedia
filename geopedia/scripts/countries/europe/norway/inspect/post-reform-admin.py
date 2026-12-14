"""
Inspect Norway's raw post-reform (2024+) municipality dataset
from Geonorge (Kartverket).

The dataset contains municipality polygons (objtype "Kommune") and
boundary lines (objtype "Grense") in EPSG:25833. Only municipality
polygons are inspected in detail.

Counties are not included as polygons or names. The first two digits
of each kommunenummer identify its county, so counties can be
dissolved from municipalities.

Inputs:
    data/raw/countries/norway/geonorge/
        Basisdata_0000_Norge_25833_Kommuner_GeoJSON.geojson

    data/raw/countries/norway/geoboundaries/
        geoBoundaries-NOR-ADM2.geojson (pre-reform comparison)

Usage:
    python scripts/countries/europe/norway/inspect/post-reform-admin.py
"""

import json
import sys

from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from pyproj import Transformer
from shapely import coverage_invalid_edges, coverage_is_valid
from shapely.geometry import shape
from shapely.strtree import STRtree
from shapely.validation import explain_validity


ROOT = Path(__file__).resolve().parents[5]

RAW_PATH = (
    ROOT
    / "data/raw/countries/norway/geonorge"
    / "Basisdata_0000_Norge_25833_Kommuner_GeoJSON.geojson"
)

PRE_REFORM_PATH = (
    ROOT
    / "data/raw/countries/norway/geoboundaries"
    / "geoBoundaries-NOR-ADM2.geojson"
)

SOURCE_CRS = "EPSG:25833"

EXPECTED_MUNICIPALITY_COUNT = 357
EXPECTED_COUNTY_COUNT = 15

MUNICIPALITY_OBJTYPE = "Kommune"

TO_WGS84 = Transformer.from_crs(
    SOURCE_CRS,
    "EPSG:4326",
    always_xy=True,
)


def print_heading(title):
    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)


def count_coordinates(coordinates):
    if not coordinates:
        return 0

    if isinstance(coordinates[0], (int, float)):
        return 1

    return sum(
        count_coordinates(item)
        for item in coordinates
    )


def load_dataset():
    # The Geonorge export starts with a UTF-8 byte order mark.
    data = json.loads(
        RAW_PATH.read_text(encoding="utf-8-sig")
    )

    print(f"File: {RAW_PATH}")
    print(f"File size: {RAW_PATH.stat().st_size / 1_000_000:.4f} MB")
    print(f"GeoJSON type: {data.get('type')}")
    print(f"Declared CRS: {data.get('crs', {}).get('properties', {}).get('name')}")

    features = data["features"]

    print(f"Total features: {len(features):,}")

    type_counts = Counter(
        (
            feature["properties"].get("objtype"),
            (feature.get("geometry") or {}).get("type"),
        )
        for feature in features
    )

    print("\nFeatures by objtype and geometry:")

    for (objtype, geometry_type), count in sorted(type_counts.items()):
        print(f"  {objtype} / {geometry_type}: {count:,}")

    return [
        feature
        for feature in features
        if feature["properties"].get("objtype") == MUNICIPALITY_OBJTYPE
    ]


def inspect_properties(features):
    print_heading("MUNICIPALITY PROPERTY SUMMARY")

    print(f"Municipality features: {len(features)}")
    print(f"Expected: {EXPECTED_MUNICIPALITY_COUNT}")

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

    for key in sorted(property_counts):
        print(f"\n  Property: {key}")
        print(f"    Present: {property_counts[key]}/{len(features)}")
        print(f"    Types: {dict(property_types[key])}")
        print(f"    Unique values: {len(property_values[key])}")

        examples = sorted(property_values[key])[:3]

        print(f"    Examples: {', '.join(examples)[:300]}")


def inspect_numbers_and_counties(features):
    print_heading("MUNICIPALITY NUMBERS AND COUNTIES")

    numbers = [
        feature["properties"]["kommunenummer"]
        for feature in features
    ]

    invalid = [
        number
        for number in numbers
        if not (isinstance(number, str) and len(number) == 4 and number.isdigit())
    ]

    print(f"Unique municipality numbers: {len(set(numbers))}")
    print(f"Invalid municipality numbers: {invalid}")

    counties = defaultdict(list)

    for feature in features:
        properties = feature["properties"]

        counties[properties["kommunenummer"][:2]].append(
            properties["kommunenavn"]
        )

    print(f"\nCounty numbers: {len(counties)} (expected {EXPECTED_COUNTY_COUNT})")

    for number, names in sorted(counties.items()):
        examples = ", ".join(sorted(names, key=str.casefold)[:4])

        print(f"  {number}: {len(names):>2} municipalities ({examples}, ...)")


def inspect_names(features):
    print_heading("NAME SUMMARY")

    names = [
        feature["properties"]["kommunenavn"]
        for feature in features
    ]

    counts = Counter(names)

    duplicates = {
        name: count
        for name, count in counts.items()
        if count > 1
    }

    print(f"Unique kommunenavn: {len(counts)}")
    print(f"Duplicate kommunenavn groups: {len(duplicates)}")

    for name, count in sorted(duplicates.items()):
        numbers = sorted(
            feature["properties"]["kommunenummer"]
            for feature in features
            if feature["properties"]["kommunenavn"] == name
        )

        print(f"  {name}: {count} ({', '.join(numbers)})")

    languages = Counter()
    combinations = Counter()
    multilingual = []
    mismatched = []

    for feature in features:
        properties = feature["properties"]

        entries = sorted(
            properties["administrativenhetnavn"],
            key=lambda entry: int(entry["rekkefolge"]),
        )

        codes = tuple(entry["sprak"] for entry in entries)

        languages.update(codes)
        combinations[codes] += 1

        if len(entries) > 1:
            multilingual.append((properties["kommunenavn"], entries))

        if entries[0]["navn"] != properties["kommunenavn"]:
            mismatched.append(
                (properties["kommunenavn"], entries[0]["navn"])
            )

    print("\nLanguages used in administrativenhetnavn:")

    for code, count in sorted(languages.items()):
        print(f"  {code}: {count}")

    print("\nLanguage combinations (in rekkefolge order):")

    for codes, count in sorted(combinations.items(), key=lambda item: -item[1]):
        print(f"  {' / '.join(codes)}: {count}")

    print(f"\nMultilingual municipalities: {len(multilingual)}")

    for name, entries in sorted(multilingual, key=lambda item: item[0].casefold()):
        parts = " | ".join(
            f"{entry['rekkefolge']}:{entry['sprak']}={entry['navn']}"
            for entry in entries
        )

        print(f"  {name}: {parts}")

    print(f"\nkommunenavn differing from first listed name: {len(mismatched)}")

    for name, first in mismatched:
        print(f"  {name} (first listed: {first})")


def inspect_geometry(features):
    print_heading("GEOMETRY SUMMARY")

    geometry_types = Counter()

    total_coordinates = 0
    components = 0
    interior_rings = 0

    invalid = []
    empty = []
    geometries = []

    for feature in features:
        name = feature["properties"]["kommunenavn"]

        geometry_data = feature["geometry"]

        geometry_types[geometry_data["type"]] += 1

        total_coordinates += count_coordinates(
            geometry_data["coordinates"]
        )

        geometry = shape(geometry_data)

        geometries.append(geometry)

        if geometry.is_empty:
            empty.append(name)
            continue

        if not geometry.is_valid:
            invalid.append((name, explain_validity(geometry)))

        polygons = (
            [geometry]
            if geometry.geom_type == "Polygon"
            else list(geometry.geoms)
        )

        components += len(polygons)

        interior_rings += sum(
            len(polygon.interiors)
            for polygon in polygons
        )

    for geometry_type, count in sorted(geometry_types.items()):
        print(f"  {geometry_type}: {count}")

    print(f"\nTotal coordinates: {total_coordinates:,}")
    print(f"Polygon components: {components:,}")
    print(f"Interior rings: {interior_rings:,}")
    print(f"Empty geometries: {len(empty)}")
    print(f"Invalid geometries: {len(invalid)}")

    for name, reason in invalid:
        print(f"  {name}: {reason}")

    west, south, east, north = (
        min(geometry.bounds[0] for geometry in geometries),
        min(geometry.bounds[1] for geometry in geometries),
        max(geometry.bounds[2] for geometry in geometries),
        max(geometry.bounds[3] for geometry in geometries),
    )

    lon_west, lat_south = TO_WGS84.transform(west, south)
    lon_east, lat_north = TO_WGS84.transform(east, north)

    print("\nBOUNDS (EPSG:25833 metres)")
    print(f"  X: {west:,.2f} to {east:,.2f}")
    print(f"  Y: {south:,.2f} to {north:,.2f}")
    print("Approximate WGS84 corners")
    print(f"  SW: {lon_west:.4f}, {lat_south:.4f}")
    print(f"  NE: {lon_east:.4f}, {lat_north:.4f}")

    return geometries


def inspect_coverage(features, geometries):
    print_heading("COVERAGE")

    array = np.array(geometries, dtype=object)

    valid = bool(coverage_is_valid(array))

    print(f"Coverage valid: {valid}")

    if not valid:
        edges = coverage_invalid_edges(array)

        affected = [
            features[index]["properties"]["kommunenavn"]
            for index, edge in enumerate(edges)
            if edge is not None and not edge.is_empty
        ]

        print(f"Municipalities with invalid edges: {len(affected)}")

        for name in sorted(affected, key=str.casefold):
            print(f"  {name}")

    tree = STRtree(array)

    overlaps = []

    for index, geometry in enumerate(geometries):
        for other in tree.query(geometry):
            if other <= index:
                continue

            area = geometry.intersection(geometries[other]).area

            if area > 0:
                overlaps.append((
                    area,
                    features[index]["properties"]["kommunenavn"],
                    features[other]["properties"]["kommunenavn"],
                ))

    print(f"Overlapping pairs: {len(overlaps)}")

    for area, first, second in sorted(overlaps, reverse=True)[:10]:
        print(f"  {first} / {second}: {area:.2f} m²")


def inspect_reform_changes(features):
    print_heading("CHANGES FROM PRE-REFORM (geoBoundaries 2022)")

    pre_reform = json.loads(
        PRE_REFORM_PATH.read_text(encoding="utf-8")
    )

    def base_names(names):
        return {
            part.strip()
            for name in names
            for part in name.replace(" – ", "|").replace(" - ", "|").split("|")
        }

    pre_names = {
        feature["properties"]["shapeName"]
        for feature in pre_reform["features"]
    }

    post_names = {
        feature["properties"]["kommunenavn"]
        for feature in features
    }

    pre_parts = base_names(pre_names)
    post_parts = base_names(post_names)

    only_post = sorted(
        (
            name
            for name in post_names
            if not base_names([name]) & pre_parts
        ),
        key=str.casefold,
    )

    only_pre = sorted(
        (
            name
            for name in pre_names
            if not base_names([name]) & post_parts
        ),
        key=str.casefold,
    )

    print(f"Pre-reform municipalities: {len(pre_names)}")
    print(f"Post-reform municipalities: {len(post_names)}")

    print(f"\nNames only in post-reform data: {len(only_post)}")

    for name in only_post:
        print(f"  {name}")

    print(f"\nNames only in pre-reform data: {len(only_pre)}")

    for name in only_pre:
        print(f"  {name}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("INSPECTING NORWAY POST-REFORM MUNICIPALITIES (GEONORGE)")

    features = load_dataset()

    inspect_properties(features)
    inspect_numbers_and_counties(features)
    inspect_names(features)

    geometries = inspect_geometry(features)

    inspect_coverage(features, geometries)
    inspect_reform_changes(features)

    print("\nInspection complete.")


if __name__ == "__main__":
    main()
