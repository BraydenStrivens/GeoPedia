"""
Process Germany's administrative boundaries for GeoPedia.

ADM1: Federal states (16)
ADM2: Administrative regions (38)
ADM3: Districts (401)

Historical administrative divisions are intentionally retained.
Duplicate district components are dissolved by name.
Parent divisions are assigned using maximum spatial overlap.
"""

import json
from collections import Counter, defaultdict
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import shape, mapping
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/germany"
OUTPUT_DIR = ROOT / "public/data/countries/germany/geojson"

PROJECT = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
).transform

EXPECTED_COUNTS = {
    1: 16,
    2: 38,
    3: 401,
}

MIN_PARENT_ALIGNMENT = 99.99


def load_level(level):
    path = RAW_DIR / f"geoBoundaries-DEU-ADM{level}.geojson"

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    features = []

    for feature in data["features"]:
        name = feature["properties"]["shapeName"]
        geometry = shape(feature["geometry"])

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(f"Invalid source geometry: {name}")

        if geometry.geom_type not in {"Polygon", "MultiPolygon"}:
            raise ValueError(f"Unexpected geometry type: {name}")

        features.append({
            "name": name,
            "geometry": geometry,
        })

    print(f"Loaded ADM{level}: {len(features)} features")

    return features


def dissolve_districts(districts):
    grouped = defaultdict(list)

    for district in districts:
        grouped[district["name"]].append(
            district["geometry"]
        )

    dissolved = []
    merged_count = 0

    for name, geometries in grouped.items():
        if len(geometries) == 1:
            geometry = geometries[0]
        else:
            geometry = unary_union(geometries)
            merged_count += len(geometries) - 1

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(
                f"Invalid dissolved geometry: {name}"
            )

        dissolved.append({
            "name": name,
            "geometry": geometry,
        })

    print("\nDistrict dissolution:")
    print(f"  Input features: {len(districts)}")
    print(f"  Merged components: {merged_count}")
    print(f"  Output features: {len(dissolved)}")

    return dissolved


def build_parent_index(parents):
    geometries = [
        transform(PROJECT, parent["geometry"])
        for parent in parents
    ]

    return geometries, STRtree(geometries)


def assign_parents(children, parents, property_name):
    parent_geometries, tree = build_parent_index(parents)

    alignments = []
    parent_counts = Counter()

    for child in children:
        geometry = transform(
            PROJECT,
            child["geometry"],
        )

        if geometry.area <= 0:
            raise ValueError(
                f"Zero-area feature: {child['name']}"
            )

        best_index = None
        best_overlap = 0.0

        for index in tree.query(geometry):
            index = int(index)

            overlap = geometry.intersection(
                parent_geometries[index]
            ).area

            if overlap > best_overlap:
                best_overlap = overlap
                best_index = index

        if best_index is None:
            raise ValueError(
                f"No {property_name} found for {child['name']}"
            )

        alignment = best_overlap / geometry.area * 100

        if alignment < MIN_PARENT_ALIGNMENT:
            raise ValueError(
                f"Low {property_name} alignment for "
                f"{child['name']}: {alignment:.6f}%"
            )

        parent_name = parents[best_index]["name"]

        child[property_name] = parent_name

        alignments.append(alignment)
        parent_counts[parent_name] += 1

    print(f"\nParent assignment: {property_name}")
    print(f"  Assigned features: {len(children)}")
    print(f"  Unique parents: {len(parent_counts)}")
    print(f"  Minimum alignment: {min(alignments):.6f}%")
    print(
        f"  Mean alignment: "
        f"{sum(alignments) / len(alignments):.6f}%"
    )


def validate_hierarchy(districts, regions):
    region_states = {
        region["name"]: region["state"]
        for region in regions
    }

    for district in districts:
        expected_state = region_states[district["region"]]

        if district["state"] != expected_state:
            raise ValueError(
                f"Hierarchy conflict for {district['name']}: "
                f"{district['state']} != {expected_state}"
            )

    print("\nHierarchy validation:")
    print("  Conflicts: 0")


def validate_features(features, level):
    expected_count = EXPECTED_COUNTS[level]

    if len(features) != expected_count:
        raise ValueError(
            f"ADM{level}: expected {expected_count} features, "
            f"found {len(features)}"
        )

    names = set()

    for feature in features:
        name = feature["name"]
        geometry = feature["geometry"]

        if name in names:
            raise ValueError(f"Duplicate feature name: {name}")

        names.add(name)

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(f"Invalid geometry: {name}")

        if geometry.geom_type not in {"Polygon", "MultiPolygon"}:
            raise ValueError(f"Unexpected geometry type: {name}")

    print(f"ADM{level} validation passed.")


def count_coordinates(coordinates):
    if not coordinates:
        return 0

    if isinstance(coordinates[0], (int, float)):
        return 1

    return sum(
        count_coordinates(item)
        for item in coordinates
    )


def export_geojson(features, filename, property_keys):
    output_features = []

    for feature in sorted(
        features,
        key=lambda item: item["name"].casefold(),
    ):
        properties = {
            key: feature[key]
            for key in property_keys
        }

        output_features.append({
            "type": "Feature",
            "id": feature["name"],
            "properties": properties,
            "geometry": mapping(feature["geometry"]),
        })

    collection = {
        "type": "FeatureCollection",
        "features": output_features,
    }

    path = OUTPUT_DIR / filename

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            collection,
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    coordinate_count = sum(
        count_coordinates(feature["geometry"]["coordinates"])
        for feature in output_features
    )

    print(f"\nExported {filename}")
    print(f"  Features: {len(output_features)}")
    print(f"  Coordinates: {coordinate_count:,}")
    print(f"  File size: {path.stat().st_size / 1e6:.4f} MB")
    print(f"  Properties: {', '.join(property_keys)}")


def main():
    print("Processing Germany's administrative boundaries...\n")

    states = load_level(1)
    regions = load_level(2)
    districts = load_level(3)

    districts = dissolve_districts(districts)

    assign_parents(regions, states, "state")
    assign_parents(districts, states, "state")
    assign_parents(districts, regions, "region")

    validate_hierarchy(districts, regions)

    print("\nFeature validation:")

    validate_features(states, 1)
    validate_features(regions, 2)
    validate_features(districts, 3)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    export_geojson(
        states,
        "states.geojson",
        ("name",),
    )

    export_geojson(
        regions,
        "regions.geojson",
        ("name", "state"),
    )

    export_geojson(
        districts,
        "districts.geojson",
        ("name", "state", "region"),
    )

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()