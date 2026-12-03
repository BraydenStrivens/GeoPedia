"""
Process Spain's INE comarca boundaries for GeoPedia.

Retains named comarcas, normalizes parent division names,
resolves duplicate comarca names, and associates each comarca
with the existing provincial and autonomous community IDs.

Original geometry detail is preserved.

Inputs:
    data/raw/countries/spain/mapspain/comarcas-ine.geojson
    public/data/countries/spain/geojson/provinces.geojson

Output:
    public/data/countries/spain/geojson/comarcas.geojson

Usage:
    python scripts/countries/europe/spain/process/comarcas.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import json
import unicodedata

from shapely import get_num_coordinates
from shapely.geometry import shape
from shapely.ops import unary_union


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/raw/countries/spain/mapspain/comarcas-ine.geojson"
)

OUTPUT_DIR = (
    ROOT / "public/data/countries/spain/geojson"
)

PROVINCES_PATH = OUTPUT_DIR / "provinces.geojson"

OUTPUT_PATH = OUTPUT_DIR / "comarcas.geojson"


PROVINCE_NAME_OVERRIDES = {
    "Araba/Álava": "Álava",
    "Alicante/Alacant": "Alicante",
    "Balears, Illes": "Illes Balears",
    "Castellón/Castelló": "Castellón",
    "Coruña, A": "A Coruña",
    "Palmas, Las": "Las Palmas",
    "Rioja, La": "La Rioja",
    "Valencia/València": "Valencia",
}

AUTONOMOUS_COMMUNITY_NAME_OVERRIDES = {
    "Asturias, Principado de": "Asturias",
    "Balears, Illes": "Illes Balears",
    "Castilla - La Mancha": "Castilla-La Mancha",
    "Cataluña": "Cataluña / Catalunya",
    "Madrid, Comunidad de": "Madrid",
    "Murcia, Región de": "Murcia",
    "Navarra, Comunidad Foral de": "Navarra",
    "País Vasco": "País Vasco / Euskadi",
    "Rioja, La": "La Rioja",
}

# Unnamed features identified during inspection.
EXCLUDED_OBJECT_IDS = {
    1,
    134,
    135,
}


def normalize_name(value, overrides=None):
    """Normalize Unicode, whitespace, and known name variants."""

    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Invalid name: {value!r}")

    name = unicodedata.normalize("NFC", value.strip())

    if overrides:
        name = overrides.get(name, name)

    return name


def load_features(path):
    """Load features from a GeoJSON FeatureCollection."""

    with path.open("r", encoding="utf-8") as file:
        collection = json.load(file)

    if collection.get("type") != "FeatureCollection":
        raise ValueError(f"Invalid FeatureCollection: {path}")

    return collection["features"]


def load_provinces():
    """Index existing provinces by normalized name."""

    provinces = {}

    for feature in load_features(PROVINCES_PATH):
        properties = feature["properties"]

        name = properties["name"]

        if name in provinces:
            raise ValueError(
                f"Duplicate reference province: {name}"
            )

        provinces[name] = {
            "admin_id": properties["admin_id"],
            "autonomous_community": properties[
                "autonomous_community"
            ],
            "autonomous_community_id": properties[
                "autonomous_community_id"
            ],
        }

    return provinces


def validate_geometry(geometry, name):
    """Validate a comarca's original polygonal geometry."""

    if geometry.is_empty:
        raise ValueError(f"Empty geometry: {name}")

    if geometry.geom_type not in ("Polygon", "MultiPolygon"):
        raise ValueError(
            f"Unexpected geometry type for {name}: "
            f"{geometry.geom_type}"
        )

    if not geometry.is_valid:
        raise ValueError(f"Invalid geometry: {name}")

    if geometry.area <= 0:
        raise ValueError(f"Nonpositive geometry area: {name}")


def process_comarcas(raw_features, provinces):
    """Normalize comarca properties and assign parent IDs."""

    features = []
    excluded_ids = set()

    for feature in raw_features:
        properties = feature["properties"]

        object_id = int(properties["OBJECTID"])

        if object_id in EXCLUDED_OBJECT_IDS:
            if properties.get("name"):
                raise ValueError(
                    f"Excluded feature now has a name: "
                    f"OBJECTID={object_id}"
                )

            excluded_ids.add(object_id)

            print(
                f"  Excluded unnamed feature: "
                f"OBJECTID={object_id}, "
                f"COMAGR={properties.get('COMAGR')}"
            )

            continue

        admin_id = properties.get("COMAGR")

        if (
            not isinstance(admin_id, str)
            or len(admin_id) != 4
            or not admin_id.isdigit()
        ):
            raise ValueError(
                f"Invalid comarca ID: {admin_id!r}"
            )

        province_code = properties.get("cpro")

        if admin_id[:2] != province_code:
            raise ValueError(
                f"Province code mismatch for {admin_id}: "
                f"{province_code}"
            )

        name = normalize_name(properties["name"])

        province_name = normalize_name(
            properties["ine.prov.name"],
            PROVINCE_NAME_OVERRIDES,
        )

        community_name = normalize_name(
            properties["ine.ccaa.name"],
            AUTONOMOUS_COMMUNITY_NAME_OVERRIDES,
        )

        province = provinces.get(province_name)

        if province is None:
            raise ValueError(
                f"Unknown province for {name}: "
                f"{province_name}"
            )

        if (
            province["autonomous_community"]
            != community_name
        ):
            raise ValueError(
                f"Autonomous community mismatch for {name}: "
                f"{community_name} != "
                f"{province['autonomous_community']}"
            )

        geometry = shape(feature["geometry"])

        validate_geometry(geometry, name)

        features.append({
            "type": "Feature",
            "id": admin_id,
            "properties": {
                "admin_id": admin_id,
                "name": name,
                "province": province_name,
                "province_id": province["admin_id"],
                "autonomous_community": community_name,
                "autonomous_community_id": province[
                    "autonomous_community_id"
                ],
            },
            "geometry": feature["geometry"],
        })

    if excluded_ids != EXCLUDED_OBJECT_IDS:
        raise ValueError(
            f"Unexpected excluded IDs: {excluded_ids}"
        )

    return features


def resolve_duplicate_names(features):
    """Disambiguate duplicate names using province names."""

    groups = defaultdict(list)

    for feature in features:
        name = feature["properties"]["name"]

        groups[name.casefold()].append(feature)

    duplicate_groups = 0
    renamed_features = 0

    for members in groups.values():
        if len(members) <= 1:
            continue

        duplicate_groups += 1

        original_name = members[0]["properties"]["name"]

        print(f"\n  {original_name} ({len(members)} features)")

        for feature in members:
            properties = feature["properties"]

            properties["name"] = (
                f"{properties['name']} "
                f"({properties['province']})"
            )

            renamed_features += 1

            print(f"    {properties['name']}")

    print(f"\n  Duplicate groups: {duplicate_groups}")
    print(f"  Renamed features: {renamed_features}")


def validate_features(features, raw_features, provinces):
    """Validate identifiers, names, parents, and geometry coverage."""

    expected_count = (
        len(raw_features) - len(EXCLUDED_OBJECT_IDS)
    )

    if len(features) != expected_count:
        raise ValueError(
            f"Expected {expected_count} features, "
            f"received {len(features)}"
        )

    ids = set()
    names = set()

    represented_provinces = set()
    represented_communities = set()

    for feature in features:
        properties = feature["properties"]

        admin_id = properties["admin_id"]
        name = properties["name"].casefold()

        if admin_id in ids:
            raise ValueError(f"Duplicate ID: {admin_id}")

        if name in names:
            raise ValueError(
                f"Unresolved duplicate name: "
                f"{properties['name']}"
            )

        if feature["id"] != admin_id:
            raise ValueError(
                f"Feature ID mismatch: {admin_id}"
            )

        ids.add(admin_id)
        names.add(name)

        represented_provinces.add(
            properties["province"]
        )

        represented_communities.add(
            properties["autonomous_community"]
        )

        validate_geometry(
            shape(feature["geometry"]),
            properties["name"],
        )

    missing_provinces = (
        set(provinces) - represented_provinces
    )

    if missing_provinces:
        raise ValueError(
            f"Missing provinces: "
            f"{sorted(missing_provinces)}"
        )

    expected_communities = {
        province["autonomous_community"]
        for province in provinces.values()
    }

    if represented_communities != expected_communities:
        raise ValueError(
            "Autonomous community coverage mismatch"
        )

    raw_geometries = {
        feature["properties"]["COMAGR"]: feature["geometry"]
        for feature in raw_features
        if int(feature["properties"]["OBJECTID"])
        not in EXCLUDED_OBJECT_IDS
    }

    if ids != set(raw_geometries):
        raise ValueError("Source identifier coverage mismatch")

    for feature in features:
        admin_id = feature["properties"]["admin_id"]

        if feature["geometry"] != raw_geometries[admin_id]:
            raise ValueError(
                f"Geometry unexpectedly modified: {admin_id}"
            )

    raw_union = unary_union([
        shape(geometry)
        for geometry in raw_geometries.values()
    ])

    processed_union = unary_union([
        shape(feature["geometry"])
        for feature in features
    ])

    coverage_difference = raw_union.symmetric_difference(
        processed_union
    ).area

    print(
        f"  Geographic coverage difference: "
        f"{coverage_difference:.12f} square degrees"
    )

    if coverage_difference > 1e-10:
        raise ValueError(
            "Processed geometry coverage differs from source"
        )

    print("  All validation checks passed.")


def write_geojson(features):
    """Write the processed comarca FeatureCollection."""

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    features.sort(
        key=lambda feature: (
            feature["properties"]["name"].casefold(),
            feature["properties"]["admin_id"],
        )
    )

    collection = {
        "type": "FeatureCollection",
        "features": features,
    }

    with OUTPUT_PATH.open("w", encoding="utf-8") as file:
        json.dump(
            collection,
            file,
            ensure_ascii=False,
            separators=(",", ":"),
        )


def print_summary(features):
    """Print processing statistics and parent distributions."""

    province_counts = Counter(
        feature["properties"]["province"]
        for feature in features
    )

    community_counts = Counter(
        feature["properties"]["autonomous_community"]
        for feature in features
    )

    coordinate_count = sum(
        get_num_coordinates(shape(feature["geometry"]))
        for feature in features
    )

    print("\nProcessing summary")
    print("-" * 60)

    print(f"  Features: {len(features):,}")
    print(f"  Unique IDs: {len(features):,}")
    print(f"  Unique names: {len(features):,}")
    print(f"  Provinces: {len(province_counts)}")
    print(f"  Autonomous divisions: {len(community_counts)}")
    print(f"  Total coordinates: {coordinate_count:,}")
    print(f"  Excluded features: {len(EXCLUDED_OBJECT_IDS)}")

    print("\nComarcas by autonomous community")
    print("-" * 60)

    for name, count in sorted(
        community_counts.items(),
        key=lambda item: item[0].casefold(),
    ):
        print(f"  {name}: {count}")

    print("\nComarcas by province")
    print("-" * 60)

    for name, count in sorted(
        province_counts.items(),
        key=lambda item: item[0].casefold(),
    ):
        print(f"  {name}: {count}")

    print(
        f"\nOutput: {OUTPUT_PATH.relative_to(ROOT)}"
    )

    print(
        f"File size: "
        f"{OUTPUT_PATH.stat().st_size / 1_000_000:.2f} MB"
    )


def main():
    print("Processing Spain's INE comarcas...\n")

    raw_features = load_features(INPUT_PATH)
    provinces = load_provinces()

    print(f"Loaded {len(raw_features)} raw features.")
    print(f"Loaded {len(provinces)} reference provinces.")

    print("\nProcessing comarca properties...")

    features = process_comarcas(
        raw_features,
        provinces,
    )

    print("\nResolving duplicate names...")

    resolve_duplicate_names(features)

    print("\nValidating processed features...")

    validate_features(
        features,
        raw_features,
        provinces,
    )

    write_geojson(features)

    print_summary(features)

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()