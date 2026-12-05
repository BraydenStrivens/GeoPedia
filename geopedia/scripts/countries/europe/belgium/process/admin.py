"""
Process Belgium's 2025 GeoRef administrative boundary datasets.

Processing:
    - Uses official administrative codes as stable identifiers.
    - Selects names according to the local linguistic area.
    - Uses bilingual Dutch/French names in Brussels.
    - Adds Brussels as a province-equivalent feature.
    - Resolves parent relationships using official administrative codes.
    - Preserves municipality language information.
    - Simplifies geometries while preserving topology.
    - Validates feature counts, identifiers, names, and hierarchy.

Inputs:
    data/raw/countries/belgium/georef-belgium-region.geojson
    data/raw/countries/belgium/georef-belgium-province.geojson
    data/raw/countries/belgium/georef-belgium-arrondissement.geojson
    data/raw/countries/belgium/georef-belgium-municipality.geojson

Outputs:
    public/data/countries/belgium/geojson/regions.geojson
    public/data/countries/belgium/geojson/provinces.geojson
    public/data/countries/belgium/geojson/arrondissements.geojson
    public/data/countries/belgium/geojson/municipalities.geojson

Usage:
    python scripts/countries/europe/belgium/process/admin.py
"""

from collections import Counter
from pathlib import Path
import json
import re
import unicodedata

import ijson

from shapely import get_num_coordinates
from shapely.geometry import shape, mapping


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/belgium"

OUTPUT_DIR = ROOT / "public/data/countries/belgium/geojson"

REFERENCE_YEAR = 2025

BRUSSELS_REGION_ID = "04000"

BRUSSELS_ARRONDISSEMENT_ID = "21000"

EXPECTED_SOURCE_COUNTS = {
    "region": 3,
    "province": 10,
    "arrondissement": 43,
    "municipality": 565,
}

EXPECTED_OUTPUT_COUNTS = {
    "regions": 3,
    "provinces": 11,
    "arrondissements": 43,
    "municipalities": 565,
}

SIMPLIFY_TOLERANCES = {
    "regions": 0.001,
    "provinces": 0.001,
    "arrondissements": 0.0005,
    "municipalities": 0.0003,
}

REGION_NAMES = {
    "02000": "Vlaanderen",
    "03000": "Wallonie",
    "04000": "Brussel / Bruxelles",
}

REGION_LANGUAGES = {
    "02000": "nl",
    "03000": "fr",
    "04000": "bilingual",
}

MUNICIPALITY_LANGUAGES = {
    "NL": "nl",
    "NL-fr": "nl",
    "FR": "fr",
    "FR-nl": "fr",
    "FR-de": "fr",
    "DE-fr": "de",
    "NL-FR": "bilingual",
}

LANGUAGE_LABELS = {
    "nl": "Dutch",
    "fr": "French",
    "de": "German",
    "bilingual": "Dutch / French",
}

EXPECTED_OFFICIAL_LANGUAGE_COUNTS = {
    "NL": 273,
    "NL-fr": 12,
    "FR": 246,
    "FR-nl": 4,
    "FR-de": 2,
    "DE-fr": 9,
    "NL-FR": 19,
}

EXPECTED_REGION_MUNICIPALITY_COUNTS = {
    "02000": 285,
    "03000": 261,
    "04000": 19,
}


# ---------------------------------------------------------------------
# Property utilities
# ---------------------------------------------------------------------

def normalize_text(value):
    """Normalize Unicode text and remove surrounding whitespace."""

    return unicodedata.normalize("NFC", value).strip()


def get_value(properties, key, required=True):
    """Extract a string from a scalar or single-element array."""

    value = properties.get(key)

    if value is None or value == [] or value == "":
        if required:
            raise ValueError(f"Missing required property: {key}")

        return None

    if isinstance(value, list):
        if len(value) != 1:
            raise ValueError(
                f"Expected one value for {key}, got {value}"
            )

        value = value[0]

    if not isinstance(value, str):
        raise ValueError(
            f"Expected a string for {key}, got {value!r}"
        )

    value = normalize_text(value)

    if not value:
        if required:
            raise ValueError(f"Empty required property: {key}")

        return None

    return value


def get_code(properties, key, required=True):
    """Extract and validate a five-digit administrative code."""

    code = get_value(
        properties,
        key,
        required=required,
    )

    if code is None:
        return None

    if not re.fullmatch(r"[0-9]{5}", code):
        raise ValueError(
            f"Invalid administrative code for {key}: {code}"
        )

    return code


def bilingual_name(dutch_name, french_name):
    """Combine Dutch and French names only when they differ."""

    if dutch_name == french_name:
        return dutch_name

    return f"{dutch_name} / {french_name}"


# ---------------------------------------------------------------------
# Naming utilities
# ---------------------------------------------------------------------

def strip_admin_prefix(name, level, language):
    """Remove administrative prefixes from subdivision names."""

    prefixes = {
        ("province", "nl"): (
            "Provincie ",
        ),
        ("province", "fr"): (
            "Province de la ",
            "Province de l’",
            "Province de l'",
            "Province des ",
            "Province du ",
            "Province de ",
            "Province d’",
            "Province d'",
            "Province ",
        ),
        ("province", "de"): (
            "Provinz ",
        ),
        ("arrondissement", "nl"): (
            "Arrondissement ",
        ),
        ("arrondissement", "fr"): (
            "Arrondissement de la ",
            "Arrondissement de l’",
            "Arrondissement de l'",
            "Arrondissement des ",
            "Arrondissement du ",
            "Arrondissement de ",
            "Arrondissement d’",
            "Arrondissement d'",
            "Arrondissement ",
        ),
        ("arrondissement", "de"): (
            "Bezirk ",
        ),
    }

    for prefix in prefixes.get((level, language), ()):
        if name.startswith(prefix):
            return normalize_text(name[len(prefix):])

    return name


def get_local_name(properties, level, language):
    """Select and normalize the appropriate local-language name."""

    property_prefixes = {
        "province": "prov",
        "arrondissement": "arr",
        "municipality": "mun",
    }

    property_prefix = property_prefixes[level]

    def get_language_name(language_code):
        name = get_value(
            properties,
            f"{property_prefix}_name_{language_code}",
        )

        return strip_admin_prefix(
            name,
            level,
            language_code,
        )

    if language == "bilingual":
        return bilingual_name(
            get_language_name("nl"),
            get_language_name("fr"),
        )

    return get_language_name(language)


# ---------------------------------------------------------------------
# Source loading
# ---------------------------------------------------------------------

def load_dataset(level):
    """Load and validate an original GeoRef dataset."""

    path = RAW_DIR / f"georef-belgium-{level}.geojson"

    if not path.exists():
        raise FileNotFoundError(path)

    records = []

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            properties = feature.get("properties") or {}

            if properties.get("year") != str(REFERENCE_YEAR):
                raise ValueError(
                    f"Unexpected reference year in {path.name}: "
                    f"{properties.get('year')}"
                )

            geometry_data = feature.get("geometry")

            if geometry_data is None:
                raise ValueError(
                    f"Missing geometry in {path.name}"
                )

            geometry = shape(geometry_data)

            validate_geometry(
                geometry,
                f"{level} source feature {len(records) + 1}",
            )

            records.append({
                "properties": properties,
                "geometry": geometry,
            })

    expected_count = EXPECTED_SOURCE_COUNTS[level]

    if len(records) != expected_count:
        raise ValueError(
            f"{level}: expected {expected_count} source features, "
            f"got {len(records)}"
        )

    return records


# ---------------------------------------------------------------------
# Geometry utilities
# ---------------------------------------------------------------------

def validate_geometry(geometry, label):
    """Ensure a geometry is nonempty, valid, and polygonal."""

    if geometry.is_empty:
        raise ValueError(f"Empty geometry: {label}")

    if geometry.geom_type not in {"Polygon", "MultiPolygon"}:
        raise ValueError(
            f"Unexpected geometry type for {label}: "
            f"{geometry.geom_type}"
        )

    if not geometry.is_valid:
        raise ValueError(f"Invalid geometry: {label}")

    if geometry.area <= 0:
        raise ValueError(f"Nonpositive geometry area: {label}")


def simplify_geometry(geometry, tolerance, label):
    """Simplify a geometry while preserving its topology."""

    simplified = geometry.simplify(
        tolerance,
        preserve_topology=True,
    )

    validate_geometry(simplified, label)

    return simplified


# ---------------------------------------------------------------------
# Administrative record utilities
# ---------------------------------------------------------------------

def create_record(admin_id, name, geometry, **metadata):
    """Create an intermediate administrative record."""

    return {
        "properties": {
            "admin_id": admin_id,
            "name": name,
            **metadata,
        },
        "geometry": geometry,
    }


def index_records(records, label):
    """Index records by their unique administrative identifiers."""

    indexed = {}

    for record in records:
        admin_id = record["properties"]["admin_id"]

        if admin_id in indexed:
            raise ValueError(
                f"Duplicate {label} identifier: {admin_id}"
            )

        indexed[admin_id] = record

    return indexed


def require_parent(index, admin_id, label):
    """Retrieve a required parent subdivision."""

    if admin_id not in index:
        raise ValueError(
            f"Unknown {label} identifier: {admin_id}"
        )

    return index[admin_id]["properties"]


def resolve_province_id(properties, region_id):
    """Resolve a province code, accounting for Brussels."""

    province_id = get_code(
        properties,
        "prov_code",
        required=False,
    )

    if region_id == BRUSSELS_REGION_ID:
        if province_id is not None:
            raise ValueError(
                f"Unexpected province code in Brussels: {province_id}"
            )

        return BRUSSELS_REGION_ID

    if province_id is None:
        raise ValueError(
            f"Missing province outside Brussels: {region_id}"
        )

    return province_id


# ---------------------------------------------------------------------
# Region processing
# ---------------------------------------------------------------------

def process_regions(source_records):
    """Process Belgium's three administrative regions."""

    records = []

    for source in source_records:
        properties = source["properties"]

        region_id = get_code(properties, "reg_code")

        if region_id not in REGION_NAMES:
            raise ValueError(
                f"Unknown region identifier: {region_id}"
            )

        records.append(
            create_record(
                region_id,
                REGION_NAMES[region_id],
                source["geometry"],
            )
        )

    if {
        record["properties"]["admin_id"]
        for record in records
    } != set(REGION_NAMES):
        raise ValueError("Unexpected region identifiers")

    return records


# ---------------------------------------------------------------------
# Province processing
# ---------------------------------------------------------------------

def process_provinces(source_records, regions):
    """Process the ten provinces and add Brussels."""

    region_index = index_records(regions, "region")

    records = []

    for source in source_records:
        properties = source["properties"]

        province_id = get_code(properties, "prov_code")

        region_id = get_code(properties, "reg_code")

        region = require_parent(
            region_index,
            region_id,
            "region",
        )

        if region_id == BRUSSELS_REGION_ID:
            raise ValueError(
                "Unexpected Brussels feature in source provinces"
            )

        name = get_local_name(
            properties,
            "province",
            REGION_LANGUAGES[region_id],
        )

        records.append(
            create_record(
                province_id,
                name,
                source["geometry"],
                region=region["name"],
                region_id=region_id,
            )
        )

    # Brussels does not belong to a province.
    # Include it as a province-equivalent feature for quiz purposes.

    brussels = region_index[BRUSSELS_REGION_ID]

    brussels_name = brussels["properties"]["name"]

    records.append(
        create_record(
            BRUSSELS_REGION_ID,
            brussels_name,
            brussels["geometry"],
            region=brussels_name,
            region_id=BRUSSELS_REGION_ID,
        )
    )

    return records


# ---------------------------------------------------------------------
# Arrondissement processing
# ---------------------------------------------------------------------

def process_arrondissements(
    source_records,
    regions,
    provinces,
):
    """Process administrative arrondissements."""

    region_index = index_records(regions, "region")

    province_index = index_records(provinces, "province")

    records = []

    for source in source_records:
        properties = source["properties"]

        arrondissement_id = get_code(properties, "arr_code")

        region_id = get_code(properties, "reg_code")

        province_id = resolve_province_id(
            properties,
            region_id,
        )

        region = require_parent(
            region_index,
            region_id,
            "region",
        )

        province = require_parent(
            province_index,
            province_id,
            "province",
        )

        if province["region_id"] != region_id:
            raise ValueError(
                f"Inconsistent region for arrondissement "
                f"{arrondissement_id}"
            )

        if (
            (region_id == BRUSSELS_REGION_ID)
            !=
            (arrondissement_id == BRUSSELS_ARRONDISSEMENT_ID)
        ):
            raise ValueError(
                f"Unexpected Brussels arrondissement relationship: "
                f"{arrondissement_id}"
            )

        name = get_local_name(
            properties,
            "arrondissement",
            REGION_LANGUAGES[region_id],
        )

        records.append(
            create_record(
                arrondissement_id,
                name,
                source["geometry"],
                region=region["name"],
                region_id=region_id,
                province=province["name"],
                province_id=province_id,
            )
        )

    return records


# ---------------------------------------------------------------------
# Municipality processing
# ---------------------------------------------------------------------

def process_municipalities(
    source_records,
    regions,
    provinces,
    arrondissements,
):
    """Process municipalities using their official languages."""

    region_index = index_records(regions, "region")

    province_index = index_records(provinces, "province")

    arrondissement_index = index_records(
        arrondissements,
        "arrondissement",
    )

    records = []

    official_language_counts = Counter()

    region_counts = Counter()

    for source in source_records:
        properties = source["properties"]

        municipality_id = get_code(properties, "mun_code")

        region_id = get_code(properties, "reg_code")

        province_id = resolve_province_id(
            properties,
            region_id,
        )

        arrondissement_id = get_code(
            properties,
            "arr_code",
        )

        region = require_parent(
            region_index,
            region_id,
            "region",
        )

        province = require_parent(
            province_index,
            province_id,
            "province",
        )

        arrondissement = require_parent(
            arrondissement_index,
            arrondissement_id,
            "arrondissement",
        )

        # Validate the complete administrative hierarchy.

        if province["region_id"] != region_id:
            raise ValueError(
                f"Inconsistent province region for "
                f"municipality {municipality_id}"
            )

        if arrondissement["region_id"] != region_id:
            raise ValueError(
                f"Inconsistent arrondissement region for "
                f"municipality {municipality_id}"
            )

        if arrondissement["province_id"] != province_id:
            raise ValueError(
                f"Inconsistent arrondissement province for "
                f"municipality {municipality_id}"
            )

        # Select the municipality's local naming language.

        official_language_code = get_value(
            properties,
            "mun_off_language",
        )

        if official_language_code not in MUNICIPALITY_LANGUAGES:
            raise ValueError(
                f"Unknown official language code: "
                f"{official_language_code}"
            )

        language = MUNICIPALITY_LANGUAGES[
            official_language_code
        ]

        allowed_languages = {
            "02000": {"nl"},
            "03000": {"fr", "de"},
            "04000": {"bilingual"},
        }

        if language not in allowed_languages[region_id]:
            raise ValueError(
                f"Unexpected language for municipality "
                f"{municipality_id}: {language}"
            )

        if language == "de" and arrondissement_id != "63000":
            raise ValueError(
                f"German-speaking municipality outside Verviers: "
                f"{municipality_id}"
            )

        name = get_local_name(
            properties,
            "municipality",
            language,
        )

        records.append(
            create_record(
                municipality_id,
                name,
                source["geometry"],
                region=region["name"],
                region_id=region_id,
                province=province["name"],
                province_id=province_id,
                arrondissement=arrondissement["name"],
                arrondissement_id=arrondissement_id,
                language=LANGUAGE_LABELS[language],
                official_language_code=official_language_code,
            )
        )

        official_language_counts[official_language_code] += 1

        region_counts[region_id] += 1

    if dict(official_language_counts) != EXPECTED_OFFICIAL_LANGUAGE_COUNTS:
        raise ValueError(
            f"Unexpected official language counts: "
            f"{dict(official_language_counts)}"
        )

    if dict(region_counts) != EXPECTED_REGION_MUNICIPALITY_COUNTS:
        raise ValueError(
            f"Unexpected municipality counts by region: "
            f"{dict(region_counts)}"
        )

    return records


# ---------------------------------------------------------------------
# Dataset validation
# ---------------------------------------------------------------------

def validate_dataset(records, label):
    """Validate feature counts, identifiers, and display names."""

    expected_count = EXPECTED_OUTPUT_COUNTS[label]

    if len(records) != expected_count:
        raise ValueError(
            f"{label}: expected {expected_count} features, "
            f"got {len(records)}"
        )

    index_records(records, label)

    names = Counter(
        record["properties"]["name"].casefold()
        for record in records
    )

    duplicates = {
        name: count
        for name, count in names.items()
        if count > 1
    }

    if duplicates:
        raise ValueError(
            f"Duplicate names in {label}: {duplicates}"
        )

    for record in records:
        properties = record["properties"]

        if not properties["name"]:
            raise ValueError(
                f"Empty name in {label}: "
                f"{properties['admin_id']}"
            )

        validate_geometry(
            record["geometry"],
            properties["name"],
        )


def validate_parent_coverage(
    children,
    parents,
    parent_property,
):
    """Ensure every parent subdivision has at least one child."""

    expected = {
        record["properties"]["admin_id"]
        for record in parents
    }

    represented = {
        record["properties"][parent_property]
        for record in children
    }

    if represented != expected:
        raise ValueError(
            f"Invalid parent coverage for {parent_property}: "
            f"missing={expected - represented}, "
            f"unexpected={represented - expected}"
        )


# ---------------------------------------------------------------------
# Output generation
# ---------------------------------------------------------------------

def prepare_output(records, label):
    """Simplify geometries and construct a GeoJSON FeatureCollection."""

    tolerance = SIMPLIFY_TOLERANCES[label]

    features = []

    original_coordinates = 0

    simplified_coordinates = 0

    for record in sorted(
        records,
        key=lambda item: (
            item["properties"]["name"].casefold(),
            item["properties"]["admin_id"],
        ),
    ):
        properties = record["properties"]

        geometry = record["geometry"]

        original_coordinates += get_num_coordinates(
            geometry
        )

        simplified = simplify_geometry(
            geometry,
            tolerance,
            properties["name"],
        )

        simplified_coordinates += get_num_coordinates(
            simplified
        )

        features.append({
            "type": "Feature",
            "id": properties["admin_id"],
            "properties": properties,
            "geometry": mapping(simplified),
        })

    return {
        "type": "FeatureCollection",
        "features": features,
    }, original_coordinates, simplified_coordinates


def write_output(label, collection):
    """Write a compact GeoJSON file."""

    path = OUTPUT_DIR / f"{label}.geojson"

    temporary_path = path.with_suffix(".geojson.tmp")

    with temporary_path.open("w", encoding="utf-8") as file:
        json.dump(
            collection,
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    temporary_path.replace(path)

    return path.stat().st_size


# ---------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------

def print_group_counts(records, property_name):
    """Print feature counts grouped by a property."""

    counts = Counter(
        record["properties"][property_name]
        for record in records
    )

    for name, count in sorted(
        counts.items(),
        key=lambda item: item[0].casefold(),
    ):
        print(f"  {name}: {count:,}")


def print_region_summary(
    regions,
    provinces,
    arrondissements,
    municipalities,
):
    """Print administrative subdivision counts by region."""

    print("\nADMINISTRATIVE HIERARCHY")
    print("-" * 65)

    for region in sorted(
        regions,
        key=lambda record: record["properties"]["name"],
    ):
        properties = region["properties"]

        region_id = properties["admin_id"]

        print(f"\n{properties['name']}")

        for label, records in (
            ("Provinces / equivalents", provinces),
            ("Arrondissements", arrondissements),
            ("Municipalities", municipalities),
        ):
            count = sum(
                record["properties"]["region_id"] == region_id
                for record in records
            )

            print(f"  {label}: {count:,}")


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main():
    print("BELGIUM ADMINISTRATIVE DATA PROCESSING")
    print(f"Reference year: {REFERENCE_YEAR}")

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("\nLoading source datasets...")

    sources = {
        level: load_dataset(level)
        for level in EXPECTED_SOURCE_COUNTS
    }

    for level, records in sources.items():
        print(f"  {level}: {len(records):,}")

    print("\nProcessing administrative hierarchy...")

    regions = process_regions(
        sources["region"]
    )

    provinces = process_provinces(
        sources["province"],
        regions,
    )

    arrondissements = process_arrondissements(
        sources["arrondissement"],
        regions,
        provinces,
    )

    municipalities = process_municipalities(
        sources["municipality"],
        regions,
        provinces,
        arrondissements,
    )

    datasets = {
        "regions": regions,
        "provinces": provinces,
        "arrondissements": arrondissements,
        "municipalities": municipalities,
    }

    print("\nValidating datasets...")

    for label, records in datasets.items():
        validate_dataset(records, label)

        print(f"  {label}: passed")

    validate_parent_coverage(
        provinces,
        regions,
        "region_id",
    )

    validate_parent_coverage(
        arrondissements,
        provinces,
        "province_id",
    )

    validate_parent_coverage(
        municipalities,
        arrondissements,
        "arrondissement_id",
    )

    print("  Parent coverage: passed")

    print("  Official language counts: passed")

    print("  Administrative hierarchy: passed")

    print_region_summary(
        regions,
        provinces,
        arrondissements,
        municipalities,
    )

    print("\nPROCESSED PROVINCE NAMES")
    print("-" * 65)

    for record in sorted(
        provinces,
        key=lambda item: item["properties"]["name"].casefold(),
    ):
        properties = record["properties"]

        print(
            f"  {properties['admin_id']} | "
            f"{properties['name']} | "
            f"{properties['region']}"
        )

    print("\nMUNICIPALITIES BY LANGUAGE")
    print("-" * 65)

    print_group_counts(
        municipalities,
        "language",
    )

    print("\nMUNICIPALITIES BY OFFICIAL LANGUAGE CODE")
    print("-" * 65)

    print_group_counts(
        municipalities,
        "official_language_code",
    )

    print("\nGERMAN-SPEAKING MUNICIPALITIES")
    print("-" * 65)

    for record in sorted(
        municipalities,
        key=lambda item: item["properties"]["name"].casefold(),
    ):
        properties = record["properties"]

        if properties["language"] == "German":
            print(
                f"  {properties['admin_id']} | "
                f"{properties['name']}"
            )

    # Prepare and validate every output before writing any files.

    prepared = {
        label: prepare_output(records, label)
        for label, records in datasets.items()
    }

    print("\nOUTPUT DATASETS")
    print("-" * 65)

    total_features = 0

    total_size = 0

    for label, result in prepared.items():
        collection, original, simplified = result

        size = write_output(label, collection)

        count = len(collection["features"])

        reduction = (
            100 * (1 - simplified / original)
            if original
            else 0
        )

        total_features += count

        total_size += size

        print(f"\n{label}.geojson")

        print(f"  Features: {count:,}")

        print(
            f"  Coordinates: "
            f"{original:,} -> {simplified:,}"
        )

        print(f"  Coordinate reduction: {reduction:.2f}%")

        print(f"  Size: {size / 1_000_000:.2f} MB")

    print("\n" + "=" * 65)
    print("FINAL SUMMARY")
    print("=" * 65)

    print(f"  Total features: {total_features:,}")

    print(f"  Total size: {total_size / 1_000_000:.2f} MB")

    print("  All validations passed.")


if __name__ == "__main__":
    main()