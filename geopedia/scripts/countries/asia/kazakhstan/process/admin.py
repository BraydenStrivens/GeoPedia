"""
Process Kazakhstan's administrative boundaries.

ADM1: Regions (облыстар) and the cities of republican significance
      (Almaty, Astana, Shymkent), dissolved from districts
ADM2: Districts (аудандар), cities of regional significance, and the city
      districts of Almaty (8), Astana (6) and Shymkent (5)

The input is OpenStreetMap, extracted by extract-osm-admin.py. The OSM
admin_level 6 units already form an exact coverage, so they are used
directly:

    - Each unit is placed in the admin_level 4 unit holding most of it.
    - Units on the Caspian coast reach into the sea, so all units are
      clipped to the OSM land polygons. The clip removes one shared water
      geometry, which keeps the coverage exact.
    - Holes between units (a gap in Astana and a few slivers) go to the
      neighbouring unit sharing the longest border with them.
    - Regions are dissolved from the districts, so both levels share
      exactly the same borders.

Every feature has an English and a Kazakh name. Labels leave out the unit
type ("Талас ауданы" -> Талас / Talas, "Ақтөбе Қ.Ә." -> Ақтөбе / Aktobe).
English names are a plain A-Z transliteration of the Kazakh name (see
romanization.py), matching English Wikipedia and the GeoGuessr map.

Duplicate district names are told apart in two steps:
    1. A city and a district with the same name get "(City)" / "(District)",
       in Kazakh "(қала)" / "(аудан)": "Pavlodar (City)".
    2. Names still used more than once get the region:
       "Abay (Karagandy)" / "Абай (Қарағанды)".

Geometry is simplified as a coverage in an equal-area projection, so
shared borders stay shared, and coordinates are rounded to 5 decimals.

Inputs:
    data/intermediate/countries/kazakhstan/admin/osm-admin-level-4.geojson
    data/intermediate/countries/kazakhstan/admin/osm-admin-level-6.geojson
    data/raw/countries/sweden/osm/land-polygons-split-4326/land_polygons.shp

Outputs:
    public/data/countries/kazakhstan/geojson/regions.geojson
    public/data/countries/kazakhstan/geojson/districts.geojson

    data/intermediate/countries/kazakhstan/admin/previews/
        regions.png
        districts.png

Usage:
    python scripts/countries/asia/kazakhstan/process/admin.py
"""

import json
import sys
import time

from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pyogrio
import shapely

from matplotlib.collections import PatchCollection
from matplotlib.patches import PathPatch
from matplotlib.path import Path as MplPath
from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.geometry.polygon import orient

sys.path.insert(0, str(Path(__file__).resolve().parent))

from romanization import romanize_place, split_unit  # noqa: E402


ROOT = Path(__file__).resolve().parents[5]

ADMIN_DIR = ROOT / "data/intermediate/countries/kazakhstan/admin"

REGIONS_PATH = ADMIN_DIR / "osm-admin-level-4.geojson"
UNITS_PATH = ADMIN_DIR / "osm-admin-level-6.geojson"

# The OSM land polygons, shared with the other countries.
LAND_PATH = ROOT / "data/raw/countries/sweden/osm/land-polygons-split-4326/land_polygons.shp"

OUTPUT_DIR = ROOT / "public/data/countries/kazakhstan/geojson"
PREVIEW_DIR = ADMIN_DIR / "previews"

REGION_COUNT = 20
DISTRICT_COUNT = 228

# Units the land clip changes (the Caspian coast), and holes filled.
EXPECTED_CLIPPED_UNITS = 10
EXPECTED_FILLED_HOLES = 12

# A unit must lie this much inside one region.
MIN_REGION_SHARE = 0.99

# Simplification tolerance in metres, and output coordinate precision.
SIMPLIFY_TOLERANCE = 150
COORDINATE_DECIMALS = 5
COORDINATE_PRECISION = 10 ** -COORDINATE_DECIMALS

MIN_ALIGNMENT = 99.99

# OSM region name -> (English, Kazakh label). Almaty Region keeps its type
# word to tell it apart from Almaty city.
REGIONS = {
    "Абай облысы": ("Abay", "Абай"),
    "Ақмола облысы": ("Akmola", "Ақмола"),
    "Ақтөбе облысы": ("Aktobe", "Ақтөбе"),
    "Алматы": ("Almaty", "Алматы"),
    "Алматы облысы": ("Almaty Region", "Алматы облысы"),
    "Астана": ("Astana", "Астана"),
    "Атырау облысы": ("Atyrau", "Атырау"),
    "Батыс Қазақстан облысы": ("West Kazakhstan", "Батыс Қазақстан"),
    "Жамбыл облысы": ("Zhambyl", "Жамбыл"),
    "Жетісу облысы": ("Zhetisu", "Жетісу"),
    "Қарағанды облысы": ("Karagandy", "Қарағанды"),
    "Қостанай облысы": ("Kostanay", "Қостанай"),
    "Қызылорда облысы": ("Kyzylorda", "Қызылорда"),
    "Маңғыстау облысы": ("Mangystau", "Маңғыстау"),
    "Павлодар облысы": ("Pavlodar", "Павлодар"),
    "Солтүстік Қазақстан облысы": ("North Kazakhstan", "Солтүстік Қазақстан"),
    "Түркістан облысы": ("Turkistan", "Түркістан"),
    "Ұлытау облысы": ("Ulytau", "Ұлытау"),
    "Шығыс Қазақстан облысы": ("East Kazakhstan", "Шығыс Қазақстан"),
    "Шымкент": ("Shymkent", "Шымкент"),
}

# Units per region, from the OSM data (2026-12-22).
EXPECTED_DISTRICTS_PER_REGION = {
    "Abay": 12, "Akmola": 20, "Aktobe": 13, "Almaty": 8, "Almaty Region": 11,
    "Astana": 6, "Atyrau": 8, "East Kazakhstan": 13, "Karagandy": 13,
    "Kostanay": 20, "Kyzylorda": 9, "Mangystau": 7, "North Kazakhstan": 14,
    "Pavlodar": 13, "Shymkent": 5, "Turkistan": 17, "Ulytau": 5,
    "West Kazakhstan": 13, "Zhambyl": 11, "Zhetisu": 10,
}

# OSM names without a type word -> (Kazakh place, kind).
PLACE_OVERRIDES = {
    "Алатау": ("Алатау", "city"),
    "Семей": ("Семей", "city"),
    "Қонаев": ("Қонаев", "city"),
}

# Kazakh place -> English, where the transliteration differs from the
# established English name.
ENGLISH_OVERRIDES = {
    "Байқоңыр": "Baikonur",
}

CITY_DISTRICT_TAGS = {
    "city": ("қала", "City"),
    "district": ("аудан", "District"),
}

EXPECTED_CITY_DISTRICT_PAIRS = 6

EQUAL_AREA = "+proj=aea +lat_1=43 +lat_2=53 +lon_0=67 +datum=WGS84 +units=m"

TO_METRIC = Transformer.from_crs("EPSG:4326", EQUAL_AREA, always_xy=True)
TO_WGS84 = Transformer.from_crs(EQUAL_AREA, "EPSG:4326", always_xy=True)


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def project(geometry, transformer):
    def apply(coords):
        x, y = transformer.transform(coords[:, 0], coords[:, 1])

        return np.column_stack([x, y])

    return shapely.transform(geometry, apply)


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


def load_features(path):
    return json.loads(path.read_text(encoding="utf-8"))["features"]


def load_regions():
    regions = [
        feature
        for feature in load_features(REGIONS_PATH)
        if str(feature["properties"].get("ISO3166-2", "")).startswith("KZ-")
    ]

    names = {feature["properties"]["name"] for feature in regions}

    if names != set(REGIONS):
        raise ValueError(
            f"Region table mismatch. Missing: {set(REGIONS) - names}; "
            f"unknown: {names - set(REGIONS)}"
        )

    for index in (0, 1):
        if len({entry[index] for entry in REGIONS.values()}) != REGION_COUNT:
            raise ValueError("Duplicate region labels.")

    print(f"Regions: {len(regions)}")

    return [
        (feature["properties"]["name"], project(shape(feature["geometry"]), TO_METRIC))
        for feature in regions
    ]


def load_districts(regions):
    features = load_features(UNITS_PATH)

    if len(features) != DISTRICT_COUNT:
        raise ValueError(f"Expected {DISTRICT_COUNT} units, found {len(features)}.")

    tree = shapely.STRtree([geometry for _, geometry in regions])
    districts = []

    for feature in features:
        name = feature["properties"]["name"]
        geometry = shape(feature["geometry"])
        metric = project(geometry, TO_METRIC)

        shares = sorted(
            (
                (regions[index][1].intersection(metric).area / metric.area, regions[index][0])
                for index in tree.query(metric)
            ),
            reverse=True,
        )

        share, region = shares[0]

        if share < MIN_REGION_SHARE:
            raise ValueError(f"{name}: only {share:.2%} inside {region}.")

        districts.append({"osm_name": name, "osm_region": region, "geometry": geometry})

    counts = Counter(REGIONS[district["osm_region"]][0] for district in districts)

    if dict(counts) != EXPECTED_DISTRICTS_PER_REGION:
        raise ValueError(f"Unexpected districts per region: {dict(sorted(counts.items()))}")

    print(f"Districts: {len(districts)} in {len(counts)} regions")

    return districts


def clip_to_land(districts):
    coverage = shapely.union_all([district["geometry"] for district in districts])

    land = pyogrio.read_dataframe(LAND_PATH, bbox=coverage.bounds)
    water = coverage.difference(shapely.union_all(land.geometry.values))

    clipped = []

    for district in districts:
        if not district["geometry"].intersects(water):
            continue

        geometry = district["geometry"].difference(water)

        if geometry.equals(district["geometry"]):
            continue

        removed = project(district["geometry"], TO_METRIC).area - project(geometry, TO_METRIC).area
        district["geometry"] = as_polygonal(polygon_parts(geometry))
        clipped.append((district["osm_name"], removed / 1e6))

    print(f"Sea removed from {len(clipped)} units:")

    for name, area in clipped:
        print(f"  {name}: {area:,.1f} km2")

    if len(clipped) != EXPECTED_CLIPPED_UNITS:
        raise ValueError(f"Expected {EXPECTED_CLIPPED_UNITS} clipped units, found {len(clipped)}.")


def fill_holes(districts):
    coverage = shapely.union_all([district["geometry"] for district in districts])

    holes = [
        shapely.Polygon(ring)
        for polygon in polygon_parts(coverage)
        for ring in polygon.interiors
    ]

    print(f"Holes between units: {len(holes)}")

    for hole in holes:
        border = [
            (district["geometry"].boundary.intersection(hole.boundary).length, index)
            for index, district in enumerate(districts)
            if district["geometry"].intersects(hole)
        ]

        length, index = max(border)
        district = districts[index]

        district["geometry"] = as_polygonal(
            polygon_parts(shapely.union_all([district["geometry"], hole]))
        )

        print(
            f"  {project(hole, TO_METRIC).area / 1e6:,.3f} km2 -> {district['osm_name']}"
        )

    if len(holes) != EXPECTED_FILLED_HOLES:
        raise ValueError(f"Expected {EXPECTED_FILLED_HOLES} holes, found {len(holes)}.")

    geometries = [district["geometry"] for district in districts]

    if not shapely.coverage_is_valid(geometries):
        raise ValueError("Units no longer form a valid coverage.")

    print("Coverage valid: True")


def name_districts(districts):
    used_places = set()

    for district in districts:
        osm_name = district["osm_name"]

        if osm_name in PLACE_OVERRIDES:
            place, kind = PLACE_OVERRIDES[osm_name]
            used_places.add(osm_name)
        else:
            place, kind = split_unit(osm_name)

        if kind not in CITY_DISTRICT_TAGS:
            raise ValueError(f"{osm_name}: unexpected unit type {kind}.")

        district["base_kk"] = place
        district["base_en"] = ENGLISH_OVERRIDES.get(place) or romanize_place(place)
        district["kind"] = kind

        region_en, region_kk = REGIONS[district["osm_region"]]
        district["region"] = region_en
        district["region_kk"] = region_kk

    if used_places != set(PLACE_OVERRIDES):
        raise ValueError(f"Place overrides not applied: {set(PLACE_OVERRIDES) - used_places}")

    places = {district["base_kk"] for district in districts}

    for place in ENGLISH_OVERRIDES:
        if place not in places:
            raise ValueError(f"English override not applied: {place}")

    # 1. One city and one district with the same name.
    groups = defaultdict(list)

    for district in districts:
        groups[district["base_kk"]].append(district)

    pairs = 0

    for place, members in groups.items():
        if sorted(member["kind"] for member in members) != ["city", "district"]:
            continue

        pairs += 1

        for member in members:
            kazakh, english = CITY_DISTRICT_TAGS[member["kind"]]

            member["base_kk"] += f" ({kazakh})"
            member["base_en"] += f" ({english})"

        print(f"  City / district pair: {members[0]['base_en']}, {members[1]['base_en']}")

    if pairs != EXPECTED_CITY_DISTRICT_PAIRS:
        raise ValueError(
            f"Expected {EXPECTED_CITY_DISTRICT_PAIRS} city/district pairs, found {pairs}."
        )

    # 2. Names still used more than once get the region.
    english_counts = Counter(district["base_en"] for district in districts)
    kazakh_counts = Counter(district["base_kk"] for district in districts)

    disambiguated = []

    for district in districts:
        if english_counts[district["base_en"]] > 1 or kazakh_counts[district["base_kk"]] > 1:
            district["name"] = f"{district['base_en']} ({district['region']})"
            district["name_kk"] = f"{district['base_kk']} ({district['region_kk']})"
            disambiguated.append(district["name"])
        else:
            district["name"] = district["base_en"]
            district["name_kk"] = district["base_kk"]

    print(f"Districts given their region: {len(disambiguated)}")

    for name in sorted(disambiguated):
        print(f"  {name}")

    for key in ("name", "name_kk"):
        duplicates = [
            name
            for name, count in Counter(district[key] for district in districts).items()
            if count > 1
        ]

        if duplicates:
            raise ValueError(f"Duplicate district {key}: {duplicates}")

    for district in districts:
        if not district["name"].isascii():
            raise ValueError(f"Non-ASCII English name: {district['name']}")


def simplify(districts):
    metric = [project(district["geometry"], TO_METRIC) for district in districts]

    simplified = shapely.coverage_simplify(
        metric,
        tolerance=SIMPLIFY_TOLERANCE,
        simplify_boundary=True,
    )

    repaired = []

    for district, geometry in zip(districts, simplified):
        # Rounding each coordinate keeps shared vertices shared.
        output = shapely.transform(
            project(geometry, TO_WGS84),
            lambda coords: np.round(coords, COORDINATE_DECIMALS),
        )

        if not output.is_valid:
            output = shapely.make_valid(output)
            repaired.append(district["osm_name"])

        parts = polygon_parts(output)

        if not parts:
            raise ValueError(f"{district['osm_name']}: Lost in simplification.")

        district["geometry"] = as_polygonal(parts)

    print(f"Simplified with {SIMPLIFY_TOLERANCE} m tolerance, rounded to {COORDINATE_DECIMALS} decimals")
    print(f"Repaired after rounding: {len(repaired)} {repaired}")


def dissolve(districts):
    groups = defaultdict(list)

    for district in districts:
        groups[district["region"]].append(district)

    regions = []

    for name, members in groups.items():
        geometry = shapely.union_all(
            [member["geometry"] for member in members],
            grid_size=COORDINATE_PRECISION,
        )

        regions.append({
            "name": name,
            "name_kk": members[0]["region_kk"],
            "geometry": as_polygonal(polygon_parts(geometry)),
        })

    return regions


def create_features(records, property_keys):
    return [
        {
            "type": "Feature",
            "id": record["name"],
            "properties": {key: record[key] for key in property_keys},
            "geometry": mapping(record["geometry"]),
        }
        for record in sorted(records, key=lambda item: item["name"].casefold())
    ]


def validate_features(features, expected_count, label):
    if len(features) != expected_count:
        raise ValueError(f"{label}: Expected {expected_count} features, found {len(features)}.")

    for key in ("name", "name_kk"):
        names = [feature["properties"][key] for feature in features]

        if len(set(names)) != expected_count:
            raise ValueError(f"{label}: Duplicate {key}.")

        for name in names:
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"{label}: Missing or invalid {key}.")

    for feature in features:
        name = feature["properties"]["name"]

        if feature["id"] != name:
            raise ValueError(f"{name}: Feature ID does not match name.")

        geometry = shape(feature["geometry"])

        if geometry.geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError(f"{name}: Unsupported geometry type.")

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(f"{name}: Invalid geometry.")

        if geometry.area <= 0:
            raise ValueError(f"{name}: Non-positive geometry area.")

    print(f"{label}: {len(features):,} features valid")


def validate_alignment(districts, regions):
    regions_by_name = {
        # Reprojecting can make tiny rings self-intersect, so the projected
        # copies are repaired before measuring.
        region["name"]: shapely.make_valid(project(region["geometry"], TO_METRIC))
        for region in regions
    }

    worst = (None, 100.0)

    for district in districts:
        geometry = shapely.make_valid(project(district["geometry"], TO_METRIC))
        share = geometry.intersection(regions_by_name[district["region"]]).area / geometry.area * 100

        if share < worst[1]:
            worst = (district["name"], share)

    print(f"Districts in regions minimum alignment: {worst[1]:.6f}% ({worst[0]})")

    if worst[1] < MIN_ALIGNMENT:
        raise ValueError(f"{worst[0]} alignment {worst[1]:.6f}% is below {MIN_ALIGNMENT}%.")


def count_coordinates(features):
    return sum(int(shapely.get_num_coordinates(shape(feature["geometry"]))) for feature in features)


def write_geojson(features, filename):
    path = OUTPUT_DIR / filename

    path.write_text(
        json.dumps(
            {"type": "FeatureCollection", "features": features},
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(f"\nExported: {path.name}")
    print(f"  Features: {len(features):,}")
    print(f"  Coordinates: {count_coordinates(features):,}")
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
    fig, ax = plt.subplots(figsize=(20, 12), dpi=200)

    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    rng = np.random.default_rng(42)
    palette = plt.get_cmap("turbo")(np.linspace(0.05, 0.95, len(features)))
    rng.shuffle(palette)

    patches = []
    colors = []

    for index, feature in enumerate(features):
        polygons = polygon_parts(project(shape(feature["geometry"]), TO_METRIC))

        for polygon in polygons:
            patches.append(polygon_to_patch(polygon))
            colors.append(palette[index])

        point = max(polygons, key=lambda polygon: polygon.area).representative_point()

        ax.text(
            point.x,
            point.y,
            feature["properties"]["name"],
            fontsize=5 if len(features) > 50 else 9,
            ha="center",
            va="center",
            color="black",
            zorder=3,
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.75, "pad": 1.0},
        )

    ax.add_collection(
        PatchCollection(patches, facecolors=colors, edgecolors="#333333", linewidths=0.3)
    )

    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.margins(0.02)
    ax.axis("off")

    fig.suptitle(title, fontsize=22, fontweight="bold", y=0.97)
    ax.set_title(f"{len(features):,} features | OpenStreetMap (2026-12-22)", fontsize=12, pad=10)
    fig.subplots_adjust(left=0.02, right=0.98, bottom=0.02, top=0.92)

    path = PREVIEW_DIR / filename
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)

    print(f"Generated preview: {path.name}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    start = time.perf_counter()

    print_heading("KAZAKHSTAN ADMINISTRATIVE PROCESSING")

    regions = load_regions()
    districts = load_districts(regions)

    print_heading("CLIPPING TO LAND")

    clip_to_land(districts)
    fill_holes(districts)

    print_heading("NAMING DISTRICTS")

    name_districts(districts)

    print_heading("SIMPLIFYING")

    simplify(districts)

    print_heading("DISSOLVING")

    regions = dissolve(districts)

    print(f"Regions: {len(regions)}")

    print_heading("VALIDATING")

    district_features = create_features(districts, ("name", "name_kk", "region"))
    region_features = create_features(regions, ("name", "name_kk"))

    validate_features(district_features, DISTRICT_COUNT, "Districts")
    validate_features(region_features, REGION_COUNT, "Regions")

    validate_alignment(districts, regions)

    print_heading("EXPORTING")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    write_geojson(region_features, "regions.geojson")
    write_geojson(district_features, "districts.geojson")

    print_heading("PREVIEWS")

    generate_preview(region_features, "regions.png", "Kazakhstan: Regions")
    generate_preview(district_features, "districts.png", "Kazakhstan: Districts")

    print_heading("PROCESSING SUMMARY")

    print(f"Regions: {len(region_features)}")
    print(f"Districts: {len(district_features)}")
    print("Geometry: clipped to land (Caspian coast), holes filled, coverage-simplified")
    print(f"          ({SIMPLIFY_TOLERANCE} m), rounded to {COORDINATE_DECIMALS} decimals;")
    print("          regions dissolved from districts.")
    print(f"Time: {time.perf_counter() - start:.1f} s")


if __name__ == "__main__":
    main()
