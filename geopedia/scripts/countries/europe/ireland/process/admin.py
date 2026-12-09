"""
Process Ireland's administrative boundary datasets for GeoPedia.

Administrative levels:
    - Provinces (4)
    - Traditional counties (26)
    - Local authorities (31)
    - Municipal districts and equivalent areas (106)
    - Local Electoral Areas (166)
    - Electoral Divisions (3,409)

Only the Republic of Ireland is included.

Geometry sources:
    - geoBoundaries ADM1, ADM2 and ADM3
    - CSO Electoral Divisions

Provinces are dissolved from traditional counties.
Local authorities are dissolved from municipal districts.

Spatial relationships are established using original geometries
before simplification.

Outputs:
    public/data/countries/ireland/geojson/

Usage:
    python scripts/countries/europe/ireland/process/admin.py
"""

import importlib.util
import json
import re
import time
import unicodedata

from collections import Counter, defaultdict
from pathlib import Path

from pyproj import Transformer

from shapely import (
    coverage_is_valid,
    coverage_simplify,
    get_num_coordinates,
)

from shapely.geometry import mapping
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[5]

OUTPUT_DIR = (
    ROOT / "public/data/countries/ireland/geojson"
)

SIMPLIFICATION_TOLERANCE = 25
MAX_AREA_CHANGE_PERCENT = 5

EXPECTED_COUNTS = {
    "provinces": 4,
    "counties": 26,
    "local-authorities": 31,
    "municipal-districts": 106,
    "local-electoral-areas": 166,
    "electoral-divisions": 3409,
}


# ---------------------------------------------------------------------------
# Existing inspection utilities
# ---------------------------------------------------------------------------

MODULE_PATH = (
    Path(__file__).resolve().parents[1]
    / "inspect/admin-geometries.py"
)

spec = importlib.util.spec_from_file_location(
    "admin_geometries",
    MODULE_PATH,
)

admin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(admin)


# ---------------------------------------------------------------------------
# Traditional provinces and counties
# ---------------------------------------------------------------------------

PROVINCE_COUNTIES = {
    "Connacht": (
        "Galway",
        "Leitrim",
        "Mayo",
        "Roscommon",
        "Sligo",
    ),
    "Leinster": (
        "Carlow",
        "Dublin",
        "Kildare",
        "Kilkenny",
        "Laois",
        "Longford",
        "Louth",
        "Meath",
        "Offaly",
        "Westmeath",
        "Wexford",
        "Wicklow",
    ),
    "Munster": (
        "Clare",
        "Cork",
        "Kerry",
        "Limerick",
        "Tipperary",
        "Waterford",
    ),
    "Ulster": (
        "Cavan",
        "Donegal",
        "Monaghan",
    ),
}

COUNTY_TO_PROVINCE = {
    county: province
    for province, counties in PROVINCE_COUNTIES.items()
    for county in counties
}


# ---------------------------------------------------------------------------
# Verified local authority assignments
# ---------------------------------------------------------------------------

LOCAL_AUTHORITY_DISTRICTS = {
    "Carlow": (
        "Carlow",
        "Muinebeag",
        "Tullow",
    ),
    "Cavan": (
        "Bailieborough-Cootehill",
        "Ballyjamesduff",
        "Cavan-Belturbet",
    ),
    "Clare": (
        "Ennis",
        "Killaloe",
        "Shannon",
        "West Clare",
    ),
    "Cork City": (
        "Cork City",
    ),
    "Cork County": (
        "Bandon-Kinsale",
        "Carrigaline",
        "Cobh",
        "East Cork",
        "Fermoy",
        "Kanturk-Mallow",
        "Macroom",
        "West Cork",
    ),
    "Donegal": (
        "Donegal",
        "Glenties",
        "Inishowen",
        "Letterkenny-Milford",
        "Lifford-Stranorlar",
    ),
    "Dublin City": (
        "Dublin City",
    ),
    "Dún Laoghaire-Rathdown": (
        "Dun Laoghaire-Rathdown",
    ),
    "Fingal": (
        "Fingal",
    ),
    "Galway City": (
        "Galway City",
    ),
    "Galway County": (
        "Athenry",
        "Ballinasloe",
        "Conamara",
        "Loughrea",
        "Tuam",
    ),
    "Kerry": (
        "An Daingean-Castleisland",
        "Kenmare",
        "Killarney",
        "Listowel",
        "Tralee",
    ),
    "Kildare": (
        "Athy",
        "Celbridge-Leixlip",
        "Clane-Maynooth",
        "Kildare-Newbridge",
        "Naas",
    ),
    "Kilkenny": (
        "Callan-Thomastown",
        "Castlecomer",
        "Kilkenny City",
        "Piltown",
    ),
    "Laois": (
        "Borris-in-Ossory-Mountmellick",
        "Graiguecullen-Portarlington",
        "Portlaoise",
    ),
    "Leitrim": (
        "Ballinamore",
        "Carrick-on-Shannon",
        "Manorhamilton",
    ),
    "Limerick": (
        "Adare-Rathkeale",
        "Cappamore-Kilmallock",
        "Limerick City",
        "Newcastle West",
    ),
    "Longford": (
        "Ballymahon",
        "Granard",
        "Longford",
    ),
    "Louth": (
        "Ardee",
        "Drogheda",
        "Dundalk",
    ),
    "Mayo": (
        "Ballina",
        "Castlebar",
        "Claremorris-Swinford",
        "Westport-Belmullet",
    ),
    "Meath": (
        "Ashbourne",
        "Kells",
        "Laytown-Bettystown",
        "Navan",
        "Ratoath",
        "Trim",
    ),
    "Monaghan": (
        "Ballybay-Clones",
        "Carrickmacross-Castleblayney",
        "Monaghan",
    ),
    "Offaly": (
        "Birr",
        "Edenderry",
        "Tullamore",
    ),
    "Roscommon": (
        "Athlone",
        "Boyle",
        "Roscommon",
    ),
    "Sligo": (
        "Ballymote-Tobercurry",
        "Sligo",
        "Sligo-Drumcliff",
    ),
    "South Dublin": (
        "South Dublin",
    ),
    "Tipperary": (
        "Carrick-on-Suir",
        "Clonmel",
        "Nenagh",
        "Thurles",
        "Tipperary-Cahir-Cashel",
    ),
    "Waterford": (
        "Comeragh",
        "Dungarvan-Lismore",
        "Waterford City",
    ),
    "Westmeath": (
        "Athlone-Moate",
        "Mullingar-Kinnegad",
    ),
    "Wexford": (
        "Enniscorthy",
        "Gorey-Kilmuckridge",
        "New Ross",
        "Rosslare",
        "Wexford",
    ),
    "Wicklow": (
        "Arklow",
        "Baltinglass",
        "Bray",
        "Greystones",
        "Wicklow",
    ),
}

# Authorities whose names differ from their traditional county.

LOCAL_AUTHORITY_COUNTY_OVERRIDES = {
    "Cork City": "Cork",
    "Cork County": "Cork",
    "Dublin City": "Dublin",
    "Dún Laoghaire-Rathdown": "Dublin",
    "Fingal": "Dublin",
    "South Dublin": "Dublin",
    "Galway City": "Galway",
    "Galway County": "Galway",
}

LOCAL_AUTHORITY_TO_COUNTY = {
    authority: LOCAL_AUTHORITY_COUNTY_OVERRIDES.get(
        authority,
        authority,
    )
    for authority in LOCAL_AUTHORITY_DISTRICTS
}


# ---------------------------------------------------------------------------
# Name normalization
# ---------------------------------------------------------------------------

def normalize_name(name):
    name = unicodedata.normalize("NFC", str(name)).strip()

    name = re.sub(
        r"\s*[-–—]\s*",
        "-",
        name,
    )

    return re.sub(r"\s+", " ", name)


def name_key(name):
    name = normalize_name(name)

    name = unicodedata.normalize("NFKD", name)

    name = "".join(
        character
        for character in name
        if not unicodedata.combining(character)
    )

    return name.casefold()


def slugify(name):
    return re.sub(
        r"[^a-z0-9]+",
        "-",
        name_key(name),
    ).strip("-")


def build_district_authority_lookup():
    lookup = {}

    for authority, districts in LOCAL_AUTHORITY_DISTRICTS.items():
        for district in districts:
            key = name_key(district)

            if key in lookup:
                raise ValueError(
                    f"Duplicate district assignment: {district}"
                )

            lookup[key] = authority

    if len(lookup) != 106:
        raise ValueError(
            f"Expected 106 district assignments, found {len(lookup)}"
        )

    return lookup


DISTRICT_TO_AUTHORITY = build_district_authority_lookup()


# ---------------------------------------------------------------------------
# Feature utilities
# ---------------------------------------------------------------------------

def create_record(admin_id, name, geometry, **properties):
    return {
        "geometry": geometry,
        "properties": {
            "admin_id": str(admin_id),
            "name": normalize_name(name),
            **properties,
        },
    }


def get_id(record):
    return record["properties"]["admin_id"]


def get_name(record):
    return record["properties"]["name"]


def index_by_name(records):
    lookup = {}

    for record in records:
        key = name_key(get_name(record))

        if key in lookup:
            raise ValueError(
                f"Duplicate lookup name: {get_name(record)}"
            )

        lookup[key] = record

    return lookup


def parent_properties(record, parent_type):
    return {
        parent_type: get_name(record),
        f"{parent_type}_id": get_id(record),
    }


def inherited_properties(record, parent_types):
    properties = record["properties"]

    result = {}

    for parent_type in parent_types:
        result[parent_type] = properties[parent_type]
        result[f"{parent_type}_id"] = properties[
            f"{parent_type}_id"
        ]

    return result


def dissolve_geometries(records):
    return admin.polygonal_geometry(
        unary_union([
            record["geometry"]
            for record in records
        ])
    )


# ---------------------------------------------------------------------------
# Spatial parent matching
# ---------------------------------------------------------------------------

class SpatialMatcher:
    def __init__(self, records):
        self.records = records

        self.geometries = [
            record["geometry"]
            for record in records
        ]

        self.tree = STRtree(self.geometries)

    def match(self, geometry):
        candidates = self.tree.query(
            geometry,
            predicate="intersects",
        )

        intersections = []

        for index in candidates:
            index = int(index)

            area = geometry.intersection(
                self.geometries[index]
            ).area

            if area > 0:
                intersections.append((area, index))

        if not intersections:
            raise ValueError(
                "No intersecting parent geometry found"
            )

        # Stable ID provides deterministic tie-breaking.
        best_area, best_index = max(
            intersections,
            key=lambda item: (
                item[0],
                get_id(self.records[item[1]]),
            ),
        )

        return (
            self.records[best_index],
            best_area / geometry.area * 100,
        )


# ---------------------------------------------------------------------------
# Provinces and counties
# ---------------------------------------------------------------------------

def process_counties(raw_counties):
    admin.print_heading("PROCESSING COUNTIES")

    records = []

    for raw in raw_counties:
        name = normalize_name(raw["name"])

        if name not in COUNTY_TO_PROVINCE:
            raise ValueError(f"Unknown county: {name}")

        province = COUNTY_TO_PROVINCE[name]

        records.append(
            create_record(
                raw["id"],
                name,
                raw["geometry"],
                province=province,
                province_id=slugify(province),
            )
        )

    return records


def process_provinces(counties):
    admin.print_heading("PROCESSING PROVINCES")

    records = []

    for province in PROVINCE_COUNTIES:
        children = [
            county
            for county in counties
            if county["properties"]["province"] == province
        ]

        if len(children) != len(PROVINCE_COUNTIES[province]):
            raise ValueError(
                f"Unexpected county count for {province}"
            )

        records.append(
            create_record(
                slugify(province),
                province,
                dissolve_geometries(children),
            )
        )

        print(f"{province}: {len(children)} counties")

    return records


# ---------------------------------------------------------------------------
# Municipal districts and local authorities
# ---------------------------------------------------------------------------

def process_local_authorities(
    raw_districts,
    raw_authorities,
    counties,
):
    admin.print_heading("PROCESSING LOCAL AUTHORITIES")

    county_lookup = index_by_name(counties)

    authority_ids = {
        name_key(raw["name"]): raw["id"]
        for raw in raw_authorities
    }

    grouped_districts = defaultdict(list)

    for raw in raw_districts:
        key = name_key(raw["name"])

        if key not in DISTRICT_TO_AUTHORITY:
            raise ValueError(
                f"Unrecognized municipal district: {raw['name']}"
            )

        authority = DISTRICT_TO_AUTHORITY[key]

        grouped_districts[authority].append(raw)

    records = []

    for authority, expected_districts in (
        LOCAL_AUTHORITY_DISTRICTS.items()
    ):
        children = grouped_districts[authority]

        if len(children) != len(expected_districts):
            raise ValueError(
                f"Unexpected district count for {authority}"
            )

        county_name = LOCAL_AUTHORITY_TO_COUNTY[authority]

        county = county_lookup[name_key(county_name)]

        records.append(
            create_record(
                authority_ids[name_key(authority)],
                authority,
                dissolve_geometries(children),
                **inherited_properties(
                    county,
                    ("province",),
                ),
                **parent_properties(county, "county"),
            )
        )

        print(f"{authority}: {len(children)} districts")

    return records


def process_municipal_districts(
    raw_districts,
    authorities,
):
    admin.print_heading("PROCESSING MUNICIPAL DISTRICTS")

    authority_lookup = index_by_name(authorities)

    records = []

    for raw in raw_districts:
        name = normalize_name(raw["name"])

        authority_name = DISTRICT_TO_AUTHORITY[
            name_key(name)
        ]

        authority = authority_lookup[
            name_key(authority_name)
        ]

        # Preserve the accented spelling used by the authority.
        if name_key(name) == name_key("Dun Laoghaire-Rathdown"):
            name = "Dún Laoghaire-Rathdown"

        records.append(
            create_record(
                raw["id"],
                name,
                raw["geometry"],
                **inherited_properties(
                    authority,
                    ("province", "county"),
                ),
                **parent_properties(
                    authority,
                    "local_authority",
                ),
            )
        )

    return records


# ---------------------------------------------------------------------------
# Local Electoral Areas
# ---------------------------------------------------------------------------

def process_leas(raw_leas, districts):
    admin.print_heading("PROCESSING LOCAL ELECTORAL AREAS")

    matcher = SpatialMatcher(districts)

    records = []
    overlaps = []

    for raw in raw_leas:
        district, overlap = matcher.match(
            raw["geometry"]
        )

        overlaps.append(overlap)

        records.append(
            create_record(
                raw["id"],
                raw["name"],
                raw["geometry"],
                **inherited_properties(
                    district,
                    (
                        "province",
                        "county",
                        "local_authority",
                    ),
                ),
                **parent_properties(
                    district,
                    "municipal_district",
                ),
            )
        )

    print(f"Matched LEAs: {len(records)}")
    print(f"Mean district overlap: {sum(overlaps) / len(overlaps):.4f}%")
    print(f"Minimum district overlap: {min(overlaps):.4f}%")

    return records


# ---------------------------------------------------------------------------
# Electoral Divisions
# ---------------------------------------------------------------------------

def process_electoral_divisions(
    raw_divisions,
    counties,
    districts,
    leas,
):
    admin.print_heading("PROCESSING ELECTORAL DIVISIONS")

    county_lookup = index_by_name(counties)

    district_matcher = SpatialMatcher(districts)
    lea_matcher = SpatialMatcher(leas)

    districts_by_id = {
        get_id(record): record
        for record in districts
    }

    records = []

    district_overlaps = []
    lea_overlaps = []

    hierarchy_mismatches = 0
    county_mismatches = 0
    province_mismatches = 0

    for raw in raw_divisions:
        geometry = raw["geometry"]
        source = raw["properties"]

        # Explicit traditional county is preferred over spatial
        # matching because the source contains historical boundaries.
        county = county_lookup[
            name_key(source["COUNTY"])
        ]

        province = county["properties"]["province"]

        if name_key(source["PROVINCE"]) != name_key(province):
            province_mismatches += 1

        spatial_district, district_overlap = (
            district_matcher.match(geometry)
        )

        lea, lea_overlap = lea_matcher.match(geometry)

        district_overlaps.append(district_overlap)
        lea_overlaps.append(lea_overlap)

        # Use the best-fit LEA's district to maintain a consistent
        # modern grouping hierarchy.
        district = districts_by_id[
            lea["properties"]["municipal_district_id"]
        ]

        if get_id(spatial_district) != get_id(district):
            hierarchy_mismatches += 1

        if (
            district["properties"]["county_id"]
            != get_id(county)
        ):
            county_mismatches += 1

        records.append(
            create_record(
                raw["id"],
                raw["name"],
                geometry,
                **inherited_properties(
                    county,
                    ("province",),
                ),
                **parent_properties(county, "county"),
                **inherited_properties(
                    district,
                    ("local_authority",),
                ),
                **parent_properties(
                    district,
                    "municipal_district",
                ),
                **parent_properties(
                    lea,
                    "local_electoral_area",
                ),
            )
        )

    print(f"Matched Electoral Divisions: {len(records):,}")

    print(
        "Mean independent district overlap: "
        f"{sum(district_overlaps) / len(district_overlaps):.4f}%"
    )

    print(
        "Minimum independent district overlap: "
        f"{min(district_overlaps):.4f}%"
    )

    print(
        "Mean LEA overlap: "
        f"{sum(lea_overlaps) / len(lea_overlaps):.4f}%"
    )

    print(f"Minimum LEA overlap: {min(lea_overlaps):.4f}%")

    print(
        "Independent district assignments differing from "
        f"LEA hierarchy: {hierarchy_mismatches}"
    )

    print(
        "Traditional county differing from modern grouping: "
        f"{county_mismatches}"
    )

    print(
        "Explicit province differing from county province: "
        f"{province_mismatches}"
    )

    if province_mismatches:
        raise ValueError(
            "Unexpected traditional province mismatches"
        )

    return records


# ---------------------------------------------------------------------------
# Duplicate name disambiguation
# ---------------------------------------------------------------------------

def disambiguate_names(records, parent_types):
    original_names = {
        get_id(record): get_name(record)
        for record in records
    }

    original_counts = Counter(
        name_key(name)
        for name in original_names.values()
    )

    duplicate_groups = sum(
        count > 1
        for count in original_counts.values()
    )

    for parent_type in parent_types:
        counts = Counter(
            name_key(get_name(record))
            for record in records
        )

        for record in records:
            if counts[name_key(get_name(record))] <= 1:
                continue

            properties = record["properties"]

            properties["name"] = (
                f"{properties['name']} "
                f"({properties[parent_type]})"
            )

    # Stable ID is the final fallback.
    counts = Counter(
        name_key(get_name(record))
        for record in records
    )

    fallback_count = 0

    for record in records:
        if counts[name_key(get_name(record))] > 1:
            record["properties"]["name"] = (
                f"{get_name(record)} ({get_id(record)})"
            )

            fallback_count += 1

    renamed_count = sum(
        get_name(record) != original_names[get_id(record)]
        for record in records
    )

    print(f"Original duplicate name groups: {duplicate_groups}")
    print(f"Renamed features: {renamed_count}")
    print(f"ID fallback names: {fallback_count}")

    final_names = [
        name_key(get_name(record))
        for record in records
    ]

    if len(final_names) != len(set(final_names)):
        raise ValueError("Unresolved duplicate names")


# ---------------------------------------------------------------------------
# Geometry simplification
# ---------------------------------------------------------------------------

def polygon_count(geometry):
    return sum(
        1 for _ in admin.iter_polygons(geometry)
    )


def geometry_is_acceptable(original, candidate):
    if candidate.is_empty or not candidate.is_valid:
        return False

    if candidate.geom_type not in ("Polygon", "MultiPolygon"):
        return False

    if polygon_count(original) != polygon_count(candidate):
        return False

    area_change = (
        abs(candidate.area - original.area)
        / original.area
        * 100
    )

    return area_change <= MAX_AREA_CHANGE_PERCENT


def simplify_geometries(records):
    originals = [
        record["geometry"]
        for record in records
    ]

    valid_coverage = bool(
        coverage_is_valid(originals)
    )

    print(f"Original valid coverage: {valid_coverage}")

    simplified = None

    if valid_coverage:
        try:
            candidates = list(
                coverage_simplify(
                    originals,
                    SIMPLIFICATION_TOLERANCE,
                )
            )

            acceptable = all(
                geometry_is_acceptable(original, candidate)
                for original, candidate in zip(
                    originals,
                    candidates,
                )
            )

            if acceptable and coverage_is_valid(candidates):
                simplified = candidates

                print(
                    "Simplification method: coverage-aware"
                )

            else:
                print(
                    "Coverage simplification failed validation; "
                    "using topology-preserving fallback."
                )

        except Exception as error:
            print(
                f"Coverage simplification failed: {error}"
            )

    if simplified is None:
        print(
            "Simplification method: topology-preserving"
        )

        simplified = []
        fallback_count = 0

        for original in originals:
            candidate = original.simplify(
                SIMPLIFICATION_TOLERANCE,
                preserve_topology=True,
            )

            if not geometry_is_acceptable(
                original,
                candidate,
            ):
                candidate = original
                fallback_count += 1

            simplified.append(candidate)

        print(
            f"Features retaining original geometry: "
            f"{fallback_count}"
        )

    before_coordinates = sum(
        get_num_coordinates(geometry)
        for geometry in originals
    )

    after_coordinates = sum(
        get_num_coordinates(geometry)
        for geometry in simplified
    )

    maximum_area_change = max(
        abs(candidate.area - original.area)
        / original.area
        * 100
        for original, candidate in zip(
            originals,
            simplified,
        )
    )

    original_coverage = unary_union(originals)
    simplified_coverage = unary_union(simplified)

    overlap_area = max(
        0,
        sum(geometry.area for geometry in simplified)
        - simplified_coverage.area,
    )

    print(f"Original coordinates: {before_coordinates:,}")
    print(f"Simplified coordinates: {after_coordinates:,}")

    print(
        "Coordinate reduction: "
        f"{(1 - after_coordinates / before_coordinates) * 100:.4f}%"
    )

    print(
        f"Maximum feature area change: "
        f"{maximum_area_change:.6f}%"
    )

    print(
        "Missing coverage: "
        f"{original_coverage.difference(simplified_coverage).area / 1e6:.6f} km²"
    )

    print(
        "Outside coverage: "
        f"{simplified_coverage.difference(original_coverage).area / 1e6:.6f} km²"
    )

    print(f"Internal overlap: {overlap_area / 1e6:.6f} km²")

    print(
        "Final valid coverage: "
        f"{bool(coverage_is_valid(simplified))}"
    )

    return [
        {
            **record,
            "geometry": geometry,
        }
        for record, geometry in zip(records, simplified)
    ]


# ---------------------------------------------------------------------------
# Administrative validation
# ---------------------------------------------------------------------------

PARENT_DATASETS = {
    "province": "provinces",
    "county": "counties",
    "local_authority": "local-authorities",
    "municipal_district": "municipal-districts",
    "local_electoral_area": "local-electoral-areas",
}

EXPECTED_PARENTS = {
    "provinces": (),
    "counties": (
        "province",
    ),
    "local-authorities": (
        "province",
        "county",
    ),
    "municipal-districts": (
        "province",
        "county",
        "local_authority",
    ),
    "local-electoral-areas": (
        "province",
        "county",
        "local_authority",
        "municipal_district",
    ),
    "electoral-divisions": (
        "province",
        "county",
        "local_authority",
        "municipal_district",
        "local_electoral_area",
    ),
}


def validate_datasets(datasets):
    admin.print_heading("ADMINISTRATIVE VALIDATION")

    indexes = {
        dataset_name: {
            get_id(record): record
            for record in records
        }
        for dataset_name, records in datasets.items()
    }

    for dataset_name, records in datasets.items():
        expected_count = EXPECTED_COUNTS[dataset_name]

        if len(records) != expected_count:
            raise ValueError(
                f"{dataset_name}: expected {expected_count}, "
                f"found {len(records)}"
            )

        if len(indexes[dataset_name]) != len(records):
            raise ValueError(
                f"Duplicate IDs in {dataset_name}"
            )

        names = [
            name_key(get_name(record))
            for record in records
        ]

        if len(names) != len(set(names)):
            raise ValueError(
                f"Duplicate names in {dataset_name}"
            )

        for record in records:
            properties = record["properties"]
            geometry = record["geometry"]

            if geometry.is_empty or not geometry.is_valid:
                raise ValueError(
                    f"Invalid geometry: {get_name(record)}"
                )

            if name_key(get_name(record)) == "northern ireland":
                raise ValueError(
                    "Northern Ireland feature found"
                )

            for parent_type in EXPECTED_PARENTS[dataset_name]:
                parent_id = properties[f"{parent_type}_id"]

                parent_dataset = PARENT_DATASETS[parent_type]

                parent = indexes[parent_dataset].get(
                    parent_id
                )

                if parent is None:
                    raise ValueError(
                        f"Unknown {parent_type} ID: {parent_id}"
                    )

                if properties[parent_type] != get_name(parent):
                    raise ValueError(
                        f"Parent name mismatch for {get_name(record)}"
                    )

        print(
            f"{dataset_name:<25} "
            f"{len(records):>5,} features — valid"
        )


# ---------------------------------------------------------------------------
# Northern Ireland boundary validation
# ---------------------------------------------------------------------------

def load_northern_ireland_geometry():
    """
    Load the excluded Northern Ireland feature from the
    CSO traditional county dataset.

    Used only for geographic validation, never for quiz output.
    """

    import ijson

    path = admin.DATASETS["cso_counties"]["path"]

    transformer = Transformer.from_crs(
        29903,
        2157,
        always_xy=True,
    )

    from shapely.geometry import shape

    with path.open("rb") as file:
        for feature in ijson.items(
            file,
            "features.item",
            use_float=True,
        ):
            properties = feature["properties"]

            if properties.get("NUTS1") != "UKN":
                continue

            geometry = admin.polygonal_geometry(
                shape(feature["geometry"])
            )

            return admin.polygonal_geometry(
                transform(
                    transformer.transform,
                    geometry,
                )
            )

    raise ValueError(
        "Northern Ireland reference geometry not found"
    )


def inspect_northern_ireland_overlap(datasets):
    admin.print_heading("NORTHERN IRELAND BORDER VALIDATION")

    northern_ireland = load_northern_ireland_geometry()

    # The CSO reference is heavily generalized.
    # A negative buffer distinguishes minor border discrepancies
    # from intersections well inside Northern Ireland.
    interior = northern_ireland.buffer(-2000)

    if interior.is_empty:
        raise ValueError(
            "Northern Ireland interior reference is empty"
        )

    for dataset_name, records in datasets.items():
        coverage = dissolve_geometries(records)

        border_overlap = coverage.intersection(
            northern_ireland
        ).area

        interior_overlap = coverage.intersection(
            interior
        ).area

        print(f"\n{dataset_name}")

        print(
            "Generalized NI reference overlap: "
            f"{border_overlap / 1e6:.6f} km²"
        )

        print(
            "NI interior overlap (2 km buffer): "
            f"{interior_overlap / 1e6:.6f} km²"
        )

        if interior_overlap > 0:
            print(
                "WARNING: Interior overlap requires review."
            )


# ---------------------------------------------------------------------------
# GeoJSON output
# ---------------------------------------------------------------------------

TO_WGS84 = Transformer.from_crs(
    2157,
    4326,
    always_xy=True,
)


def write_geojson(dataset_name, records):
    features = []

    for record in sorted(
        records,
        key=lambda record: get_name(record).casefold(),
    ):
        geometry = transform(
            TO_WGS84.transform,
            record["geometry"],
        )

        geometry = admin.polygonal_geometry(geometry)

        min_lon, min_lat, max_lon, max_lat = geometry.bounds

        if not (
            -12 <= min_lon <= max_lon <= -4
            and 50 <= min_lat <= max_lat <= 57
        ):
            raise ValueError(
                f"Invalid output bounds: {get_name(record)}"
            )

        features.append({
            "type": "Feature",
            "id": get_id(record),
            "properties": record["properties"],
            "geometry": mapping(geometry),
        })

    path = OUTPUT_DIR / f"{dataset_name}.geojson"

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            {
                "type": "FeatureCollection",
                "features": features,
            },
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    size = path.stat().st_size / 1e6

    print(
        f"{path.name:<32} "
        f"{len(features):>5,} features  "
        f"{size:>8.2f} MB"
    )

    return size


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    started = time.perf_counter()

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    dataset_names = (
        "cso_local_authorities",
        "gb_counties",
        "gb_municipal_districts",
        "gb_leas",
        "cso_electoral_divisions",
    )

    raw = {
        name: admin.load_dataset(
            name,
            admin.DATASETS[name],
        )
        for name in dataset_names
    }

    counties = process_counties(
        raw["gb_counties"]
    )

    provinces = process_provinces(counties)

    authorities = process_local_authorities(
        raw["gb_municipal_districts"],
        raw["cso_local_authorities"],
        counties,
    )

    districts = process_municipal_districts(
        raw["gb_municipal_districts"],
        authorities,
    )

    admin.print_heading("MUNICIPAL DISTRICT NAMES")

    disambiguate_names(
        districts,
        ("local_authority",),
    )

    leas = process_leas(
        raw["gb_leas"],
        districts,
    )

    admin.print_heading("LOCAL ELECTORAL AREA NAMES")

    disambiguate_names(
        leas,
        (
            "local_authority",
            "municipal_district",
        ),
    )

    divisions = process_electoral_divisions(
        raw["cso_electoral_divisions"],
        counties,
        districts,
        leas,
    )

    admin.print_heading("ELECTORAL DIVISION NAMES")

    disambiguate_names(
        divisions,
        (
            "county",
            "local_electoral_area",
        ),
    )

    datasets = {
        "provinces": provinces,
        "counties": counties,
        "local-authorities": authorities,
        "municipal-districts": districts,
        "local-electoral-areas": leas,
        "electoral-divisions": divisions,
    }

    # Parent matching and dissolving are completed before
    # any geometry simplification takes place.

    validate_datasets(datasets)

    for dataset_name, records in datasets.items():
        admin.print_heading(
            f"SIMPLIFICATION: {dataset_name}"
        )

        if dataset_name == "electoral-divisions":
            print("Retaining original geometry detail.")
            continue

        datasets[dataset_name] = simplify_geometries(
            records
        )

    validate_datasets(datasets)

    inspect_northern_ireland_overlap(datasets)

    admin.print_heading("WRITING GEOJSON FILES")

    total_size = 0

    for dataset_name, records in datasets.items():
        total_size += write_geojson(
            dataset_name,
            records,
        )

    admin.print_heading("PROCESSING COMPLETE")

    print(f"Datasets: {len(datasets)}")

    print(
        f"Total features: "
        f"{sum(len(records) for records in datasets.values()):,}"
    )

    print(f"Total file size: {total_size:.2f} MB")
    print(f"Elapsed: {time.perf_counter() - started:.2f}s")


if __name__ == "__main__":
    main()