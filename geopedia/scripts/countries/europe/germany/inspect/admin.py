"""
Inspect Germany's raw geoBoundaries administrative datasets.
"""

import json
from collections import Counter
from pathlib import Path

from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/germany"


def count_coordinates(coordinates):
    if not coordinates:
        return 0

    if isinstance(coordinates[0], (int, float)):
        return 1

    return sum(count_coordinates(item) for item in coordinates)


def inspect_file(path):
    print("\n" + "=" * 80)
    print(path.name)
    print("=" * 80)

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    features = data["features"]

    print(f"\nFile size: {path.stat().st_size / 1_000_000:.4f} MB")
    print(f"Feature count: {len(features)}")

    print("\nSample properties:")
    print(
        json.dumps(
            features[0]["properties"],
            ensure_ascii=False,
            indent=2,
        )
    )

    property_keys = Counter()
    geometry_types = Counter()
    names = Counter()
    identifiers = Counter()
    shape_types = Counter()

    invalid_features = []
    empty_features = []
    coordinate_count = 0
    polygon_count = 0
    hole_count = 0
    bounds = []

    for feature in features:
        properties = feature["properties"]
        geometry = feature["geometry"]

        property_keys.update(properties.keys())

        name = properties.get("shapeName")
        identifier = properties.get("shapeID")
        shape_type = properties.get("shapeType")

        names[name] += 1
        identifiers[identifier] += 1
        shape_types[shape_type] += 1

        if geometry is None:
            empty_features.append(name)
            continue

        geometry_types[geometry["type"]] += 1

        coordinate_count += count_coordinates(
            geometry["coordinates"]
        )

        geom = shape(geometry)

        if geom.is_empty:
            empty_features.append(name)
            continue

        if not geom.is_valid:
            invalid_features.append(name)

        bounds.append(geom.bounds)

        if geom.geom_type == "Polygon":
            polygon_count += 1
            hole_count += len(geom.interiors)

        elif geom.geom_type == "MultiPolygon":
            polygon_count += len(geom.geoms)
            hole_count += sum(
                len(polygon.interiors)
                for polygon in geom.geoms
            )

    print("\nProperty keys:")
    for key, count in sorted(property_keys.items()):
        print(f"  {key}: {count}")

    print("\nShape types:")
    for key, count in shape_types.items():
        print(f"  {key}: {count}")

    print("\nGeometry types:")
    for key, count in geometry_types.items():
        print(f"  {key}: {count}")

    print(f"\nPolygon components: {polygon_count:,}")
    print(f"Interior holes: {hole_count:,}")
    print(f"Coordinate count: {coordinate_count:,}")

    print(f"\nInvalid geometries: {len(invalid_features)}")
    for name in invalid_features:
        print(f"  {name}")

    print(f"\nEmpty geometries: {len(empty_features)}")
    for name in empty_features:
        print(f"  {name}")

    duplicate_names = {
        name: count
        for name, count in names.items()
        if count > 1
    }

    duplicate_ids = {
        identifier: count
        for identifier, count in identifiers.items()
        if count > 1
    }

    print(f"\nDuplicate names: {len(duplicate_names)}")
    for name, count in duplicate_names.items():
        print(f"  {name}: {count}")

    print(f"\nDuplicate identifiers: {len(duplicate_ids)}")
    for identifier, count in duplicate_ids.items():
        print(f"  {identifier}: {count}")

    if bounds:
        west = min(bound[0] for bound in bounds)
        south = min(bound[1] for bound in bounds)
        east = max(bound[2] for bound in bounds)
        north = max(bound[3] for bound in bounds)

        print("\nGeographic bounds:")
        print(f"  West:  {west:.6f}")
        print(f"  South: {south:.6f}")
        print(f"  East:  {east:.6f}")
        print(f"  North: {north:.6f}")

    print("\nAdministrative division names:")

    for index, name in enumerate(
        sorted(names.keys(), key=lambda value: str(value).casefold()),
        start=1,
    ):
        print(f"  {index:>3}. {name}")


def main():
    for level in (1, 2, 3):
        path = RAW_DIR / f"geoBoundaries-DEU-ADM{level}.geojson"
        inspect_file(path)

    print("\nInspection complete.")


if __name__ == "__main__":
    main()