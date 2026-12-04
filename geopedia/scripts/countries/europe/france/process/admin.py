"""
Process France's administrative boundary datasets.

Processes ADM1, ADM2, ADM3, and ADM5 into GeoPedia-compatible
GeoJSON datasets covering metropolitan France and Corsica.

Administrative hierarchy:
    Region
    Department
    Arrondissement
    Commune

Features:
    - Streaming JSON parsing.
    - Overseas commune exclusion.
    - Department number identifiers.
    - Spatial parent assignment using original geometries.
    - Hierarchical administrative metadata.
    - Duplicate name resolution.
    - Topology-preserving geometry simplification.
    - Automatic ADM5 file size adjustment.
    - Geometry and hierarchy validation.

Inputs:
    data/raw/countries/france/geoBoundaries-FRA-ADM1.geojson
    data/raw/countries/france/geoBoundaries-FRA-ADM2.geojson
    data/raw/countries/france/geoBoundaries-FRA-ADM3.geojson
    data/raw/countries/france/geoBoundaries-FRA-ADM5.geojson

Outputs:
    public/data/countries/france/geojson/regions.geojson
    public/data/countries/france/geojson/departments.geojson
    public/data/countries/france/geojson/arrondissements.geojson
    public/data/countries/france/geojson/communes.geojson

Usage:
    python scripts/countries/europe/france/process/admin.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import gc
import json
import unicodedata

import ijson

from pyproj import Transformer

from shapely import (
    get_num_coordinates,
    make_valid,
    prepare,
    set_precision,
)

from shapely.geometry import shape, mapping
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/france"

OUTPUT_DIR = ROOT / "public/data/countries/france/geojson"


# ---------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------

ADMIN_LEVELS = {
    1: "regions",
    2: "departments",
    3: "arrondissements",
    5: "communes",
}

EXPECTED_RAW_COUNTS = {
    1: 13,
    2: 96,
    3: 320,
    5: 35010,
}

EXPECTED_COUNTS = {
    1: 13,
    2: 96,
    3: 320,
    5: 34881,
}

SIMPLIFY_TOLERANCES = {
    1: 0.005,
    2: 0.002,
    3: 0.0015,
    5: 0.0015,
}

METROPOLITAN_BOUNDS = (
    -6.0,
    41.0,
    10.0,
    52.0,
)

LOW_OVERLAP_THRESHOLD = 90.0

MAX_COMMUNES_FILE_SIZE = 40_000_000

MAX_COMMUNES_SIMPLIFY_TOLERANCE = 0.005

COMMUNES_TOLERANCE_MULTIPLIER = 1.25

COMMUNES_COORDINATE_GRID = 0.000001

PROGRESS_INTERVAL = 2500


# Equal-area projection centered on metropolitan France.
PROJECT = Transformer.from_crs(
    "EPSG:4326",
    (
        "+proj=laea "
        "+lat_0=46.5 "
        "+lon_0=2.5 "
        "+datum=WGS84 "
        "+units=m "
        "+no_defs"
    ),
    always_xy=True,
).transform


# ---------------------------------------------------------------------
# Department identifiers
# ---------------------------------------------------------------------

DEPARTMENT_CODES = {
    "Ain": "01",
    "Aisne": "02",
    "Allier": "03",
    "Alpes-de-Haute-Provence": "04",
    "Hautes-Alpes": "05",
    "Alpes-Maritimes": "06",
    "Ardèche": "07",
    "Ardennes": "08",
    "Ariège": "09",
    "Aube": "10",
    "Aude": "11",
    "Aveyron": "12",
    "Bouches-du-Rhône": "13",
    "Calvados": "14",
    "Cantal": "15",
    "Charente": "16",
    "Charente-Maritime": "17",
    "Cher": "18",
    "Corrèze": "19",
    "Corse-du-Sud": "2A",
    "Haute-Corse": "2B",
    "Côte-d'Or": "21",
    "Côtes-d'Armor": "22",
    "Creuse": "23",
    "Dordogne": "24",
    "Doubs": "25",
    "Drôme": "26",
    "Eure": "27",
    "Eure-et-Loir": "28",
    "Finistère": "29",
    "Gard": "30",
    "Haute-Garonne": "31",
    "Gers": "32",
    "Gironde": "33",
    "Hérault": "34",
    "Ille-et-Vilaine": "35",
    "Indre": "36",
    "Indre-et-Loire": "37",
    "Isère": "38",
    "Jura": "39",
    "Landes": "40",
    "Loir-et-Cher": "41",
    "Loire": "42",
    "Haute-Loire": "43",
    "Loire-Atlantique": "44",
    "Loiret": "45",
    "Lot": "46",
    "Lot-et-Garonne": "47",
    "Lozère": "48",
    "Maine-et-Loire": "49",
    "Manche": "50",
    "Marne": "51",
    "Haute-Marne": "52",
    "Mayenne": "53",
    "Meurthe-et-Moselle": "54",
    "Meuse": "55",
    "Morbihan": "56",
    "Moselle": "57",
    "Nièvre": "58",
    "Nord": "59",
    "Oise": "60",
    "Orne": "61",
    "Pas-de-Calais": "62",
    "Puy-de-Dôme": "63",
    "Pyrénées-Atlantiques": "64",
    "Hautes-Pyrénées": "65",
    "Pyrénées-Orientales": "66",
    "Bas-Rhin": "67",
    "Haut-Rhin": "68",
    "Rhône": "69",
    "Haute-Saône": "70",
    "Saône-et-Loire": "71",
    "Sarthe": "72",
    "Savoie": "73",
    "Haute-Savoie": "74",
    "Paris": "75",
    "Seine-Maritime": "76",
    "Seine-et-Marne": "77",
    "Yvelines": "78",
    "Deux-Sèvres": "79",
    "Somme": "80",
    "Tarn": "81",
    "Tarn-et-Garonne": "82",
    "Var": "83",
    "Vaucluse": "84",
    "Vendée": "85",
    "Vienne": "86",
    "Haute-Vienne": "87",
    "Vosges": "88",
    "Yonne": "89",
    "Territoire de Belfort": "90",
    "Essonne": "91",
    "Hauts-de-Seine": "92",
    "Seine-Saint-Denis": "93",
    "Val-de-Marne": "94",
    "Val-d'Oise": "95",
}


DEPARTMENT_NAME_OVERRIDES = {
    "Côtes d'Armor": "Côtes-d'Armor",
}


# ---------------------------------------------------------------------
# Name utilities
# ---------------------------------------------------------------------

def normalize_name(value):
    """Normalize an administrative division name."""

    if not isinstance(value, str):
        raise ValueError(f"Invalid administrative name: {value}")

    name = unicodedata.normalize("NFC", value).strip()

    if not name:
        raise ValueError("Encountered an empty administrative name")

    return name


def get_division_name(properties, level):
    """Return the normalized administrative division name."""

    name = normalize_name(properties["shapeName"])

    if level == 2:
        name = DEPARTMENT_NAME_OVERRIDES.get(name, name)

    return name


def get_admin_id(properties, level, name):
    """Return the stable identifier for an administrative division."""

    if level == 1:
        admin_id = properties["shapeISO"]

    elif level == 2:
        if name not in DEPARTMENT_CODES:
            raise ValueError(
                f"Missing department code for {name}"
            )

        admin_id = DEPARTMENT_CODES[name]

    else:
        admin_id = properties["shapeID"]

    if not isinstance(admin_id, str) or not admin_id.strip():
        raise ValueError(
            f"Invalid identifier for ADM{level}: {name}"
        )

    return admin_id.strip()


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
            raise ValueError("Geometry has no polygonal components")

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


def project_geometry(geometry):
    """Project geometry into the equal-area coordinate system."""

    return prepare_geometry(
        transform(PROJECT, geometry)
    )


def is_metropolitan_geometry(geometry):
    """Check whether geometry is within metropolitan bounds."""

    min_x, min_y, max_x, max_y = geometry.bounds

    west, south, east, north = METROPOLITAN_BOUNDS

    return (
        min_x >= west
        and min_y >= south
        and max_x <= east
        and max_y <= north
    )


def simplify_geometry(
    geometry,
    tolerance,
    coordinate_grid=None,
):
    """Simplify geometry while preserving polygon validity."""

    simplified = geometry.simplify(
        tolerance,
        preserve_topology=True,
    )

    simplified = prepare_geometry(simplified)

    if coordinate_grid is not None:
        rounded = set_precision(
            simplified,
            coordinate_grid,
            mode="valid_output",
        )

        # Preserve the unrounded geometry if rounding would
        # remove the entire administrative division.
        if (
            not rounded.is_empty
            and rounded.is_valid
            and rounded.area > 0
            and rounded.geom_type in {
                "Polygon",
                "MultiPolygon",
            }
        ):
            simplified = rounded

    return prepare_geometry(simplified)


# ---------------------------------------------------------------------
# Dataset loading
# ---------------------------------------------------------------------

def load_divisions(level):
    """Load and normalize an administrative boundary dataset."""

    path = RAW_DIR / f"geoBoundaries-FRA-ADM{level}.geojson"

    if not path.exists():
        raise FileNotFoundError(path)

    print(f"\nLoading ADM{level} — {ADMIN_LEVELS[level]}")

    divisions = []

    excluded = []

    raw_count = 0

    raw_coordinate_count = 0

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            raw_count += 1

            properties = feature["properties"]

            name = get_division_name(properties, level)

            geometry = prepare_geometry(
                shape(feature["geometry"])
            )

            metropolitan = is_metropolitan_geometry(
                geometry
            )

            if not metropolitan:
                if level != 5:
                    raise ValueError(
                        f"Unexpected overseas ADM{level} "
                        f"division: {name}"
                    )

                excluded.append(name)
                continue

            admin_id = get_admin_id(
                properties,
                level,
                name,
            )

            raw_coordinate_count += get_num_coordinates(
                geometry
            )

            divisions.append({
                "admin_id": admin_id,
                "name": name,
                "geometry": geometry,
            })

            if raw_count % PROGRESS_INTERVAL == 0:
                print(
                    f"  Read {raw_count:,} features...",
                    flush=True,
                )

    expected_raw = EXPECTED_RAW_COUNTS[level]

    if raw_count != expected_raw:
        raise ValueError(
            f"ADM{level} raw count changed: "
            f"expected {expected_raw:,}, "
            f"found {raw_count:,}"
        )

    expected_retained = EXPECTED_COUNTS[level]

    if len(divisions) != expected_retained:
        raise ValueError(
            f"ADM{level} retained count mismatch: "
            f"expected {expected_retained:,}, "
            f"found {len(divisions):,}"
        )

    ids = [division["admin_id"] for division in divisions]

    if len(set(ids)) != len(ids):
        raise ValueError(
            f"ADM{level} contains duplicate identifiers"
        )

    if level == 2:
        actual_codes = set(ids)
        expected_codes = set(DEPARTMENT_CODES.values())

        if actual_codes != expected_codes:
            raise ValueError(
                "Department code coverage mismatch: "
                f"missing={expected_codes - actual_codes}, "
                f"unexpected={actual_codes - expected_codes}"
            )

    print(f"  Raw features: {raw_count:,}")
    print(f"  Retained features: {len(divisions):,}")
    print(f"  Excluded overseas features: {len(excluded):,}")
    print(f"  Retained coordinates: {raw_coordinate_count:,}")

    return divisions


# ---------------------------------------------------------------------
# Spatial parent assignment
# ---------------------------------------------------------------------

def build_parent_index(parents):
    """Build a spatial index of projected parent geometries."""

    projected_geometries = []

    for parent in parents:
        geometry = project_geometry(parent["geometry"])

        prepare(geometry)

        projected_geometries.append(geometry)

    tree = STRtree(projected_geometries)

    return tree, projected_geometries


def find_parent(
    child_geometry,
    parents,
    tree,
    projected_geometries,
):
    """Find the parent with the greatest intersection area."""

    child_area = child_geometry.area

    candidate_indices = sorted(
        int(index)
        for index in tree.query(child_geometry)
    )

    best_index = None
    best_area = 0.0

    for index in candidate_indices:
        parent_geometry = projected_geometries[index]

        # A fully covered child has the maximum possible
        # intersection area, so no overlay is necessary.
        if parent_geometry.covers(child_geometry):
            return parents[index], 100.0

        if not parent_geometry.intersects(child_geometry):
            continue

        intersection_area = parent_geometry.intersection(
            child_geometry
        ).area

        if intersection_area > best_area:
            best_area = intersection_area
            best_index = index

    if best_index is None:
        return None, 0.0

    overlap = min(
        100.0,
        best_area / child_area * 100,
    )

    return parents[best_index], overlap


def assign_parents(
    children,
    parents,
    parent_property,
    inherited_properties=(),
):
    """Assign spatial parents and inherit administrative metadata."""

    print(f"\nAssigning {parent_property} parents")

    tree, projected_geometries = build_parent_index(
        parents
    )

    low_overlap = []

    unmatched = []

    parent_counts = Counter()

    for index, child in enumerate(children, start=1):
        child_geometry = project_geometry(
            child["geometry"]
        )

        parent, overlap = find_parent(
            child_geometry,
            parents,
            tree,
            projected_geometries,
        )

        if parent is None:
            unmatched.append({
                "name": child["name"],
                "admin_id": child["admin_id"],
            })

            continue

        child[parent_property] = parent["name"]

        child[f"{parent_property}_id"] = parent["admin_id"]

        for property_name in inherited_properties:
            child[property_name] = parent[property_name]

        parent_counts[parent["admin_id"]] += 1

        if overlap < LOW_OVERLAP_THRESHOLD:
            low_overlap.append({
                "name": child["name"],
                "admin_id": child["admin_id"],
                "parent": parent["name"],
                "overlap": overlap,
            })

        if index % PROGRESS_INTERVAL == 0:
            print(
                f"  Processed {index:,}/{len(children):,}",
                flush=True,
            )

    print(
        f"  Matched: "
        f"{len(children) - len(unmatched):,}/{len(children):,}"
    )

    print(f"  Unmatched: {len(unmatched):,}")

    print(
        f"  Parents represented: "
        f"{len(parent_counts):,}/{len(parents):,}"
    )

    print(
        f"  Matches below {LOW_OVERLAP_THRESHOLD:.0f}%: "
        f"{len(low_overlap):,}"
    )

    if low_overlap:
        print("\n  Lowest-overlap matches:")

        for item in sorted(
            low_overlap,
            key=lambda item: item["overlap"],
        )[:20]:
            print(
                f"    {item['name']} -> "
                f"{item['parent']} "
                f"({item['overlap']:.2f}%)"
            )

    if unmatched:
        print("\n  Unmatched divisions:")

        for item in unmatched[:30]:
            print(
                f"    {item['name']} | "
                f"{item['admin_id']}"
            )

        raise ValueError(
            f"{len(unmatched):,} divisions could not "
            f"be assigned a {parent_property}"
        )

    unused_parents = [
        parent["name"]
        for parent in parents
        if parent["admin_id"] not in parent_counts
    ]

    if unused_parents:
        print("\n  Parents without assigned children:")

        for name in unused_parents:
            print(f"    {name}")

    del tree
    del projected_geometries

    gc.collect()


# ---------------------------------------------------------------------
# Duplicate commune names
# ---------------------------------------------------------------------

def group_by_name(divisions):
    """Group administrative divisions by their names."""

    groups = defaultdict(list)

    for division in divisions:
        groups[division["name"]].append(division)

    return groups


def resolve_duplicate_commune_names(communes):
    """Disambiguate duplicate communes using their parent names."""

    print("\nResolving duplicate commune names")

    groups = group_by_name(communes)

    duplicate_groups = {
        name: members
        for name, members in groups.items()
        if len(members) > 1
    }

    renamed_count = sum(
        len(members)
        for members in duplicate_groups.values()
    )

    arrondissement_suffix_count = 0

    for original_name, members in duplicate_groups.items():
        department_counts = Counter(
            member["department_id"]
            for member in members
        )

        for member in members:
            department = member["department"]

            if department_counts[member["department_id"]] == 1:
                member["name"] = (
                    f"{original_name} ({department})"
                )

            else:
                arrondissement = member["arrondissement"]

                member["name"] = (
                    f"{original_name} "
                    f"({department}, {arrondissement})"
                )

                arrondissement_suffix_count += 1

    remaining_duplicates = {
        name: members
        for name, members in group_by_name(communes).items()
        if len(members) > 1
    }

    print(f"  Duplicate name groups: {len(duplicate_groups):,}")
    print(f"  Renamed communes: {renamed_count:,}")

    print(
        f"  Required arrondissement suffix: "
        f"{arrondissement_suffix_count:,}"
    )

    print(
        f"  Remaining duplicate groups: "
        f"{len(remaining_duplicates):,}"
    )

    if remaining_duplicates:
        print("\n  Unresolved duplicate names:")

        for name, members in remaining_duplicates.items():
            print(f"\n    {name}")

            for member in members:
                print(
                    f"      {member['admin_id']} | "
                    f"{member['department']} | "
                    f"{member['arrondissement']}"
                )

        raise ValueError(
            "Some commune names require manual disambiguation"
        )


# ---------------------------------------------------------------------
# Dataset validation
# ---------------------------------------------------------------------

def validate_divisions(divisions, level):
    """Validate identifiers, names, and administrative properties."""

    expected_count = EXPECTED_COUNTS[level]

    if len(divisions) != expected_count:
        raise ValueError(
            f"ADM{level} feature count mismatch"
        )

    ids = [division["admin_id"] for division in divisions]

    names = [division["name"] for division in divisions]

    if len(set(ids)) != len(ids):
        raise ValueError(
            f"ADM{level} contains duplicate identifiers"
        )

    if len(set(names)) != len(names):
        raise ValueError(
            f"ADM{level} contains duplicate names"
        )

    required_properties = [
        "admin_id",
        "name",
    ]

    if level >= 2:
        required_properties.extend([
            "region",
            "region_id",
        ])

    if level >= 3:
        required_properties.extend([
            "department",
            "department_id",
        ])

    if level == 5:
        required_properties.extend([
            "arrondissement",
            "arrondissement_id",
        ])

    for division in divisions:
        for property_name in required_properties:
            value = division.get(property_name)

            if not isinstance(value, str) or not value.strip():
                raise ValueError(
                    f"Missing {property_name} for "
                    f"{division['name']}"
                )

        prepare_geometry(division["geometry"])

    print(
        f"  ADM{level}: "
        f"{len(divisions):,} valid divisions, "
        f"{len(set(ids)):,} unique IDs, "
        f"{len(set(names)):,} unique names"
    )


def validate_hierarchy(
    regions,
    departments,
    arrondissements,
    communes,
):
    """Validate all inherited administrative relationships."""

    print("\nValidating administrative hierarchy")

    region_lookup = {
        region["admin_id"]: region
        for region in regions
    }

    department_lookup = {
        department["admin_id"]: department
        for department in departments
    }

    arrondissement_lookup = {
        arrondissement["admin_id"]: arrondissement
        for arrondissement in arrondissements
    }

    for department in departments:
        region = region_lookup[department["region_id"]]

        if department["region"] != region["name"]:
            raise ValueError(
                f"Invalid region relationship: "
                f"{department['name']}"
            )

    for arrondissement in arrondissements:
        department = department_lookup[
            arrondissement["department_id"]
        ]

        if (
            arrondissement["department"] != department["name"]
            or arrondissement["region"] != department["region"]
            or arrondissement["region_id"] != department["region_id"]
        ):
            raise ValueError(
                f"Invalid department relationship: "
                f"{arrondissement['name']}"
            )

    for commune in communes:
        arrondissement = arrondissement_lookup[
            commune["arrondissement_id"]
        ]

        if commune["arrondissement"] != arrondissement["name"]:
            raise ValueError(
                f"Invalid arrondissement relationship: "
                f"{commune['name']}"
            )

        for property_name in (
            "department",
            "department_id",
            "region",
            "region_id",
        ):
            if commune[property_name] != arrondissement[property_name]:
                raise ValueError(
                    f"Invalid inherited {property_name}: "
                    f"{commune['name']}"
                )

    print("  All administrative relationships are consistent")


# ---------------------------------------------------------------------
# GeoJSON writing
# ---------------------------------------------------------------------

def get_output_properties(division, level):
    """Return the properties included in the processed GeoJSON."""

    properties = {
        "admin_id": division["admin_id"],
        "name": division["name"],
    }

    if level == 5:
        properties.update({
            "arrondissement": division["arrondissement"],
            "arrondissement_id": division["arrondissement_id"],
        })

    if level >= 3:
        properties.update({
            "department": division["department"],
            "department_id": division["department_id"],
        })

    if level >= 2:
        properties.update({
            "region": division["region"],
            "region_id": division["region_id"],
        })

    return properties


def round_coordinates(value, decimals):
    """Round serialized coordinates to avoid floating-point artifacts."""

    if isinstance(value, (list, tuple)):
        return [
            round_coordinates(item, decimals)
            for item in value
        ]

    return round(value, decimals)


def write_geojson(
    divisions,
    level,
    path,
    tolerance,
    coordinate_grid=None,
):
    """Write a simplified administrative GeoJSON dataset."""

    sorted_divisions = sorted(
        divisions,
        key=lambda division: (
            division["name"].casefold(),
            division["admin_id"],
        ),
    )

    original_coordinates = 0

    simplified_coordinates = 0

    rounding_fallbacks = 0

    with path.open(
        "w",
        encoding="utf-8",
        newline="\n",
    ) as file:
        file.write(
            '{"type":"FeatureCollection","features":['
        )

        for index, division in enumerate(sorted_divisions):
            original_geometry = division["geometry"]

            geometry = simplify_geometry(
                original_geometry,
                tolerance,
                coordinate_grid,
            )

            geometry_data = mapping(geometry)

            if coordinate_grid is not None:
                rounded_data = {
                    "type": geometry_data["type"],
                    "coordinates": round_coordinates(
                        geometry_data["coordinates"],
                        6,
                    ),
                }

                rounded_geometry = shape(rounded_data)

                if (
                    not rounded_geometry.is_empty
                    and rounded_geometry.is_valid
                    and rounded_geometry.area > 0
                ):
                    geometry = rounded_geometry
                    geometry_data = rounded_data

                else:
                    rounding_fallbacks += 1

            original_coordinates += get_num_coordinates(
                original_geometry
            )

            simplified_coordinates += get_num_coordinates(
                geometry
            )

            feature = {
                "type": "Feature",
                "id": division["admin_id"],
                "properties": get_output_properties(
                    division,
                    level,
                ),
                "geometry": geometry_data,
            }

            if index > 0:
                file.write(",")

            json.dump(
                feature,
                file,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )

            if (index + 1) % PROGRESS_INTERVAL == 0:
                print(
                    f"    Written {index + 1:,}/"
                    f"{len(sorted_divisions):,}",
                    flush=True,
                )

        file.write("]}")

    size = path.stat().st_size

    reduction = (
        1 - simplified_coordinates / original_coordinates
    ) * 100

    print(f"  Tolerance: {tolerance:.7f}")

    print(
        f"  Coordinate rounding: "
        f"{'6 decimals' if coordinate_grid else 'Disabled'}"
    )

    print(f"  Original coordinates: {original_coordinates:,}")

    print(
        f"  Simplified coordinates: "
        f"{simplified_coordinates:,}"
    )

    print(f"  Coordinate reduction: {reduction:.2f}%")

    print(f"  File size: {size / 1_000_000:.2f} MB")

    if rounding_fallbacks:
        print(
            f"  Serialization rounding fallbacks: "
            f"{rounding_fallbacks:,}"
        )

    return size


def write_standard_dataset(divisions, level):
    """Write a dataset using its configured simplification tolerance."""

    filename = f"{ADMIN_LEVELS[level]}.geojson"

    path = OUTPUT_DIR / filename

    temporary_path = path.with_suffix(".geojson.tmp")

    print(f"\nWriting {filename}")

    try:
        size = write_geojson(
            divisions,
            level,
            temporary_path,
            SIMPLIFY_TOLERANCES[level],
        )

        temporary_path.replace(path)

        return size

    finally:
        temporary_path.unlink(missing_ok=True)


def write_communes(communes):
    """Write ADM5 while enforcing the maximum file size."""

    path = OUTPUT_DIR / "communes.geojson"

    temporary_path = path.with_suffix(".geojson.tmp")

    tolerance = SIMPLIFY_TOLERANCES[5]

    coordinate_grid = None

    attempt = 1

    print("\nWriting communes.geojson")

    print(
        f"  Maximum file size: "
        f"{MAX_COMMUNES_FILE_SIZE / 1_000_000:.2f} MB"
    )

    try:
        while True:
            print(f"\n  Attempt {attempt}")

            size = write_geojson(
                communes,
                5,
                temporary_path,
                tolerance,
                coordinate_grid,
            )

            if size <= MAX_COMMUNES_FILE_SIZE:
                temporary_path.replace(path)

                print("\n  ADM5 file size requirement satisfied")

                return size

            print(
                f"  Exceeds maximum by "
                f"{(size - MAX_COMMUNES_FILE_SIZE) / 1_000_000:.2f} MB"
            )

            # Try coordinate rounding before sacrificing
            # additional geographic detail.
            if coordinate_grid is None:
                coordinate_grid = COMMUNES_COORDINATE_GRID

                print(
                    "  Enabling six-decimal coordinate rounding"
                )

            else:
                if tolerance >= MAX_COMMUNES_SIMPLIFY_TOLERANCE:
                    raise ValueError(
                        "Unable to satisfy the ADM5 file size "
                        "limit within the configured maximum "
                        "simplification tolerance"
                    )

                tolerance = min(
                    tolerance * COMMUNES_TOLERANCE_MULTIPLIER,
                    MAX_COMMUNES_SIMPLIFY_TOLERANCE,
                )

                print(
                    f"  Increasing simplification tolerance "
                    f"to {tolerance:.7f}"
                )

            attempt += 1

    finally:
        temporary_path.unlink(missing_ok=True)


# ---------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------

def print_region_summary(regions, communes):
    """Print commune counts grouped by region."""

    counts = Counter(
        commune["region_id"]
        for commune in communes
    )

    print("\nCOMMUNES BY REGION")
    print("-" * 65)

    for region in sorted(
        regions,
        key=lambda region: region["name"].casefold(),
    ):
        print(
            f"  {region['name']:<35} "
            f"{counts[region['admin_id']]:>7,}"
        )

    print("-" * 65)

    print(f"  {'Total':<35} {len(communes):>7,}")


def print_output_summary(datasets, output_sizes):
    """Print the final processed dataset summary."""

    print("\n" + "=" * 70)
    print("FINAL OUTPUT SUMMARY")
    print("=" * 70)

    total_features = 0

    total_size = 0

    for level, divisions in datasets.items():
        filename = f"{ADMIN_LEVELS[level]}.geojson"

        count = len(divisions)

        size = output_sizes[level]

        total_features += count
        total_size += size

        print(
            f"  {filename:<25} "
            f"{count:>7,} features | "
            f"{size / 1_000_000:>7.2f} MB"
        )

    print("-" * 70)

    print(
        f"  {'Total':<25} "
        f"{total_features:>7,} features | "
        f"{total_size / 1_000_000:>7.2f} MB"
    )

    print("\nAll validation checks passed.")


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main():
    print("FRANCE ADMINISTRATIVE BOUNDARY PROCESSING")

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Load and assign higher administrative levels first.

    regions = load_divisions(1)

    departments = load_divisions(2)

    assign_parents(
        departments,
        regions,
        "region",
    )

    arrondissements = load_divisions(3)

    assign_parents(
        arrondissements,
        departments,
        "department",
        inherited_properties=(
            "region",
            "region_id",
        ),
    )

    communes = load_divisions(5)

    assign_parents(
        communes,
        arrondissements,
        "arrondissement",
        inherited_properties=(
            "department",
            "department_id",
            "region",
            "region_id",
        ),
    )

    resolve_duplicate_commune_names(communes)

    datasets = {
        1: regions,
        2: departments,
        3: arrondissements,
        5: communes,
    }

    print("\nVALIDATING DATASETS")
    print("-" * 65)

    for level, divisions in datasets.items():
        validate_divisions(divisions, level)

    validate_hierarchy(
        regions,
        departments,
        arrondissements,
        communes,
    )

    print_region_summary(
        regions,
        communes,
    )

    output_sizes = {}

    for level in (1, 2, 3):
        output_sizes[level] = write_standard_dataset(
            datasets[level],
            level,
        )

    output_sizes[5] = write_communes(communes)

    print_output_summary(
        datasets,
        output_sizes,
    )


if __name__ == "__main__":
    main()