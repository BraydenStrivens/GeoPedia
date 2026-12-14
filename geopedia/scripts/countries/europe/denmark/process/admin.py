"""
Process Denmark's administrative boundary datasets.

ADM1: Regions
ADM2: Municipalities

Preserves original geometries and coordinate precision.
Uses source parent assignments validated during inspection.
"""

import json
import sys

from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from matplotlib.collections import PatchCollection
from matplotlib.path import Path as MplPath
from matplotlib.patches import PathPatch

from pyproj import Transformer
from shapely.geometry import shape
from shapely.geometry.polygon import orient
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/denmark"

OUTPUT_DIR = ROOT / "public/data/countries/denmark/geojson"

PREVIEW_DIR = (
    ROOT / "data/intermediate/countries/denmark/admin/previews"
)

TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
)

REGION_COUNT = 5
MUNICIPALITY_COUNT = 98

EXPECTED_REGION_COUNTS = {
    "Hovedstaden": 29,
    "Midtjylland": 19,
    "Nordjylland": 11,
    "Sjælland": 17,
    "Syddanmark": 22,
}

MUNICIPALITY_NAME_OVERRIDES = {
    "Copenhagen": "København / Copenhagen",
}


def load_dataset(level):
    path = RAW_DIR / f"geoBoundaries-DNK-{level}.geojson"

    data = json.loads(
        path.read_text(encoding="utf-8")
    )

    if data.get("type") != "FeatureCollection":
        raise ValueError(
            f"{path.name}: Expected FeatureCollection."
        )

    return data["features"]


def validate_geometry(geometry_data, name):
    geometry = shape(geometry_data)

    if geometry.geom_type not in ("Polygon", "MultiPolygon"):
        raise ValueError(
            f"{name}: Unsupported geometry type."
        )

    if geometry.is_empty:
        raise ValueError(
            f"{name}: Empty geometry."
        )

    if not geometry.is_valid:
        raise ValueError(
            f"{name}: Invalid geometry."
        )

    if geometry.area <= 0:
        raise ValueError(
            f"{name}: Non-positive geometry area."
        )

    return geometry


def count_coordinates(coordinates):
    if not coordinates:
        return 0

    if isinstance(coordinates[0], (int, float)):
        return 1

    return sum(
        count_coordinates(item)
        for item in coordinates
    )


def validate_features(features, expected_count):
    if len(features) != expected_count:
        raise ValueError(
            f"Expected {expected_count} features, "
            f"found {len(features)}."
        )

    names = [
        feature["properties"]["name"]
        for feature in features
    ]

    if len(set(names)) != expected_count:
        raise ValueError("Duplicate feature names.")

    for feature in features:
        name = feature["properties"]["name"]

        if not isinstance(name, str) or not name.strip():
            raise ValueError("Missing or invalid feature name.")

        if feature["id"] != name:
            raise ValueError(
                f"{name}: Feature ID does not match name."
            )

        validate_geometry(
            feature["geometry"],
            name,
        )


def process_regions(raw_features):
    regions = []

    regions_by_id = {}
    regions_by_name = {}

    for feature in raw_features:
        properties = feature["properties"]

        name = properties["shapeName"]
        source_id = properties["shapeID"]

        if source_id in regions_by_id:
            raise ValueError(
                f"Duplicate region source ID: {source_id}"
            )

        geometry = validate_geometry(
            feature["geometry"],
            name,
        )

        regions_by_id[source_id] = name

        regions_by_name[name] = transform(
            TRANSFORMER.transform,
            geometry,
        )

        regions.append({
            "type": "Feature",
            "id": name,
            "properties": {
                "name": name,
            },
            "geometry": feature["geometry"],
        })

    regions.sort(
        key=lambda feature:
            feature["properties"]["name"].casefold()
    )

    validate_features(
        regions,
        REGION_COUNT,
    )

    return regions, regions_by_id, regions_by_name


def process_municipalities(
    raw_features,
    regions_by_id,
    regions_by_name,
):
    municipalities = []

    region_counts = Counter()
    alignments = []

    applied_overrides = set()

    for feature in raw_features:
        properties = feature["properties"]

        raw_name = properties["shapeName"]

        name = MUNICIPALITY_NAME_OVERRIDES.get(
            raw_name,
            raw_name,
        )

        if name != raw_name:
            applied_overrides.add(raw_name)

            print(
                f"  Renamed: {raw_name} -> {name}"
            )

        region_name = properties["ADM1_NAME"]
        region_id = properties["ADM1_ID"]

        if region_name not in regions_by_name:
            raise ValueError(
                f"{name}: Unknown region {region_name}."
            )

        if regions_by_id.get(region_id) != region_name:
            raise ValueError(
                f"{name}: Inconsistent parent region."
            )

        geometry = validate_geometry(
            feature["geometry"],
            name,
        )

        projected = transform(
            TRANSFORMER.transform,
            geometry,
        )

        parent_geometry = regions_by_name[region_name]

        alignment = (
            projected.intersection(parent_geometry).area
            / projected.area
            * 100
        )

        if alignment < 99.99:
            raise ValueError(
                f"{name}: Parent alignment too low "
                f"({alignment:.8f}%)."
            )

        alignments.append(alignment)

        region_counts[region_name] += 1

        municipalities.append({
            "type": "Feature",
            "id": name,
            "properties": {
                "name": name,
                "region": region_name,
            },
            "geometry": feature["geometry"],
        })

    municipalities.sort(
        key=lambda feature:
            feature["properties"]["name"].casefold()
    )

    validate_features(
        municipalities,
        MUNICIPALITY_COUNT,
    )

    if applied_overrides != set(MUNICIPALITY_NAME_OVERRIDES):
        raise ValueError(
            "Not all municipality name overrides were applied."
        )

    if dict(region_counts) != EXPECTED_REGION_COUNTS:
        raise ValueError(
            f"Unexpected municipality distribution: "
            f"{dict(region_counts)}"
        )

    print("\nMunicipalities by region:")

    for region, count in sorted(region_counts.items()):
        print(f"  {region}: {count}")

    print(
        f"\nMean parent alignment: "
        f"{sum(alignments) / len(alignments):.8f}%"
    )

    print(
        f"Minimum parent alignment: "
        f"{min(alignments):.8f}%"
    )

    return municipalities


def write_geojson(features, filename):
    path = OUTPUT_DIR / filename

    data = {
        "type": "FeatureCollection",
        "features": features,
    }

    path.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    coordinate_count = sum(
        count_coordinates(
            feature["geometry"]["coordinates"]
        )
        for feature in features
    )

    print(f"\nExported: {path.name}")
    print(f"  Features: {len(features)}")
    print(f"  Coordinates: {coordinate_count:,}")
    print(
        f"  File size: "
        f"{path.stat().st_size / 1_000_000:.4f} MB"
    )


def polygon_to_patch(polygon):
    polygon = orient(
        polygon,
        sign=1.0,
    )

    vertices = []
    codes = []

    rings = [
        polygon.exterior,
        *polygon.interiors,
    ]

    for ring in rings:
        coordinates = list(ring.coords)

        vertices.extend(coordinates)

        codes.extend(
            [MplPath.MOVETO]
            + [MplPath.LINETO] * (len(coordinates) - 2)
            + [MplPath.CLOSEPOLY]
        )

    return PathPatch(
        MplPath(vertices, codes)
    )


def generate_preview(
    features,
    filename,
    title,
    show_labels=False,
):
    fig, ax = plt.subplots(
        figsize=(10, 10),
        dpi=240,
    )

    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    rng = np.random.default_rng(42)

    palette = plt.get_cmap("turbo")(
        np.linspace(0.05, 0.95, len(features))
    )

    rng.shuffle(palette)

    patches = []
    colors = []

    for index, feature in enumerate(features):
        geometry = transform(
            TRANSFORMER.transform,
            shape(feature["geometry"]),
        )

        polygons = (
            [geometry]
            if geometry.geom_type == "Polygon"
            else list(geometry.geoms)
        )

        for polygon in polygons:
            patches.append(
                polygon_to_patch(polygon)
            )

            colors.append(palette[index])

        if show_labels:
            largest_polygon = max(
                polygons,
                key=lambda polygon: polygon.area,
            )

            point = largest_polygon.representative_point()

            ax.text(
                point.x,
                point.y,
                feature["properties"]["name"],
                fontsize=9,
                ha="center",
                va="center",
                color="black",
                zorder=3,
                bbox={
                    "facecolor": "white",
                    "edgecolor": "none",
                    "alpha": 0.75,
                    "pad": 2,
                },
            )

    collection = PatchCollection(
        patches,
        facecolors=colors,
        edgecolors="#333333",
        linewidths=0.65 if show_labels else 0.35,
    )

    ax.add_collection(collection)

    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.margins(0.025)
    ax.axis("off")

    fig.suptitle(
        title,
        fontsize=20,
        fontweight="bold",
        y=0.96,
    )

    ax.set_title(
        f"{len(features)} features | Original geometries",
        fontsize=11,
        pad=12,
    )

    fig.subplots_adjust(
        left=0.03,
        right=0.97,
        bottom=0.03,
        top=0.90,
    )

    path = PREVIEW_DIR / filename

    fig.savefig(
        path,
        dpi=240,
        facecolor="white",
    )

    plt.close(fig)

    print(f"Generated preview: {path.name}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print("=" * 70)
    print("DENMARK ADMINISTRATIVE PROCESSING")
    print("=" * 70)

    raw_regions = load_dataset("ADM1")
    raw_municipalities = load_dataset("ADM2")

    print("\nProcessing regions...")

    regions, regions_by_id, regions_by_name = process_regions(
        raw_regions
    )

    print("\nProcessing municipalities...")

    municipalities = process_municipalities(
        raw_municipalities,
        regions_by_id,
        regions_by_name,
    )

    print("\nAll validation checks passed.")

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    PREVIEW_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    write_geojson(
        regions,
        "regions.geojson",
    )

    write_geojson(
        municipalities,
        "municipalities.geojson",
    )

    print("\nGenerating previews...")

    generate_preview(
        regions,
        "regions.png",
        "Denmark - Regions",
        show_labels=True,
    )

    generate_preview(
        municipalities,
        "municipalities.png",
        "Denmark - Municipalities",
    )

    print("\n" + "=" * 70)
    print("PROCESSING SUMMARY")
    print("=" * 70)

    print(f"Regions: {len(regions)}")
    print(f"Municipalities: {len(municipalities)}")

    print(
        f"Total administrative questions: "
        f"{len(regions) + len(municipalities)}"
    )

    print("Geometry modifications: None")
    print("Coordinate simplification: None")
    print("Coordinate rounding: None")
    print("PNG previews: 2")

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()