"""
Process Spain's geographic telephone area codes.

Associates each province and autonomous city with its geographic
telephone area code using a manually defined mapping.

Generates two datasets:
    - Full geographic area codes.
    - Two-digit geographic area code prefixes.

Provinces and autonomous cities sharing the same area code or
prefix are dissolved into a single geographic feature.

Existing processed provincial geometries are reused without
additional simplification or coordinate rounding.

Input:
    public/data/countries/spain/geojson/provinces.geojson

Outputs:
    public/data/countries/spain/geojson/area-codes.geojson
    public/data/countries/spain/geojson/area-code-prefixes.geojson

Usage:
    python scripts/countries/europe/spain/process/area-codes.py
"""

from collections import defaultdict
from pathlib import Path
import json
import re

from shapely.geometry import mapping, shape
from shapely.ops import unary_union


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_DIR = (
    ROOT / "public/data/countries/spain/geojson"
)

INPUT_PATH = GEOJSON_DIR / "provinces.geojson"

AREA_CODES_OUTPUT = (
    GEOJSON_DIR / "area-codes.geojson"
)

AREA_CODE_PREFIXES_OUTPUT = (
    GEOJSON_DIR / "area-code-prefixes.geojson"
)


# Geographic telephone area codes associated with Spain's
# provinces and autonomous cities.
#
# Based on the reference dialing code map, with explicit
# assignments for Málaga, Ceuta, and Melilla.
#
# Both two-digit and three-digit area codes are retained.
PROVINCIAL_AREA_CODES = {
    "A Coruña": "981",
    "Álava": "945",
    "Albacete": "967",
    "Alicante": "96",
    "Almería": "950",
    "Asturias": "98",
    "Ávila": "920",
    "Badajoz": "924",
    "Barcelona": "93",
    "Bizkaia": "94",
    "Burgos": "947",
    "Cáceres": "927",
    "Cádiz": "956",
    "Cantabria": "942",
    "Castellón": "964",
    "Ceuta": "956",
    "Ciudad Real": "926",
    "Córdoba": "957",
    "Cuenca": "969",
    "Gipuzkoa": "943",
    "Girona": "972",
    "Granada": "958",
    "Guadalajara": "949",
    "Huelva": "959",
    "Huesca": "974",
    "Illes Balears": "971",
    "Jaén": "953",
    "La Rioja": "941",
    "Las Palmas": "928",
    "León": "987",
    "Lleida": "973",
    "Lugo": "982",
    "Madrid": "91",
    "Málaga": "952",
    "Melilla": "952",
    "Murcia": "968",
    "Navarra": "948",
    "Ourense": "988",
    "Palencia": "979",
    "Pontevedra": "986",
    "Salamanca": "923",
    "Santa Cruz de Tenerife": "922",
    "Segovia": "921",
    "Sevilla": "95",
    "Soria": "975",
    "Tarragona": "977",
    "Teruel": "978",
    "Toledo": "925",
    "Valencia": "96",
    "Valladolid": "983",
    "Zamora": "980",
    "Zaragoza": "976",
}


EXPECTED_PROVINCE_COUNT = 52
EXPECTED_AREA_CODE_COUNT = 49
EXPECTED_PREFIX_COUNT = 8

COVERAGE_TOLERANCE = 1e-8


def validate_geometry(geometry, label):
    """Ensure a geometry is valid, nonempty, and polygonal."""

    if geometry.is_empty:
        raise ValueError(f"{label}: empty geometry")

    if geometry.geom_type not in ("Polygon", "MultiPolygon"):
        raise ValueError(
            f"{label}: unexpected geometry type "
            f"{geometry.geom_type}"
        )

    if not geometry.is_valid:
        raise ValueError(f"{label}: invalid geometry")

    if geometry.area <= 0:
        raise ValueError(f"{label}: nonpositive geometry area")


def load_provinces():
    """Load and validate the processed provincial geometries."""

    with INPUT_PATH.open("r", encoding="utf-8") as file:
        collection = json.load(file)

    if collection.get("type") != "FeatureCollection":
        raise ValueError("Invalid source FeatureCollection")

    features = collection["features"]

    if len(features) != EXPECTED_PROVINCE_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_PROVINCE_COUNT} provinces, "
            f"found {len(features)}"
        )

    provinces = {}

    for feature in features:
        properties = feature["properties"]

        name = properties["name"]

        if name in provinces:
            raise ValueError(f"Duplicate province name: {name}")

        geometry = shape(feature["geometry"])

        validate_geometry(geometry, name)

        provinces[name] = geometry

    return provinces


def validate_area_code_dictionary(provinces):
    """Validate dictionary coverage and area code formatting."""

    source_names = set(provinces)
    dictionary_names = set(PROVINCIAL_AREA_CODES)

    missing = source_names - dictionary_names
    unknown = dictionary_names - source_names

    if missing or unknown:
        raise ValueError(
            "Province dictionary mismatch:\n"
            f"  Missing provinces: {sorted(missing)}\n"
            f"  Unknown provinces: {sorted(unknown)}"
        )

    for province, area_code in PROVINCIAL_AREA_CODES.items():
        if not re.fullmatch(r"9[0-9]{1,2}", area_code):
            raise ValueError(
                f"Invalid area code for {province}: {area_code}"
            )

    area_codes = set(PROVINCIAL_AREA_CODES.values())

    prefixes = {
        area_code[:2]
        for area_code in area_codes
    }

    if len(area_codes) != EXPECTED_AREA_CODE_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_AREA_CODE_COUNT} area codes, "
            f"found {len(area_codes)}"
        )

    if len(prefixes) != EXPECTED_PREFIX_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_PREFIX_COUNT} prefixes, "
            f"found {len(prefixes)}"
        )


def group_provinces(provinces, use_prefix=False):
    """Group provincial geometries by area code or prefix."""

    groups = defaultdict(list)

    for name, geometry in provinces.items():
        area_code = PROVINCIAL_AREA_CODES[name]

        group_key = (
            area_code[:2]
            if use_prefix
            else area_code
        )

        groups[group_key].append({
            "name": name,
            "geometry": geometry,
        })

    return groups


def dissolve_geometries(members, label):
    """Dissolve member geometries without additional simplification."""

    geometries = [
        member["geometry"]
        for member in members
    ]

    if len(geometries) == 1:
        geometry = geometries[0]
    else:
        geometry = unary_union(geometries)

    validate_geometry(geometry, label)

    return geometry


def build_area_code_features(groups):
    """Generate one geographic feature per full area code."""

    features = []

    for area_code, members in sorted(groups.items()):
        names = sorted(
            (
                member["name"]
                for member in members
            ),
            key=str.casefold,
        )

        geometry = dissolve_geometries(
            members,
            f"Area code {area_code}",
        )

        features.append({
            "type": "Feature",
            "id": area_code,
            "properties": {
                "area_code": area_code,
                "prefix": area_code[:2],
                "name": " / ".join(names),
            },
            "geometry": mapping(geometry),
        })

    return features


def build_prefix_features(groups):
    """Generate one geographic feature per two-digit prefix."""

    features = []

    for prefix, members in sorted(groups.items()):
        geometry = dissolve_geometries(
            members,
            f"Area code prefix {prefix}",
        )

        features.append({
            "type": "Feature",
            "id": prefix,
            "properties": {
                "area_code": prefix,
            },
            "geometry": mapping(geometry),
        })

    return features


def validate_group_assignments(groups, provinces, label):
    """Ensure every source province is assigned exactly once."""

    assigned_names = [
        member["name"]
        for members in groups.values()
        for member in members
    ]

    if sorted(assigned_names) != sorted(provinces):
        raise ValueError(
            f"{label}: provinces were lost or assigned "
            "multiple times"
        )


def validate_features(features, expected_count, expected_codes):
    """Validate output feature counts, identifiers, and geometries."""

    if len(features) != expected_count:
        raise ValueError(
            f"Expected {expected_count} features, "
            f"found {len(features)}"
        )

    codes = set()

    for feature in features:
        area_code = feature["properties"]["area_code"]

        if area_code in codes:
            raise ValueError(
                f"Duplicate area code: {area_code}"
            )

        if feature["id"] != area_code:
            raise ValueError(
                f"Feature ID mismatch: {area_code}"
            )

        geometry = shape(feature["geometry"])

        validate_geometry(
            geometry,
            f"Output feature {area_code}",
        )

        codes.add(area_code)

    if codes != expected_codes:
        raise ValueError(
            "Output area code mismatch:\n"
            f"  Missing: {sorted(expected_codes - codes)}\n"
            f"  Unexpected: {sorted(codes - expected_codes)}"
        )


def validate_coverage(source_geometry, features, label):
    """Ensure dissolved features preserve the source coverage."""

    output_geometry = unary_union([
        shape(feature["geometry"])
        for feature in features
    ])

    difference = source_geometry.symmetric_difference(
        output_geometry
    )

    difference_area = difference.area

    print(
        f"  {label}: "
        f"{difference_area:.12f} square degrees difference"
    )

    if difference_area > COVERAGE_TOLERANCE:
        raise ValueError(
            f"{label}: geographic coverage changed during dissolve"
        )


def write_geojson(path, features):
    """Write a compact GeoJSON FeatureCollection."""

    collection = {
        "type": "FeatureCollection",
        "features": features,
    }

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            collection,
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )


def print_area_code_summary(groups, features):
    """Report full area code counts and merged divisions."""

    print("\nFull area codes")
    print("-" * 60)

    print(f"  Features: {len(features):,}")

    two_digit_count = sum(
        len(code) == 2
        for code in groups
    )

    three_digit_count = sum(
        len(code) == 3
        for code in groups
    )

    print(f"  Two-digit codes: {two_digit_count:,}")
    print(f"  Three-digit codes: {three_digit_count:,}")

    shared_codes = {
        code: members
        for code, members in groups.items()
        if len(members) > 1
    }

    print(f"  Shared area codes: {len(shared_codes):,}")

    if shared_codes:
        print("\n  Merged divisions:")

        for code, members in sorted(shared_codes.items()):
            names = sorted(
                (
                    member["name"]
                    for member in members
                ),
                key=str.casefold,
            )

            print(f"    {code}: {', '.join(names)}")

    print(f"\n  Output: {AREA_CODES_OUTPUT.relative_to(ROOT)}")
    print(
        f"  File size: "
        f"{AREA_CODES_OUTPUT.stat().st_size / 1_000_000:.2f} MB"
    )


def print_prefix_summary(groups, features):
    """Report prefix counts and associated provinces."""

    print("\nTwo-digit area code prefixes")
    print("-" * 60)

    print(f"  Features: {len(features):,}")

    for prefix, members in sorted(groups.items()):
        names = sorted(
            (
                member["name"]
                for member in members
            ),
            key=str.casefold,
        )

        print(f"\n  {prefix}- ({len(names)} divisions):")
        print(f"    {', '.join(names)}")

    print(
        f"\n  Output: "
        f"{AREA_CODE_PREFIXES_OUTPUT.relative_to(ROOT)}"
    )

    print(
        f"  File size: "
        f"{AREA_CODE_PREFIXES_OUTPUT.stat().st_size / 1_000_000:.2f} MB"
    )


def main():
    print("Processing Spain's geographic telephone area codes...")

    provinces = load_provinces()

    print(f"\nLoaded {len(provinces):,} provinces and autonomous cities.")

    validate_area_code_dictionary(provinces)

    print("Area code dictionary validation passed.")

    area_code_groups = group_provinces(
        provinces,
        use_prefix=False,
    )

    prefix_groups = group_provinces(
        provinces,
        use_prefix=True,
    )

    validate_group_assignments(
        area_code_groups,
        provinces,
        "Full area codes",
    )

    validate_group_assignments(
        prefix_groups,
        provinces,
        "Area code prefixes",
    )

    print("\nDissolving full area code geometries...")

    area_code_features = build_area_code_features(
        area_code_groups
    )

    print("Dissolving two-digit prefix geometries...")

    prefix_features = build_prefix_features(
        prefix_groups
    )

    validate_features(
        area_code_features,
        EXPECTED_AREA_CODE_COUNT,
        set(area_code_groups),
    )

    validate_features(
        prefix_features,
        EXPECTED_PREFIX_COUNT,
        set(prefix_groups),
    )

    print("\nValidating geographic coverage...")

    source_geometry = unary_union(
        list(provinces.values())
    )

    validate_coverage(
        source_geometry,
        area_code_features,
        "Full area codes",
    )

    validate_coverage(
        source_geometry,
        prefix_features,
        "Area code prefixes",
    )

    print("\nAll validation checks passed.")

    write_geojson(
        AREA_CODES_OUTPUT,
        area_code_features,
    )

    write_geojson(
        AREA_CODE_PREFIXES_OUTPUT,
        prefix_features,
    )

    print_area_code_summary(
        area_code_groups,
        area_code_features,
    )

    print_prefix_summary(
        prefix_groups,
        prefix_features,
    )

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()