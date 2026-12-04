"""
Process France's traditional geographic telephone area codes.

Uses original administrative geometries at three levels:
    ADM2 — Departments
    ADM3 — Arrondissements
    ADM5 — Municipal arrondissements of Marseille

Five departments are subdivided using arrondissement boundaries.
Marseille city is reconstructed from its 16 municipal
arrondissements.

Gironde is the only region with multiple accepted area codes.

All dissolving and subdivision operations are performed before
geometry simplification.

Inputs:
    data/raw/countries/france/geoBoundaries-FRA-ADM2.geojson
    data/raw/countries/france/geoBoundaries-FRA-ADM3.geojson
    data/raw/countries/france/geoBoundaries-FRA-ADM5.geojson
    public/data/countries/france/geojson/departments.geojson
    public/data/countries/france/geojson/arrondissements.geojson

Outputs:
    public/data/countries/france/geojson/area-codes.geojson
    public/data/countries/france/geojson/area-code-prefixes.geojson

Usage:
    python scripts/countries/europe/france/process/area-codes.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import json
import unicodedata

import ijson

from shapely import get_num_coordinates, make_valid
from shapely.geometry import shape, mapping
from shapely.ops import unary_union
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/france"

OUTPUT_DIR = ROOT / "public/data/countries/france/geojson"


# ---------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------

SIMPLIFY_TOLERANCE = 0.005

EXPECTED_DEPARTMENT_COUNT = 96

EXPECTED_PREFIX_COUNTS = {
    "01": 8,
    "02": 20,
    "03": 23,
    "04": 25,
    "05": 20,
}

SUBDIVIDED_DEPARTMENTS = {
    "13",  # Bouches-du-Rhône
    "38",  # Isère
    "54",  # Meurthe-et-Moselle
    "59",  # Nord
    "69",  # Rhône
}

NAME_OVERRIDES = {
    "Côtes d'Armor": "Côtes-d'Armor",
}

MARSEILLE_ARRONDISSEMENT_ID = "44848369B38270006069559"

# Geographic area tolerance in square degrees.
AREA_EPSILON = 1e-9


# ---------------------------------------------------------------------
# Department area code assignments
# ---------------------------------------------------------------------

# Departments subdivided using ADM3 are omitted from this mapping.

DEPARTMENT_AREA_CODES = {
    # 01 — Île-de-France
    "75": ("01",),             # Paris
    "77": ("01",),             # Seine-et-Marne
    "78": ("01",),             # Yvelines
    "91": ("01",),             # Essonne
    "92": ("01",),             # Hauts-de-Seine
    "93": ("01",),             # Seine-Saint-Denis
    "94": ("01",),             # Val-de-Marne
    "95": ("01",),             # Val-d'Oise

    # 02 — Northwestern France
    "14": ("02-31",),          # Calvados
    "18": ("02-48",),          # Cher
    "22": ("02-96",),          # Côtes-d'Armor
    "27": ("02-32",),          # Eure
    "28": ("02-37",),          # Eure-et-Loir
    "29": ("02-98",),          # Finistère
    "35": ("02-99",),          # Ille-et-Vilaine
    "36": ("02-54",),          # Indre
    "37": ("02-47",),          # Indre-et-Loire
    "41": ("02-54",),          # Loir-et-Cher
    "44": ("02-40",),          # Loire-Atlantique
    "45": ("02-38",),          # Loiret
    "49": ("02-41",),          # Maine-et-Loire
    "50": ("02-33",),          # Manche
    "53": ("02-43",),          # Mayenne
    "56": ("02-97",),          # Morbihan
    "61": ("02-33",),          # Orne
    "72": ("02-43",),          # Sarthe
    "76": ("02-35",),          # Seine-Maritime
    "85": ("02-51",),          # Vendée

    # 03 — Northeastern France
    "02": ("03-23",),          # Aisne
    "08": ("03-24",),          # Ardennes
    "10": ("03-25",),          # Aube
    "21": ("03-80",),          # Côte-d'Or
    "25": ("03-81",),          # Doubs
    "39": ("03-84",),          # Jura
    "51": ("03-26",),          # Marne
    "52": ("03-25",),          # Haute-Marne
    "55": ("03-29",),          # Meuse
    "57": ("03-87",),          # Moselle
    "58": ("03-86",),          # Nièvre
    "60": ("03-44",),          # Oise
    "62": ("03-21",),          # Pas-de-Calais
    "67": ("03-88",),          # Bas-Rhin
    "68": ("03-89",),          # Haut-Rhin
    "70": ("03-84",),          # Haute-Saône
    "71": ("03-85",),          # Saône-et-Loire
    "80": ("03-22",),          # Somme
    "88": ("03-29",),          # Vosges
    "89": ("03-86",),          # Yonne
    "90": ("03-84",),          # Territoire de Belfort

    # 04 — Southeastern France
    "01": ("04-74",),          # Ain
    "03": ("04-70",),          # Allier
    "04": ("04-92",),          # Alpes-de-Haute-Provence
    "05": ("04-92",),          # Hautes-Alpes
    "06": ("04-93",),          # Alpes-Maritimes
    "07": ("04-75",),          # Ardèche
    "11": ("04-68",),          # Aude
    "15": ("04-71",),          # Cantal
    "2A": ("04-95",),          # Corse-du-Sud
    "2B": ("04-95",),          # Haute-Corse
    "26": ("04-75",),          # Drôme
    "30": ("04-66",),          # Gard
    "34": ("04-67",),          # Hérault
    "42": ("04-77",),          # Loire
    "43": ("04-71",),          # Haute-Loire
    "48": ("04-66",),          # Lozère
    "63": ("04-73",),          # Puy-de-Dôme
    "66": ("04-68",),          # Pyrénées-Orientales
    "73": ("04-79",),          # Savoie
    "74": ("04-50",),          # Haute-Savoie
    "83": ("04-94",),          # Var
    "84": ("04-90",),          # Vaucluse

    # 05 — Southwestern France
    "09": ("05-61",),          # Ariège
    "12": ("05-65",),          # Aveyron
    "16": ("05-45",),          # Charente
    "17": ("05-46",),          # Charente-Maritime
    "19": ("05-55",),          # Corrèze
    "23": ("05-55",),          # Creuse
    "24": ("05-53",),          # Dordogne
    "31": ("05-61",),          # Haute-Garonne
    "32": ("05-62",),          # Gers
    "33": ("05-56", "05-57"),   # Gironde
    "40": ("05-58",),          # Landes
    "46": ("05-65",),          # Lot
    "47": ("05-53",),          # Lot-et-Garonne
    "64": ("05-59",),          # Pyrénées-Atlantiques
    "65": ("05-62",),          # Hautes-Pyrénées
    "79": ("05-49",),          # Deux-Sèvres
    "81": ("05-63",),          # Tarn
    "82": ("05-63",),          # Tarn-et-Garonne
    "86": ("05-49",),          # Vienne
    "87": ("05-55",),          # Haute-Vienne
}


# ---------------------------------------------------------------------
# Arrondissement area code assignments
# ---------------------------------------------------------------------

ARRONDISSEMENT_AREA_CODES = {
    # Nord (59)
    "44848369B23089242581912": "03-27",  # Avesnes-sur-Helpe
    "44848369B39909336505085": "03-27",  # Cambrai
    "44848369B12311551435871": "03-27",  # Douai
    "44848369B55876549394052": "03-28",  # Dunkerque
    "44848369B30656648376570": "03-20",  # Lille
    "44848369B51773291035899": "03-27",  # Valenciennes

    # Meurthe-et-Moselle (54)
    "44848369B37689813407053": "03-83",  # Lunéville
    "44848369B71514304722236": "03-83",  # Nancy
    "44848369B78150904007002": "03-83",  # Toul
    "44848369B16928493483285": "03-82",  # Val de Briey

    # Rhône (69)
    "44848369B9559088186032": "04-78",   # Lyon
    "44848369B41200678995102": "04-72",  # Villefranche-sur-Saône

    # Isère (38)
    "44848369B24777956990755": "04-76",  # Grenoble
    "44848369B76093377586683": "04-74",  # La Tour-du-Pin
    "44848369B2356951900238": "04-74",   # Vienne

    # Bouches-du-Rhône (13)
    "44848369B67963939477529": "04-42",  # Aix-en-Provence
    "44848369B80024025842028": "04-90",  # Arles
    "44848369B67069995295363": "04-42",  # Istres
    "44848369B38270006069559": "04-42",  # Marseille remainder
}


# ---------------------------------------------------------------------
# Marseille municipal arrondissement identifiers
# ---------------------------------------------------------------------

MARSEILLE_COMMUNE_IDS = {
    "35783486B80789905558036",  # 1er
    "35783486B54314297501880",  # 2e
    "35783486B29180180998596",  # 3e
    "35783486B24178858466635",  # 4e
    "35783486B26705842546133",  # 5e
    "35783486B58547363534475",  # 6e
    "35783486B40991863827310",  # 7e
    "35783486B60398294023824",  # 8e
    "35783486B20706387968326",  # 9e
    "35783486B27577668054007",  # 10e
    "35783486B2246965868680",   # 11e
    "35783486B16926999705429",  # 12e
    "35783486B78462649619059",  # 13e
    "35783486B49485443030041",  # 14e
    "35783486B31810738441639",  # 15e
    "35783486B86171458933487",  # 16e
}


# ---------------------------------------------------------------------
# Geometry utilities
# ---------------------------------------------------------------------

def polygon_parts(geometry):
    """Extract polygonal components from a geometry."""

    if geometry.is_empty:
        return []

    if geometry.geom_type == "Polygon":
        return [geometry]

    if geometry.geom_type in {
        "MultiPolygon",
        "GeometryCollection",
    }:
        parts = []

        for part in geometry.geoms:
            parts.extend(polygon_parts(part))

        return parts

    return []


def prepare_geometry(geometry):
    """Return a valid, nonempty polygonal geometry."""

    if not geometry.is_valid:
        geometry = make_valid(geometry)

    if geometry.geom_type not in {
        "Polygon",
        "MultiPolygon",
    }:
        parts = polygon_parts(geometry)

        if not parts:
            raise ValueError(
                "Geometry has no polygonal components"
            )

        geometry = unary_union(parts)

    if geometry.is_empty:
        raise ValueError("Encountered an empty geometry")

    if not geometry.is_valid:
        raise ValueError("Encountered an invalid geometry")

    if geometry.geom_type not in {
        "Polygon",
        "MultiPolygon",
    }:
        raise ValueError(
            f"Unexpected geometry type: {geometry.geom_type}"
        )

    if geometry.area <= 0:
        raise ValueError("Geometry has no positive area")

    return geometry


def dissolve_geometries(geometries):
    """Dissolve geometries into one polygonal geometry."""

    geometries = list(geometries)

    if not geometries:
        raise ValueError("Cannot dissolve an empty geometry list")

    return prepare_geometry(
        unary_union(geometries)
    )


def simplify_geometry(geometry):
    """Simplify geometry while preserving individual topology."""

    return prepare_geometry(
        geometry.simplify(
            SIMPLIFY_TOLERANCE,
            preserve_topology=True,
        )
    )


def normalize_name(value):
    """Normalize administrative names."""

    if not isinstance(value, str):
        raise ValueError(f"Invalid administrative name: {value}")

    name = unicodedata.normalize("NFC", value).strip()

    if not name:
        raise ValueError("Encountered an empty name")

    return NAME_OVERRIDES.get(name, name)


# ---------------------------------------------------------------------
# Dataset loading
# ---------------------------------------------------------------------

def load_processed_properties(filename):
    """Load properties from a processed administrative dataset."""

    path = OUTPUT_DIR / filename

    properties = {}

    with path.open("rb") as file:
        items = ijson.items(
            file,
            "features.item.properties",
            use_float=True,
        )

        for item in items:
            admin_id = item["admin_id"]

            if admin_id in properties:
                raise ValueError(
                    f"Duplicate identifier in {filename}: {admin_id}"
                )

            properties[admin_id] = item

    return properties


def load_departments():
    """Load original department geometries and processed IDs."""

    print("\nLoading departments")

    metadata = load_processed_properties(
        "departments.geojson"
    )

    metadata_by_name = {
        normalize_name(item["name"]): item
        for item in metadata.values()
    }

    departments = {}

    path = RAW_DIR / "geoBoundaries-FRA-ADM2.geojson"

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            name = normalize_name(
                feature["properties"]["shapeName"]
            )

            if name not in metadata_by_name:
                raise ValueError(
                    f"Unknown raw department: {name}"
                )

            admin_id = metadata_by_name[name]["admin_id"]

            if admin_id in departments:
                raise ValueError(
                    f"Duplicate raw department: {admin_id}"
                )

            departments[admin_id] = {
                "admin_id": admin_id,
                "name": name,
                "geometry": prepare_geometry(
                    shape(feature["geometry"])
                ),
            }

    if len(departments) != EXPECTED_DEPARTMENT_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_DEPARTMENT_COUNT} departments, "
            f"found {len(departments)}"
        )

    if set(departments) != set(metadata):
        raise ValueError("Raw department coverage mismatch")

    print(f"  Loaded {len(departments)} departments")

    return departments


def load_selected_raw_geometries(level, selected_ids):
    """Load only the requested raw administrative geometries."""

    path = RAW_DIR / f"geoBoundaries-FRA-ADM{level}.geojson"

    selected_ids = set(selected_ids)

    geometries = {}

    print(
        f"\nLoading {len(selected_ids)} selected "
        f"ADM{level} geometries"
    )

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            properties = feature["properties"]

            admin_id = properties["shapeID"]

            if admin_id not in selected_ids:
                continue

            if admin_id in geometries:
                raise ValueError(
                    f"Duplicate raw ADM{level} ID: {admin_id}"
                )

            name = normalize_name(properties["shapeName"])

            geometries[admin_id] = {
                "admin_id": admin_id,
                "name": name,
                "geometry": prepare_geometry(
                    shape(feature["geometry"])
                ),
            }

            print(f"  Found {name}", flush=True)

    missing_ids = selected_ids - set(geometries)

    if missing_ids:
        raise ValueError(
            f"Missing ADM{level} identifiers: {missing_ids}"
        )

    print(f"  Loaded {len(geometries)} geometries")

    return geometries


def load_arrondissements():
    """Load raw arrondissements belonging to subdivided departments."""

    metadata = load_processed_properties(
        "arrondissements.geojson"
    )

    selected_metadata = {
        admin_id: item
        for admin_id, item in metadata.items()
        if item["department_id"] in SUBDIVIDED_DEPARTMENTS
    }

    expected_ids = set(ARRONDISSEMENT_AREA_CODES)

    actual_ids = set(selected_metadata)

    if expected_ids != actual_ids:
        raise ValueError(
            "Arrondissement assignment coverage mismatch: "
            f"missing={actual_ids - expected_ids}, "
            f"unexpected={expected_ids - actual_ids}"
        )

    arrondissements = load_selected_raw_geometries(
        3,
        expected_ids,
    )

    for admin_id, arrondissement in arrondissements.items():
        item = selected_metadata[admin_id]

        arrondissement["department_id"] = item["department_id"]
        arrondissement["department"] = item["department"]

        if arrondissement["name"] != item["name"]:
            raise ValueError(
                f"Arrondissement name mismatch: {admin_id}"
            )

    return arrondissements


# ---------------------------------------------------------------------
# Marseille city construction
# ---------------------------------------------------------------------

def build_marseille_city():
    """Dissolve the 16 municipal arrondissements of Marseille."""

    print("\nReconstructing Marseille city")

    communes = load_selected_raw_geometries(
        5,
        MARSEILLE_COMMUNE_IDS,
    )

    if len(communes) != 16:
        raise ValueError(
            f"Expected 16 Marseille communes, found {len(communes)}"
        )

    expected_names = {
        "Marseille 1er Arrondissement",
        *{
            f"Marseille {number}e Arrondissement"
            for number in range(2, 17)
        },
    }

    actual_names = {
        commune["name"]
        for commune in communes.values()
    }

    if actual_names != expected_names:
        raise ValueError(
            "Marseille municipal arrondissement name mismatch: "
            f"missing={expected_names - actual_names}, "
            f"unexpected={actual_names - expected_names}"
        )

    geometry = dissolve_geometries(
        commune["geometry"]
        for commune in communes.values()
    )

    print("  All 16 municipal arrondissements dissolved")

    print(
        f"  Coordinates: "
        f"{get_num_coordinates(geometry):,}"
    )

    return geometry


# ---------------------------------------------------------------------
# Assignment validation
# ---------------------------------------------------------------------

def validate_assignments(departments, arrondissements):
    """Validate department and arrondissement assignment coverage."""

    print("\nValidating area code assignments")

    whole_department_ids = set(DEPARTMENT_AREA_CODES)

    subdivided_ids = SUBDIVIDED_DEPARTMENTS

    if whole_department_ids & subdivided_ids:
        raise ValueError(
            "A department is assigned both as a whole and subdivided"
        )

    if whole_department_ids | subdivided_ids != set(departments):
        raise ValueError("Department assignment coverage mismatch")

    arrondissement_department_ids = {
        arrondissement["department_id"]
        for arrondissement in arrondissements.values()
    }

    if arrondissement_department_ids != subdivided_ids:
        raise ValueError(
            "Subdivided department coverage mismatch"
        )

    multiple_code_departments = {
        admin_id
        for admin_id, codes in DEPARTMENT_AREA_CODES.items()
        if len(codes) > 1
    }

    if multiple_code_departments != {"33"}:
        raise ValueError(
            "Gironde must be the only multi-answer department"
        )

    all_codes = {
        code
        for codes in DEPARTMENT_AREA_CODES.values()
        for code in codes
    }

    all_codes.update(ARRONDISSEMENT_AREA_CODES.values())

    all_codes.add("04-91")

    for code in all_codes:
        if code == "01":
            continue

        if (
            len(code) != 5
            or code[:2] not in {"02", "03", "04", "05"}
            or code[2] != "-"
            or not code[3:].isdigit()
        ):
            raise ValueError(f"Invalid area code: {code}")

    print(
        f"  Whole departments: "
        f"{len(whole_department_ids)}"
    )

    print(
        f"  Subdivided departments: "
        f"{len(subdivided_ids)}"
    )

    print(
        f"  Assigned arrondissements: "
        f"{len(arrondissements)}"
    )

    print(f"  Unique detailed codes: {len(all_codes)}")

    return all_codes


# ---------------------------------------------------------------------
# Detailed geographic assignments
# ---------------------------------------------------------------------

def create_assignment(
    name,
    department_id,
    codes,
    geometry,
):
    """Create an individual geographic area code assignment."""

    codes = tuple(sorted(codes))

    prefixes = {
        code[:2]
        for code in codes
    }

    if len(prefixes) != 1:
        raise ValueError(
            f"Assignment spans multiple telephone zones: {name}"
        )

    return {
        "name": name,
        "department_id": department_id,
        "area_codes": codes,
        "prefix": next(iter(prefixes)),
        "geometry": prepare_geometry(geometry),
    }


def build_department_subdivisions(
    department,
    arrondissements,
    marseille_city,
):
    """
    Partition a department using its original arrondissements.

    Clip arrondissement geometries to the parent department.
    Resolve minor overlaps and assign uncovered boundary
    fragments to the nearest existing subdivision.
    """

    department_id = department["admin_id"]

    department_geometry = department["geometry"]

    members = sorted(
        (
            arrondissement
            for arrondissement in arrondissements.values()
            if arrondissement["department_id"] == department_id
        ),
        key=lambda item: item["admin_id"],
    )

    if not members:
        raise ValueError(
            f"No arrondissements for {department['name']}"
        )

    print(
        f"\n  Subdividing {department['name']} "
        f"({department_id})"
    )

    assignments = []

    assigned_geometry = None

    overlap_area = 0.0

    for arrondissement in members:
        admin_id = arrondissement["admin_id"]

        geometry = prepare_geometry(
            arrondissement["geometry"].intersection(
                department_geometry
            )
        )

        if assigned_geometry is not None:
            overlap_area += geometry.intersection(
                assigned_geometry
            ).area

            geometry = prepare_geometry(
                geometry.difference(assigned_geometry)
            )

        if assigned_geometry is None:
            assigned_geometry = geometry

        else:
            assigned_geometry = dissolve_geometries([
                assigned_geometry,
                geometry,
            ])

        code = ARRONDISSEMENT_AREA_CODES[admin_id]

        if admin_id == MARSEILLE_ARRONDISSEMENT_ID:
            city_geometry = prepare_geometry(
                marseille_city.intersection(geometry)
            )

            remainder_geometry = prepare_geometry(
                geometry.difference(city_geometry)
            )

            city_coverage = (
                city_geometry.area / marseille_city.area * 100
            )

            print(
                f"    Marseille city coverage after clipping: "
                f"{city_coverage:.6f}%"
            )

            if city_coverage < 99:
                raise ValueError(
                    "Unexpectedly large Marseille clipping loss"
                )

            assignments.append(
                create_assignment(
                    "Marseille",
                    department_id,
                    ("04-91",),
                    city_geometry,
                )
            )

            assignments.append(
                create_assignment(
                    "Marseille arrondissement (excluding city)",
                    department_id,
                    (code,),
                    remainder_geometry,
                )
            )

            print("    Marseille city -> 04-91")
            print("    Marseille remainder -> 04-42")

        else:
            assignments.append(
                create_assignment(
                    arrondissement["name"],
                    department_id,
                    (code,),
                    geometry,
                )
            )

            print(
                f"    {arrondissement['name']} -> {code}"
            )

    # Identify any gaps caused by differences between the raw
    # ADM2 and ADM3 boundaries.

    uncovered = department_geometry.difference(
        assigned_geometry
    )

    uncovered_area = uncovered.area

    uncovered_percentage = (
        uncovered_area / department_geometry.area * 100
    )

    overlap_percentage = (
        overlap_area / department_geometry.area * 100
    )

    print(
        f"    Original subdivision overlap: "
        f"{overlap_percentage:.8f}%"
    )

    print(
        f"    Uncovered department area: "
        f"{uncovered_percentage:.8f}%"
    )

    # Large discrepancies should be inspected manually rather
    # than automatically assigned.

    if uncovered_percentage > 1:
        raise ValueError(
            f"Excessive subdivision coverage gap in "
            f"{department['name']}"
        )

    if overlap_percentage > 1:
        raise ValueError(
            f"Excessive subdivision overlap in "
            f"{department['name']}"
        )

    uncovered_parts = polygon_parts(uncovered)

    if uncovered_parts:
        print(
            f"    Assigning {len(uncovered_parts):,} "
            f"uncovered boundary fragments"
        )

        additions = defaultdict(list)

        for part in uncovered_parts:
            if part.area <= 0:
                continue

            # Prefer the subdivision sharing the longest
            # boundary with the uncovered fragment.

            shared_lengths = [
                part.boundary.intersection(
                    assignment["geometry"].boundary
                ).length
                for assignment in assignments
            ]

            if max(shared_lengths) > 0:
                best_index = max(
                    range(len(assignments)),
                    key=lambda index: shared_lengths[index],
                )

            else:
                best_index = min(
                    range(len(assignments)),
                    key=lambda index: part.distance(
                        assignments[index]["geometry"]
                    ),
                )

            additions[best_index].append(part)

        for index, parts in additions.items():
            assignments[index]["geometry"] = dissolve_geometries([
                assignments[index]["geometry"],
                *parts,
            ])

    reconstructed = dissolve_geometries(
        assignment["geometry"]
        for assignment in assignments
    )

    difference_area = department_geometry.symmetric_difference(
        reconstructed
    ).area

    print(
        f"    Final coverage difference: "
        f"{difference_area:.12f} deg²"
    )

    if difference_area > AREA_EPSILON:
        raise ValueError(
            f"Department reconstruction mismatch: "
            f"{department['name']}"
        )

    return assignments


def build_assignments(
    departments,
    arrondissements,
    marseille_city,
):
    """Build detailed telephone region assignments."""

    print("\nBuilding detailed geographic assignments")

    assignments = []

    for department_id, department in sorted(
        departments.items()
    ):
        if department_id in SUBDIVIDED_DEPARTMENTS:
            assignments.extend(
                build_department_subdivisions(
                    department,
                    arrondissements,
                    marseille_city,
                )
            )

        else:
            assignments.append(
                create_assignment(
                    department["name"],
                    department_id,
                    DEPARTMENT_AREA_CODES[department_id],
                    department["geometry"],
                )
            )

    print(
        f"\n  Total geographic assignments: "
        f"{len(assignments)}"
    )

    return assignments


# ---------------------------------------------------------------------
# Detailed area code features
# ---------------------------------------------------------------------

def build_area_code_features(assignments):
    """Dissolve all geographic assignments sharing identical codes."""

    print("\nDissolving detailed area code regions")

    groups = defaultdict(list)

    for assignment in assignments:
        groups[assignment["area_codes"]].append(assignment)

    features = []

    for index, (codes, members) in enumerate(
        sorted(groups.items()),
        start=1,
    ):
        names = sorted(
            {
                member["name"]
                for member in members
            },
            key=str.casefold,
        )

        geometry = dissolve_geometries(
            member["geometry"]
            for member in members
        )

        feature_id = "_".join(codes)

        if codes == ("01",):
            name = "Île-de-France"

        else:
            name = " / ".join(names)

        features.append({
            "id": feature_id,
            "properties": {
                "id": feature_id,
                "area_codes": list(codes),
                "prefix": codes[0][:2],
                "name": name,
            },
            "geometry": geometry,
        })

        print(
            f"  [{index}/{len(groups)}] "
            f"{', '.join(codes)}: {name}",
            flush=True,
        )

    print(f"  Detailed features: {len(features)}")

    return features


# ---------------------------------------------------------------------
# Two-digit area code features
# ---------------------------------------------------------------------

def build_prefix_features(departments, assignments):
    """Dissolve original departments by telephone zone."""

    print("\nDissolving two-digit telephone zones")

    department_prefixes = defaultdict(set)

    for assignment in assignments:
        department_prefixes[
            assignment["department_id"]
        ].add(assignment["prefix"])

    groups = defaultdict(list)

    for department_id, department in departments.items():
        prefixes = department_prefixes[department_id]

        if len(prefixes) != 1:
            raise ValueError(
                f"Department has invalid prefix assignments: "
                f"{department['name']}"
            )

        prefix = next(iter(prefixes))

        groups[prefix].append(department)

    actual_counts = {
        prefix: len(members)
        for prefix, members in groups.items()
    }

    if actual_counts != EXPECTED_PREFIX_COUNTS:
        raise ValueError(
            f"Unexpected prefix department counts: {actual_counts}"
        )

    features = []

    for prefix, members in sorted(groups.items()):
        print(
            f"  Dissolving {prefix}: "
            f"{len(members)} departments",
            flush=True,
        )

        geometry = dissolve_geometries(
            member["geometry"]
            for member in members
        )

        features.append({
            "id": prefix,
            "properties": {
                "area_code": prefix,
            },
            "geometry": geometry,
        })

    return features


# ---------------------------------------------------------------------
# Geographic validation
# ---------------------------------------------------------------------

def measure_overlaps(features):
    """Measure positive-area overlaps between output features."""

    geometries = [
        feature["geometry"]
        for feature in features
    ]

    tree = STRtree(geometries)

    overlap_count = 0

    total_overlap_area = 0.0

    largest_overlap = 0.0

    largest_pair = None

    for index, geometry in enumerate(geometries):
        candidates = tree.query(
            geometry,
            predicate="intersects",
        )

        for candidate in candidates:
            candidate = int(candidate)

            if candidate <= index:
                continue

            area = geometry.intersection(
                geometries[candidate]
            ).area

            if area <= AREA_EPSILON:
                continue

            overlap_count += 1

            total_overlap_area += area

            if area > largest_overlap:
                largest_overlap = area

                largest_pair = (
                    features[index]["id"],
                    features[candidate]["id"],
                )

    return {
        "count": overlap_count,
        "total_area": total_overlap_area,
        "largest_area": largest_overlap,
        "largest_pair": largest_pair,
    }


def validate_geographic_coverage(
    features,
    reference_geometry,
    label,
    strict,
):
    """Validate geographic coverage and feature overlaps."""

    print(f"\n  {label}")

    ids = [
        feature["id"]
        for feature in features
    ]

    if len(ids) != len(set(ids)):
        raise ValueError(f"Duplicate feature IDs in {label}")

    for feature in features:
        prepare_geometry(feature["geometry"])

    coverage = dissolve_geometries(
        feature["geometry"]
        for feature in features
    )

    missing_area = reference_geometry.difference(
        coverage
    ).area

    extra_area = coverage.difference(
        reference_geometry
    ).area

    difference_area = missing_area + extra_area

    difference_percentage = (
        difference_area / reference_geometry.area * 100
    )

    overlaps = measure_overlaps(features)

    print(f"    Features: {len(features)}")

    print(f"    Missing area: {missing_area:.10f} deg²")

    print(f"    Extra area: {extra_area:.10f} deg²")

    print(
        f"    Coverage difference: "
        f"{difference_percentage:.8f}%"
    )

    print(
        f"    Overlapping feature pairs: "
        f"{overlaps['count']}"
    )

    print(
        f"    Total pairwise overlap area: "
        f"{overlaps['total_area']:.10f} deg²"
    )

    if overlaps["largest_pair"] is not None:
        first, second = overlaps["largest_pair"]

        print(
            f"    Largest overlap: {first} / {second} "
            f"({overlaps['largest_area']:.10f} deg²)"
        )

    if strict:
        if difference_area > AREA_EPSILON:
            raise ValueError(
                f"Raw geographic coverage mismatch: {label}"
            )

        if overlaps["total_area"] > AREA_EPSILON:
            raise ValueError(
                f"Raw geographic overlap detected: {label}"
            )


def validate_area_codes(features, expected_codes):
    """Validate detailed question and multi-answer coverage."""

    actual_codes = {
        code
        for feature in features
        for code in feature["properties"]["area_codes"]
    }

    if actual_codes != expected_codes:
        raise ValueError(
            "Detailed area code coverage mismatch: "
            f"missing={expected_codes - actual_codes}, "
            f"unexpected={actual_codes - expected_codes}"
        )

    multi_answer_features = [
        feature
        for feature in features
        if len(feature["properties"]["area_codes"]) > 1
    ]

    if len(multi_answer_features) != 1:
        raise ValueError(
            "Expected exactly one multi-answer feature"
        )

    gironde = multi_answer_features[0]

    if gironde["properties"]["area_codes"] != [
        "05-56",
        "05-57",
    ]:
        raise ValueError(
            "Unexpected multi-answer area codes"
        )

    if gironde["properties"]["name"] != "Gironde":
        raise ValueError(
            "Gironde must be the only multi-answer region"
        )

    if len(features) != len(actual_codes) - 1:
        raise ValueError(
            "Unexpected detailed feature-to-question ratio"
        )

    print("\n  All detailed area codes represented")

    print("  Gironde is the only multi-answer feature")


# ---------------------------------------------------------------------
# Simplification and GeoJSON writing
# ---------------------------------------------------------------------

def simplify_features(features):
    """Simplify all features after dissolving their raw geometries."""

    simplified_features = []

    for feature in features:
        simplified_features.append({
            **feature,
            "geometry": simplify_geometry(
                feature["geometry"]
            ),
        })

    return simplified_features


def write_geojson(filename, features):
    """Write validated features as compact GeoJSON."""

    path = OUTPUT_DIR / filename

    temporary_path = path.with_suffix(".geojson.tmp")

    collection = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": feature["id"],
                "properties": feature["properties"],
                "geometry": mapping(feature["geometry"]),
            }
            for feature in features
        ],
    }

    try:
        with temporary_path.open(
            "w",
            encoding="utf-8",
            newline="\n",
        ) as file:
            json.dump(
                collection,
                file,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )

        temporary_path.replace(path)

    finally:
        temporary_path.unlink(missing_ok=True)

    size = path.stat().st_size

    print(f"\nWriting {filename}")

    print(f"  Features: {len(features)}")

    print(f"  File size: {size / 1_000_000:.2f} MB")

    return size


# ---------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------

def print_simplification_summary(
    original,
    simplified,
    label,
):
    """Print coordinate reduction statistics."""

    original_count = sum(
        get_num_coordinates(feature["geometry"])
        for feature in original
    )

    simplified_count = sum(
        get_num_coordinates(feature["geometry"])
        for feature in simplified
    )

    reduction = (
        1 - simplified_count / original_count
    ) * 100

    print(f"\n  {label}")

    print(f"    Original coordinates: {original_count:,}")

    print(f"    Simplified coordinates: {simplified_count:,}")

    print(f"    Coordinate reduction: {reduction:.2f}%")


def print_question_summary(features):
    """Print detailed question counts by telephone zone."""

    groups = defaultdict(set)

    for feature in features:
        properties = feature["properties"]

        groups[properties["prefix"]].update(
            properties["area_codes"]
        )

    print("\nDETAILED AREA CODE QUESTIONS")
    print("-" * 60)

    total = 0

    for prefix, codes in sorted(groups.items()):
        print(f"  {prefix}: {len(codes)} questions")

        print(f"    {', '.join(sorted(codes))}")

        total += len(codes)

    print("-" * 60)

    print(f"  Total detailed questions: {total}")

    return total


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main():
    print("FRANCE TELEPHONE AREA CODE PROCESSING")

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    departments = load_departments()

    arrondissements = load_arrondissements()

    marseille_city = build_marseille_city()

    expected_codes = validate_assignments(
        departments,
        arrondissements,
    )

    assignments = build_assignments(
        departments,
        arrondissements,
        marseille_city,
    )

    detailed_features = build_area_code_features(
        assignments
    )

    prefix_features = build_prefix_features(
        departments,
        assignments,
    )

    print("\nBuilding metropolitan France reference geometry")

    reference_geometry = dissolve_geometries(
        department["geometry"]
        for department in departments.values()
    )

    print("\nVALIDATING RAW GEOGRAPHIES")
    print("-" * 60)

    validate_area_codes(
        detailed_features,
        expected_codes,
    )

    validate_geographic_coverage(
        detailed_features,
        reference_geometry,
        "Detailed area codes",
        strict=True,
    )

    validate_geographic_coverage(
        prefix_features,
        reference_geometry,
        "Two-digit prefixes",
        strict=True,
    )

    print("\nSIMPLIFYING GEOGRAPHIES")
    print("-" * 60)

    print(f"  Tolerance: {SIMPLIFY_TOLERANCE}")

    simplified_detailed = simplify_features(
        detailed_features
    )

    simplified_prefixes = simplify_features(
        prefix_features
    )

    print_simplification_summary(
        detailed_features,
        simplified_detailed,
        "Detailed area codes",
    )

    print_simplification_summary(
        prefix_features,
        simplified_prefixes,
        "Two-digit prefixes",
    )

    print("\nVALIDATING SIMPLIFIED GEOGRAPHIES")
    print("-" * 60)

    validate_geographic_coverage(
        simplified_detailed,
        reference_geometry,
        "Detailed area codes",
        strict=False,
    )

    validate_geographic_coverage(
        simplified_prefixes,
        reference_geometry,
        "Two-digit prefixes",
        strict=False,
    )

    detailed_size = write_geojson(
        "area-codes.geojson",
        simplified_detailed,
    )

    prefix_size = write_geojson(
        "area-code-prefixes.geojson",
        simplified_prefixes,
    )

    question_count = print_question_summary(
        simplified_detailed
    )

    print("\n" + "=" * 70)
    print("FINAL OUTPUT SUMMARY")
    print("=" * 70)

    print(
        f"  area-codes.geojson: "
        f"{len(simplified_detailed)} features | "
        f"{question_count} questions | "
        f"{detailed_size / 1_000_000:.2f} MB"
    )

    print(
        f"  area-code-prefixes.geojson: "
        f"{len(simplified_prefixes)} features | "
        f"{len(simplified_prefixes)} questions | "
        f"{prefix_size / 1_000_000:.2f} MB"
    )

    print("-" * 70)

    print(
        f"  Total: "
        f"{question_count + len(simplified_prefixes)} questions | "
        f"{(detailed_size + prefix_size) / 1_000_000:.2f} MB"
    )

    print("\nAll mandatory validation checks passed.")


if __name__ == "__main__":
    main()