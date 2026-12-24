"""
Build Kazakhstan's telephone area code zones from its regions.

Full codes: the 3-digit codes after the trunk 8 or +7 (+7 7172 for Astana
is area code 717). Every zone follows region borders, as on the Plonkit
reference map (data/raw/countries/kazakhstan/area-codes-reference.webp),
so the zones are dissolved from public/.../regions.geojson:

    - Most regions have one code.
    - Shymkent shares 725 with Turkistan Region, and Almaty city shares 727
      with Almaty Region.
    - Ulytau Region was split from Karagandy in 2022 and given 710, but on
      Street View it mostly still shows Karagandy's 721, so it accepts both.

2-digit prefixes: 71 and 72. Ulytau accepts both.

Both quizzes are multiple-answer, and regions are dissolved by their whole
answer set, so every zone is one feature: the 3-digit level has one zone per
set of codes (Ulytau is [710, 721]), and the 2-digit level has three zones,
[71], [72] and [71, 72].

Input:
    public/data/countries/kazakhstan/geojson/regions.geojson

Outputs:
    public/data/countries/kazakhstan/geojson/area-codes.geojson
    public/data/countries/kazakhstan/geojson/area-codes-2-digit.geojson

    data/intermediate/countries/kazakhstan/area-codes/previews/
        area-codes.png
        area-codes-2-digit.png

Usage:
    python scripts/countries/asia/kazakhstan/process/area-codes.py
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

PREVIEW_DIR = ROOT / "data/intermediate/countries/kazakhstan/area-codes/previews"

# Region (English name, as in regions.geojson) -> area codes.
REGION_AREA_CODES = {
    "West Kazakhstan": ["711"],
    "Atyrau": ["712"],
    "Aktobe": ["713"],
    "Kostanay": ["714"],
    "North Kazakhstan": ["715"],
    "Akmola": ["716"],
    "Astana": ["717"],
    "Pavlodar": ["718"],
    "Ulytau": ["710", "721"],
    "Karagandy": ["721"],
    "Abay": ["722"],
    "East Kazakhstan": ["723"],
    "Kyzylorda": ["724"],
    "Turkistan": ["725"],
    "Shymkent": ["725"],
    "Zhambyl": ["726"],
    "Almaty": ["727"],
    "Almaty Region": ["727"],
    "Zhetisu": ["728"],
    "Mangystau": ["729"],
}

FULL_ZONE_COUNT = 18
FULL_CODE_COUNT = 18

PREFIX_ZONE_COUNT = 3
PREFIX_CODE_COUNT = 2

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

    if names != set(REGION_AREA_CODES):
        raise ValueError(
            f"Region table mismatch. Missing: {set(REGION_AREA_CODES) - names}; "
            f"unknown: {names - set(REGION_AREA_CODES)}"
        )

    for codes in REGION_AREA_CODES.values():
        for code in codes:
            if len(code) != 3 or not code.startswith("7") or not code.isdigit():
                raise ValueError(f"Invalid area code: {code}")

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
            feature["properties"]["name"],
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

    print_heading("KAZAKHSTAN AREA CODES")

    regions = load_regions()

    full = dissolve(regions, lambda name: REGION_AREA_CODES[name])
    prefixes = dissolve(regions, lambda name: [code[:2] for code in REGION_AREA_CODES[name]])

    print_heading("VALIDATING")

    validate(full, FULL_ZONE_COUNT, FULL_CODE_COUNT, "Full codes")
    validate(prefixes, PREFIX_ZONE_COUNT, PREFIX_CODE_COUNT, "2-digit prefixes")

    full_features = [
        {
            "type": "Feature",
            "id": " / ".join(zone["codes"]),
            "properties": {
                "id": " / ".join(zone["codes"]),
                "name": " / ".join(zone["codes"]),
                "area_codes": zone["codes"],
                "prefix2": sorted({code[:2] for code in zone["codes"]}),
            },
            "geometry": mapping(zone["geometry"]),
        }
        for zone in full
    ]

    prefix_features = [
        {
            "type": "Feature",
            "id": " / ".join(zone["codes"]),
            "properties": {
                "id": " / ".join(zone["codes"]),
                "name": " / ".join(f"{code}-" for code in zone["codes"]),
                "prefixes": zone["codes"],
            },
            "geometry": mapping(zone["geometry"]),
        }
        for zone in prefixes
    ]

    print_heading("EXPORTING")

    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    write_geojson(full_features, "area-codes.geojson")
    write_geojson(prefix_features, "area-codes-2-digit.geojson")

    print_heading("PREVIEWS")

    generate_preview(full_features, "area-codes.png", "Kazakhstan: Area Codes")
    generate_preview(prefix_features, "area-codes-2-digit.png", "Kazakhstan: 2-Digit Prefixes")

    print_heading("PROCESSING SUMMARY")

    print(f"Full codes: {len(full_features)} zones, {FULL_CODE_COUNT} codes")
    print(f"2-digit prefixes: {len(prefix_features)} zones, {PREFIX_CODE_COUNT} prefixes")
    print("Geometry: regions dissolved by answer set (no simplification beyond regions.geojson).")


if __name__ == "__main__":
    main()
