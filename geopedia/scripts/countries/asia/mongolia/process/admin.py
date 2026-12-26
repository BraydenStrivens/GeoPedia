"""
Process Mongolia's administrative boundaries.

ADM1: Provinces (аймгууд) and the capital Ulaanbaatar, dissolved from
      districts
ADM2: Sums (сумд) and the 9 districts (дүүргүүд) of Ulaanbaatar

The input is OpenStreetMap, extracted by extract-osm-admin.py. The OSM
admin_level 6 units already form an exact coverage of the country with no
holes, so they are used directly:

    - Each unit is placed in the admin_level 4 unit holding most of it.
    - Provinces are dissolved from the districts, so both levels share
      exactly the same borders.

Every feature has an English and a Mongolian name. Labels leave out the
unit type ("Даланзадгад сум" -> Даланзадгад / Dalanzadgad). English names
are a plain A-Z transliteration of the Mongolian Cyrillic name (see
romanization.py), matching English Wikipedia and the GeoGuessr map.

Native names come from OSM's name:mn. Where it is missing or wrong, the
Cyrillic part of OSM's name is used (see NATIVE_NAME_OVERRIDES).

District names used more than once get their province:
"Bulgan (Arkhangai)" / "Булган (Архангай)".

Geometry is simplified as a coverage in an equal-area projection, so
shared borders stay shared, and coordinates are rounded to 5 decimals.

Inputs:
    data/intermediate/countries/mongolia/admin/osm-admin-level-4.geojson
    data/intermediate/countries/mongolia/admin/osm-admin-level-6.geojson

Outputs:
    public/data/countries/mongolia/geojson/provinces.geojson
    public/data/countries/mongolia/geojson/districts.geojson

    data/intermediate/countries/mongolia/admin/previews/
        provinces.png
        districts.png

Usage:
    python scripts/countries/asia/mongolia/process/admin.py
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

ADMIN_DIR = ROOT / "data/intermediate/countries/mongolia/admin"

PROVINCES_PATH = ADMIN_DIR / "osm-admin-level-4.geojson"
UNITS_PATH = ADMIN_DIR / "osm-admin-level-6.geojson"

OUTPUT_DIR = ROOT / "public/data/countries/mongolia/geojson"
PREVIEW_DIR = ADMIN_DIR / "previews"

PROVINCE_COUNT = 22
DISTRICT_COUNT = 340

# A unit must lie this much inside one province.
MIN_PROVINCE_SHARE = 0.99

# Simplification tolerance in metres, and output coordinate precision.
SIMPLIFY_TOLERANCE = 150
COORDINATE_DECIMALS = 5
COORDINATE_PRECISION = 10 ** -COORDINATE_DECIMALS

MIN_ALIGNMENT = 99.99

# Units per province, from the OSM data (2026-12-23). Bayan-Olgii has 14:
# Tsagaannuur, once a village of Nogoonnuur, is its own sum.
EXPECTED_DISTRICTS_PER_PROVINCE = {
    "Arkhangai": 19, "Bayan-Olgii": 14, "Bayankhongor": 20, "Bulgan": 16,
    "Darkhan-Uul": 4, "Dornod": 14, "Dornogovi": 14, "Dundgovi": 15,
    "Govi-Altai": 18, "Govisumber": 3, "Khentii": 18, "Khovd": 17,
    "Khovsgol": 23, "Omnogovi": 15, "Orkhon": 2, "Ovorkhangai": 19,
    "Selenge": 17, "Sukhbaatar": 13, "Tov": 27, "Ulaanbaatar": 9,
    "Uvs": 19, "Zavkhan": 24,
}

# OSM relation id -> Mongolian name, where name:mn is missing or wrong.
NATIVE_NAME_OVERRIDES = {
    # name:mn says "Хангай сум" (another sum in Arkhangai); name, name:en
    # and Wikidata (Q2089868) all say Khairkhan.
    7302541: "Хайрхан сум",
    # Baganuur district of Ulaanbaatar has no name:mn.
    14669140: "Багануур дүүрэг",
}

# Units of each kind: sums carry "сум", Ulaanbaatar's districts "дүүрэг".
# Some sums have no type word in name:mn.
EXPECTED_UNIT_KINDS = {"sum": 322, "district": 8, None: 10}

EXPECTED_DISAMBIGUATED = 109

EQUAL_AREA = "+proj=aea +lat_1=43 +lat_2=50 +lon_0=104 +datum=WGS84 +units=m"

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


def load_provinces():
    features = [
        feature
        for feature in load_features(PROVINCES_PATH)
        if str(feature["properties"].get("ISO3166-2", "")).startswith("MN-")
    ]

    if len(features) != PROVINCE_COUNT:
        raise ValueError(f"Expected {PROVINCE_COUNT} provinces, found {len(features)}.")

    provinces = []

    for feature in features:
        native = feature["properties"]["name:mn"]

        provinces.append({
            "name": romanize_place(native),
            "name_mn": native,
            "geometry": project(shape(feature["geometry"]), TO_METRIC),
        })

    print(f"Provinces: {len(provinces)}")

    return provinces


def load_districts(provinces):
    features = load_features(UNITS_PATH)

    if len(features) != DISTRICT_COUNT:
        raise ValueError(f"Expected {DISTRICT_COUNT} units, found {len(features)}.")

    tree = shapely.STRtree([province["geometry"] for province in provinces])
    districts = []
    used_overrides = set()

    for feature in features:
        properties = feature["properties"]
        osm_id = properties["osm_id"]

        if osm_id in NATIVE_NAME_OVERRIDES:
            native = NATIVE_NAME_OVERRIDES[osm_id]
            used_overrides.add(osm_id)
        elif properties.get("name:mn"):
            native = properties["name:mn"]
        else:
            raise ValueError(f"{properties['name']}: No name:mn and no override.")

        geometry = shape(feature["geometry"])
        metric = project(geometry, TO_METRIC)

        share, index = max(
            (provinces[index]["geometry"].intersection(metric).area / metric.area, index)
            for index in tree.query(metric)
        )

        if share < MIN_PROVINCE_SHARE:
            raise ValueError(f"{native}: only {share:.2%} inside {provinces[index]['name']}.")

        districts.append({
            "osm_id": osm_id,
            "osm_name": native,
            "province": provinces[index]["name"],
            "province_mn": provinces[index]["name_mn"],
            "geometry": geometry,
        })

    if used_overrides != set(NATIVE_NAME_OVERRIDES):
        raise ValueError(
            f"Native name overrides not applied: {set(NATIVE_NAME_OVERRIDES) - used_overrides}"
        )

    counts = Counter(district["province"] for district in districts)

    if dict(counts) != EXPECTED_DISTRICTS_PER_PROVINCE:
        raise ValueError(f"Unexpected districts per province: {dict(sorted(counts.items()))}")

    geometries = [district["geometry"] for district in districts]

    if not shapely.coverage_is_valid(geometries):
        raise ValueError("Units do not form a valid coverage.")

    holes = [
        ring
        for polygon in polygon_parts(shapely.union_all(geometries))
        for ring in polygon.interiors
    ]

    if holes:
        raise ValueError(f"Coverage has {len(holes)} holes.")

    print(f"Districts: {len(districts)} in {len(counts)} provinces")
    print("Coverage valid, no holes: True")

    return districts


def name_districts(districts):
    kinds = Counter()

    for district in districts:
        place, kind = split_unit(district["osm_name"])
        kinds[kind] += 1

        district["base_mn"] = place
        district["base_en"] = romanize_place(place)

    print(f"Type words: {dict(kinds)}")

    if dict(kinds) != EXPECTED_UNIT_KINDS:
        raise ValueError(f"Unexpected unit kinds: {dict(kinds)}")

    english_counts = Counter(district["base_en"] for district in districts)
    native_counts = Counter(district["base_mn"] for district in districts)

    disambiguated = []

    for district in districts:
        if english_counts[district["base_en"]] > 1 or native_counts[district["base_mn"]] > 1:
            district["name"] = f"{district['base_en']} ({district['province']})"
            district["name_mn"] = f"{district['base_mn']} ({district['province_mn']})"
            disambiguated.append(district["name"])
        else:
            district["name"] = district["base_en"]
            district["name_mn"] = district["base_mn"]

    print(f"Districts given their province: {len(disambiguated)}")

    for name in sorted(disambiguated, key=str.casefold):
        print(f"  {name}")

    if len(disambiguated) != EXPECTED_DISAMBIGUATED:
        raise ValueError(
            f"Expected {EXPECTED_DISAMBIGUATED} disambiguated names, found {len(disambiguated)}."
        )

    for key in ("name", "name_mn"):
        duplicates = [
            name
            for name, count in Counter(district[key] for district in districts).items()
            if count > 1
        ]

        if duplicates:
            raise ValueError(f"Duplicate district {key}: {duplicates}")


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
            repaired.append(district["name"])

        parts = polygon_parts(output)

        if not parts:
            raise ValueError(f"{district['name']}: Lost in simplification.")

        district["geometry"] = as_polygonal(parts)

    print(f"Simplified with {SIMPLIFY_TOLERANCE} m tolerance, rounded to {COORDINATE_DECIMALS} decimals")
    print(f"Repaired after rounding: {len(repaired)} {repaired}")


def dissolve(districts):
    groups = defaultdict(list)

    for district in districts:
        groups[district["province"]].append(district)

    provinces = []

    for name, members in groups.items():
        geometry = shapely.union_all(
            [member["geometry"] for member in members],
            grid_size=COORDINATE_PRECISION,
        )

        provinces.append({
            "name": name,
            "name_mn": members[0]["province_mn"],
            "geometry": as_polygonal(polygon_parts(geometry)),
        })

    return provinces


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

    for key in ("name", "name_mn"):
        names = [feature["properties"][key] for feature in features]

        if len(set(names)) != expected_count:
            raise ValueError(f"{label}: Duplicate {key}.")

        for name in names:
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"{label}: Missing or invalid {key}.")

    for feature in features:
        name = feature["properties"]["name"]

        if not name.isascii():
            raise ValueError(f"{label}: Non-ASCII English name: {name}")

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


def validate_alignment(districts, provinces):
    provinces_by_name = {
        # Reprojecting can make tiny rings self-intersect, so the projected
        # copies are repaired before measuring.
        province["name"]: shapely.make_valid(project(province["geometry"], TO_METRIC))
        for province in provinces
    }

    worst = (None, 100.0)

    for district in districts:
        geometry = shapely.make_valid(project(district["geometry"], TO_METRIC))
        share = (
            geometry.intersection(provinces_by_name[district["province"]]).area
            / geometry.area
            * 100
        )

        if share < worst[1]:
            worst = (district["name"], share)

    print(f"Districts in provinces minimum alignment: {worst[1]:.6f}% ({worst[0]})")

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
    ax.set_title(f"{len(features):,} features | OpenStreetMap (2026-12-23)", fontsize=12, pad=10)
    fig.subplots_adjust(left=0.02, right=0.98, bottom=0.02, top=0.92)

    path = PREVIEW_DIR / filename
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)

    print(f"Generated preview: {path.name}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    start = time.perf_counter()

    print_heading("MONGOLIA ADMINISTRATIVE PROCESSING")

    provinces = load_provinces()
    districts = load_districts(provinces)

    print_heading("NAMING DISTRICTS")

    name_districts(districts)

    print_heading("SIMPLIFYING")

    simplify(districts)

    print_heading("DISSOLVING")

    provinces = dissolve(districts)

    print(f"Provinces: {len(provinces)}")

    print_heading("VALIDATING")

    district_features = create_features(districts, ("name", "name_mn", "province"))
    province_features = create_features(provinces, ("name", "name_mn"))

    validate_features(district_features, DISTRICT_COUNT, "Districts")
    validate_features(province_features, PROVINCE_COUNT, "Provinces")

    validate_alignment(districts, provinces)

    print_heading("EXPORTING")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    write_geojson(province_features, "provinces.geojson")
    write_geojson(district_features, "districts.geojson")

    print_heading("PREVIEWS")

    generate_preview(province_features, "provinces.png", "Mongolia: Provinces")
    generate_preview(district_features, "districts.png", "Mongolia: Districts")

    print_heading("PROCESSING SUMMARY")

    print(f"Provinces: {len(province_features)}")
    print(f"Districts: {len(district_features)}")
    print(f"Geometry: coverage-simplified ({SIMPLIFY_TOLERANCE} m), rounded to")
    print(f"          {COORDINATE_DECIMALS} decimals; provinces dissolved from districts.")
    print(f"Time: {time.perf_counter() - start:.1f} s")


if __name__ == "__main__":
    main()
