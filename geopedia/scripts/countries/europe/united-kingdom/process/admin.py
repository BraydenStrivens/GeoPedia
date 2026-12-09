"""
Process ONS administrative boundaries for the United Kingdom.

Produces four administrative datasets:
    - Constituent countries
    - Counties and unitary authorities
    - Local authority districts
    - Wards

Uses official ONS geographic identifiers and parent relationships
where available. English non-metropolitan districts are assigned
to their parent counties using maximum geographic intersection.

Welsh administrative names are displayed bilingually when the
English and Welsh names differ.

The large wards dataset is streamed using ijson and simplified
before being retained in memory.

Inputs:
    data/raw/countries/united-kingdom/geoportal/*.geojson

Outputs:
    public/data/countries/united-kingdom/geojson/
        constituent-countries.geojson
        counties-unitary-authorities.geojson
        local-authority-districts.geojson
        wards.geojson

Usage:
    python scripts/countries/europe/united-kingdom/process/admin.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import json
import unicodedata

import ijson

from pyproj import CRS, Transformer

from shapely import get_num_coordinates, set_precision
from shapely.geometry import shape, mapping
from shapely.ops import transform
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

INPUT_DIR = (
    ROOT / "data/raw/countries/united-kingdom/geoportal"
)

OUTPUT_DIR = (
    ROOT / "public/data/countries/united-kingdom/geojson"
)

WARD_SIMPLIFICATION_TOLERANCE = 0.0003

WARD_COORDINATE_PRECISION = 6

WARD_TARGET_SIZE_MB = 30

PROGRESS_INTERVAL = 1000

COUNTRY_IDS = {
    "E": "E92000001",
    "N": "N92000002",
    "S": "S92000003",
    "W": "W92000004",
}

EXPECTED_COUNTS = {
    "countries": 4,
    "counties": 218,
    "districts": 361,
    "wards": 8413,
}

EXPECTED_DISTRIBUTIONS = {
    "countries": {
        "E": 1,
        "N": 1,
        "S": 1,
        "W": 1,
    },
    "counties": {
        "E": 153,
        "N": 11,
        "S": 32,
        "W": 22,
    },
    "districts": {
        "E": 296,
        "N": 11,
        "S": 32,
        "W": 22,
    },
    "wards": {
        "E": 6834,
        "N": 462,
        "S": 355,
        "W": 762,
    },
}

NAME_OVERRIDES = {
    "Kingston upon Hull, City of": "Kingston upon Hull",
    "Herefordshire, County of": "Herefordshire",
    "Bristol, City of": "Bristol",
}

EQUAL_AREA_CRS = CRS.from_proj4(
    "+proj=laea +lat_0=55 +lon_0=-3 "
    "+datum=WGS84 +units=m +no_defs"
)

PROJECTOR = Transformer.from_crs(
    "EPSG:4326",
    EQUAL_AREA_CRS,
    always_xy=True,
).transform


# ---------------------------------------------------------------------
# File discovery and reading
# ---------------------------------------------------------------------

def find_dataset(pattern):
    """Find exactly one source file matching the pattern."""

    matches = sorted(INPUT_DIR.glob(pattern))

    if len(matches) != 1:
        raise ValueError(
            f"Expected one file matching {pattern!r}, "
            f"found {len(matches)}"
        )

    return matches[0]


def read_features(pattern):
    """Stream features from a source GeoJSON file."""

    path = find_dataset(pattern)

    with path.open("rb") as file:
        yield from ijson.items(
            file,
            "features.item",
            use_float=True,
        )


# ---------------------------------------------------------------------
# Names
# ---------------------------------------------------------------------

def normalize_name(value):
    """Normalize Unicode and surrounding whitespace."""

    if value is None:
        return ""

    return unicodedata.normalize(
        "NFC",
        str(value),
    ).strip()


def get_name(properties, prefix, admin_id):
    """Construct the administrative display name."""

    english_name = normalize_name(
        properties.get(f"{prefix}NM")
    )

    welsh_name = normalize_name(
        properties.get(f"{prefix}NMW")
    )

    if not english_name:
        raise ValueError(
            f"Missing English name for {admin_id}"
        )

    english_name = NAME_OVERRIDES.get(
        english_name,
        english_name,
    )

    if admin_id.startswith("W"):
        if not welsh_name:
            raise ValueError(
                f"Missing Welsh name for "
                f"{admin_id}: {english_name}"
            )

        if english_name.casefold() != welsh_name.casefold():
            return f"{english_name} / {welsh_name}"

    return english_name


# ---------------------------------------------------------------------
# Geometry validation
# ---------------------------------------------------------------------

def validate_geometry(geometry, label):
    """Ensure a geometry is a valid nonempty polygonal feature."""

    if geometry.is_empty:
        raise ValueError(
            f"Empty geometry: {label}"
        )

    if geometry.geom_type not in {
        "Polygon",
        "MultiPolygon",
    }:
        raise ValueError(
            f"Unexpected geometry type for {label}: "
            f"{geometry.geom_type}"
        )

    if not geometry.is_valid:
        raise ValueError(
            f"Invalid geometry: {label}"
        )

    if geometry.area <= 0:
        raise ValueError(
            f"Non-positive geometry area: {label}"
        )

    min_x, min_y, max_x, max_y = geometry.bounds

    if not (
        -180 <= min_x <= max_x <= 180
        and -90 <= min_y <= max_y <= 90
    ):
        raise ValueError(
            f"Unexpected coordinate bounds for {label}: "
            f"{geometry.bounds}"
        )


def get_geometry(feature, label):
    """Read and validate a source geometry."""

    geometry = shape(feature["geometry"])

    validate_geometry(geometry, label)

    return geometry


# ---------------------------------------------------------------------
# Feature construction
# ---------------------------------------------------------------------

def create_record(admin_id, name, geometry, **properties):
    """Construct an internal administrative record."""

    return {
        "admin_id": admin_id,
        "name": name,
        "geometry": geometry,
        **properties,
    }


def get_admin_id(properties, prefix):
    """Read an official ONS geographic identifier."""

    admin_id = normalize_name(
        properties.get(f"{prefix}CD")
    )

    if (
        len(admin_id) != 9
        or admin_id[0] not in COUNTRY_IDS
        or not admin_id[1:].isdigit()
    ):
        raise ValueError(
            f"Invalid ONS identifier: {admin_id!r}"
        )

    return admin_id


def index_records(records):
    """Index records by their unique administrative identifiers."""

    indexed = {}

    for record in records:
        admin_id = record["admin_id"]

        if admin_id in indexed:
            raise ValueError(
                f"Duplicate administrative ID: {admin_id}"
            )

        indexed[admin_id] = record

    return indexed


# ---------------------------------------------------------------------
# Constituent countries
# ---------------------------------------------------------------------

def process_countries():
    """Process the four constituent countries."""

    print("\nCONSTITUENT COUNTRIES")
    print("-" * 65)

    records = []

    for feature in read_features(
        "Countries_December_2025*.geojson"
    ):
        properties = feature["properties"]

        admin_id = get_admin_id(
            properties,
            "CTRY25",
        )

        name = get_name(
            properties,
            "CTRY25",
            admin_id,
        )

        geometry = get_geometry(
            feature,
            name,
        )

        records.append(
            create_record(
                admin_id,
                name,
                geometry,
            )
        )

        print(f"  {admin_id}: {name}")

    if {
        record["admin_id"]
        for record in records
    } != set(COUNTRY_IDS.values()):
        raise ValueError(
            "Unexpected constituent country code set"
        )

    return records


# ---------------------------------------------------------------------
# Counties and unitary authorities
# ---------------------------------------------------------------------

def process_counties(countries):
    """Process counties and unitary authorities."""

    print("\nCOUNTIES AND UNITARY AUTHORITIES")
    print("-" * 65)

    countries_by_id = index_records(countries)

    records = []

    for feature in read_features(
        "Counties_and_Unitary_Authorities_December_2025*.geojson"
    ):
        properties = feature["properties"]

        admin_id = get_admin_id(
            properties,
            "CTYUA25",
        )

        name = get_name(
            properties,
            "CTYUA25",
            admin_id,
        )

        geometry = get_geometry(
            feature,
            name,
        )

        country = countries_by_id[
            COUNTRY_IDS[admin_id[0]]
        ]

        records.append(
            create_record(
                admin_id,
                name,
                geometry,
                country=country["name"],
                country_id=country["admin_id"],
            )
        )

    print(f"  Processed: {len(records):,}")

    print("  Parent assignment: official code prefix")

    return records


# ---------------------------------------------------------------------
# Spatial county matching
# ---------------------------------------------------------------------

def create_county_spatial_index(counties):
    """Index English non-metropolitan counties in equal-area space."""

    candidates = [
        county
        for county in counties
        if county["admin_id"].startswith("E10")
    ]

    geometries = [
        transform(
            PROJECTOR,
            county["geometry"],
        )
        for county in candidates
    ]

    return (
        candidates,
        geometries,
        STRtree(geometries),
    )


def find_parent_county(geometry, spatial_index):
    """Find the county with the largest positive intersection."""

    counties, geometries, tree = spatial_index

    projected = transform(
        PROJECTOR,
        geometry,
    )

    best_index = None

    best_area = 0.0

    for index in tree.query(projected):
        index = int(index)

        intersection_area = projected.intersection(
            geometries[index]
        ).area

        if intersection_area > best_area:
            best_index = index

            best_area = intersection_area

    if best_index is None:
        raise ValueError(
            "No positive-area parent county intersection"
        )

    overlap_percentage = (
        best_area / projected.area * 100
    )

    return (
        counties[best_index],
        overlap_percentage,
    )


# ---------------------------------------------------------------------
# Local authority districts
# ---------------------------------------------------------------------

def process_districts(counties):
    """Process districts and establish their county relationships."""

    print("\nLOCAL AUTHORITY DISTRICTS")
    print("-" * 65)

    counties_by_id = index_records(counties)

    spatial_index = create_county_spatial_index(
        counties
    )

    records = []

    exact_matches = 0

    spatial_matches = 0

    overlap_percentages = []

    low_overlap_matches = []

    for feature in read_features(
        "Local_Authority_Districts_DEC_2025*.geojson"
    ):
        properties = feature["properties"]

        admin_id = get_admin_id(
            properties,
            "LAD25",
        )

        name = get_name(
            properties,
            "LAD25",
            admin_id,
        )

        geometry = get_geometry(
            feature,
            name,
        )

        if admin_id in counties_by_id:
            county = counties_by_id[admin_id]

            exact_matches += 1

        elif admin_id.startswith("E07"):
            county, overlap = find_parent_county(
                geometry,
                spatial_index,
            )

            spatial_matches += 1

            overlap_percentages.append(overlap)

            if overlap < 90:
                low_overlap_matches.append((
                    name,
                    county["name"],
                    overlap,
                ))

        else:
            raise ValueError(
                f"Unexpected unmatched district: "
                f"{admin_id} ({name})"
            )

        records.append(
            create_record(
                admin_id,
                name,
                geometry,
                country=county["country"],
                country_id=county["country_id"],
                county_unitary_authority=county["name"],
                county_unitary_authority_id=county["admin_id"],
            )
        )

    print(f"  Processed: {len(records):,}")

    print(f"  Exact code matches: {exact_matches:,}")

    print(f"  Spatial matches: {spatial_matches:,}")

    if exact_matches != 197 or spatial_matches != 164:
        raise ValueError(
            "Unexpected district parent assignment counts"
        )

    if overlap_percentages:
        print(
            f"  Minimum spatial overlap: "
            f"{min(overlap_percentages):.6f}%"
        )

        print(
            f"  Average spatial overlap: "
            f"{sum(overlap_percentages) / len(overlap_percentages):.6f}%"
        )

    print(
        f"  Spatial matches below 90%: "
        f"{len(low_overlap_matches):,}"
    )

    for name, county, overlap in low_overlap_matches:
        print(
            f"    {name} -> {county}: "
            f"{overlap:.6f}%"
        )

    return records


# ---------------------------------------------------------------------
# Ward geometry simplification
# ---------------------------------------------------------------------

def simplify_ward_geometry(geometry, label):
    """
    Simplify and round a ward geometry.

    Falls back to progressively smaller tolerances if the
    resulting geometry is invalid or changes area excessively.
    """

    original_area = geometry.area

    original_parts = (
        len(geometry.geoms)
        if geometry.geom_type == "MultiPolygon"
        else 1
    )

    tolerances = [
        WARD_SIMPLIFICATION_TOLERANCE,
        WARD_SIMPLIFICATION_TOLERANCE / 2,
        WARD_SIMPLIFICATION_TOLERANCE / 4,
        0,
    ]

    grid_size = 10 ** -WARD_COORDINATE_PRECISION

    for tolerance in tolerances:
        simplified = geometry.simplify(
            tolerance,
            preserve_topology=True,
        )

        try:
            simplified = set_precision(
                simplified,
                grid_size,
                mode="valid_output",
            )
        except Exception:
            continue

        if (
            simplified.is_empty
            or not simplified.is_valid
            or simplified.geom_type not in {
                "Polygon",
                "MultiPolygon",
            }
        ):
            continue

        simplified_parts = (
            len(simplified.geoms)
            if simplified.geom_type == "MultiPolygon"
            else 1
        )

        if simplified_parts != original_parts:
            continue

        area_change = (
            abs(simplified.area - original_area)
            / original_area
            * 100
        )

        if area_change > 5:
            continue

        validate_geometry(
            simplified,
            label,
        )

        return (
            simplified,
            tolerance,
            area_change,
        )

    # Preserve the original geometry rather than dropping
    # a ward or damaging its geographic representation.

    return geometry, None, 0.0


# ---------------------------------------------------------------------
# Wards
# ---------------------------------------------------------------------

def process_wards(districts):
    """Stream, simplify, and assign parent metadata to wards."""

    print("\nWARDS")
    print("-" * 65)

    districts_by_id = index_records(districts)

    records = []

    parent_ids = set()

    parent_name_mismatches = set()

    raw_coordinates = 0

    processed_coordinates = 0

    tolerance_counts = Counter()

    maximum_area_change = 0.0

    maximum_area_change_name = None

    for index, feature in enumerate(
        read_features("WD_DEC_2026_UK_BFC.geojson"),
        start=1,
    ):
        properties = feature["properties"]

        admin_id = get_admin_id(
            properties,
            "WD26",
        )

        name = get_name(
            properties,
            "WD26",
            admin_id,
        )

        district_id = normalize_name(
            properties.get("LAD26CD")
        )

        if district_id not in districts_by_id:
            raise ValueError(
                f"Ward references an unknown district: "
                f"{admin_id} ({name}) -> {district_id}"
            )

        district = districts_by_id[district_id]

        if admin_id[0] != district_id[0]:
            raise ValueError(
                f"Ward and district country mismatch: "
                f"{admin_id} -> {district_id}"
            )

        parent_ids.add(district_id)

        source_district_name = normalize_name(
            properties.get("LAD26NM")
        )

        source_district_name = NAME_OVERRIDES.get(
            source_district_name,
            source_district_name,
        )

        expected_district_name = district["name"].split(
            " / ",
            1,
        )[0]

        if source_district_name != expected_district_name:
            parent_name_mismatches.add((
                district_id,
                source_district_name,
                expected_district_name,
            ))

        geometry = get_geometry(
            feature,
            name,
        )

        raw_coordinates += get_num_coordinates(
            geometry
        )

        geometry, tolerance, area_change = (
            simplify_ward_geometry(
                geometry,
                name,
            )
        )

        tolerance_counts[tolerance] += 1

        processed_coordinates += get_num_coordinates(
            geometry
        )

        if area_change > maximum_area_change:
            maximum_area_change = area_change

            maximum_area_change_name = name

        records.append(
            create_record(
                admin_id,
                name,
                geometry,
                country=district["country"],
                country_id=district["country_id"],
                county_unitary_authority=(
                    district["county_unitary_authority"]
                ),
                county_unitary_authority_id=(
                    district["county_unitary_authority_id"]
                ),
                district=district["name"],
                district_id=district["admin_id"],
            )
        )

        if index % PROGRESS_INTERVAL == 0:
            print(
                f"  Processed {index:,} wards "
                f"({processed_coordinates:,} coordinates)...",
                flush=True,
            )

    if parent_ids != set(districts_by_id):
        missing = set(districts_by_id) - parent_ids

        unexpected = parent_ids - set(districts_by_id)

        raise ValueError(
            "Ward parent district code set mismatch: "
            f"missing={sorted(missing)}, "
            f"unexpected={sorted(unexpected)}"
        )

    print(f"\n  Processed: {len(records):,}")

    print(
        f"  Unique parent districts: "
        f"{len(parent_ids):,}"
    )

    print("  Parent district code sets: passed")

    print(
        f"  Parent name mismatches: "
        f"{len(parent_name_mismatches):,}"
    )

    for code, source, expected in sorted(
        parent_name_mismatches
    ):
        print(
            f"    {code}: "
            f"{source!r} != {expected!r}"
        )

    print("\nWARD SIMPLIFICATION")
    print("-" * 65)

    print(
        f"  Original coordinates: "
        f"{raw_coordinates:,}"
    )

    print(
        f"  Processed coordinates: "
        f"{processed_coordinates:,}"
    )

    print(
        f"  Coordinate reduction: "
        f"{(1 - processed_coordinates / raw_coordinates) * 100:.2f}%"
    )

    print(
        f"  Maximum area change: "
        f"{maximum_area_change:.6f}%"
    )

    print(
        f"  Maximum area change ward: "
        f"{maximum_area_change_name}"
    )

    print("\n  Simplification tolerance distribution:")

    for tolerance, count in tolerance_counts.items():
        label = (
            "Original geometry"
            if tolerance is None
            else str(tolerance)
        )

        print(f"    {label}: {count:,}")

    return records


# ---------------------------------------------------------------------
# Duplicate ward names
# ---------------------------------------------------------------------

def group_by_name(records):
    """Group records by case-insensitive display name."""

    groups = defaultdict(list)

    for record in records:
        groups[record["name"].casefold()].append(
            record
        )

    return groups


def disambiguate_ward_names(wards):
    """Append parent districts to duplicate ward names."""

    print("\nWARD NAME DISAMBIGUATION")
    print("-" * 65)

    groups = group_by_name(wards)

    duplicate_groups = [
        group
        for group in groups.values()
        if len(group) > 1
    ]

    renamed = 0

    for group in duplicate_groups:
        for ward in group:
            ward["name"] = (
                f"{ward['name']} ({ward['district']})"
            )

            renamed += 1

    remaining_groups = [
        group
        for group in group_by_name(wards).values()
        if len(group) > 1
    ]

    # If duplicate names still exist within the same district,
    # use official identifiers as a final disambiguation.

    fallback_count = 0

    for group in remaining_groups:
        for ward in group:
            ward["name"] = (
                f"{ward['name']} [{ward['admin_id']}]"
            )

            fallback_count += 1

    unresolved = [
        group
        for group in group_by_name(wards).values()
        if len(group) > 1
    ]

    if unresolved:
        raise ValueError(
            "Unresolved duplicate ward names"
        )

    print(
        f"  Duplicate display-name groups: "
        f"{len(duplicate_groups):,}"
    )

    print(
        f"  Wards renamed using parent district: "
        f"{renamed:,}"
    )

    print(
        f"  Wards requiring identifier suffix: "
        f"{fallback_count:,}"
    )

    print("  Unresolved duplicates: 0")


# ---------------------------------------------------------------------
# Dataset validation
# ---------------------------------------------------------------------

def validate_dataset(label, records):
    """Validate feature counts, names, identifiers, and geometries."""

    expected_count = EXPECTED_COUNTS[label]

    if len(records) != expected_count:
        raise ValueError(
            f"{label}: expected {expected_count:,} features, "
            f"found {len(records):,}"
        )

    ids = set()

    names = set()

    distribution = Counter()

    for record in records:
        admin_id = record["admin_id"]

        name = record["name"]

        if not name:
            raise ValueError(
                f"Missing name for {admin_id}"
            )

        if admin_id in ids:
            raise ValueError(
                f"Duplicate ID in {label}: {admin_id}"
            )

        if name.casefold() in names:
            raise ValueError(
                f"Duplicate name in {label}: {name}"
            )

        ids.add(admin_id)

        names.add(name.casefold())

        distribution[admin_id[0]] += 1

        validate_geometry(
            record["geometry"],
            name,
        )

    if distribution != EXPECTED_DISTRIBUTIONS[label]:
        raise ValueError(
            f"Unexpected country distribution in {label}: "
            f"{dict(distribution)}"
        )

    print(
        f"  {label}: "
        f"{len(records):,} valid unique features"
    )


def validate_hierarchy(
    countries,
    counties,
    districts,
    wards,
):
    """Validate all inherited administrative relationships."""

    countries_by_id = index_records(countries)

    counties_by_id = index_records(counties)

    districts_by_id = index_records(districts)

    for records in [counties, districts, wards]:
        for record in records:
            country = countries_by_id[
                record["country_id"]
            ]

            if record["country"] != country["name"]:
                raise ValueError(
                    f"Country name mismatch: "
                    f"{record['admin_id']}"
                )

            if record["country_id"] != COUNTRY_IDS[
                record["admin_id"][0]
            ]:
                raise ValueError(
                    f"Country ID mismatch: "
                    f"{record['admin_id']}"
                )

    for records in [districts, wards]:
        for record in records:
            county = counties_by_id[
                record["county_unitary_authority_id"]
            ]

            if (
                record["county_unitary_authority"]
                != county["name"]
            ):
                raise ValueError(
                    f"County name mismatch: "
                    f"{record['admin_id']}"
                )

            if record["country_id"] != county["country_id"]:
                raise ValueError(
                    f"County country mismatch: "
                    f"{record['admin_id']}"
                )

    for ward in wards:
        district = districts_by_id[
            ward["district_id"]
        ]

        if ward["district"] != district["name"]:
            raise ValueError(
                f"District name mismatch: "
                f"{ward['admin_id']}"
            )

        for property_name in [
            "country",
            "country_id",
            "county_unitary_authority",
            "county_unitary_authority_id",
        ]:
            if ward[property_name] != district[property_name]:
                raise ValueError(
                    f"Inherited {property_name} mismatch: "
                    f"{ward['admin_id']}"
                )

    if {
        county["country_id"]
        for county in counties
    } != set(countries_by_id):
        raise ValueError(
            "Not all countries have child counties"
        )

    if {
        district["county_unitary_authority_id"]
        for district in districts
    } != set(counties_by_id):
        raise ValueError(
            "Not all counties have child districts"
        )

    if {
        ward["district_id"]
        for ward in wards
    } != set(districts_by_id):
        raise ValueError(
            "Not all districts have child wards"
        )

    print("  Administrative hierarchy: passed")

    print("  Inherited parent properties: passed")

    print("  All parent divisions represented: passed")


# ---------------------------------------------------------------------
# Administrative distribution
# ---------------------------------------------------------------------

def print_distribution(
    countries,
    counties,
    districts,
    wards,
):
    """Report feature counts by constituent country."""

    print("\nCOUNTRY DISTRIBUTION")
    print("-" * 65)

    county_counts = Counter(
        record["country_id"]
        for record in counties
    )

    district_counts = Counter(
        record["country_id"]
        for record in districts
    )

    ward_counts = Counter(
        record["country_id"]
        for record in wards
    )

    for country in countries:
        admin_id = country["admin_id"]

        print(f"\n  {country['name']}")

        print(
            f"    Counties / UA: "
            f"{county_counts[admin_id]:,}"
        )

        print(
            f"    Districts: "
            f"{district_counts[admin_id]:,}"
        )

        print(
            f"    Wards: "
            f"{ward_counts[admin_id]:,}"
        )


# ---------------------------------------------------------------------
# GeoJSON serialization
# ---------------------------------------------------------------------

def round_coordinates(value, precision):
    """Round nested GeoJSON coordinate arrays."""

    if isinstance(value, (list, tuple)):
        return [
            round_coordinates(item, precision)
            for item in value
        ]

    return round(value, precision)


def serialize_feature(record, precision=None):
    """Convert an internal record into a GeoJSON feature."""

    geometry = mapping(
        record["geometry"]
    )

    if precision is not None:
        rounded_geometry = {
            "type": geometry["type"],
            "coordinates": round_coordinates(
                geometry["coordinates"],
                precision,
            ),
        }

        rounded_shape = shape(
            rounded_geometry
        )

        # Only use rounded coordinates if the geometry
        # remains valid and retains all polygon components.

        original_parts = (
            len(record["geometry"].geoms)
            if record["geometry"].geom_type == "MultiPolygon"
            else 1
        )

        rounded_parts = (
            len(rounded_shape.geoms)
            if rounded_shape.geom_type == "MultiPolygon"
            else 1
        )

        if (
            rounded_shape.is_valid
            and not rounded_shape.is_empty
            and rounded_shape.area > 0
            and original_parts == rounded_parts
        ):
            geometry = rounded_geometry

    properties = {
        key: value
        for key, value in record.items()
        if key != "geometry"
    }

    return {
        "type": "Feature",
        "id": record["admin_id"],
        "properties": properties,
        "geometry": geometry,
    }


def write_dataset(
    filename,
    records,
    precision=None,
):
    """Write a compact GeoJSON dataset using an atomic replacement."""

    path = OUTPUT_DIR / filename

    temporary_path = path.with_suffix(
        ".geojson.tmp"
    )

    ordered_records = sorted(
        records,
        key=lambda record: record["admin_id"],
    )

    coordinate_count = 0

    geometry_types = Counter()

    try:
        with temporary_path.open(
            "w",
            encoding="utf-8",
        ) as file:
            file.write(
                '{"type":"FeatureCollection","features":['
            )

            for index, record in enumerate(
                ordered_records
            ):
                feature = serialize_feature(
                    record,
                    precision,
                )

                output_geometry = shape(
                    feature["geometry"]
                )

                validate_geometry(
                    output_geometry,
                    record["name"],
                )

                coordinate_count += get_num_coordinates(
                    output_geometry
                )

                geometry_types[
                    output_geometry.geom_type
                ] += 1

                if index > 0:
                    file.write(",")

                json.dump(
                    feature,
                    file,
                    ensure_ascii=False,
                    separators=(",", ":"),
                    allow_nan=False,
                )

            file.write("]}")

        temporary_path.replace(path)

    finally:
        if temporary_path.exists():
            temporary_path.unlink()

    size_mb = path.stat().st_size / 1_000_000

    print(f"\n{filename}")

    print(
        f"  Features: {len(records):,}"
    )

    print(
        f"  Geometry types: {dict(geometry_types)}"
    )

    print(
        f"  Coordinates: {coordinate_count:,}"
    )

    print(
        f"  Size: {size_mb:.2f} MB"
    )

    return {
        "filename": filename,
        "features": len(records),
        "coordinates": coordinate_count,
        "size_mb": size_mb,
    }


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main():
    print("UNITED KINGDOM ADMINISTRATIVE PROCESSING")

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    countries = process_countries()

    counties = process_counties(
        countries
    )

    districts = process_districts(
        counties
    )

    wards = process_wards(
        districts
    )

    disambiguate_ward_names(
        wards
    )

    print("\nVALIDATION")
    print("-" * 65)

    validate_dataset(
        "countries",
        countries,
    )

    validate_dataset(
        "counties",
        counties,
    )

    validate_dataset(
        "districts",
        districts,
    )

    validate_dataset(
        "wards",
        wards,
    )

    validate_hierarchy(
        countries,
        counties,
        districts,
        wards,
    )

    print_distribution(
        countries,
        counties,
        districts,
        wards,
    )

    print("\nOUTPUT DATASETS")
    print("-" * 65)

    summaries = [
        write_dataset(
            "constituent-countries.geojson",
            countries,
        ),
        write_dataset(
            "counties-unitary-authorities.geojson",
            counties,
        ),
        write_dataset(
            "local-authority-districts.geojson",
            districts,
        ),
        write_dataset(
            "wards.geojson",
            wards,
            precision=WARD_COORDINATE_PRECISION,
        ),
    ]

    ward_summary = summaries[-1]

    print("\n" + "=" * 65)
    print("FINAL SUMMARY")
    print("=" * 65)

    print(
        f"  Total features: "
        f"{sum(s['features'] for s in summaries):,}"
    )

    print(
        f"  Total coordinates: "
        f"{sum(s['coordinates'] for s in summaries):,}"
    )

    print(
        f"  Total size: "
        f"{sum(s['size_mb'] for s in summaries):.2f} MB"
    )

    print(
        f"  Ward simplification tolerance: "
        f"{WARD_SIMPLIFICATION_TOLERANCE}"
    )

    print(
        f"  Ward coordinate precision: "
        f"{WARD_COORDINATE_PRECISION}"
    )

    print(
        f"  Ward target size: "
        f"{WARD_TARGET_SIZE_MB:.2f} MB"
    )

    print(
        f"  Actual ward size: "
        f"{ward_summary['size_mb']:.2f} MB"
    )

    print(
        f"  Ward file size reduction: "
        f"{(1 - ward_summary['size_mb'] / (find_dataset('WD_DEC_2026_UK_BFC.geojson').stat().st_size / 1_000_000)) * 100:.2f}%"
    )

    print("  All validations passed.")


if __name__ == "__main__":
    main()