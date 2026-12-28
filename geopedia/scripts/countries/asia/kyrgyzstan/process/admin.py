"""
Process Kyrgyzstan's administrative boundaries.

ADM1: Regions (облустар) and the cities of Bishkek and Osh, dissolved
      from districts
ADM2: Districts (райондор), cities of regional significance, the 4
      districts of Bishkek, and Osh city

The input is OpenStreetMap, extracted by extract-osm-admin.py. The OSM
admin_level 6 units form an exact coverage of the country apart from
one overlap and three kinds of hole:

    - Kyzyl-Kyya city lies inside the Kadamjay District polygon, which
      has no hole for it. The city is cut out of the district, as cities
      of regional significance are not part of districts.

    - Osh city has no districts, so its admin_level 4 polygon is added as
      one unit.
    - Bishkek's 4 districts cover only part of the city. Each uncovered
      area goes to the Bishkek district sharing the longest border with
      it. Detached parts of the city, such as Manas Airport, go to the
      nearest Bishkek district. Slivers smaller than 1 km2 elsewhere go to the neighbour in the
      same region sharing the longest border.
    - Lake Issyk-Kul belongs to no district, and the Uzbek and Tajik
      enclaves in Batken Region (Sokh, Vorukh, Shakhimardan) are not
      Kyrgyz. Both are left out of both levels.

Every unit is placed in the admin_level 4 unit holding most of it, and
regions are dissolved from the districts, so both levels share exactly
the same borders.

Every feature has an English and a Kyrgyz name. Labels leave out the unit
type ("Аксы району" -> Аксы / Aksy, "Каракол шаары" -> Каракол / Karakol).
English names are a plain A-Z transliteration of the Kyrgyz name (see
romanization.py). Jalal-Abad city was renamed Manas in 2025; its region
keeps the name Jalal-Abad.

A city and a district with the same name get "(City)" / "(District)", in
Kyrgyz "(шаар)" / "(район)": "Naryn (City)", "Manas (District)".

Geometry is simplified as a coverage in an equal-area projection, so
shared borders stay shared, and coordinates are rounded to 5 decimals.

Inputs:
    data/intermediate/countries/kyrgyzstan/admin/osm-admin-level-4.geojson
    data/intermediate/countries/kyrgyzstan/admin/osm-admin-level-6.geojson

Outputs:
    public/data/countries/kyrgyzstan/geojson/regions.geojson
    public/data/countries/kyrgyzstan/geojson/districts.geojson

    data/intermediate/countries/kyrgyzstan/admin/previews/
        regions.png
        districts.png

Usage:
    python scripts/countries/asia/kyrgyzstan/process/admin.py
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

ADMIN_DIR = ROOT / "data/intermediate/countries/kyrgyzstan/admin"

REGIONS_PATH = ADMIN_DIR / "osm-admin-level-4.geojson"
UNITS_PATH = ADMIN_DIR / "osm-admin-level-6.geojson"

OUTPUT_DIR = ROOT / "public/data/countries/kyrgyzstan/geojson"
PREVIEW_DIR = ADMIN_DIR / "previews"

REGION_COUNT = 9
DISTRICT_COUNT = 58

# ISO 3166-2 code -> (English, Kyrgyz label). Osh Region keeps its type
# word to tell it apart from Osh city.
REGIONS = {
    "KG-B": ("Batken", "Баткен"),
    "KG-C": ("Chuy", "Чүй"),
    "KG-GB": ("Bishkek", "Бишкек"),
    "KG-GO": ("Osh", "Ош"),
    "KG-J": ("Jalal-Abad", "Жалал-Абад"),
    "KG-N": ("Naryn", "Нарын"),
    "KG-O": ("Osh Region", "Ош облусу"),
    "KG-T": ("Talas", "Талас"),
    "KG-Y": ("Ysyk-Kol", "Ысык-Көл"),
}

# Level-4 units without level-6 units, added to the districts as one unit.
UNDIVIDED_REGIONS = {"KG-GO"}

# Units per region, from the OSM data (2026-12-27).
EXPECTED_DISTRICTS_PER_REGION = {
    "Batken": 6, "Bishkek": 4, "Chuy": 9, "Jalal-Abad": 13, "Naryn": 6,
    "Osh": 1, "Osh Region": 7, "Talas": 5, "Ysyk-Kol": 7,
}

# A level-6 unit belongs to Kyrgyzstan when this much of it lies inside
# the national outline, and must lie this much inside one region.
MIN_INSIDE_SHARE = 0.5
MIN_REGION_SHARE = 0.99

# Holes in Bishkek, and slivers smaller than this, go to a neighbour.
MAX_SLIVER_AREA = 1e6
EXPECTED_FILLED_HOLES = 8
# Lake Issyk-Kul and the enclaves of Sokh, Vorukh and Shakhimardan.
EXPECTED_KEPT_HOLES = 4

# Units drawn over other units: OSM name -> names cut out of it.
OVERLAP_FIXES = {
    "Кадамжай району": ["Кызыл-Кыя шаары"],
}

# OSM names without a type word -> kind.
KIND_OVERRIDES = {
    "Балыкчы": "city",
    "Баткен": "city",
    "Манас": "city",
}

CITY_DISTRICT_TAGS = {
    "city": ("шаар", "City"),
    "district": ("район", "District"),
}

EXPECTED_CITY_DISTRICT_PAIRS = 4

# Simplification tolerance in metres, and output coordinate precision.
SIMPLIFY_TOLERANCE = 100
COORDINATE_DECIMALS = 5
COORDINATE_PRECISION = 10 ** -COORDINATE_DECIMALS

MIN_ALIGNMENT = 99.99

EQUAL_AREA = "+proj=aea +lat_1=40 +lat_2=43 +lon_0=74.5 +datum=WGS84 +units=m"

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


def native_name(properties):
    return properties.get("name:ky") or properties["name"]


def load_regions():
    regions = [
        feature
        for feature in load_features(REGIONS_PATH)
        if str(feature["properties"].get("ISO3166-2", "")).startswith("KG-")
    ]

    codes = {feature["properties"]["ISO3166-2"] for feature in regions}

    if codes != set(REGIONS) or len(regions) != REGION_COUNT:
        raise ValueError(
            f"Region table mismatch. Missing: {set(REGIONS) - codes}; "
            f"unknown: {codes - set(REGIONS)}"
        )

    print(f"Regions: {len(regions)}")

    return [
        {
            "code": feature["properties"]["ISO3166-2"],
            "osm_name": native_name(feature["properties"]),
            "geometry": shape(feature["geometry"]),
            "metric": project(shape(feature["geometry"]), TO_METRIC),
        }
        for feature in regions
    ]


def load_districts(regions):
    country = shapely.union_all([region["geometry"] for region in regions])
    tree = shapely.STRtree([region["metric"] for region in regions])

    districts = []
    outside = []

    for feature in load_features(UNITS_PATH):
        geometry = shape(feature["geometry"])

        if geometry.intersection(country).area / geometry.area < MIN_INSIDE_SHARE:
            outside.append(feature["properties"].get("name"))
            continue

        name = native_name(feature["properties"])
        metric = project(geometry, TO_METRIC)

        share, index = max(
            (regions[index]["metric"].intersection(metric).area / metric.area, index)
            for index in tree.query(metric)
        )

        if share < MIN_REGION_SHARE:
            raise ValueError(f"{name}: only {share:.2%} inside {regions[index]['code']}.")

        districts.append({
            "osm_name": name,
            "code": regions[index]["code"],
            "geometry": geometry,
        })

    print(f"Level-6 units of neighbouring countries left out: {len(outside)}")

    for region in regions:
        if region["code"] in UNDIVIDED_REGIONS:
            districts.append({
                "osm_name": region["osm_name"],
                "code": region["code"],
                "geometry": region["geometry"],
            })
            print(f"Added undivided region as a unit: {region['osm_name']}")

    if len(districts) != DISTRICT_COUNT:
        raise ValueError(f"Expected {DISTRICT_COUNT} units, found {len(districts)}.")

    counts = Counter(REGIONS[district["code"]][0] for district in districts)

    if dict(counts) != EXPECTED_DISTRICTS_PER_REGION:
        raise ValueError(f"Unexpected districts per region: {dict(sorted(counts.items()))}")

    print(f"Districts: {len(districts)} in {len(counts)} regions")

    return districts


def fix_overlaps(districts):
    by_name = {district["osm_name"]: district for district in districts}

    for name, inner_names in OVERLAP_FIXES.items():
        district = by_name[name]
        inner = shapely.union_all([by_name[inner_name]["geometry"] for inner_name in inner_names])

        overlap = project(district["geometry"].intersection(inner), TO_METRIC).area

        if overlap <= 0:
            raise ValueError(f"{name}: no overlap with {inner_names}.")

        district["geometry"] = as_polygonal(polygon_parts(district["geometry"].difference(inner)))

        print(f"  Cut {', '.join(inner_names)} out of {name}: {overlap / 1e6:,.2f} km2")


def fill_holes(districts, regions):
    bishkek = next(region["geometry"] for region in regions if region["code"] == "KG-GB")
    coverage = shapely.union_all([district["geometry"] for district in districts])

    holes = [
        shapely.Polygon(ring)
        for polygon in polygon_parts(coverage)
        for ring in polygon.interiors
    ]

    filled = 0
    kept = []

    for hole in holes:
        area = project(hole, TO_METRIC).area

        if area >= MAX_SLIVER_AREA and not bishkek.contains(hole.representative_point()):
            kept.append(hole)
            print(f"  Kept hole: {area / 1e6:,.1f} km2 at {hole.representative_point()}")
            continue

        # Only districts of the region holding the hole: Bishkek's gaps
        # border Chuy districts for longer than Bishkek ones.
        point = hole.representative_point()
        code = next(region["code"] for region in regions if region["geometry"].contains(point))

        border = [
            (district["geometry"].boundary.intersection(hole.boundary).length, index)
            for index, district in enumerate(districts)
            if district["code"] == code and district["geometry"].intersects(hole)
        ]

        if border:
            _, index = max(border)
        else:
            # A detached part of the region (Manas Airport belongs to
            # Bishkek) goes to the nearest district of the region.
            _, index = min(
                (district["geometry"].distance(hole), index)
                for index, district in enumerate(districts)
                if district["code"] == code
            )

        district = districts[index]

        district["geometry"] = as_polygonal(
            polygon_parts(shapely.union_all([district["geometry"], hole]))
        )
        filled += 1

        print(f"  {area / 1e6:,.3f} km2 -> {district['osm_name']}")

    print(f"Holes filled: {filled}, kept: {len(kept)}")

    if filled != EXPECTED_FILLED_HOLES or len(kept) != EXPECTED_KEPT_HOLES:
        raise ValueError(
            f"Expected {EXPECTED_FILLED_HOLES} filled and {EXPECTED_KEPT_HOLES} kept holes, "
            f"found {filled} and {len(kept)}."
        )

    geometries = [district["geometry"] for district in districts]

    if not shapely.coverage_is_valid(geometries):
        raise ValueError("Units do not form a valid coverage.")

    print("Coverage valid: True")


def name_districts(districts):
    used_overrides = set()

    for district in districts:
        osm_name = district["osm_name"]
        place, kind = split_unit(osm_name)

        if district["code"] in UNDIVIDED_REGIONS:
            kind = "city"
        elif kind is None:
            if osm_name not in KIND_OVERRIDES:
                raise ValueError(f"No unit type in name: {osm_name}")

            kind = KIND_OVERRIDES[osm_name]
            used_overrides.add(osm_name)

        if kind not in CITY_DISTRICT_TAGS:
            raise ValueError(f"{osm_name}: unexpected unit type {kind}.")

        district["base_ky"] = place
        district["base_en"] = romanize_place(place)
        district["kind"] = kind
        district["region"], district["region_ky"] = REGIONS[district["code"]]

    if used_overrides != set(KIND_OVERRIDES):
        raise ValueError(f"Kind overrides not applied: {set(KIND_OVERRIDES) - used_overrides}")

    groups = defaultdict(list)

    for district in districts:
        groups[district["base_ky"]].append(district)

    pairs = 0

    for members in groups.values():
        if len(members) == 1:
            continue

        if sorted(member["kind"] for member in members) != ["city", "district"]:
            raise ValueError(f"Unexpected repeated name: {[m['osm_name'] for m in members]}")

        pairs += 1

        for member in members:
            kyrgyz, english = CITY_DISTRICT_TAGS[member["kind"]]

            member["base_ky"] += f" ({kyrgyz})"
            member["base_en"] += f" ({english})"

        print(f"  City / district pair: {members[0]['base_en']}, {members[1]['base_en']}")

    if pairs != EXPECTED_CITY_DISTRICT_PAIRS:
        raise ValueError(
            f"Expected {EXPECTED_CITY_DISTRICT_PAIRS} city/district pairs, found {pairs}."
        )

    for district in districts:
        district["name"] = district["base_en"]
        district["name_ky"] = district["base_ky"]

    for key in ("name", "name_ky"):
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
        groups[district["region"]].append(district)

    regions = []

    for name, members in groups.items():
        geometry = shapely.union_all(
            [member["geometry"] for member in members],
            grid_size=COORDINATE_PRECISION,
        )

        regions.append({
            "name": name,
            "name_ky": members[0]["region_ky"],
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

    for key in ("name", "name_ky"):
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
            fontsize=7 if len(features) > 50 else 10,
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
    ax.set_title(f"{len(features):,} features | OpenStreetMap (2026-12-27)", fontsize=12, pad=10)
    fig.subplots_adjust(left=0.02, right=0.98, bottom=0.02, top=0.92)

    path = PREVIEW_DIR / filename
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)

    print(f"Generated preview: {path.name}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    start = time.perf_counter()

    print_heading("KYRGYZSTAN ADMINISTRATIVE PROCESSING")

    regions = load_regions()
    districts = load_districts(regions)

    print_heading("FIXING OVERLAPS AND HOLES")

    fix_overlaps(districts)
    fill_holes(districts, regions)

    print_heading("NAMING DISTRICTS")

    name_districts(districts)

    print_heading("SIMPLIFYING")

    simplify(districts)

    print_heading("DISSOLVING")

    regions = dissolve(districts)

    print(f"Regions: {len(regions)}")

    print_heading("VALIDATING")

    district_features = create_features(districts, ("name", "name_ky", "region"))
    region_features = create_features(regions, ("name", "name_ky"))

    validate_features(district_features, DISTRICT_COUNT, "Districts")
    validate_features(region_features, REGION_COUNT, "Regions")

    validate_alignment(districts, regions)

    print_heading("EXPORTING")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    write_geojson(region_features, "regions.geojson")
    write_geojson(district_features, "districts.geojson")

    print_heading("PREVIEWS")

    generate_preview(region_features, "regions.png", "Kyrgyzstan: Regions")
    generate_preview(district_features, "districts.png", "Kyrgyzstan: Districts")

    print_heading("PROCESSING SUMMARY")

    print(f"Regions: {len(region_features)}")
    print(f"Districts: {len(district_features)}")
    print("Geometry: Osh city added as a unit, Bishkek gaps and slivers filled,")
    print("          Lake Issyk-Kul and the Batken enclaves left out,")
    print(f"          coverage-simplified ({SIMPLIFY_TOLERANCE} m),")
    print(f"          rounded to {COORDINATE_DECIMALS} decimals; regions dissolved from districts.")
    print(f"Time: {time.perf_counter() - start:.1f} s")


if __name__ == "__main__":
    main()
