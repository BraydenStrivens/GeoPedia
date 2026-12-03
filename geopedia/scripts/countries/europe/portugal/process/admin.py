
"""
Process Portugal's administrative boundary datasets.

Generates simplified GeoJSON files for:

    ADM1: Districts and Autonomous Regions
    ADM2: Municipalities
    ADM3: Civil Parishes

Administrative relationships are determined directly from
administrative codes rather than spatial intersections.

Municipality names and geometries are obtained from the
alternative 2024 municipality dataset.

Duplicate administrative names are disambiguated using
their parent divisions.

Input:
    data/raw/countries/portugal/geoBoundaries-PRT-ADM1.geojson
    data/raw/countries/portugal/municipalities-portugal.geojson
    data/raw/countries/portugal/geoBoundaries-PRT-ADM3.geojson

Output:
    public/data/countries/portugal/geojson/districts-regions.geojson
    public/data/countries/portugal/geojson/municipalities.geojson
    public/data/countries/portugal/geojson/civil-parishes.geojson

Usage:
    python scripts/countries/europe/portugal/process/admin.py
"""

import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import ijson
from shapely import make_valid
from shapely.geometry import shape, mapping
from shapely.ops import unary_union


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/portugal"
OUTPUT_DIR = ROOT / "public/data/countries/portugal/geojson"

INPUT_FILES = {
    1: RAW_DIR / "geoBoundaries-PRT-ADM1.geojson",
    2: RAW_DIR / "municipalities-portugal.geojson",
    3: RAW_DIR / "geoBoundaries-PRT-ADM3.geojson",
}

OUTPUT_FILES = {
    1: OUTPUT_DIR / "districts-regions.geojson",
    2: OUTPUT_DIR / "municipalities.geojson",
    3: OUTPUT_DIR / "civil-parishes.geojson",
}

# Counts established by inspecting the actual source datasets.
EXPECTED_COUNTS = {
    1: 20,
    2: 308,
    3: 3092,
}

SIMPLIFY_TOLERANCES = {
    1: 0.005,
    2: 0.001,
    3: 0.0005,
}

DISTRICT_NAMES = {
    "01": "Aveiro",
    "02": "Beja",
    "03": "Braga",
    "04": "Bragança",
    "05": "Castelo Branco",
    "06": "Coimbra",
    "07": "Évora",
    "08": "Faro",
    "09": "Guarda",
    "10": "Leiria",
    "11": "Lisboa",
    "12": "Portalegre",
    "13": "Porto",
    "14": "Santarém",
    "15": "Setúbal",
    "16": "Viana do Castelo",
    "17": "Vila Real",
    "18": "Viseu",
    "20": "Açores",
    "30": "Madeira",
}

ISLAND_NAMES = {
    "31": "Madeira",
    "32": "Porto Santo",
    "41": "Santa Maria",
    "42": "São Miguel",
    "43": "Terceira",
    "44": "Graciosa",
    "45": "São Jorge",
    "46": "Pico",
    "47": "Faial",
    "48": "Flores",
    "49": "Corvo",
}


def normalize_name(name):
    """Normalize Unicode without removing Portuguese accents."""

    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"Invalid administrative name: {name!r}")

    return unicodedata.normalize("NFC", name.strip())


def extract_polygonal_geometry(geometry):
    """Extract polygonal components from a geometry."""

    if geometry.is_empty:
        return None

    if geometry.geom_type in {"Polygon", "MultiPolygon"}:
        return geometry

    if geometry.geom_type == "GeometryCollection":
        polygons = []

        for part in geometry.geoms:
            polygonal = extract_polygonal_geometry(part)

            if polygonal is not None:
                polygons.append(polygonal)

        if polygons:
            return unary_union(polygons)

    return None


def prepare_geometry(geometry):
    """Repair invalid geometry and retain polygonal components."""

    if not geometry.is_valid:
        geometry = make_valid(geometry)

    geometry = extract_polygonal_geometry(geometry)

    if geometry is None or geometry.is_empty:
        raise ValueError("Geometry has no polygonal components")

    if not geometry.is_valid:
        raise ValueError("Geometry remains invalid after repair")

    return geometry


def simplify_geometry(raw_geometry, level):
    """Prepare and simplify an administrative geometry."""

    geometry = prepare_geometry(shape(raw_geometry))

    simplified = geometry.simplify(
        SIMPLIFY_TOLERANCES[level],
        preserve_topology=True,
    )

    return prepare_geometry(simplified)


def get_geographic_area(district_code):
    """Determine the broad geographic area of a district."""

    if district_code == "20":
        return "Açores"

    if district_code == "30":
        return "Madeira"

    if district_code in DISTRICT_NAMES:
        return "Mainland Portugal"

    raise ValueError(
        f"Unknown district code: {district_code}"
    )


def get_district_code(municipality_code):
    """Determine the ADM1 code from a municipality code."""

    prefix = municipality_code[:2]

    if prefix in {"31", "32"}:
        return "30"

    if prefix in {
        "41", "42", "43", "44", "45",
        "46", "47", "48", "49",
    }:
        return "20"

    if prefix in DISTRICT_NAMES and prefix not in {"20", "30"}:
        return prefix

    raise ValueError(
        f"Unknown municipality prefix: {municipality_code}"
    )


def make_feature(properties, geometry):
    """Construct a GeoJSON feature."""

    return {
        "type": "Feature",
        "id": properties["admin_id"],
        "properties": properties,
        "geometry": mapping(geometry),
    }


def read_districts():
    """Read and normalize ADM1 districts and autonomous regions."""

    print("\n========== PROCESSING ADM1 ==========")

    districts = {}

    with INPUT_FILES[1].open("rb") as file:
        for feature in ijson.items(
            file,
            "features.item",
            use_float=True,
        ):
            props = feature["properties"]

            iso_code = props["shapeISO"]

            if not isinstance(iso_code, str):
                raise ValueError(
                    f"Invalid district ISO code: {iso_code}"
                )

            match = re.fullmatch(r"PT-([0-9]{2})", iso_code)

            if not match:
                raise ValueError(
                    f"Unexpected district ISO code: {iso_code}"
                )

            district_code = match.group(1)

            if district_code not in DISTRICT_NAMES:
                raise ValueError(
                    f"Unknown district code: {district_code}"
                )

            if iso_code in districts:
                raise ValueError(
                    f"Duplicate district ID: {iso_code}"
                )

            name = DISTRICT_NAMES[district_code]

            division_type = (
                "Autonomous Region"
                if district_code in {"20", "30"}
                else "District"
            )

            properties = {
                "admin_id": iso_code,
                "name": name,
                "type": division_type,
                "geographic_area": get_geographic_area(
                    district_code
                ),
            }

            geometry = simplify_geometry(
                feature["geometry"],
                level=1,
            )

            districts[iso_code] = make_feature(
                properties,
                geometry,
            )

            print(
                f"  {iso_code}: "
                f"{props['shapeName']} -> {name}"
            )

    expected_ids = {
        f"PT-{code}"
        for code in DISTRICT_NAMES
    }

    if set(districts) != expected_ids:
        raise ValueError(
            "District ID set mismatch.\n"
            f"Missing: {sorted(expected_ids - set(districts))}\n"
            f"Unexpected: {sorted(set(districts) - expected_ids)}"
        )

    print(f"\n  Processed districts: {len(districts)}")

    return districts


def read_municipalities(districts):
    """Read municipalities and assign their parent districts."""

    print("\n========== PROCESSING ADM2 ==========")

    municipalities = {}
    source_district_names = defaultdict(set)

    with INPUT_FILES[2].open("rb") as file:
        for feature in ijson.items(
            file,
            "features.item",
            use_float=True,
        ):
            props = feature["properties"]

            municipality_code = props["con_code"]

            if (
                not isinstance(municipality_code, str)
                or not re.fullmatch(
                    r"[0-9]{4}",
                    municipality_code,
                )
            ):
                raise ValueError(
                    f"Invalid municipality code: "
                    f"{municipality_code}"
                )

            if municipality_code in municipalities:
                raise ValueError(
                    f"Duplicate municipality code: "
                    f"{municipality_code}"
                )

            name = normalize_name(props["con_name"])

            district_code = get_district_code(
                municipality_code
            )

            district_id = f"PT-{district_code}"

            if district_id not in districts:
                raise ValueError(
                    f"Missing district {district_id} for {name}"
                )

            district_props = districts[
                district_id
            ]["properties"]

            source_district_names[district_id].add(
                normalize_name(props["dis_name"])
            )

            # Mainland district codes should match directly.
            # Island codes are consolidated into autonomous regions.
            if district_code not in {"20", "30"}:
                source_code = str(props["dis_code"]).zfill(2)

                if source_code != district_code:
                    raise ValueError(
                        f"District code mismatch for {name}: "
                        f"{source_code} != {district_code}"
                    )

                if normalize_name(props["dis_name"]) != district_props["name"]:
                    raise ValueError(
                        f"District name mismatch for {name}: "
                        f"{props['dis_name']} != "
                        f"{district_props['name']}"
                    )

            properties = {
                "admin_id": municipality_code,
                "name": name,
                "district_region": district_props["name"],
                "district_region_id": district_id,
                "geographic_area": district_props[
                    "geographic_area"
                ],
                "island": ISLAND_NAMES.get(
                    municipality_code[:2]
                ),
            }

            geometry = simplify_geometry(
                feature["geometry"],
                level=2,
            )

            municipalities[municipality_code] = make_feature(
                properties,
                geometry,
            )

    print(f"  Processed municipalities: {len(municipalities)}")

    print("\n  Source district names:")

    for district_id, names in sorted(
        source_district_names.items()
    ):
        print(
            f"    {district_id}: "
            f"{', '.join(sorted(names))}"
        )

    return municipalities


def read_parishes(municipalities):
    """Read civil parishes and assign their parent divisions."""

    print("\n========== PROCESSING ADM3 ==========")

    parishes = {}
    municipality_counts = Counter()
    alphanumeric_count = 0

    with INPUT_FILES[3].open("rb") as file:
        for feature in ijson.items(
            file,
            "features.item",
            use_float=True,
        ):
            props = feature["properties"]

            parish_code = props["shapeISO"]

            if (
                not isinstance(parish_code, str)
                or not re.fullmatch(
                    r"[0-9]{4}[0-9A-Z]{2}",
                    parish_code,
                )
            ):
                raise ValueError(
                    f"Invalid parish code: {parish_code}"
                )

            if parish_code in parishes:
                raise ValueError(
                    f"Duplicate parish code: {parish_code}"
                )

            if not parish_code.isdigit():
                alphanumeric_count += 1

            name = normalize_name(props["shapeName"])

            municipality_code = parish_code[:4]

            if municipality_code not in municipalities:
                raise ValueError(
                    f"Missing municipality {municipality_code} "
                    f"for {name}"
                )

            municipality_props = municipalities[
                municipality_code
            ]["properties"]

            properties = {
                "admin_id": parish_code,
                "name": name,
                "municipality": municipality_props["name"],
                "municipality_id": municipality_code,
                "district_region": municipality_props[
                    "district_region"
                ],
                "district_region_id": municipality_props[
                    "district_region_id"
                ],
                "geographic_area": municipality_props[
                    "geographic_area"
                ],
                "island": municipality_props["island"],
            }

            geometry = simplify_geometry(
                feature["geometry"],
                level=3,
            )

            parishes[parish_code] = make_feature(
                properties,
                geometry,
            )

            municipality_counts[municipality_code] += 1

    missing_municipalities = (
        set(municipalities)
        - set(municipality_counts)
    )

    if missing_municipalities:
        raise ValueError(
            "Municipalities without parishes: "
            f"{sorted(missing_municipalities)}"
        )

    print(f"  Processed parishes: {len(parishes)}")
    print(f"  Alphanumeric parish codes: {alphanumeric_count}")
    print(
        f"  Municipalities represented: "
        f"{len(municipality_counts)}"
    )

    print(
        f"  Minimum parishes per municipality: "
        f"{min(municipality_counts.values())}"
    )

    print(
        f"  Maximum parishes per municipality: "
        f"{max(municipality_counts.values())}"
    )

    return parishes


def disambiguate_names(features, parent_property, level):
    """Append parent division names to duplicate names."""

    print(f"\n========== DISAMBIGUATING ADM{level} ==========")

    features_by_name = defaultdict(list)

    for feature in features.values():
        props = feature["properties"]

        features_by_name[
            props["name"].casefold()
        ].append(props)

    duplicate_groups = 0
    renamed_count = 0

    for duplicates in features_by_name.values():
        if len(duplicates) <= 1:
            continue

        duplicate_groups += 1

        for props in duplicates:
            original_name = props["name"]
            parent_name = props[parent_property]

            props["name"] = (
                f"{original_name} ({parent_name})"
            )

            renamed_count += 1

            # Avoid printing hundreds of parish names.
            if renamed_count <= 30:
                print(f"  {props['name']}")

    if renamed_count > 30:
        print(
            f"  ... {renamed_count - 30} "
            f"additional renamed features"
        )

    final_names = Counter(
        feature["properties"]["name"].casefold()
        for feature in features.values()
    )

    remaining_duplicates = {
        name: count
        for name, count in final_names.items()
        if count > 1
    }

    if remaining_duplicates:
        raise ValueError(
            f"Unresolved ADM{level} duplicate names: "
            f"{remaining_duplicates}"
        )

    print(f"\n  Duplicate name groups: {duplicate_groups}")
    print(f"  Renamed features: {renamed_count}")


def validate_features(features, level):
    """Validate administrative feature IDs and names."""

    expected_count = EXPECTED_COUNTS[level]

    if len(features) != expected_count:
        raise ValueError(
            f"ADM{level}: Expected {expected_count} features, "
            f"found {len(features)}"
        )

    names = set()

    for admin_id, feature in features.items():
        props = feature["properties"]

        if (
            feature["id"] != admin_id
            or props["admin_id"] != admin_id
        ):
            raise ValueError(
                f"Feature ID mismatch: {admin_id}"
            )

        name = props["name"].casefold()

        if name in names:
            raise ValueError(
                f"Duplicate ADM{level} name: {props['name']}"
            )

        names.add(name)

    print(f"  ADM{level} validation passed.")


def write_dataset(features, level):
    """Write a processed administrative GeoJSON file."""

    path = OUTPUT_FILES[level]

    print(f"\n========== WRITING ADM{level} ==========")

    validate_features(features, level)

    sorted_features = sorted(
        features.values(),
        key=lambda feature: (
            feature["properties"]["name"].casefold()
        ),
    )

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            {
                "type": "FeatureCollection",
                "features": sorted_features,
            },
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    size_mb = path.stat().st_size / 1_000_000

    print(f"  File: {path.name}")
    print(f"  Features: {len(sorted_features)}")
    print(f"  Size: {size_mb:.2f} MB")

    return size_mb


def print_grouping_summary(datasets):
    """Print feature counts by geographic area and island."""

    print("\n========== GEOGRAPHIC AREA SUMMARY ==========")

    for level, features in datasets.items():
        counts = Counter(
            feature["properties"]["geographic_area"]
            for feature in features.values()
        )

        print(f"\n  ADM{level}:")

        for area, count in sorted(counts.items()):
            print(f"    {area}: {count}")

    print("\n========== DISTRICT SUMMARY ==========")

    for level in (2, 3):
        counts = Counter(
            feature["properties"]["district_region"]
            for feature in datasets[level].values()
        )

        print(f"\n  ADM{level}:")

        for district, count in sorted(counts.items()):
            print(f"    {district}: {count}")

    print("\n========== ISLAND SUMMARY ==========")

    for level in (2, 3):
        counts = Counter(
            feature["properties"]["island"]
            for feature in datasets[level].values()
            if feature["properties"]["island"] is not None
        )

        print(f"\n  ADM{level}:")

        for island, count in sorted(counts.items()):
            print(f"    {island}: {count}")


def main():
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    districts = read_districts()

    municipalities = read_municipalities(districts)

    # Resolve municipality names before assigning parish parents.
    disambiguate_names(
        municipalities,
        parent_property="district_region",
        level=2,
    )

    parishes = read_parishes(municipalities)

    disambiguate_names(
        parishes,
        parent_property="municipality",
        level=3,
    )

    datasets = {
        1: districts,
        2: municipalities,
        3: parishes,
    }

    # Validate all datasets before writing any output.
    print("\n========== VALIDATING DATASETS ==========")

    for level, features in datasets.items():
        validate_features(features, level)

    sizes = {
        level: write_dataset(features, level)
        for level, features in datasets.items()
    }

    print_grouping_summary(datasets)

    print("\n========== OUTPUT SUMMARY ==========")

    for level, features in datasets.items():
        print(
            f"  {OUTPUT_FILES[level].name}: "
            f"{len(features)} features, "
            f"{sizes[level]:.2f} MB"
        )

    total_features = sum(
        len(features)
        for features in datasets.values()
    )

    print(f"\n  Total features: {total_features}")
    print(f"  Total size: {sum(sizes.values()):.2f} MB")

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()
