"""
Build the units Finland's road numbering zones are made from.

Many municipalities were merged across road numbering zone borders
(Salo, Hämeenlinna, ...), so whole municipalities match the road numbers
only 91.9% of the time. Postal code areas are finer (3,018) and reach
94.9%. Each postal area is clipped to its own municipality on the admin
map, so the zones keep the admin coastline and municipal borders:

    1. Every mainland municipality (Åland excluded) is split by the postal
       areas whose municipality code (kunta) is its own.
    2. Parts of the municipality no own postal area covers (coast and border
       differences between the datasets) join the unit they share the
       longest border with, or the nearest one.
    3. A municipality without postal areas stays one unit.

Overlays run on the output's 1e-6 degree grid, so units share exact
borders.

Inputs:
    public/data/countries/finland/geojson/municipalities.geojson
    data/raw/countries/finland/statfi/municipalities.geojson
    data/raw/countries/finland/statfi/postal-areas.geojson

Outputs:
    data/intermediate/countries/finland/road-numbering/
        road-units.geojson

Usage:
    python scripts/countries/europe/finland/process/build-road-units.py
"""

import json
import sys
import time

from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import shapely

from shapely.geometry import mapping, shape
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

MUNICIPALITIES_PATH = ROOT / "public/data/countries/finland/geojson/municipalities.geojson"

RAW_DIR = ROOT / "data/raw/countries/finland/statfi"

RAW_MUNICIPALITIES_PATH = RAW_DIR / "municipalities.geojson"
POSTAL_AREAS_PATH = RAW_DIR / "postal-areas.geojson"

OUTPUT_PATH = ROOT / "data/intermediate/countries/finland/road-numbering/road-units.geojson"

EXCLUDED_REGIONS = {"Åland"}

GRID_SIZE = 1e-6

MUNICIPALITY_COUNT = 292
POSTAL_AREA_COUNT = 3018

# Units must cover their municipality to within this share of its area.
MIN_COVERAGE = 99.999

def print_heading(title):
    print()
    print("=" * 70)
    print(title)
    print("=" * 70)


def polygonal(geometry):
    parts = [
        part
        for part in shapely.get_parts(geometry)
        if part.geom_type == "Polygon" and not part.is_empty and part.area > 0
    ]

    if not parts:
        return None

    if len(parts) == 1:
        return parts[0]

    return shapely.MultiPolygon(parts)


def load_municipalities():
    data = json.loads(MUNICIPALITIES_PATH.read_text(encoding="utf-8"))
    raw = json.loads(RAW_MUNICIPALITIES_PATH.read_text(encoding="utf-8"))

    raw_geometries = [shape(feature["geometry"]) for feature in raw["features"]]
    raw_codes = [feature["properties"]["kunta"] for feature in raw["features"]]

    tree = STRtree(raw_geometries)

    municipalities = []

    for feature in data["features"]:
        if feature["properties"]["region"] in EXCLUDED_REGIONS:
            continue

        geometry = shape(feature["geometry"])

        matches = tree.query(geometry.representative_point(), predicate="intersects")

        if len(matches) != 1:
            raise ValueError(f"{feature['properties']['name']}: No unique source municipality.")

        municipalities.append({
            "name": feature["properties"]["name"],
            "code": raw_codes[int(matches[0])],
            "geometry": geometry,
        })

    if len(municipalities) != MUNICIPALITY_COUNT:
        raise ValueError(
            f"Expected {MUNICIPALITY_COUNT} municipalities, found {len(municipalities)}."
        )

    print(f"Mainland municipalities: {len(municipalities)}")

    return municipalities


def load_postal_areas():
    data = json.loads(POSTAL_AREAS_PATH.read_text(encoding="utf-8"))

    if len(data["features"]) != POSTAL_AREA_COUNT:
        raise ValueError(
            f"Expected {POSTAL_AREA_COUNT} postal areas, found {len(data['features'])}."
        )

    areas = defaultdict(list)

    for feature in data["features"]:
        properties = feature["properties"]

        areas[properties["kunta"]].append({
            "postal_code": properties["posti_alue"],
            "geometry": shapely.make_valid(shape(feature["geometry"])),
        })

    print(f"Postal areas: {len(data['features']):,}")

    return areas


def shared_border(a, b):
    return shapely.intersection(a.boundary, b.boundary, grid_size=GRID_SIZE).length


def split_municipality(municipality, postal_areas, statistics):
    whole = municipality["geometry"]

    pieces = []

    for area in postal_areas:
        piece = polygonal(shapely.intersection(whole, area["geometry"], grid_size=GRID_SIZE))

        if piece is not None:
            pieces.append({"postal_code": area["postal_code"], "geometry": piece})

    if not pieces:
        statistics["whole_municipalities"] += 1

        return [{"postal_code": None, "geometry": whole}]

    covered = shapely.union_all([piece["geometry"] for piece in pieces], grid_size=GRID_SIZE)

    leftover = polygonal(shapely.difference(whole, covered, grid_size=GRID_SIZE))

    if leftover is not None:
        for part in shapely.get_parts(leftover):
            borders = [shared_border(part, piece["geometry"]) for piece in pieces]

            if max(borders) > 0:
                target = pieces[int(np.argmax(borders))]
                statistics["leftover_by_border"] += 1
            else:
                target = min(pieces, key=lambda piece: piece["geometry"].distance(part))
                statistics["leftover_by_distance"] += 1

            target["geometry"] = polygonal(
                shapely.union(target["geometry"], part, grid_size=GRID_SIZE)
            )

    return pieces


def validate(municipality, units):
    # Area shares within one municipality, so degrees are fine here.
    whole = municipality["geometry"]
    geometries = [unit["geometry"] for unit in units]

    union = shapely.union_all(geometries, grid_size=GRID_SIZE)

    total = sum(geometry.area for geometry in geometries)
    covered = shapely.intersection(union, whole, grid_size=GRID_SIZE).area

    coverage = covered / whole.area * 100
    overlap = (total - union.area) / whole.area * 100

    if coverage < MIN_COVERAGE or overlap > 100 - MIN_COVERAGE:
        raise ValueError(
            f"{municipality['name']}: Units cover {coverage:.4f}% with "
            f"{overlap:.4f}% overlap."
        )

    return coverage


def renode(features, municipalities):
    """Rebuild the units from globally noded faces, so neighbours share vertices.

    Units clipped from different municipalities meet along municipal borders,
    where one side can carry vertices the other lacks. Noding all unit
    boundaries together and rebuilding each unit from the faces inside it
    gives a valid coverage.
    """
    started = time.perf_counter()

    geometries = [shape(feature["geometry"]) for feature in features]

    lines = shapely.union_all(
        [geometry.boundary for geometry in geometries],
        grid_size=GRID_SIZE,
    )

    faces = list(shapely.get_parts(shapely.polygonize(list(shapely.get_parts(lines)))))

    points = np.array([face.representative_point() for face in faces], dtype=object)

    tree = STRtree(geometries)
    face_indices, unit_indices = tree.query(points, predicate="within")

    owners = defaultdict(list)
    assigned = set()

    for face_index, unit_index in zip(face_indices, unit_indices):
        if face_index in assigned:
            continue

        assigned.add(face_index)
        owners[int(unit_index)].append(faces[int(face_index)])

    # Faces inside a municipality that no unit claims are slivers left by
    # the overlays; they join the unit they share the longest border with.
    municipality_tree = STRtree([municipality["geometry"] for municipality in municipalities])

    filled = 0

    for face_index, face in enumerate(faces):
        if face_index in assigned:
            continue

        if not len(municipality_tree.query(face.representative_point(), predicate="within")):
            continue

        candidates = tree.query(face, predicate="intersects")

        borders = [
            shared_border(face, geometries[int(candidate)])
            for candidate in candidates
        ]

        if not borders or max(borders) <= 0:
            raise ValueError("A sliver face has no neighbouring unit.")

        owners[int(candidates[int(np.argmax(borders))])].append(face)
        assigned.add(face_index)
        filled += 1

    for index, feature in enumerate(features):
        if not owners[index]:
            raise ValueError(f"{feature['id']}: No faces after noding.")

        geometry = polygonal(
            shapely.coverage_union_all(np.array(owners[index], dtype=object))
        )

        before = geometries[index].area

        if abs(geometry.area - before) / before > 1e-4:
            raise ValueError(f"{feature['id']}: Area changed by noding.")

        feature["geometry"] = mapping(geometry)

    print(
        f"Noded faces: {len(faces):,} "
        f"(slivers filled {filled:,}, outside {len(faces) - len(assigned):,}), "
        f"{time.perf_counter() - started:.1f} seconds"
    )


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    started = time.perf_counter()

    print_heading("FINLAND ROAD NUMBERING UNITS")

    municipalities = load_municipalities()
    postal_areas = load_postal_areas()

    statistics = Counter()
    features = []
    minimum_coverage = 100.0

    for municipality in municipalities:
        units = split_municipality(municipality, postal_areas[municipality["code"]], statistics)

        minimum_coverage = min(minimum_coverage, validate(municipality, units))

        for unit in units:
            unit_id = f"{municipality['code']}-{unit['postal_code'] or 'all'}"

            features.append({
                "type": "Feature",
                "id": unit_id,
                "properties": {
                    "unit": unit_id,
                    "municipality": municipality["name"],
                    "postal_code": unit["postal_code"],
                },
                "geometry": mapping(unit["geometry"]),
            })

    renode(features, municipalities)

    ids = [feature["id"] for feature in features]

    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate unit ids.")

    geometries = np.array([shape(feature["geometry"]) for feature in features], dtype=object)

    valid = bool(shapely.coverage_is_valid(geometries))

    print(f"Unit coverage valid: {valid}")

    if not valid:
        raise ValueError("Unit coverage is invalid.")

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    OUTPUT_PATH.write_text(
        json.dumps(
            {"type": "FeatureCollection", "features": features},
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print_heading("PROCESSING SUMMARY")

    print(f"Units: {len(features):,}")

    for key, count in sorted(statistics.items()):
        print(f"  {key}: {count:,}")

    print(f"Minimum municipality coverage: {minimum_coverage:.4f}%")
    print(f"Output: {OUTPUT_PATH.relative_to(ROOT)} ({OUTPUT_PATH.stat().st_size / 1e6:.2f} MB)")
    print(f"Processing time: {time.perf_counter() - started:.2f} seconds")

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()
