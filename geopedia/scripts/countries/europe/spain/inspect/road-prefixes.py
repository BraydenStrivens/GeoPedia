"""
Inspect the polygon components of Spain's island provinces.

Identifies the individual polygon components within Illes Balears,
Las Palmas, and Santa Cruz de Tenerife before splitting them into
island-specific road prefix features.

Reports polygon indices, geographic bounds, representative points,
centroids, coordinate counts, and projected areas.

Input:
    public/data/countries/spain/geojson/provinces.geojson

Output:
    data/raw/countries/spain/road-prefix-inspection.txt

Usage:
    python scripts/countries/europe/spain/inspect/road-prefixes.py
"""

from pathlib import Path
import json

from pyproj import Transformer
from shapely import get_num_coordinates
from shapely.geometry import shape
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "public/data/countries/spain/geojson/provinces.geojson"
)

OUTPUT_PATH = (
    ROOT
    / "data/raw/countries/spain/road-prefix-inspection.txt"
)

ISLAND_PROVINCES = [
    "Illes Balears",
    "Las Palmas",
    "Santa Cruz de Tenerife",
]

PROJECT = Transformer.from_crs(
    "EPSG:4326",
    (
        "+proj=laea "
        "+lat_0=38 "
        "+lon_0=-5 "
        "+datum=WGS84 "
        "+units=m "
        "+no_defs"
    ),
    always_xy=True,
).transform


def get_polygon_components(geometry):
    """Return the individual polygons represented by a geometry."""

    if geometry.geom_type == "Polygon":
        return [geometry]

    if geometry.geom_type == "MultiPolygon":
        return list(geometry.geoms)

    raise ValueError(
        f"Unexpected geometry type: {geometry.geom_type}"
    )


def inspect_polygon(polygon, index):
    """Collect geographic and geometric information for one polygon."""

    projected = transform(PROJECT, polygon)

    centroid = polygon.centroid
    representative_point = polygon.representative_point()

    return {
        "index": index,
        "area_km2": projected.area / 1_000_000,
        "centroid": (
            centroid.x,
            centroid.y,
        ),
        "representative_point": (
            representative_point.x,
            representative_point.y,
        ),
        "bounds": polygon.bounds,
        "coordinate_count": get_num_coordinates(polygon),
        "valid": polygon.is_valid,
    }


def format_coordinates(coordinates):
    """Format geographic coordinates for the inspection report."""

    return ", ".join(
        f"{coordinate:.6f}"
        for coordinate in coordinates
    )


def inspect_province(feature):
    """Generate an inspection report for one island province."""

    properties = feature["properties"]

    name = properties["name"]
    admin_id = properties["admin_id"]

    geometry = shape(feature["geometry"])

    polygons = get_polygon_components(geometry)

    components = [
        inspect_polygon(polygon, index)
        for index, polygon in enumerate(polygons)
    ]

    components.sort(
        key=lambda component: component["area_km2"],
        reverse=True,
    )

    total_area = sum(
        component["area_km2"]
        for component in components
    )

    lines = [
        "",
        "=" * 80,
        name,
        "=" * 80,
        f"Administrative ID: {admin_id}",
        f"Geometry type: {geometry.geom_type}",
        f"Valid geometry: {geometry.is_valid}",
        f"Polygon components: {len(polygons):,}",
        f"Total coordinates: {get_num_coordinates(geometry):,}",
        f"Total area: {total_area:,.4f} km²",
        f"Bounds: {format_coordinates(geometry.bounds)}",
        "",
        "Polygon components (sorted by descending area)",
        "-" * 80,
    ]

    for component in components:
        area_percentage = (
            component["area_km2"] / total_area * 100
            if total_area > 0
            else 0
        )

        lines.extend([
            "",
            f'Polygon index: {component["index"]}',
            f'  Area: {component["area_km2"]:,.6f} km²',
            f"  Province area: {area_percentage:.6f}%",
            (
                "  Centroid: "
                + format_coordinates(component["centroid"])
            ),
            (
                "  Representative point: "
                + format_coordinates(
                    component["representative_point"]
                )
            ),
            (
                "  Bounds: "
                + format_coordinates(component["bounds"])
            ),
            f'  Coordinates: {component["coordinate_count"]:,}',
            f'  Valid: {component["valid"]}',
        ])

    return lines


def main():
    print("Inspecting Spain's island provinces...")

    with INPUT_PATH.open("r", encoding="utf-8") as file:
        feature_collection = json.load(file)

    features_by_name = {
        feature["properties"]["name"]: feature
        for feature in feature_collection["features"]
    }

    missing_provinces = [
        name
        for name in ISLAND_PROVINCES
        if name not in features_by_name
    ]

    if missing_provinces:
        raise ValueError(
            f"Missing island provinces: {missing_provinces}"
        )

    lines = [
        "Spain island province inspection",
        "=" * 80,
        f"Source: {INPUT_PATH.relative_to(ROOT)}",
        f"Island provinces: {len(ISLAND_PROVINCES)}",
        "",
        "Coordinates are reported as longitude, latitude.",
        "Polygon indices are zero-based original component indices.",
    ]

    for province_name in ISLAND_PROVINCES:
        feature = features_by_name[province_name]

        lines.extend(
            inspect_province(feature)
        )

        geometry = shape(feature["geometry"])

        print(
            f"  {province_name}: "
            f"{len(get_polygon_components(geometry)):,} polygons"
        )

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )

    print("\nInspection complete.")
    print(f"  Output: {OUTPUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()