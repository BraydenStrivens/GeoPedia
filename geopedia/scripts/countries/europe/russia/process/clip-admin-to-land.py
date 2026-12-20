"""
Select Russia's federal subjects and municipal units, and clip them to land.

Subjects: the 83 internationally recognised federal subjects (OSM
admin_level 4, without the Republic of Crimea and Sevastopol).

Municipal units:
    - OSM admin_level 6 (municipal raions, municipal okrugs, urban okrugs,
      closed cities) inside the 83 subjects.
    - Moscow's 12 administrative okrugs and Saint Petersburg's 18 districts
      (admin_level 5). These two cities have no level-6 units.

Each unit is placed in the subject that contains its representative point.
Units in Crimea and in neighbouring countries are dropped.

OSM boundaries include territorial waters, so every unit and subject is
clipped to the OSM land polygons. The clip leaves borders between
neighbours with slightly different vertices, so all borders are re-noded
together and polygonized into faces, and each face is given to one unit:
    - Faces inside one unit go to it. Faces inside several (overlaps) go
      to the smallest, which keeps cities enclaved in a district whose OSM
      polygon has no hole for them (Dzerzhinsky in Lyubertsy).
    - Faces on subject land that no unit covers (gaps: mostly lakes and
      river deltas such as Lake Khanka and the Volga delta) go to the unit
      of that subject sharing the longest border with them, or to the
      nearest one when they touch none.
    - Faces outside every subject are sea and are dropped.
Units rebuilt from the faces form an exact coverage.

Chukotka crosses the antimeridian. Longitudes below 0 are shifted by +360
so every polygon is continuous (MapLibre accepts longitudes above 180).

Inputs:
    data/intermediate/countries/russia/admin/osm-admin-level-4.geojson
    data/intermediate/countries/russia/admin/osm-admin-level-5.geojson
    data/intermediate/countries/russia/admin/osm-admin-level-6.geojson
    data/raw/countries/sweden/osm/land-polygons-split-4326/land_polygons.shp

Output:
    data/intermediate/countries/russia/admin/land-units.geojson

Usage:
    python scripts/countries/europe/russia/process/clip-admin-to-land.py
"""

import json
import sys
import time

from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pyogrio
import shapely

from pyproj import Transformer
from shapely.geometry import mapping, shape


ROOT = Path(__file__).resolve().parents[5]

ADMIN_DIR = ROOT / "data/intermediate/countries/russia/admin"

SUBJECTS_PATH = ADMIN_DIR / "osm-admin-level-4.geojson"
CITY_DIVISIONS_PATH = ADMIN_DIR / "osm-admin-level-5.geojson"
UNITS_PATH = ADMIN_DIR / "osm-admin-level-6.geojson"

# The OSM land polygons downloaded for Sweden cover the whole world.
LAND_PATH = ROOT / "data/raw/countries/sweden/osm/land-polygons-split-4326/land_polygons.shp"

OUTPUT_PATH = ADMIN_DIR / "land-units.geojson"

# Russia's extent, read in two parts because of the antimeridian.
LAND_BBOXES = [
    (19.0, 41.0, 180.0, 82.5),
    (-180.0, 60.0, -168.0, 72.5),
]

EXCLUDED_SUBJECTS = {
    "Республика Крым",
    "Автономна Республіка Крим",
    "Севастополь",
}

SUBJECT_COUNT = 83

# Level-5 divisions used for the two federal cities, by name suffix.
CITY_DIVISION_SUFFIXES = {
    "Москва": "административный округ",
    "Санкт-Петербург": "район",
}

EXPECTED_CITY_DIVISION_COUNTS = {
    "Москва": 12,
    "Санкт-Петербург": 18,
}

# Units whose representative point lies in another subject's OSM polygon.
# Sarov, a closed city of Nizhny Novgorod Oblast, lies mostly inside
# Mordovia's OSM polygon.
SUBJECT_OVERRIDES = {
    "городской округ Саров": "Нижегородская область",
}

LEVEL_6_UNIT_COUNT = 2267
UNIT_COUNT = LEVEL_6_UNIT_COUNT + sum(EXPECTED_CITY_DIVISION_COUNTS.values())

# Level-6 units outside the 83 subjects (Crimea, Kazakhstan, Mongolia, China).
EXPECTED_DROPPED_UNITS = 40

# Equal-area projection for Russia, used for areas and lengths.
TO_METRIC = Transformer.from_crs(
    "EPSG:4326",
    "+proj=aea +lat_1=52 +lat_2=64 +lon_0=105 +datum=WGS84 +units=m",
    always_xy=True,
)

# Overlaps and gaps below this size are slivers and are not listed.
REPORT_AREA_KM2 = 25.0


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def shift_antimeridian(geometry):
    return shapely.transform(
        geometry,
        lambda coords: np.column_stack([
            np.where(coords[:, 0] < 0, coords[:, 0] + 360, coords[:, 0]),
            coords[:, 1],
        ]),
    )


def to_metric(geometry):
    return shapely.transform(
        geometry,
        lambda coords: np.column_stack(TO_METRIC.transform(coords[:, 0], coords[:, 1])),
    )


def area_km2(geometry):
    return shapely.area(to_metric(geometry)) / 1e6


def polygonal(geometry):
    # make_valid can return a GeometryCollection holding MultiPolygons, so
    # the parts are unpacked twice.
    parts = [
        part
        for member in shapely.get_parts(geometry)
        for part in shapely.get_parts(member)
        if part.geom_type == "Polygon" and not part.is_empty
    ]

    if not parts:
        return shapely.Polygon()

    return shapely.union_all(parts) if len(parts) > 1 else parts[0]


def load_features(path):
    return json.loads(path.read_text(encoding="utf-8"))["features"]


def prepare(geometry):
    return shapely.make_valid(shift_antimeridian(shape(geometry)))


def load_subjects():
    subjects = []

    for feature in load_features(SUBJECTS_PATH):
        name = feature["properties"]["name"]

        if name in EXCLUDED_SUBJECTS:
            continue

        subjects.append({
            "name": name,
            "geometry": polygonal(prepare(feature["geometry"])),
        })

    names = [subject["name"] for subject in subjects]

    if len(subjects) != SUBJECT_COUNT or len(set(names)) != SUBJECT_COUNT:
        raise ValueError(f"Expected {SUBJECT_COUNT} unique subjects, found {len(subjects)}.")

    print(f"Subjects: {len(subjects)}")

    return subjects


def assign_subject(geometry, name, subjects, tree):
    if name in SUBJECT_OVERRIDES:
        return SUBJECT_OVERRIDES[name]

    hits = tree.query(geometry.representative_point(), predicate="within")

    if len(hits) > 1:
        raise ValueError(f"{name}: Lies in several subjects.")

    return subjects[int(hits[0])]["name"] if len(hits) else None


def load_units(subjects):
    tree = shapely.STRtree([subject["geometry"] for subject in subjects])

    units = []
    dropped = []

    for feature in load_features(UNITS_PATH):
        properties = feature["properties"]
        geometry = polygonal(prepare(feature["geometry"]))
        subject = assign_subject(geometry, properties["name"], subjects, tree)

        if subject is None:
            dropped.append(properties["name"])
            continue

        if subject in CITY_DIVISION_SUFFIXES:
            raise ValueError(f"{properties['name']}: Level-6 unit in {subject}.")

        units.append({
            "osm_name": properties["name"],
            "osm_name_en": properties.get("name:en"),
            "osm_status": properties.get("official_status"),
            "wikidata": properties.get("wikidata"),
            "level": 6,
            "subject": subject,
            "geometry": geometry,
        })

    if len(units) != LEVEL_6_UNIT_COUNT:
        raise ValueError(f"Expected {LEVEL_6_UNIT_COUNT} level-6 units, found {len(units)}.")

    if len(dropped) != EXPECTED_DROPPED_UNITS:
        raise ValueError(f"Expected {EXPECTED_DROPPED_UNITS} dropped units, found {len(dropped)}.")

    for override in SUBJECT_OVERRIDES:
        if not any(unit["osm_name"] == override for unit in units):
            raise ValueError(f"Subject override not applied: {override}")

    print(f"Level-6 units: {len(units):,} ({len(dropped)} outside the subjects dropped)")

    division_counts = Counter()

    for feature in load_features(CITY_DIVISIONS_PATH):
        properties = feature["properties"]
        geometry = polygonal(prepare(feature["geometry"]))
        subject = assign_subject(geometry, properties["name"], subjects, tree)

        suffix = CITY_DIVISION_SUFFIXES.get(subject)

        if suffix is None or not properties["name"].endswith(suffix):
            continue

        division_counts[subject] += 1

        units.append({
            "osm_name": properties["name"],
            "osm_name_en": properties.get("name:en"),
            "osm_status": properties.get("official_status"),
            "wikidata": properties.get("wikidata"),
            "level": 5,
            "subject": subject,
            "geometry": geometry,
        })

    if dict(division_counts) != EXPECTED_CITY_DIVISION_COUNTS:
        raise ValueError(f"Unexpected city division counts: {dict(division_counts)}")

    print(f"City divisions: {dict(division_counts)}")

    if len(units) != UNIT_COUNT:
        raise ValueError(f"Expected {UNIT_COUNT} units, found {len(units)}.")

    return units


def load_land():
    pieces = []

    for bbox in LAND_BBOXES:
        frame = pyogrio.read_dataframe(LAND_PATH, bbox=bbox)
        pieces.extend(shift_antimeridian(geometry) for geometry in frame.geometry.values)

    print(f"Land polygon pieces: {len(pieces):,}")

    return np.array(pieces)


def clip_to_land(records, land, label):
    tree = shapely.STRtree(land)

    for index, record in enumerate(records, start=1):
        geometry = record["geometry"]
        hits = tree.query(geometry)

        parts = shapely.intersection(geometry, land[hits])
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

        if index % 500 == 0:
            print(f"  {label}: {index:,} / {len(records):,}")

    print(f"Clipped {len(records):,} {label} to land")


def shared_border(first, second):
    return shapely.length(shapely.intersection(first.boundary, second.boundary))


def build_coverage(units, subjects):
    """Re-node all borders and give every land face to one unit."""
    lines = [unit["geometry"].boundary for unit in units]
    lines += [subject["geometry"].boundary for subject in subjects]

    noded = shapely.union_all(lines)
    faces = shapely.get_parts(shapely.polygonize(shapely.get_parts(noded)))
    points = shapely.point_on_surface(faces)

    print(f"Faces: {len(faces):,}")

    unit_areas = np.array([unit["geometry"].area for unit in units])
    unit_subjects = np.array([unit["subject"] for unit in units])

    # Faces inside one or more units: the smallest unit wins, which keeps
    # enclaves such as Dzerzhinsky inside Lyubertsy.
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

    # Faces on subject land that no unit covers are gaps; faces outside
    # every subject are sea and are dropped.
    face_subject = np.full(len(faces), None, dtype=object)

    face_index, subject_index = shapely.STRtree([subject["geometry"] for subject in subjects]).query(
        points, predicate="within",
    )

    for face, subject in zip(face_index, subject_index):
        face_subject[face] = subjects[subject]["name"]

    pending = {
        int(face)
        for face in np.flatnonzero(owner < 0)
        if face_subject[face] is not None
    }

    print(f"Gap faces: {len(pending):,}")

    face_tree = shapely.STRtree(faces)
    gap_report = Counter()

    def assign(face, unit):
        owner[face] = unit
        gap_report[(face_subject[face], units[unit]["osm_name"])] += area_km2(faces[face])

    # Give each gap face to the unit of the same subject that it shares the
    # longest border with, repeating until no more faces can be placed.
    while pending:
        placed = 0

        for face in sorted(pending):
            borders = Counter()

            for neighbour in face_tree.query(faces[face], predicate="intersects"):
                unit = owner[neighbour]

                if neighbour == face or unit < 0 or unit_subjects[unit] != face_subject[face]:
                    continue

                borders[unit] += shared_border(faces[face], faces[neighbour])

            if borders and max(borders.values()) > 0:
                assign(face, max(borders, key=borders.get))
                pending.discard(face)
                placed += 1

        if not placed:
            break

    # Islands touching no unit of their subject go to the nearest one.
    for face in sorted(pending):
        own = np.flatnonzero(unit_subjects == face_subject[face])
        assign(face, min(own, key=lambda unit: units[unit]["geometry"].distance(faces[face])))

    print(f"Gaps filled: {len(gap_report):,} subject / unit pairs")

    for (subject, unit), area in sorted(gap_report.items(), key=lambda item: -item[1]):
        if area >= REPORT_AREA_KM2:
            print(f"  {subject}: {area:,.1f} km2 to {unit}")

    print(f"Sea faces dropped: {int(np.sum((owner < 0))):,}")

    faces_by_unit = defaultdict(list)

    for face, unit in enumerate(owner):
        if unit >= 0:
            faces_by_unit[int(unit)].append(faces[face])

    for index, unit in enumerate(units):
        if index not in faces_by_unit:
            raise ValueError(f"{unit['osm_name']}: No faces left.")

        unit["geometry"] = polygonal(shapely.coverage_union_all(faces_by_unit[index]))


def validate_units(units):
    for unit in units:
        geometry = unit["geometry"]

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(f"{unit['osm_name']}: Invalid geometry.")

    valid = shapely.coverage_is_valid([unit["geometry"] for unit in units])

    print(f"Coverage valid: {valid}")

    if not valid:
        raise ValueError("Units do not form a valid coverage.")


def write_units(units):
    features = [
        {
            "type": "Feature",
            "properties": {
                key: unit[key]
                for key in ("osm_name", "osm_name_en", "osm_status", "wikidata", "level", "subject")
            },
            "geometry": mapping(unit["geometry"]),
        }
        for unit in units
    ]

    OUTPUT_PATH.write_text(
        json.dumps(
            {"type": "FeatureCollection", "features": features},
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(f"\nExported: {OUTPUT_PATH.name}")
    print(f"  Features: {len(features):,}")
    print(f"  File size: {OUTPUT_PATH.stat().st_size / 1_000_000:.1f} MB")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    start = time.perf_counter()

    print_heading("RUSSIA ADMIN LAND CLIPPING")

    subjects = load_subjects()
    units = load_units(subjects)
    land = load_land()

    print_heading("CLIPPING TO LAND")

    clip_to_land(subjects, land, "subjects")
    clip_to_land(units, land, "units")

    print_heading("BUILDING COVERAGE")

    build_coverage(units, subjects)
    validate_units(units)

    write_units(units)

    print_heading("PROCESSING SUMMARY")

    print(f"Subjects: {len(subjects)}")
    print(f"Units: {len(units):,}")
    print("Geometry: clipped to OSM land polygons; overlaps and gaps resolved;")
    print("          longitudes below 0 shifted by +360 (antimeridian).")
    print(f"Time: {time.perf_counter() - start:.1f} s")


if __name__ == "__main__":
    main()
