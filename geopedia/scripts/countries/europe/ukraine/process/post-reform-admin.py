"""
Process Ukraine's current administrative boundaries (since the July 2020
reform).

ADM1: Oblasts (області), the Autonomous Republic of Crimea, and the
      cities of Kyiv and Sevastopol
ADM2: Raions (райони) created by the 2020 reform, plus Kyiv and Sevastopol
ADM3: Hromadas (територіальні громади), plus Kyiv

The input is OpenStreetMap, extracted by extract-osm-admin.py:
    - admin_level 4: the 27 units with an ISO 3166-2 code. The Russian
      duplicates of Crimea and Sevastopol have none and are left out.
    - admin_level 6: the 136 raions, which have a KATOTTH code starting
      "UA". Crimea's 10 raions are the ones claimed by Ukraine
      (claimed_by != RU); OSM also holds the Russian-administered units.
    - admin_level 7: the 1,469 hromadas. Ukraine formed none in Crimea or
      Sevastopol, so the hromada map leaves them out.

KATOTTH codes nest: a hromada UA65040030000056170 is in raion UA6504 and
oblast UA65. The hromadas, Crimea's raions, Kyiv and Sevastopol form the
base units. They are clipped to the OSM land polygons (OSM boundaries
include territorial waters), re-noded into one exact coverage, simplified
together, and raions and oblasts are dissolved from them, so all three
levels share exactly the same borders.

Labels leave out the unit type and are given in Ukrainian and in English,
romanized with Ukraine's official transliteration (see romanization.py):
"Бучанський район" -> Бучанський / Buchanskyi. Oblasts keep their
conventional English names (Zaporizhzhia Oblast), and carry their license
plate code (see OBLAST_PLATE_CODES).

Hromadas sharing a name get their oblast in brackets, the way Ukrainian
sources tell them apart: "Іванівська (Херсонська область)" /
"Ivanivska (Kherson Oblast)". Where such hromadas are in the same oblast,
the hromada type is added ("Покровська (Дніпропетровська область, міська)"
/ "Pokrovska (Dnipropetrovsk Oblast, Urban)"), or the raion when the
types are the same.

The Chornobyl Exclusion Zone belongs to no hromada: it stays in its raions
(Vyshhorod and Korosten) and is left blank on the hromada map.

Inputs:
    data/intermediate/countries/ukraine/admin/osm-admin-level-4.geojson
    data/intermediate/countries/ukraine/admin/osm-admin-level-6.geojson
    data/intermediate/countries/ukraine/admin/osm-admin-level-7.geojson
    data/raw/countries/sweden/osm/land-polygons-split-4326/land_polygons.shp

Outputs:
    public/data/countries/ukraine/geojson/
        oblasts.geojson
        post-reform-raions.geojson
        hromadas.geojson

    data/intermediate/countries/ukraine/admin/previews/
        oblasts.png
        post-reform-raions.png
        hromadas.png

Usage:
    python scripts/countries/europe/ukraine/process/post-reform-admin.py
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

ADMIN_DIR = ROOT / "data/intermediate/countries/ukraine/admin"

OBLASTS_PATH = ADMIN_DIR / "osm-admin-level-4.geojson"
RAIONS_PATH = ADMIN_DIR / "osm-admin-level-6.geojson"
HROMADAS_PATH = ADMIN_DIR / "osm-admin-level-7.geojson"

# The OSM land polygons downloaded for Sweden cover the whole world.
LAND_PATH = ROOT / "data/raw/countries/sweden/osm/land-polygons-split-4326/land_polygons.shp"
LAND_BBOX = (21.5, 43.5, 41.0, 53.0)

OUTPUT_DIR = ROOT / "public/data/countries/ukraine/geojson"
PREVIEW_DIR = ADMIN_DIR / "previews"

OBLAST_COUNT = 27
RAION_COUNT = 136
HROMADA_COUNT = 1469

# ISO 3166-2 code -> (KATOTTH prefix, English name). Kyiv and Sevastopol
# are cities with special status.
OBLASTS = {
    "UA-05": ("UA05", "Vinnytsia Oblast"),
    "UA-07": ("UA07", "Volyn Oblast"),
    "UA-09": ("UA44", "Luhansk Oblast"),
    "UA-12": ("UA12", "Dnipropetrovsk Oblast"),
    "UA-14": ("UA14", "Donetsk Oblast"),
    "UA-18": ("UA18", "Zhytomyr Oblast"),
    "UA-21": ("UA21", "Zakarpattia Oblast"),
    "UA-23": ("UA23", "Zaporizhzhia Oblast"),
    "UA-26": ("UA26", "Ivano-Frankivsk Oblast"),
    "UA-30": ("UA80", "Kyiv"),
    "UA-32": ("UA32", "Kyiv Oblast"),
    "UA-35": ("UA35", "Kirovohrad Oblast"),
    "UA-40": ("UA85", "Sevastopol"),
    "UA-43": ("UA01", "Autonomous Republic of Crimea"),
    "UA-46": ("UA46", "Lviv Oblast"),
    "UA-48": ("UA48", "Mykolaiv Oblast"),
    "UA-51": ("UA51", "Odesa Oblast"),
    "UA-53": ("UA53", "Poltava Oblast"),
    "UA-56": ("UA56", "Rivne Oblast"),
    "UA-59": ("UA59", "Sumy Oblast"),
    "UA-61": ("UA61", "Ternopil Oblast"),
    "UA-63": ("UA63", "Kharkiv Oblast"),
    "UA-65": ("UA65", "Kherson Oblast"),
    "UA-68": ("UA68", "Khmelnytskyi Oblast"),
    "UA-71": ("UA71", "Cherkasy Oblast"),
    "UA-74": ("UA74", "Chernihiv Oblast"),
    "UA-77": ("UA73", "Chernivtsi Oblast"),
}

# License plate region codes on the 2004 plates (from the Plonkit reference
# map), stored on the oblasts as "plate_code". The letters are those shared
# by the Cyrillic and Latin alphabets, written here in Latin.
OBLAST_PLATE_CODES = {
    "Autonomous Republic of Crimea": "AK",
    "Cherkasy Oblast": "CA",
    "Chernihiv Oblast": "CB",
    "Chernivtsi Oblast": "CE",
    "Dnipropetrovsk Oblast": "AE",
    "Donetsk Oblast": "AH",
    "Ivano-Frankivsk Oblast": "AT",
    "Kharkiv Oblast": "AX",
    "Kherson Oblast": "BT",
    "Khmelnytskyi Oblast": "BX",
    "Kirovohrad Oblast": "BA",
    "Kyiv": "AA",
    "Kyiv Oblast": "AI",
    "Luhansk Oblast": "BB",
    "Lviv Oblast": "BC",
    "Mykolaiv Oblast": "BE",
    "Odesa Oblast": "BH",
    "Poltava Oblast": "BI",
    "Rivne Oblast": "BK",
    "Sevastopol": "CH",
    "Sumy Oblast": "BM",
    "Ternopil Oblast": "BO",
    "Vinnytsia Oblast": "AB",
    "Volyn Oblast": "AC",
    "Zakarpattia Oblast": "AO",
    "Zaporizhzhia Oblast": "AP",
    "Zhytomyr Oblast": "AM",
}

# Cities with special status, which have no raions: each is one unit on
# every map. Sevastopol has no hromadas either.
CITY_PREFIXES = {"UA80", "UA85"}
HROMADA_CITY_PREFIXES = {"UA80"}

# Oblast with raions but no hromadas.
CRIMEA_PREFIX = "UA01"

# Raions per oblast (KATOTTH prefix), from the 2020 reform.
EXPECTED_RAIONS_PER_OBLAST = {
    "UA01": 10, "UA05": 6, "UA07": 4, "UA12": 7, "UA14": 8, "UA18": 4,
    "UA21": 6, "UA23": 5, "UA26": 6, "UA32": 7, "UA35": 4, "UA44": 8,
    "UA46": 7, "UA48": 4, "UA51": 7, "UA53": 4, "UA56": 4, "UA59": 5,
    "UA61": 3, "UA63": 7, "UA65": 5, "UA68": 3, "UA71": 4, "UA73": 3,
    "UA74": 5,
}

# Base units must lie this much inside their oblast's OSM polygon.
MIN_OBLAST_SHARE = 0.99

# Hromadas sharing a name, by how they are told apart: the oblast, or for
# names repeated within an oblast, the oblast and the hromada type, or the
# oblast and the raion when the types are the same.
EXPECTED_DISAMBIGUATED = {"oblast": 229, "oblast and type": 15, "oblast and raion": 4}

# Hromada types, in the official names, and their English forms.
HROMADA_TYPES = {
    "міська": "Urban",
    "селищна": "Settlement",
    "сільська": "Rural",
}

# The Chornobyl Exclusion Zone belongs to no hromada. The parts of these
# raions outside their hromadas become base units of the raion, left out
# of the hromada map. Other uncovered areas (estuaries and lakes) go to a
# neighbouring hromada.
EXCLUSION_ZONE_RAIONS = {"UA3210", "UA1806"}
MIN_EXCLUSION_ZONE_KM2 = 100
EXPECTED_EXCLUSION_ZONE_PARTS = 2

# Overlaps and gaps below this size are slivers and are not listed.
REPORT_AREA_KM2 = 5.0

# Simplification tolerance in metres, and output coordinate precision.
SIMPLIFY_TOLERANCE = 100
COORDINATE_DECIMALS = 5
COORDINATE_PRECISION = 10 ** -COORDINATE_DECIMALS

MIN_ALIGNMENT = 99.99

TO_METRIC = Transformer.from_crs("EPSG:4326", "EPSG:3035", always_xy=True)
TO_WGS84 = Transformer.from_crs("EPSG:3035", "EPSG:4326", always_xy=True)


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def project(geometry, transformer):
    def apply(coords):
        x, y = transformer.transform(coords[:, 0], coords[:, 1])

        return np.column_stack([x, y])

    return shapely.transform(geometry, apply)


def area_km2(geometry):
    return project(geometry, TO_METRIC).area / 1e6


def polygon_parts(geometry):
    # make_valid can return a GeometryCollection holding MultiPolygons, so
    # the parts are unpacked twice.
    return [
        part
        for member in shapely.get_parts(geometry)
        for part in shapely.get_parts(member)
        if part.geom_type == "Polygon" and not part.is_empty
    ]


def as_polygonal(parts):
    if not parts:
        return shapely.Polygon()

    if len(parts) == 1:
        return parts[0]

    return shapely.MultiPolygon(parts)


def polygonal(geometry):
    parts = polygon_parts(geometry)

    if len(parts) > 1:
        return as_polygonal(polygon_parts(shapely.union_all(parts)))

    return as_polygonal(parts)


def load_features(path):
    return json.loads(path.read_text(encoding="utf-8"))["features"]


def prepare(geometry):
    return polygonal(shapely.make_valid(shape(geometry)))


def load_oblasts():
    oblasts = []

    for feature in load_features(OBLASTS_PATH):
        properties = feature["properties"]
        code = properties.get("ISO3166-2")

        if not code:
            continue

        prefix, name = OBLASTS[code]
        native = properties.get("name:uk") or properties["name"]

        oblasts.append({
            "prefix": prefix,
            "name": name,
            "name_uk": native,
            "geometry": prepare(feature["geometry"]),
        })

    codes = {oblast["prefix"] for oblast in oblasts}

    if len(oblasts) != OBLAST_COUNT or codes != {prefix for prefix, _ in OBLASTS.values()}:
        raise ValueError(f"Expected the {OBLAST_COUNT} oblasts, found {len(oblasts)}.")

    print(f"Oblasts: {len(oblasts)}")

    return {oblast["prefix"]: oblast for oblast in oblasts}


def load_raions():
    raions = {}

    for feature in load_features(RAIONS_PATH):
        properties = feature["properties"]
        code = str(properties.get("katotth", ""))

        if not code.startswith("UA") or properties.get("claimed_by") == "RU":
            continue

        native = properties.get("name:uk") or properties["name"]
        place, kind = split_unit(native)

        if kind != "raion":
            raise ValueError(f"Not a raion name: {native}")

        key = code[:6]

        if key in raions:
            raise ValueError(f"Two raions with KATOTTH prefix {key}.")

        raions[key] = {
            "key": key,
            "prefix": code[:4],
            "name_uk": place,
            "name": romanize_place(place),
            "geometry": prepare(feature["geometry"]),
        }

    if len(raions) != RAION_COUNT:
        raise ValueError(f"Expected {RAION_COUNT} raions, found {len(raions)}.")

    counts = Counter(raion["prefix"] for raion in raions.values())

    if dict(counts) != EXPECTED_RAIONS_PER_OBLAST:
        raise ValueError(f"Unexpected raions per oblast: {dict(sorted(counts.items()))}")

    print(f"Raions: {len(raions)} in {len(counts)} oblasts")

    return raions


def load_units(oblasts, raions):
    """Base units: hromadas, Crimea's raions, Kyiv and Sevastopol."""
    units = []

    for feature in load_features(HROMADAS_PATH):
        properties = feature["properties"]
        code = properties["katotth"]
        native = properties.get("name:uk") or properties["name"]
        place, kind = split_unit(native)

        if kind != "hromada":
            raise ValueError(f"Not a hromada name: {native}")

        if code[:6] not in raions:
            raise ValueError(f"{native}: No raion {code[:6]}.")

        units.append({
            "kind": "hromada",
            "osm_name": native,
            "base_uk": place,
            "type_uk": native.split()[-2],
            "raion": code[:6],
            "prefix": code[:4],
            "geometry": prepare(feature["geometry"]),
        })

    if len(units) != HROMADA_COUNT:
        raise ValueError(f"Expected {HROMADA_COUNT} hromadas, found {len(units)}.")

    for raion in raions.values():
        if raion["prefix"] == CRIMEA_PREFIX:
            units.append({
                "kind": "raion",
                "osm_name": raion["name_uk"],
                "raion": raion["key"],
                "prefix": raion["prefix"],
                "geometry": raion["geometry"],
            })

    zone_parts = 0

    for key in sorted(EXCLUSION_ZONE_RAIONS):
        hromadas = shapely.union_all([unit["geometry"] for unit in units if unit["raion"] == key])
        remainder = shapely.make_valid(raions[key]["geometry"].difference(hromadas))

        for part in polygon_parts(remainder):
            if area_km2(part) < MIN_EXCLUSION_ZONE_KM2:
                continue

            zone_parts += 1

            units.append({
                "kind": "zone",
                "osm_name": f"Зона відчуження ({raions[key]['name_uk']} район)",
                "raion": key,
                "prefix": raions[key]["prefix"],
                "geometry": part,
            })

            print(f"  Exclusion zone in {raions[key]['name']} Raion: {area_km2(part):,.1f} km2")

    if zone_parts != EXPECTED_EXCLUSION_ZONE_PARTS:
        raise ValueError(f"Expected {EXPECTED_EXCLUSION_ZONE_PARTS} exclusion zone parts, found {zone_parts}.")

    for prefix in sorted(CITY_PREFIXES):
        oblast = oblasts[prefix]

        units.append({
            "kind": "city",
            "osm_name": oblast["name_uk"],
            "base_uk": oblast["name_uk"],
            "raion": prefix,
            "prefix": prefix,
            "geometry": oblast["geometry"],
        })

    # Every unit must lie in the oblast its KATOTTH code names.
    for unit in units:
        geometry = project(unit["geometry"], TO_METRIC)
        oblast = project(oblasts[unit["prefix"]]["geometry"], TO_METRIC)
        share = shapely.make_valid(geometry).intersection(shapely.make_valid(oblast)).area / geometry.area

        if share < MIN_OBLAST_SHARE:
            raise ValueError(f"{unit['osm_name']}: only {share:.2%} inside {unit['prefix']}.")

    print(f"Base units: {len(units):,} ({Counter(unit['kind'] for unit in units)})")

    return units


def load_land():
    frame = pyogrio.read_dataframe(LAND_PATH, bbox=LAND_BBOX)
    pieces = np.array(frame.geometry.values)

    print(f"Land polygon pieces: {len(pieces):,}")

    return pieces


def clip_to_land(records, land, label):
    tree = shapely.STRtree(land)

    for record in records:
        geometry = record["geometry"]
        parts = shapely.intersection(geometry, land[tree.query(geometry)])

        polygons = [
            part
            for piece in parts
            for part in shapely.get_parts(piece)
            if part.geom_type == "Polygon" and not part.is_empty
        ]

        # The cut pieces do not share exact vertices along the tile edges,
        # so they are merged with a full union rather than a coverage union.
        record["geometry"] = polygonal(shapely.union_all(polygons)) if polygons else shapely.Polygon()

        if record["geometry"].is_empty:
            raise ValueError(f"{label} {record.get('osm_name', record.get('name'))}: No land.")

    print(f"Clipped {len(records):,} {label} to land")


def shared_border(first, second):
    return shapely.length(shapely.intersection(first.boundary, second.boundary))


def build_coverage(units, oblasts):
    """Re-node all borders and give every land face to one unit."""
    lines = [unit["geometry"].boundary for unit in units]
    lines += [oblast["geometry"].boundary for oblast in oblasts]

    noded = shapely.union_all(lines)
    faces = shapely.get_parts(shapely.polygonize(shapely.get_parts(noded)))
    points = shapely.point_on_surface(faces)

    print(f"Faces: {len(faces):,}")

    unit_areas = np.array([unit["geometry"].area for unit in units])
    unit_prefixes = np.array([unit["prefix"] for unit in units])

    # Faces inside one or more units: the smallest unit wins.
    owner = np.full(len(faces), -1)
    hits = defaultdict(list)

    face_index, unit_index = shapely.STRtree([unit["geometry"] for unit in units]).query(
        points, predicate="within",
    )

    for face, unit in zip(face_index, unit_index):
        hits[face].append(unit)

        if owner[face] < 0 or unit_areas[unit] < unit_areas[owner[face]]:
            owner[face] = unit

    overlaps = Counter()

    for face, members in hits.items():
        if len(members) > 1:
            names = tuple(sorted(units[member]["osm_name"] for member in members))
            overlaps[(units[owner[face]]["osm_name"], names)] += area_km2(faces[face])

    print(f"Overlapping faces: {sum(1 for members in hits.values() if len(members) > 1):,}")

    for (kept, names), area in sorted(overlaps.items(), key=lambda item: -item[1]):
        if area >= REPORT_AREA_KM2:
            print(f"  {' / '.join(names)}: {area:,.1f} km2 kept by {kept}")

    # Faces on oblast land that no unit covers are gaps; faces outside
    # every oblast are sea and are dropped.
    face_prefix = np.full(len(faces), None, dtype=object)

    face_index, oblast_index = shapely.STRtree([oblast["geometry"] for oblast in oblasts]).query(
        points, predicate="within",
    )

    for face, oblast in zip(face_index, oblast_index):
        face_prefix[face] = oblasts[oblast]["prefix"]

    pending = {
        int(face)
        for face in np.flatnonzero(owner < 0)
        if face_prefix[face] is not None
    }

    print(f"Gap faces: {len(pending):,}")

    face_tree = shapely.STRtree(faces)
    gap_report = Counter()

    def assign(face, unit):
        owner[face] = unit
        gap_report[(face_prefix[face], units[unit]["osm_name"])] += area_km2(faces[face])

    # Give each gap face to the unit of the same oblast that it shares the
    # longest border with, repeating until no more faces can be placed.
    while pending:
        placed = 0

        for face in sorted(pending):
            borders = Counter()

            for neighbour in face_tree.query(faces[face], predicate="intersects"):
                unit = owner[neighbour]

                if neighbour == face or unit < 0 or unit_prefixes[unit] != face_prefix[face]:
                    continue

                borders[unit] += shared_border(faces[face], faces[neighbour])

            if borders and max(borders.values()) > 0:
                assign(face, max(borders, key=borders.get))
                pending.discard(face)
                placed += 1

        if not placed:
            break

    # Islands touching no unit of their oblast go to the nearest one.
    for face in sorted(pending):
        own = np.flatnonzero(unit_prefixes == face_prefix[face])
        assign(face, min(own, key=lambda unit: units[unit]["geometry"].distance(faces[face])))

    print(f"Gaps filled: {len(gap_report):,} oblast / unit pairs")

    for (prefix, unit), area in sorted(gap_report.items(), key=lambda item: -item[1]):
        if area >= REPORT_AREA_KM2:
            print(f"  {prefix}: {area:,.1f} km2 to {unit}")

    print(f"Sea faces dropped: {int(np.sum(owner < 0)):,}")

    faces_by_unit = defaultdict(list)

    for face, unit in enumerate(owner):
        if unit >= 0:
            faces_by_unit[int(unit)].append(faces[face])

    for index, unit in enumerate(units):
        if index not in faces_by_unit:
            raise ValueError(f"{unit['osm_name']}: No faces left.")

        unit["geometry"] = polygonal(shapely.coverage_union_all(faces_by_unit[index]))

    if not shapely.coverage_is_valid([unit["geometry"] for unit in units]):
        raise ValueError("Units do not form a valid coverage.")

    print("Coverage valid: True")


def name_hromadas(units, oblasts, raions):
    hromadas = [unit for unit in units if unit["kind"] in ("hromada", "city")]

    for unit in hromadas:
        unit["base_en"] = romanize_place(unit["base_uk"])

    # Grouped by the English name, which also catches names that differ
    # only in letters the romanization drops (Іванківська / Іваньківська).
    groups = defaultdict(list)

    for unit in hromadas:
        groups[unit["base_en"]].append(unit)

    counts = Counter()

    for members in groups.values():
        if len(members) == 1:
            continue

        by_prefix = defaultdict(list)

        for member in members:
            by_prefix[member["prefix"]].append(member)

        for prefix, same_oblast in by_prefix.items():
            oblast = oblasts[prefix]

            if len(same_oblast) == 1:
                extra = None
                counts["oblast"] += 1
            elif len({member["type_uk"] for member in same_oblast}) == len(same_oblast):
                extra = "type"
                counts["oblast and type"] += len(same_oblast)
            else:
                extra = "raion"
                counts["oblast and raion"] += len(same_oblast)

            for member in same_oblast:
                suffix_uk = oblast["name_uk"]
                suffix_en = oblast["name"]

                if extra == "type":
                    suffix_uk += f", {member['type_uk']}"
                    suffix_en += f", {HROMADA_TYPES[member['type_uk']]}"
                elif extra == "raion":
                    raion = raions[member["raion"]]
                    suffix_uk += f", {raion['name_uk']} район"
                    suffix_en += f", {raion['name']} Raion"

                member["base_uk"] += f" ({suffix_uk})"
                member["base_en"] += f" ({suffix_en})"

    print(f"Hromadas sharing a name, told apart by: {dict(counts)}")

    if dict(counts) != EXPECTED_DISAMBIGUATED:
        raise ValueError(f"Expected disambiguated hromadas {EXPECTED_DISAMBIGUATED}, found {dict(counts)}.")

    for unit in hromadas:
        unit["name"] = unit["base_en"]
        unit["name_uk"] = unit["base_uk"]


def simplify(units):
    metric = [project(unit["geometry"], TO_METRIC) for unit in units]

    simplified = shapely.coverage_simplify(
        metric,
        tolerance=SIMPLIFY_TOLERANCE,
        simplify_boundary=True,
    )

    repaired = []

    for unit, geometry in zip(units, simplified):
        # Rounding each coordinate keeps shared vertices shared.
        output = shapely.transform(
            project(geometry, TO_WGS84),
            lambda coords: np.round(coords, COORDINATE_DECIMALS),
        )

        if not output.is_valid:
            output = shapely.make_valid(output)
            repaired.append(unit["osm_name"])

        parts = polygon_parts(output)

        if not parts:
            raise ValueError(f"{unit['osm_name']}: Lost in simplification.")

        unit["geometry"] = as_polygonal(parts)

    print(f"Simplified with {SIMPLIFY_TOLERANCE} m tolerance, rounded to {COORDINATE_DECIMALS} decimals")
    print(f"Repaired after rounding: {len(repaired)} {repaired}")


def dissolve(units, key):
    groups = defaultdict(list)

    for unit in units:
        groups[unit[key]].append(unit["geometry"])

    return {
        value: as_polygonal(polygon_parts(shapely.union_all(geometries, grid_size=COORDINATE_PRECISION)))
        for value, geometries in groups.items()
    }


def build_levels(units, oblasts, raions):
    raion_geometries = dissolve(units, "raion")
    oblast_geometries = dissolve(units, "prefix")

    oblast_records = [
        {
            "name": oblast["name"],
            "name_uk": oblast["name_uk"],
            "geometry": oblast_geometries[prefix],
        }
        for prefix, oblast in oblasts.items()
    ]

    raion_records = [
        {
            "name": raion["name"],
            "name_uk": raion["name_uk"],
            "oblast": oblasts[raion["prefix"]]["name"],
            "geometry": raion_geometries[key],
        }
        for key, raion in raions.items()
    ]

    for prefix in sorted(CITY_PREFIXES):
        oblast = oblasts[prefix]

        raion_records.append({
            "name": oblast["name"],
            "name_uk": oblast["name_uk"],
            "oblast": oblast["name"],
            "geometry": raion_geometries[prefix],
        })

    hromada_records = []

    for unit in units:
        if unit["kind"] in ("raion", "zone") or (
            unit["kind"] == "city" and unit["prefix"] not in HROMADA_CITY_PREFIXES
        ):
            continue

        raion = raions.get(unit["raion"])

        hromada_records.append({
            "name": unit["name"],
            "name_uk": unit["name_uk"],
            "oblast": oblasts[unit["prefix"]]["name"],
            "raion": raion["name"] if raion else oblasts[unit["prefix"]]["name"],
            "geometry": unit["geometry"],
        })

    return oblast_records, raion_records, hromada_records


def add_oblast_codes(oblast_features, codes, key, label):
    names = {feature["properties"]["name"] for feature in oblast_features}
    unknown = set(codes) - names

    if unknown:
        raise ValueError(f"{label} names not found: {sorted(unknown)}")

    if len(set(codes.values())) != len(codes):
        raise ValueError(f"Duplicate {label}.")

    for feature in oblast_features:
        code = codes.get(feature["properties"]["name"])

        if code:
            feature["properties"][key] = code

    print(f"Oblast {label}: {len(codes)} of {len(oblast_features)} oblasts")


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

    for key in ("name", "name_uk"):
        names = [feature["properties"][key] for feature in features]

        if len(set(names)) != expected_count:
            duplicates = [name for name, count in Counter(names).items() if count > 1]
            raise ValueError(f"{label}: Duplicate {key}: {duplicates}")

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


def validate_alignment(children, parents, parent_key, label):
    parents_by_name = {
        # Reprojecting can make tiny rings self-intersect, so the projected
        # copies are repaired before measuring.
        parent["name"]: shapely.make_valid(project(parent["geometry"], TO_METRIC))
        for parent in parents
    }

    worst = (None, 100.0)

    for child in children:
        geometry = shapely.make_valid(project(child["geometry"], TO_METRIC))
        share = geometry.intersection(parents_by_name[child[parent_key]]).area / geometry.area * 100

        if share < worst[1]:
            worst = (child["name"], share)

    print(f"{label} minimum alignment: {worst[1]:.6f}% ({worst[0]})")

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


def generate_preview(features, filename, title, labelled, source="OpenStreetMap (2026-12-29)"):
    fig, ax = plt.subplots(figsize=(20, 14), dpi=200)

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

        if labelled:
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
        PatchCollection(
            patches,
            facecolors=colors,
            edgecolors="#333333",
            linewidths=0.3 if len(features) < 500 else 0.1,
        )
    )

    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.margins(0.02)
    ax.axis("off")

    fig.suptitle(title, fontsize=22, fontweight="bold", y=0.97)
    ax.set_title(f"{len(features):,} features | {source}", fontsize=12, pad=10)
    fig.subplots_adjust(left=0.02, right=0.98, bottom=0.02, top=0.92)

    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    path = PREVIEW_DIR / filename
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)

    print(f"Generated preview: {path.name}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    start = time.perf_counter()

    print_heading("UKRAINE POST-REFORM ADMINISTRATIVE PROCESSING")

    oblasts = load_oblasts()
    raions = load_raions()
    units = load_units(oblasts, raions)
    land = load_land()

    print_heading("CLIPPING TO LAND")

    oblast_list = list(oblasts.values())

    clip_to_land(oblast_list, land, "oblasts")
    clip_to_land(units, land, "units")

    print_heading("BUILDING COVERAGE")

    build_coverage(units, oblast_list)

    print_heading("NAMING HROMADAS")

    name_hromadas(units, oblasts, raions)

    print_heading("SIMPLIFYING")

    simplify(units)

    print_heading("DISSOLVING")

    oblast_records, raion_records, hromada_records = build_levels(units, oblasts, raions)

    print(f"Oblasts: {len(oblast_records)}, raions: {len(raion_records)}, hromadas: {len(hromada_records):,}")

    print_heading("VALIDATING")

    oblast_features = create_features(oblast_records, ("name", "name_uk"))
    raion_features = create_features(raion_records, ("name", "name_uk", "oblast"))
    hromada_features = create_features(hromada_records, ("name", "name_uk", "oblast", "raion"))

    validate_features(oblast_features, OBLAST_COUNT, "Oblasts")
    add_oblast_codes(oblast_features, OBLAST_PLATE_CODES, "plate_code", "plate codes")
    validate_features(raion_features, RAION_COUNT + len(CITY_PREFIXES), "Raions")
    validate_features(hromada_features, HROMADA_COUNT + len(HROMADA_CITY_PREFIXES), "Hromadas")

    validate_alignment(raion_records, oblast_records, "oblast", "Raions in oblasts")
    validate_alignment(hromada_records, raion_records, "raion", "Hromadas in raions")

    print_heading("EXPORTING")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    write_geojson(oblast_features, "oblasts.geojson")
    write_geojson(raion_features, "post-reform-raions.geojson")
    write_geojson(hromada_features, "hromadas.geojson")

    print_heading("PREVIEWS")

    generate_preview(oblast_features, "oblasts.png", "Ukraine: Oblasts", True)
    generate_preview(raion_features, "post-reform-raions.png", "Ukraine: Raions (Post-Reform)", True)
    generate_preview(hromada_features, "hromadas.png", "Ukraine: Hromadas", False)

    print_heading("PROCESSING SUMMARY")

    print(f"Oblasts: {len(oblast_features)}")
    print(f"Raions: {len(raion_features)} (136 raions, Kyiv and Sevastopol)")
    print(f"Hromadas: {len(hromada_features):,} (1,469 hromadas and Kyiv; none in Crimea or Sevastopol)")
    print("Geometry: clipped to OSM land polygons; overlaps and gaps resolved;")
    print(f"          coverage-simplified ({SIMPLIFY_TOLERANCE} m), rounded to {COORDINATE_DECIMALS} decimals;")
    print("          raions and oblasts dissolved from the base units.")
    print(f"Time: {time.perf_counter() - start:.1f} s")


if __name__ == "__main__":
    main()
