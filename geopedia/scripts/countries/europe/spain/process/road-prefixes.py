"""
Process Spain's autonomous community and provincial road prefixes.

Reuses the processed administrative GeoJSONs and associates each
geographic feature with its corresponding road prefixes.

Administrative divisions without road prefixes are excluded.

The three island provinces are split into island-specific features.
Smaller offshore polygons are assigned to their nearest principal
island. Formentera is merged with Ibiza, and La Graciosa is merged
with Lanzarote.

Existing geometries are preserved without additional simplification.

Inputs:
    public/data/countries/spain/geojson/autonomous-communities.geojson
    public/data/countries/spain/geojson/provinces.geojson

Outputs:
    public/data/countries/spain/geojson/autonomous-community-road-prefixes.geojson
    public/data/countries/spain/geojson/provincial-road-prefixes.geojson

Usage:
    python scripts/countries/europe/spain/process/road-prefixes.py
"""

from collections import defaultdict
from pathlib import Path
import json

from pyproj import Transformer
from shapely import get_num_coordinates
from shapely.geometry import MultiPolygon, Point, mapping, shape
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_DIR = (
    ROOT / "public/data/countries/spain/geojson"
)

AUTONOMOUS_COMMUNITIES_INPUT = (
    GEOJSON_DIR / "autonomous-communities.geojson"
)

PROVINCES_INPUT = (
    GEOJSON_DIR / "provinces.geojson"
)

AUTONOMOUS_COMMUNITIES_OUTPUT = (
    GEOJSON_DIR / "autonomous-community-road-prefixes.geojson"
)

PROVINCES_OUTPUT = (
    GEOJSON_DIR / "provincial-road-prefixes.geojson"
)


# Road prefixes associated with Spain's provinces and autonomous
# cities. Island province mappings are replaced by island-specific
# mappings during processing.
PROVINCIAL_ROAD_PREFIXES = {
    "A Coruña": ["AC", "DP"],
    "Álava": ["A"],
    "Albacete": ["AB"],
    "Alicante": ["CV"],
    "Almería": ["AL", "ALP"],
    "Asturias": ["AS"],
    "Ávila": ["AV", "AV-P"],
    "Badajoz": ["BA"],
    "Barcelona": ["B", "BV", "BP"],
    "Bizkaia": ["BI"],
    "Burgos": ["BU", "BU-P", "BU-V"],
    "Cáceres": ["CC"],
    "Cádiz": ["CA"],
    "Cantabria": ["CA", "S"],
    "Castellón": ["CV"],
    "Ceuta": [],
    "Ciudad Real": ["CR"],
    "Córdoba": ["CO", "CP", "CV"],
    "Cuenca": ["CUV"],
    "Gipuzkoa": ["GI"],
    "Girona": ["GI", "GIV", "GIP"],
    "Granada": ["GR"],
    "Guadalajara": ["GU"],
    "Huelva": ["HU", "HF", "HV"],
    "Huesca": ["HU", "HU-V"],
    "Illes Balears": ["EL", "PM", "PMV", "Ma", "Me"],
    "Jaén": ["JA", "JV", "JF"],
    "La Rioja": ["LR"],
    "Las Palmas": ["GC", "FV", "LZ"],
    "León": ["LE"],
    "Lleida": ["LL", "LV", "LP"],
    "Lugo": ["LU", "LU-P"],
    "Madrid": ["M"],
    "Málaga": ["MA"],
    "Melilla": [],
    "Murcia": ["RM", "MU"],
    "Navarra": ["NA"],
    "Ourense": ["OU"],
    "Palencia": ["P", "PP"],
    "Pontevedra": ["EP", "PO"],
    "Salamanca": ["SA"],
    "Santa Cruz de Tenerife": ["HI", "LP", "GM", "CV", "TF"],
    "Segovia": ["SG", "SG-V", "SG/P"],
    "Sevilla": ["SE"],
    "Soria": ["SO", "SO-P"],
    "Tarragona": ["T", "TV", "TP"],
    "Teruel": ["TE", "TE-V"],
    "Toledo": ["TO"],
    "Valencia": ["CV"],
    "Valladolid": ["VA", "VP"],
    "Zamora": ["ZA", "ZA-P"],
    "Zaragoza": ["CV", "CHE"],
}


# Island-specific road prefixes replacing the province-wide
# mappings for Spain's three island provinces.
ISLAND_ROAD_PREFIXES = {
    "Illes Balears": {
        "Mallorca": ["Ma"],
        "Menorca": ["Me"],
        "Ibiza": ["EL", "PM", "PMV"],
        "Formentera": ["PM"],
    },
    "Las Palmas": {
        "Gran Canaria": ["GC"],
        "Fuerteventura": ["FV"],
        "Lanzarote": ["LZ"],
        "La Graciosa": [],
    },
    "Santa Cruz de Tenerife": {
        "Tenerife": ["TF"],
        "La Palma": ["LP"],
        "La Gomera": ["CV", "GM"],
        "El Hierro": ["HI"],
    },
}


# Road prefixes associated with Spain's autonomous communities
# and autonomous cities.
AUTONOMOUS_COMMUNITY_ROAD_PREFIXES = {
    "Andalucía": ["A"],
    "Aragón": ["A"],
    "Asturias": ["AS"],
    "Canarias": [],
    "Cantabria": ["S", "CA"],
    "Castilla-La Mancha": ["CM"],
    "Castilla y León": ["CL"],
    "Cataluña / Catalunya": ["C"],
    "Ceuta": [],
    "Comunitat Valenciana": ["CV"],
    "Extremadura": ["EX"],
    "Galicia": ["AG"],
    "Illes Balears": [],
    "La Rioja": ["LR"],
    "Madrid": ["M"],
    "Melilla": [],
    "Murcia": ["RM", "MU"],
    "Navarra": ["NA"],
    "País Vasco / Euskadi": [],
}


# Representative points obtained from the island province
# inspection report. Coordinates are longitude, latitude.
#
# Each point identifies the polygon containing its corresponding
# island independently of the original polygon component order.
ISLAND_ANCHOR_POINTS = {
    "Illes Balears": {
        "Mallorca": (2.888232, 39.613415),
        "Menorca": (4.049902, 39.949418),
        "Ibiza": (1.419247, 38.974846),
        "Formentera": (1.433333, 38.705042),
    },
    "Las Palmas": {
        "Gran Canaria": (-15.606301, 27.958736),
        "Fuerteventura": (-14.004052, 28.401803),
        "Lanzarote": (-13.636940, 29.037997),
        "La Graciosa": (-13.505335, 29.254973),
        "Isla de Lobos": (-13.823395, 28.748835),
    },
    "Santa Cruz de Tenerife": {
        "Tenerife": (-16.621248, 28.293763),
        "La Palma": (-17.857481, 28.656186),
        "La Gomera": (-17.225628, 28.120693),
        "El Hierro": (-18.038593, 27.742063),
    },
}


# Islands whose geometries and road prefixes are merged into
# another island's output feature.
ISLAND_MERGES = {
    "Formentera": "Ibiza",
    "La Graciosa": "Lanzarote",
    "Isla de Lobos": "Fuerteventura",
}


# Human-readable names for merged island features.
ISLAND_NAME_OVERRIDES = {
    "Ibiza": "Ibiza / Formentera",
    "Lanzarote": "Lanzarote / La Graciosa",
}


# Stable identifiers for island-specific geographic features.
ISLAND_IDS = {
    "Mallorca": "mallorca",
    "Menorca": "menorca",
    "Ibiza": "ibiza-formentera",
    "Gran Canaria": "gran-canaria",
    "Fuerteventura": "fuerteventura",
    "Lanzarote": "lanzarote-la-graciosa",
    "Tenerife": "tenerife",
    "La Palma": "la-palma",
    "La Gomera": "la-gomera",
    "El Hierro": "el-hierro",
}


EXPECTED_COMPONENT_COUNTS = {
    "Illes Balears": 144,
    "Las Palmas": 5,
    "Santa Cruz de Tenerife": 4,
}

EXPECTED_AUTONOMOUS_COMMUNITY_COUNT = 14
EXPECTED_PROVINCIAL_COUNT = 57


# Metric projection used only for offshore polygon distance
# calculations. Output geometries remain in EPSG:4326.
PROJECT = Transformer.from_crs(
    "EPSG:4326",
    (
        "+proj=laea "
        "+lat_0=38 "
        "+lon_0=-5 "
        "+datum=WGS84 "
        "+units=m "
        "+no_defs"
    ),
    always_xy=True,
).transform


def load_features(path):
    """Load features from an existing administrative GeoJSON."""

    with path.open("r", encoding="utf-8") as file:
        collection = json.load(file)

    if collection["type"] != "FeatureCollection":
        raise ValueError(f"Invalid FeatureCollection: {path}")

    return collection["features"]


def normalize_prefixes(prefixes):
    """Remove duplicate prefixes while preserving case and punctuation."""

    return sorted(
        set(prefixes),
        key=lambda prefix: (prefix.casefold(), prefix),
    )


def validate_dictionary(features, dictionary, label):
    """Ensure dictionary keys exactly match the source feature names."""

    source_names = [
        feature["properties"]["name"]
        for feature in features
    ]

    if len(source_names) != len(set(source_names)):
        raise ValueError(f"{label}: duplicate source names")

    missing = set(source_names) - set(dictionary)
    unknown = set(dictionary) - set(source_names)

    if missing or unknown:
        raise ValueError(
            f"{label} dictionary mismatch:\n"
            f"  Missing names: {sorted(missing)}\n"
            f"  Unknown names: {sorted(unknown)}"
        )


def validate_island_prefixes():
    """Ensure island mappings agree with province-wide mappings."""

    for province, islands in ISLAND_ROAD_PREFIXES.items():
        island_prefixes = {
            prefix
            for prefixes in islands.values()
            for prefix in prefixes
        }

        province_prefixes = set(
            PROVINCIAL_ROAD_PREFIXES[province]
        )

        if island_prefixes != province_prefixes:
            raise ValueError(
                f"Island prefix mismatch for {province}:\n"
                f"  Island-only: "
                f"{sorted(island_prefixes - province_prefixes)}\n"
                f"  Province-only: "
                f"{sorted(province_prefixes - island_prefixes)}"
            )


def get_polygon_components(geometry):
    """Return all polygon components without modifying them."""

    if geometry.geom_type == "Polygon":
        return [geometry]

    if geometry.geom_type == "MultiPolygon":
        return list(geometry.geoms)

    raise ValueError(
        f"Unexpected geometry type: {geometry.geom_type}"
    )


def create_feature(feature_id, properties, geometry):
    """Create a GeoJSON feature with a stable identifier."""

    return {
        "type": "Feature",
        "id": feature_id,
        "properties": {
            "id": feature_id,
            **properties,
        },
        "geometry": geometry,
    }


def process_autonomous_communities(features):
    """Generate road prefix features for autonomous communities."""

    validate_dictionary(
        features,
        AUTONOMOUS_COMMUNITY_ROAD_PREFIXES,
        "Autonomous communities",
    )

    output = []

    print("\nProcessing autonomous community road prefixes...")

    for feature in features:
        properties = feature["properties"]

        name = properties["name"]
        admin_id = properties["admin_id"]

        prefixes = AUTONOMOUS_COMMUNITY_ROAD_PREFIXES[name]

        if not prefixes:
            print(f"  Excluded: {name}")
            continue

        output.append(
            create_feature(
                admin_id,
                {
                    "name": name,
                    "road_prefixes": normalize_prefixes(prefixes),
                },
                feature["geometry"],
            )
        )

    return output


def identify_anchor_polygons(polygons, province):
    """Identify the principal island polygons using anchor points."""

    anchor_indices = {}

    for island, coordinates in ISLAND_ANCHOR_POINTS[province].items():
        point = Point(*coordinates)

        matches = [
            index
            for index, polygon in enumerate(polygons)
            if polygon.covers(point)
        ]

        if len(matches) != 1:
            raise ValueError(
                f"{province}: expected one polygon for "
                f"{island}, found {len(matches)}"
            )

        anchor_indices[island] = matches[0]

    if len(set(anchor_indices.values())) != len(anchor_indices):
        raise ValueError(
            f"{province}: multiple islands share an anchor polygon"
        )

    return anchor_indices


def assign_polygon_components(polygons, anchor_indices):
    """Assign every polygon to its nearest principal island."""

    projected_polygons = [
        transform(PROJECT, polygon)
        for polygon in polygons
    ]

    island_by_index = {
        index: island
        for island, index in anchor_indices.items()
    }

    assignments = defaultdict(list)

    for index, polygon in enumerate(projected_polygons):
        if index in island_by_index:
            island = island_by_index[index]
        else:
            island = min(
                anchor_indices,
                key=lambda name: polygon.distance(
                    projected_polygons[anchor_indices[name]]
                ),
            )

        assignments[island].append(index)

    return assignments


def merge_island_assignments(assignments, province):
    """Merge designated islands and combine their road prefixes."""

    merged_indices = defaultdict(list)
    merged_prefixes = defaultdict(set)

    for island, indices in assignments.items():
        target = ISLAND_MERGES.get(island, island)

        merged_indices[target].extend(indices)

        prefixes = ISLAND_ROAD_PREFIXES[province].get(
            island,
            [],
        )

        merged_prefixes[target].update(prefixes)

    return merged_indices, merged_prefixes


def validate_polygon_assignments(assignments, polygon_count):
    """Ensure every source polygon is assigned exactly once."""

    assigned_indices = [
        index
        for indices in assignments.values()
        for index in indices
    ]

    if sorted(assigned_indices) != list(range(polygon_count)):
        raise ValueError(
            "Polygon components were lost or assigned multiple times"
        )


def split_island_province(feature):
    """Replace an island province with island-specific features."""

    properties = feature["properties"]

    province = properties["name"]
    province_id = properties["admin_id"]
    autonomous_community = properties["autonomous_community"]

    geometry = shape(feature["geometry"])
    polygons = get_polygon_components(geometry)

    expected_count = EXPECTED_COMPONENT_COUNTS[province]

    if len(polygons) != expected_count:
        raise ValueError(
            f"{province}: expected {expected_count} polygon "
            f"components, found {len(polygons)}. "
            "Inspect the updated source geometry before continuing."
        )

    print(f"\n  Splitting {province}...")
    print(f"    Source polygons: {len(polygons):,}")

    anchor_indices = identify_anchor_polygons(
        polygons,
        province,
    )

    assignments = assign_polygon_components(
        polygons,
        anchor_indices,
    )

    merged_indices, merged_prefixes = merge_island_assignments(
        assignments,
        province,
    )

    validate_polygon_assignments(
        merged_indices,
        len(polygons),
    )

    output = []

    for island, indices in merged_indices.items():
        name = ISLAND_NAME_OVERRIDES.get(island, island)

        prefixes = normalize_prefixes(
            merged_prefixes[island]
        )

        if not prefixes:
            raise ValueError(
                f"{province}: {name} has no road prefixes"
            )

        feature_id = f"{province_id}-{ISLAND_IDS[island]}"

        components = [
            polygons[index]
            for index in sorted(indices)
        ]

        if len(components) == 1:
            island_geometry = components[0]
        else:
            island_geometry = MultiPolygon(components)

        if not island_geometry.is_valid:
            raise ValueError(
                f"Invalid output geometry for {name}"
            )

        output.append(
            create_feature(
                feature_id,
                {
                    "name": name,
                    "province": province,
                    "autonomous_community": autonomous_community,
                    "road_prefixes": prefixes,
                },
                mapping(island_geometry),
            )
        )

        print(
            f"    {name}: "
            f"{len(components):,} polygons | "
            f"{', '.join(prefixes)}"
        )

    output_coordinate_count = sum(
        get_num_coordinates(shape(feature["geometry"]))
        for feature in output
    )

    if output_coordinate_count != get_num_coordinates(geometry):
        raise ValueError(
            f"{province}: coordinate count changed during splitting"
        )

    print("    All polygon components and coordinates preserved.")

    return output


def process_provinces(features):
    """Generate provincial and island-specific road prefix features."""

    validate_dictionary(
        features,
        PROVINCIAL_ROAD_PREFIXES,
        "Provinces",
    )

    validate_island_prefixes()

    output = []

    print("\nProcessing provincial road prefixes...")

    for feature in features:
        properties = feature["properties"]

        name = properties["name"]
        admin_id = properties["admin_id"]

        if name in ISLAND_ROAD_PREFIXES:
            output.extend(
                split_island_province(feature)
            )
            continue

        prefixes = PROVINCIAL_ROAD_PREFIXES[name]

        if not prefixes:
            print(f"  Excluded: {name}")
            continue

        output.append(
            create_feature(
                admin_id,
                {
                    "name": name,
                    "province": name,
                    "autonomous_community": (
                        properties["autonomous_community"]
                    ),
                    "road_prefixes": normalize_prefixes(prefixes),
                },
                feature["geometry"],
            )
        )

    return output


def validate_features(features, expected_count, expected_prefixes):
    """Validate feature counts, identifiers, prefixes, and geometries."""

    if len(features) != expected_count:
        raise ValueError(
            f"Expected {expected_count} features, "
            f"found {len(features)}"
        )

    ids = set()
    names = set()
    actual_prefixes = set()

    for feature in features:
        properties = feature["properties"]

        feature_id = feature["id"]
        name = properties["name"]
        prefixes = properties["road_prefixes"]

        if feature_id in ids:
            raise ValueError(f"Duplicate feature ID: {feature_id}")

        if name in names:
            raise ValueError(f"Duplicate feature name: {name}")

        if properties["id"] != feature_id:
            raise ValueError(f"Feature ID mismatch: {name}")

        if not prefixes:
            raise ValueError(f"Missing road prefixes: {name}")

        if len(prefixes) != len(set(prefixes)):
            raise ValueError(f"Duplicate road prefixes: {name}")

        if any(
            not isinstance(prefix, str) or not prefix.strip()
            for prefix in prefixes
        ):
            raise ValueError(f"Invalid road prefix: {name}")

        geometry = shape(feature["geometry"])

        if (
            geometry.is_empty
            or not geometry.is_valid
            or geometry.geom_type not in ("Polygon", "MultiPolygon")
            or geometry.area <= 0
        ):
            raise ValueError(f"Invalid geometry: {name}")

        ids.add(feature_id)
        names.add(name)
        actual_prefixes.update(prefixes)

    if actual_prefixes != expected_prefixes:
        raise ValueError(
            "Output road prefix mismatch:\n"
            f"  Missing: {sorted(expected_prefixes - actual_prefixes)}\n"
            f"  Unexpected: {sorted(actual_prefixes - expected_prefixes)}"
        )


def write_geojson(path, features):
    """Write a compact GeoJSON FeatureCollection."""

    features.sort(
        key=lambda feature: (
            feature["properties"]["name"].casefold(),
            feature["id"],
        )
    )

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


def print_summary(label, features, path):
    """Report output counts, shared prefixes, and file size."""

    features_by_prefix = defaultdict(list)

    for feature in features:
        properties = feature["properties"]

        for prefix in properties["road_prefixes"]:
            features_by_prefix[prefix].append(
                properties["name"]
            )

    shared_prefixes = {
        prefix: names
        for prefix, names in features_by_prefix.items()
        if len(names) > 1
    }

    multiple_prefix_count = sum(
        len(feature["properties"]["road_prefixes"]) > 1
        for feature in features
    )

    size_mb = path.stat().st_size / 1_000_000

    print(f"\n{label}")
    print("-" * 60)
    print(f"  Features: {len(features):,}")
    print(f"  Unique road prefixes: {len(features_by_prefix):,}")
    print(f"  Features with multiple prefixes: {multiple_prefix_count:,}")
    print(f"  Shared road prefixes: {len(shared_prefixes):,}")

    if shared_prefixes:
        print("\n  Shared prefixes:")

        for prefix in normalize_prefixes(shared_prefixes):
            names = sorted(
                shared_prefixes[prefix],
                key=str.casefold,
            )

            print(f"    {prefix}: {', '.join(names)}")

    print(f"\n  Output: {path.relative_to(ROOT)}")
    print(f"  File size: {size_mb:.2f} MB")


def main():
    print("Processing Spain's road prefixes...")

    autonomous_communities = load_features(
        AUTONOMOUS_COMMUNITIES_INPUT
    )

    provinces = load_features(PROVINCES_INPUT)

    community_features = process_autonomous_communities(
        autonomous_communities
    )

    provincial_features = process_provinces(provinces)

    expected_community_prefixes = {
        prefix
        for prefixes in AUTONOMOUS_COMMUNITY_ROAD_PREFIXES.values()
        for prefix in prefixes
    }

    expected_provincial_prefixes = {
        prefix
        for prefixes in PROVINCIAL_ROAD_PREFIXES.values()
        for prefix in prefixes
    }

    validate_features(
        community_features,
        EXPECTED_AUTONOMOUS_COMMUNITY_COUNT,
        expected_community_prefixes,
    )

    validate_features(
        provincial_features,
        EXPECTED_PROVINCIAL_COUNT,
        expected_provincial_prefixes,
    )

    print("\nAll validation checks passed.")

    write_geojson(
        AUTONOMOUS_COMMUNITIES_OUTPUT,
        community_features,
    )

    write_geojson(
        PROVINCES_OUTPUT,
        provincial_features,
    )

    print_summary(
        "Autonomous community road prefixes",
        community_features,
        AUTONOMOUS_COMMUNITIES_OUTPUT,
    )

    print_summary(
        "Provincial road prefixes",
        provincial_features,
        PROVINCES_OUTPUT,
    )

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()