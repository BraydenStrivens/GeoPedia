"""
Inspect duplicate and multilingual municipality names in Norway's
raw pre-reform (2020-2023) ADM2 dataset.

Checks whether duplicate-name features are fragments of the same
municipality (same parent county, touching or disjoint pieces) and
lists names containing multiple language variants.

Also reports simplification candidates for the production GeoJSON.
"""

import json
import sys

from collections import defaultdict
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform, unary_union


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/norway/geoboundaries"

ADM1_PATH = RAW_DIR / "geoBoundaries-NOR-ADM1.geojson"
ADM2_PATH = RAW_DIR / "geoBoundaries-NOR-ADM2.geojson"

TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
)

NAME_SEPARATORS = (" – ", " - ", " / ")

SIMPLIFY_TOLERANCES_M = (0, 10, 25, 50, 100)


def load_features(path):
    data = json.loads(
        path.read_text(encoding="utf-8")
    )

    return data["features"]


def count_coordinates(coordinates):
    if not coordinates:
        return 0

    if isinstance(coordinates[0], (int, float)):
        return 1

    return sum(
        count_coordinates(item)
        for item in coordinates
    )


def project(geometry):
    return transform(
        TRANSFORMER.transform,
        geometry,
    )


def inspect_duplicates(features):
    print("\n" + "=" * 80)
    print("DUPLICATE MUNICIPALITY NAMES")
    print("=" * 80)

    groups = defaultdict(list)

    for feature in features:
        groups[feature["properties"]["shapeName"]].append(feature)

    duplicates = {
        name: items
        for name, items in groups.items()
        if len(items) > 1
    }

    print(f"Duplicate name groups: {len(duplicates)}")
    print(
        f"Extra features: "
        f"{sum(len(items) - 1 for items in duplicates.values())}"
    )

    for name, items in sorted(duplicates.items()):
        print(f"\n  {name}: {len(items)} features")

        parents = {
            item["properties"]["ADM1_NAME"]
            for item in items
        }

        print(f"    Parent counties: {sorted(parents)}")

        geometries = [
            project(shape(item["geometry"]))
            for item in items
        ]

        for item, geometry in zip(items, geometries):
            print(
                f"    source_id={item['properties']['source_id']:>4} "
                f"shapeID={item['properties']['shapeID']} "
                f"area={geometry.area / 1_000_000:,.3f} km² "
                f"type={item['geometry']['type']}"
            )

        for first in range(len(geometries)):
            for second in range(first + 1, len(geometries)):
                a = geometries[first]
                b = geometries[second]

                overlap = a.intersection(b).area

                print(
                    f"    Pair {first}-{second}: "
                    f"touches={a.touches(b)} "
                    f"intersects={a.intersects(b)} "
                    f"overlap={overlap / 1_000_000:,.6f} km² "
                    f"distance={a.distance(b):,.1f} m"
                )

    return duplicates


def inspect_multilingual_names(features):
    print("\n" + "=" * 80)
    print("MULTILINGUAL NAMES")
    print("=" * 80)

    names = sorted(
        {
            feature["properties"]["shapeName"]
            for feature in features
            if any(
                separator in feature["properties"]["shapeName"]
                for separator in NAME_SEPARATORS
            )
        },
        key=str.casefold,
    )

    print(f"Names containing a separator: {len(names)}")

    for name in names:
        print(f"  {name}")


def inspect_county_coverage(adm1_features, adm2_features):
    print("\n" + "=" * 80)
    print("COUNTY COVERAGE")
    print("=" * 80)

    counties = {
        feature["properties"]["shapeName"]: project(
            shape(feature["geometry"])
        )
        for feature in adm1_features
    }

    by_county = defaultdict(list)

    for feature in adm2_features:
        by_county[feature["properties"]["ADM1_NAME"]].append(
            project(shape(feature["geometry"]))
        )

    for county, geometry in sorted(counties.items()):
        children = unary_union(by_county[county])

        unique_names = {
            feature["properties"]["shapeName"]
            for feature in adm2_features
            if feature["properties"]["ADM1_NAME"] == county
        }

        coverage = (
            children.intersection(geometry).area
            / geometry.area
            * 100
        )

        print(
            f"  {county}: {len(unique_names)} municipalities, "
            f"county covered {coverage:.4f}%"
        )


def inspect_simplification(name, features):
    print("\n" + "=" * 80)
    print(f"SIMPLIFICATION CANDIDATES: {name}")
    print("=" * 80)

    geometries = [
        project(shape(feature["geometry"]))
        for feature in features
    ]

    inverse = Transformer.from_crs(
        "EPSG:3035",
        "EPSG:4326",
        always_xy=True,
    )

    for tolerance in SIMPLIFY_TOLERANCES_M:
        simplified = [
            geometry.simplify(
                tolerance,
                preserve_topology=True,
            )
            if tolerance
            else geometry
            for geometry in geometries
        ]

        coordinates = sum(
            count_coordinates(
                json.loads(
                    json.dumps(
                        transform(
                            inverse.transform,
                            geometry,
                        ).__geo_interface__["coordinates"]
                    )
                )
            )
            for geometry in simplified
        )

        print(
            f"  Tolerance {tolerance:>3} m: "
            f"{coordinates:>10,} coordinates"
        )


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print("Inspecting Norway municipality names and geometry...")

    adm1 = load_features(ADM1_PATH)
    adm2 = load_features(ADM2_PATH)

    inspect_duplicates(adm2)
    inspect_multilingual_names(adm2)
    inspect_county_coverage(adm1, adm2)
    inspect_simplification("ADM1", adm1)
    inspect_simplification("ADM2", adm2)

    print("\nInspection complete.")


if __name__ == "__main__":
    main()
