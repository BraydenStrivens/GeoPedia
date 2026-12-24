"""
Build Kazakhstan's street sign code zones from its regions.

Street signs carry a QR code with a short code printed under it, and its
first letter gives the region. The letters follow the regions as they were
before 2022, from the Plonkit reference map (data/raw/countries/kazakhstan/
street-sign-codes-reference.webp), so the zones are dissolved from
public/.../regions.geojson:

    - Most regions have one letter.
    - The regions split off in 2022 share their old region's letter:
      Zhetisu with Almaty Region (B), Abay with East Kazakhstan (F) and
      Ulytau with Karagandy (M).
    - Shymkent, formerly part of South Kazakhstan (now Turkistan Region),
      shares X.
    - Almaty (A) and Astana (Z) have their own letters.

Input:
    public/data/countries/kazakhstan/geojson/regions.geojson

Output:
    public/data/countries/kazakhstan/geojson/street-sign-codes.geojson

    data/intermediate/countries/kazakhstan/street-sign-codes/previews/
        street-sign-codes.png

Usage:
    python scripts/countries/asia/kazakhstan/process/street-sign-codes.py
"""

import json
import sys

from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import shapely
import shapely.ops

from matplotlib.collections import PatchCollection
from matplotlib.patches import PathPatch
from matplotlib.path import Path as MplPath
from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.geometry.polygon import orient


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_DIR = ROOT / "public/data/countries/kazakhstan/geojson"

INPUT_PATH = GEOJSON_DIR / "regions.geojson"

PREVIEW_DIR = ROOT / "data/intermediate/countries/kazakhstan/street-sign-codes/previews"

# Region (English name, as in regions.geojson) -> street sign letter.
REGION_CODES = {
    "Almaty": "A",
    "Almaty Region": "B",
    "Zhetisu": "B",
    "Akmola": "C",
    "Aktobe": "D",
    "Atyrau": "E",
    "East Kazakhstan": "F",
    "Abay": "F",
    "Zhambyl": "H",
    "West Kazakhstan": "L",
    "Karagandy": "M",
    "Ulytau": "M",
    "Kyzylorda": "N",
    "Kostanay": "P",
    "Mangystau": "R",
    "Pavlodar": "S",
    "North Kazakhstan": "T",
    "Turkistan": "X",
    "Shymkent": "X",
    "Astana": "Z",
}

ZONE_COUNT = 16

COORDINATE_DECIMALS = 5
COORDINATE_PRECISION = 10 ** -COORDINATE_DECIMALS

EQUAL_AREA = "+proj=aea +lat_1=43 +lat_2=53 +lon_0=67 +datum=WGS84 +units=m"

TO_METRIC = Transformer.from_crs("EPSG:4326", EQUAL_AREA, always_xy=True)


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def polygon_parts(geometry):
    return [
        part
        for member in shapely.get_parts(geometry)
        for part in shapely.get_parts(member)
        if part.geom_type == "Polygon" and not part.is_empty
    ]


def as_polygonal(parts):
    if len(parts) == 1:
        return parts[0]

    return shapely.MultiPolygon(parts)


def load_regions():
    features = json.loads(INPUT_PATH.read_text(encoding="utf-8"))["features"]

    names = {feature["properties"]["name"] for feature in features}

    if names != set(REGION_CODES):
        raise ValueError(
            f"Region table mismatch. Missing: {set(REGION_CODES) - names}; "
            f"unknown: {names - set(REGION_CODES)}"
        )

    for code in REGION_CODES.values():
        if len(code) != 1 or not code.isalpha() or not code.isupper():
            raise ValueError(f"Invalid street sign code: {code}")

    print(f"Regions: {len(features)}")

    return [(feature["properties"]["name"], shape(feature["geometry"])) for feature in features]


def dissolve(regions, codes_for):
    """Dissolve regions by their whole answer set; return sorted zone records."""
    groups = defaultdict(list)

    for name, geometry in regions:
        groups[tuple(sorted(set(codes_for(name))))].append((name, geometry))

    zones = []

    for codes, members in groups.items():
        geometry = shapely.union_all(
            [geometry for _, geometry in members],
            grid_size=COORDINATE_PRECISION,
        )

        zones.append({
            "codes": list(codes),
            "regions": sorted(name for name, _ in members),
            "geometry": as_polygonal(polygon_parts(geometry)),
        })

    return sorted(zones, key=lambda zone: zone["codes"])


def validate(zones, expected_zones, expected_codes, label):
    if len(zones) != expected_zones:
        raise ValueError(f"{label}: Expected {expected_zones} zones, found {len(zones)}.")

    codes = {code for zone in zones for code in zone["codes"]}

    if len(codes) != expected_codes:
        raise ValueError(f"{label}: Expected {expected_codes} codes, found {len(codes)}.")

    for zone in zones:
        geometry = zone["geometry"]

        if geometry.is_empty or not geometry.is_valid or geometry.area <= 0:
            raise ValueError(f"{label}: Invalid geometry for {zone['codes']}.")

    if not shapely.coverage_is_valid([zone["geometry"] for zone in zones]):
        raise ValueError(f"{label}: Zones do not form a valid coverage.")

    print(f"{label}: {len(zones)} zones, {len(codes)} codes, coverage valid")

    for zone in zones:
        print(f"  {' / '.join(zone['codes']):10} {', '.join(zone['regions'])}")


def write_geojson(features, filename):
    path = GEOJSON_DIR / filename

    path.write_text(
        json.dumps(
            {"type": "FeatureCollection", "features": features},
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    coordinates = sum(
        int(shapely.get_num_coordinates(shape(feature["geometry"]))) for feature in features
    )

    print(f"\nExported: {path.name}")
    print(f"  Features: {len(features)}")
    print(f"  Coordinates: {coordinates:,}")
    print(f"  File size: {path.stat().st_size / 1_000_000:.4f} MB")


def polygon_to_patch(polygon):
    polygon = orient(polygon, sign=1.0)

    vertices = []
    codes = []

    for ring in (polygon.exterior, *polygon.interiors):
        coordinates = list(ring.coords)

        vertices.extend(coordinates)
        codes.extend(
            [MplPath.MOVETO]
            + [MplPath.LINETO] * (len(coordinates) - 2)
            + [MplPath.CLOSEPOLY]
        )

    return PathPatch(MplPath(vertices, codes))


def generate_preview(features, filename, title):
    fig, ax = plt.subplots(figsize=(20, 12), dpi=150)

    rng = np.random.default_rng(42)
    palette = plt.get_cmap("turbo")(np.linspace(0.05, 0.95, len(features)))
    rng.shuffle(palette)

    patches = []
    colors = []

    for index, feature in enumerate(features):
        geometry = shapely.ops.transform(TO_METRIC.transform, shape(feature["geometry"]))
        polygons = polygon_parts(geometry)

        for polygon in polygons:
            patches.append(polygon_to_patch(polygon))
            colors.append(palette[index])

        point = max(polygons, key=lambda polygon: polygon.area).representative_point()

        ax.text(
            point.x,
            point.y,
            feature["properties"]["code"],
            fontsize=14,
            fontweight="bold",
            ha="center",
            va="center",
            zorder=3,
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.75, "pad": 2},
        )

    ax.add_collection(
        PatchCollection(patches, facecolors=colors, edgecolors="#333333", linewidths=0.5)
    )

    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.axis("off")

    fig.suptitle(title, fontsize=22, fontweight="bold")

    path = PREVIEW_DIR / filename
    fig.savefig(path, facecolor="white")
    plt.close(fig)

    print(f"Generated preview: {path.name}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("KAZAKHSTAN STREET SIGN CODES")

    regions = load_regions()

    zones = dissolve(regions, lambda name: [REGION_CODES[name]])

    print_heading("VALIDATING")

    validate(zones, ZONE_COUNT, ZONE_COUNT, "Street sign codes")

    features = [
        {
            "type": "Feature",
            "id": zone["codes"][0],
            "properties": {"code": zone["codes"][0]},
            "geometry": mapping(zone["geometry"]),
        }
        for zone in zones
    ]

    print_heading("EXPORTING")

    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    write_geojson(features, "street-sign-codes.geojson")

    print_heading("PREVIEWS")

    generate_preview(features, "street-sign-codes.png", "Kazakhstan: Street Sign Codes")

    print_heading("PROCESSING SUMMARY")

    print(f"Street sign codes: {len(features)} zones")
    print("Geometry: regions dissolved by code (no simplification beyond regions.geojson).")


if __name__ == "__main__":
    main()
