"""
Clip Sweden's districts to land and assign their parent areas.

ADM1: Counties (län)
ADM2: Municipalities (kommuner)
ADM3: Districts (distrikt)

Lantmäteriet's districts extend into the sea up to the territorial border.
They are clipped to the OpenStreetMap land polygons, and islands smaller
than ISLAND_MIN_AREA are dropped. A district always keeps its largest part.

Districts are assigned to the GISCO municipality they overlap most. GISCO
is generalised at 1:1 million, so this assignment is checked against
MIN_MUNICIPALITY_ALIGNMENT, not the usual 99.99%. Counties follow from the
first two digits of the municipality code. The municipality and county
geometries are later dissolved from these districts (process/admin.py), so
the published levels nest exactly.

Inputs:
    data/raw/countries/sweden/lantmateriet/distrikt.gpkg
    data/raw/countries/sweden/osm/land-polygons-split-4326/land_polygons.shp
    data/raw/countries/sweden/gisco/ref-lau-2024-01m.geojson/
        LAU_RG_01M_2024_4326.geojson
    data/raw/countries/sweden/gisco/ref-nuts-2024-01m.geojson/
        NUTS_RG_01M_2024_4326_LEVL_3.geojson (county names check)

Outputs:
    data/intermediate/countries/sweden/admin/clipped-districts.geojson
        (EPSG:3035, coordinates on a 1 cm grid)

Usage:
    python scripts/countries/europe/sweden/process/clip-districts.py
"""

import json
import sqlite3
import sys
import time

from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import shapefile
import shapely

from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/sweden"

DISTRICTS_PATH = RAW_DIR / "lantmateriet/distrikt.gpkg"

LAND_PATH = RAW_DIR / "osm/land-polygons-split-4326/land_polygons.shp"

MUNICIPALITIES_PATH = (
    RAW_DIR / "gisco/ref-lau-2024-01m.geojson/LAU_RG_01M_2024_4326.geojson"
)

COUNTIES_PATH = (
    RAW_DIR
    / "gisco/ref-nuts-2024-01m.geojson/NUTS_RG_01M_2024_4326_LEVL_3.geojson"
)

OUTPUT_DIR = ROOT / "data/intermediate/countries/sweden/admin"

OUTPUT_PATH = OUTPUT_DIR / "clipped-districts.geojson"

PROJECTED_CRS = "EPSG:3035"

COUNTRY_CODE = "SE"

DISTRICT_COUNT = 2523
MUNICIPALITY_COUNT = 290
COUNTY_COUNT = 21

# Islands (connected land areas, across district borders) smaller than
# this are dropped, unless they are a district's largest part.
ISLAND_MIN_AREA = 10_000

# Lowest accepted share of a district's land inside its GISCO municipality.
# The lowest found is Sundbyberg (81.0%), where GISCO's 1:1 million
# generalisation cuts through the small urban municipalities.
MIN_MUNICIPALITY_ALIGNMENT = 80

# Grid size for the intermediate coordinates, in metres.
OUTPUT_GRID_SIZE = 0.01

# Margin around the district bounds when reading land polygons, in degrees.
BBOX_MARGIN = 0.1

# Official county codes (first two digits of the municipality code).
COUNTY_NAMES = {
    "01": "Stockholms län",
    "03": "Uppsala län",
    "04": "Södermanlands län",
    "05": "Östergötlands län",
    "06": "Jönköpings län",
    "07": "Kronobergs län",
    "08": "Kalmar län",
    "09": "Gotlands län",
    "10": "Blekinge län",
    "12": "Skåne län",
    "13": "Hallands län",
    "14": "Västra Götalands län",
    "17": "Värmlands län",
    "18": "Örebro län",
    "19": "Västmanlands län",
    "20": "Dalarnas län",
    "21": "Gävleborgs län",
    "22": "Västernorrlands län",
    "23": "Jämtlands län",
    "24": "Västerbottens län",
    "25": "Norrbottens län",
}

# GISCO NUTS 3 ids, used only to check the county names.
NUTS_COUNTY_CODES = {
    "SE110": "01",
    "SE121": "03",
    "SE122": "04",
    "SE123": "05",
    "SE211": "06",
    "SE212": "07",
    "SE213": "08",
    "SE214": "09",
    "SE221": "10",
    "SE224": "12",
    "SE231": "13",
    "SE232": "14",
    "SE311": "17",
    "SE124": "18",
    "SE125": "19",
    "SE312": "20",
    "SE313": "21",
    "SE321": "22",
    "SE322": "23",
    "SE331": "24",
    "SE332": "25",
}

EXPECTED_MUNICIPALITY_COUNTS = {
    "Blekinge län": 5,
    "Dalarnas län": 15,
    "Gotlands län": 1,
    "Gävleborgs län": 10,
    "Hallands län": 6,
    "Jämtlands län": 8,
    "Jönköpings län": 13,
    "Kalmar län": 12,
    "Kronobergs län": 8,
    "Norrbottens län": 14,
    "Skåne län": 33,
    "Stockholms län": 26,
    "Södermanlands län": 9,
    "Uppsala län": 8,
    "Värmlands län": 16,
    "Västerbottens län": 15,
    "Västernorrlands län": 7,
    "Västmanlands län": 10,
    "Västra Götalands län": 49,
    "Örebro län": 12,
    "Östergötlands län": 13,
}

EXPECTED_DISTRICT_COUNTS = {
    "Blekinge län": 38,
    "Dalarnas län": 53,
    "Gotlands län": 92,
    "Gävleborgs län": 61,
    "Hallands län": 99,
    "Jämtlands län": 65,
    "Jönköpings län": 128,
    "Kalmar län": 109,
    "Kronobergs län": 86,
    "Norrbottens län": 38,
    "Skåne län": 382,
    "Stockholms län": 138,
    "Södermanlands län": 70,
    "Uppsala län": 113,
    "Värmlands län": 93,
    "Västerbottens län": 44,
    "Västernorrlands län": 64,
    "Västmanlands län": 58,
    "Västra Götalands län": 567,
    "Örebro län": 61,
    "Östergötlands län": 164,
}

GPKG_ENVELOPE_SIZES = {
    0: 0,
    1: 32,
    2: 48,
    3: 48,
    4: 64,
}

GISCO_TO_METRIC = Transformer.from_crs(
    "EPSG:4326",
    PROJECTED_CRS,
    always_xy=True,
)

SWEREF_TO_METRIC = Transformer.from_crs(
    "EPSG:3006",
    PROJECTED_CRS,
    always_xy=True,
)

SWEREF_TO_WGS84 = Transformer.from_crs(
    "EPSG:3006",
    "EPSG:4326",
    always_xy=True,
)


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def parse_gpkg_geometry(blob):
    if blob[:2] != b"GP":
        raise ValueError("Not a GeoPackage geometry blob.")

    envelope = (blob[3] >> 1) & 0b111

    return shapely.from_wkb(
        blob[8 + GPKG_ENVELOPE_SIZES[envelope]:]
    )


def polygon_parts(geometry):
    return [
        part
        for part in shapely.get_parts(geometry)
        if part.geom_type == "Polygon" and not part.is_empty
    ]


def load_districts():
    connection = sqlite3.connect(
        f"file:{DISTRICTS_PATH.as_posix()}?mode=ro",
        uri=True,
    )

    try:
        rows = connection.execute(
            "SELECT distriktskod, distriktsnamn, SHAPE FROM distrikt"
        ).fetchall()

    finally:
        connection.close()

    districts = []

    for code, name, blob in rows:
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{code}: Missing district name.")

        geometry = parse_gpkg_geometry(blob)

        if (
            geometry.is_empty
            or not geometry.is_valid
            or geometry.geom_type not in ("Polygon", "MultiPolygon")
        ):
            raise ValueError(f"{code} {name}: Invalid source geometry.")

        districts.append({
            "code": str(code),
            "name": name.strip(),
            "native_geometry": geometry,
            "geometry": transform(SWEREF_TO_METRIC.transform, geometry),
        })

    if len(districts) != DISTRICT_COUNT:
        raise ValueError(
            f"Expected {DISTRICT_COUNT} districts, found {len(districts)}."
        )

    if len({district["code"] for district in districts}) != DISTRICT_COUNT:
        raise ValueError("Duplicate district codes.")

    print(f"Districts: {len(districts):,}")

    return districts


def load_municipalities():
    data = json.loads(MUNICIPALITIES_PATH.read_text(encoding="utf-8"))

    municipalities = []

    for feature in data["features"]:
        properties = feature["properties"]

        if properties["CNTR_CODE"] != COUNTRY_CODE:
            continue

        code = properties["GISCO_ID"].removeprefix(f"{COUNTRY_CODE}_")
        county_code = code[:2]

        if len(code) != 4 or not code.isdigit():
            raise ValueError(f"Unexpected municipality code: {code}")

        if county_code not in COUNTY_NAMES:
            raise ValueError(f"{code}: Unknown county code {county_code}.")

        geometry = transform(
            GISCO_TO_METRIC.transform,
            shape(feature["geometry"]),
        )

        if not geometry.is_valid:
            raise ValueError(f"{code}: Invalid municipality geometry.")

        municipalities.append({
            "code": code,
            "name": properties["LAU_NAME"].strip(),
            "county_code": county_code,
            "county": COUNTY_NAMES[county_code],
            "geometry": geometry,
        })

    if len(municipalities) != MUNICIPALITY_COUNT:
        raise ValueError(
            f"Expected {MUNICIPALITY_COUNT} municipalities, "
            f"found {len(municipalities)}."
        )

    for key in ("code", "name"):
        if len({item[key] for item in municipalities}) != MUNICIPALITY_COUNT:
            raise ValueError(f"Duplicate municipality {key}s.")

    counts = Counter(item["county"] for item in municipalities)

    if dict(counts) != EXPECTED_MUNICIPALITY_COUNTS:
        raise ValueError(f"Unexpected municipality distribution: {dict(counts)}")

    print(f"Municipalities: {len(municipalities)}")
    print(f"Counties: {len(counts)}")

    return municipalities


def check_county_names():
    data = json.loads(COUNTIES_PATH.read_text(encoding="utf-8"))

    names = {
        feature["properties"]["NUTS_ID"]: feature["properties"]["NUTS_NAME"]
        for feature in data["features"]
        if feature["properties"]["CNTR_CODE"] == COUNTRY_CODE
    }

    if set(names) != set(NUTS_COUNTY_CODES):
        raise ValueError(f"Unexpected NUTS ids: {sorted(names)}")

    for nuts_id, code in NUTS_COUNTY_CODES.items():
        if names[nuts_id] != COUNTY_NAMES[code]:
            raise ValueError(
                f"{nuts_id}: GISCO name {names[nuts_id]!r} does not match "
                f"{COUNTY_NAMES[code]!r}."
            )

    print(f"County names match GISCO NUTS: {len(names)}")


def land_bbox(districts):
    west, south, east, north = shapely.total_bounds([
        district["native_geometry"]
        for district in districts
    ])

    corners = [
        SWEREF_TO_WGS84.transform(x, y)
        for x in (west, east)
        for y in (south, north)
    ]

    return (
        min(lon for lon, _ in corners) - BBOX_MARGIN,
        min(lat for _, lat in corners) - BBOX_MARGIN,
        max(lon for lon, _ in corners) + BBOX_MARGIN,
        max(lat for _, lat in corners) + BBOX_MARGIN,
    )


def load_land(bbox):
    west, south, east, north = bbox

    reader = shapefile.Reader(str(LAND_PATH))

    pieces = []

    try:
        for land_shape in reader.iterShapes(bbox=bbox):
            shape_west, shape_south, shape_east, shape_north = land_shape.bbox

            if (
                shape_east < west
                or shape_west > east
                or shape_north < south
                or shape_south > north
            ):
                continue

            piece = transform(
                GISCO_TO_METRIC.transform,
                shape(land_shape.__geo_interface__),
            )

            if not piece.is_valid:
                raise ValueError("Invalid land polygon.")

            pieces.append(piece)

    finally:
        reader.close()

    print(f"Land polygons read: {len(pieces):,}")

    return pieces


def merge_land(pieces):
    """
    Merge the split land polygons into seamless, non-overlapping polygons.

    The split polygons overlap slightly at the grid seams. Clipping each
    district against its own overlapping pieces puts seam vertices on one
    side of a shared border but not the other, which breaks the coverage.
    """

    start = time.perf_counter()

    land = polygon_parts(
        shapely.union_all(np.array(pieces, dtype=object))
    )

    print(f"Merged land polygons: {len(land):,}")
    print(f"Merge time: {time.perf_counter() - start:.2f} seconds")

    return land


def clip_to_land(districts, land):
    tree = STRtree(land)

    # The mainland polygon has millions of coordinates, so prepare it once
    # instead of rebuilding its index for every containment test.
    shapely.prepare(np.array(land, dtype=object))

    inland = 0

    for district in districts:
        geometry = district["geometry"]

        candidates = [
            land[int(index)]
            for index in tree.query(geometry, predicate="intersects")
        ]

        if not candidates:
            raise ValueError(f"{district['name']}: No land found.")

        # Districts entirely on land keep their original geometry, so
        # inland borders are never re-noded.
        if any(
            shapely.contains_properly(candidate, geometry)
            for candidate in candidates
        ):
            district["land"] = shapely.MultiPolygon(polygon_parts(geometry))
            inland += 1
            continue

        # The merged land polygons are disjoint, so the clipped pieces can
        # be collected without another union.
        parts = [
            part
            for candidate in candidates
            for part in polygon_parts(
                shapely.intersection(geometry, candidate)
            )
        ]

        if not parts:
            raise ValueError(f"{district['name']}: No land after clipping.")

        district["land"] = shapely.MultiPolygon(parts)

    district_area = sum(item["geometry"].area for item in districts)
    land_area = sum(item["land"].area for item in districts)

    print(f"Districts entirely on land: {inland:,}")
    print(f"Districts clipped: {len(districts) - inland:,}")
    print(f"District area: {district_area / 1_000_000:,.3f} km²")
    print(f"Land area: {land_area / 1_000_000:,.3f} km²")
    print(f"Sea area removed: {(district_area - land_area) / 1_000_000:,.3f} km²")


def validate_coverage(geometries, label):
    valid = bool(
        shapely.coverage_is_valid(np.array(geometries, dtype=object))
    )

    print(f"{label} coverage valid: {valid}")

    if not valid:
        raise ValueError(f"{label} coverage is invalid.")


def drop_small_islands(districts):
    parts = []

    for index, district in enumerate(districts):
        district_parts = polygon_parts(district["land"])

        largest = max(range(len(district_parts)), key=lambda i: district_parts[i].area)

        parts.extend(
            (index, part, position == largest)
            for position, part in enumerate(district_parts)
        )

    print(f"Land parts before: {len(parts):,}")

    # Islands are measured across district borders, so an island shared
    # by two districts is kept or dropped as a whole.
    islands = polygon_parts(
        shapely.coverage_union_all(
            np.array([part for _, part, _ in parts], dtype=object)
        )
    )

    island_areas = np.array([island.area for island in islands])

    small_islands = [
        island
        for island, area in zip(islands, island_areas)
        if area < ISLAND_MIN_AREA
    ]

    print(f"Islands: {len(islands):,}")
    print(f"Islands below {ISLAND_MIN_AREA:,} m²: {len(small_islands):,}")

    tree = STRtree(small_islands)

    kept = defaultdict(list)

    dropped = 0
    dropped_area = 0
    preserved = []

    for index, part, is_largest in parts:
        in_small_island = len(
            tree.query(part.representative_point(), predicate="within")
        ) > 0

        if in_small_island and not is_largest:
            dropped += 1
            dropped_area += part.area
            continue

        if in_small_island:
            preserved.append(districts[index]["name"])

        kept[index].append(part)

    for index, district in enumerate(districts):
        district["land"] = shapely.MultiPolygon(kept[index])

    print(f"Land parts dropped: {dropped:,}")
    print(f"Land area dropped: {dropped_area / 1_000_000:,.3f} km²")
    print(f"Land parts after: {len(parts) - dropped:,}")
    print(f"Small islands kept as a district's largest part: {len(preserved)}")

    for name in preserved:
        print(f"  {name}")

    return dropped, dropped_area


def assign_municipalities(districts, municipalities):
    tree = STRtree([item["geometry"] for item in municipalities])

    alignments = []

    for district in districts:
        geometry = district["geometry"]

        overlaps = sorted(
            (
                (geometry.intersection(municipalities[int(index)]["geometry"]).area,
                 municipalities[int(index)])
                for index in tree.query(geometry, predicate="intersects")
            ),
            key=lambda item: item[0],
            reverse=True,
        )

        inside = sum(area for area, _ in overlaps)

        if inside <= 0:
            raise ValueError(f"{district['name']}: No municipality found.")

        area, municipality = overlaps[0]

        alignment = area / inside * 100

        if alignment < MIN_MUNICIPALITY_ALIGNMENT:
            raise ValueError(
                f"{district['name']}: Municipality alignment "
                f"{alignment:.2f}% is below {MIN_MUNICIPALITY_ALIGNMENT}%."
            )

        district["municipality_code"] = municipality["code"]
        district["municipality"] = municipality["name"]
        district["county_code"] = municipality["county_code"]
        district["county"] = municipality["county"]
        district["alignment"] = alignment

        alignments.append(alignment)

    values = np.array(alignments)

    print(f"Mean municipality alignment: {values.mean():.4f}%")
    print(f"Minimum municipality alignment: {values.min():.4f}%")
    print(f"Below 95%: {int(np.sum(values < 95))}")

    print("\nLowest alignments:")

    for district in sorted(districts, key=lambda item: item["alignment"])[:10]:
        print(
            f"  {district['name']} -> {district['municipality']}: "
            f"{district['alignment']:.4f}%"
        )

    without_districts = {
        item["code"] for item in municipalities
    } - {
        district["municipality_code"] for district in districts
    }

    if without_districts:
        raise ValueError(
            f"Municipalities without districts: {sorted(without_districts)}"
        )

    counts = Counter(district["county"] for district in districts)

    print("\nDistricts by county:")

    for county, count in sorted(counts.items()):
        print(f"  {county}: {count}")

    if dict(counts) != EXPECTED_DISTRICT_COUNTS:
        raise ValueError(f"Unexpected district distribution: {dict(counts)}")


def write_output(districts):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    features = []

    for district in sorted(districts, key=lambda item: item["code"]):
        geometry = shapely.set_precision(district["land"], OUTPUT_GRID_SIZE)

        parts = polygon_parts(geometry)

        if not parts:
            raise ValueError(f"{district['name']}: Empty after precision.")

        district["output"] = shapely.MultiPolygon(parts)

        features.append({
            "type": "Feature",
            "id": district["code"],
            "properties": {
                "code": district["code"],
                "name": district["name"],
                "municipality_code": district["municipality_code"],
                "municipality": district["municipality"],
                "county_code": district["county_code"],
                "county": district["county"],
                "municipality_alignment": round(district["alignment"], 6),
            },
            "geometry": json.loads(shapely.to_geojson(district["output"])),
        })

    validate_coverage(
        [district["output"] for district in districts],
        "Output district",
    )

    OUTPUT_PATH.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "crs": {
                    "type": "name",
                    "properties": {"name": PROJECTED_CRS},
                },
                "features": features,
            },
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    coordinates = sum(
        int(shapely.get_num_coordinates(district["output"]))
        for district in districts
    )

    print(f"\nExported: {OUTPUT_PATH.name}")
    print(f"  Features: {len(features):,}")
    print(f"  Coordinates: {coordinates:,}")
    print(f"  File size: {OUTPUT_PATH.stat().st_size / 1_000_000:.2f} MB")

    return coordinates


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    start = time.perf_counter()

    print_heading("SWEDEN DISTRICT CLIPPING")

    print("\nLoading sources...")

    districts = load_districts()
    municipalities = load_municipalities()

    check_county_names()

    print_heading("CLIPPING TO LAND")

    land = merge_land(load_land(land_bbox(districts)))

    clip_to_land(districts, land)

    validate_coverage(
        [district["land"] for district in districts],
        "Clipped district",
    )

    print_heading("DROPPING SMALL ISLANDS")

    dropped, dropped_area = drop_small_islands(districts)

    print_heading("ASSIGNING MUNICIPALITIES")

    assign_municipalities(districts, municipalities)

    print_heading("EXPORTING")

    coordinates = write_output(districts)

    print_heading("PROCESSING SUMMARY")

    print(f"Districts: {len(districts):,}")
    print(f"Municipalities: {MUNICIPALITY_COUNT}")
    print(f"Counties: {COUNTY_COUNT}")
    print("Geometry modifications: Clipped to OSM land polygons")
    print(
        f"Islands dropped: {dropped:,} parts below {ISLAND_MIN_AREA:,} m² "
        f"({dropped_area / 1_000_000:,.3f} km²)"
    )
    print(f"Coordinate precision: {OUTPUT_GRID_SIZE} m grid in {PROJECTED_CRS}")
    print(f"Coordinates: {coordinates:,}")
    print(f"Processing time: {time.perf_counter() - start:.2f} seconds")

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()
