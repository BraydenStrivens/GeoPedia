"""
Process Spain's administrative boundary datasets.

Normalizes autonomous community and province names, determines
administrative hierarchy using maximum spatial intersection,
disambiguates duplicate municipality names, and simplifies
geometries for map rendering.

Inputs:
    data/raw/countries/spain/geoBoundaries-ESP-ADM1.geojson
    data/raw/countries/spain/geoBoundaries-ESP-ADM2.geojson
    data/raw/countries/spain/geoBoundaries-ESP-ADM3.geojson

Outputs:
    public/data/countries/spain/geojson/autonomous-communities.geojson
    public/data/countries/spain/geojson/provinces.geojson
    public/data/countries/spain/geojson/municipalities.geojson

Usage:
    python scripts/countries/europe/spain/process/admin.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import json
import unicodedata

import ijson
from pyproj import Transformer
from shapely import make_valid
from shapely.geometry import shape, mapping
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/spain"
OUTPUT_DIR = ROOT / "public/data/countries/spain/geojson"

ADMIN_PATHS = {
    level: RAW_DIR / f"geoBoundaries-ESP-ADM{level}.geojson"
    for level in (1, 2, 3)
}

OUTPUT_PATHS = {
    1: OUTPUT_DIR / "autonomous-communities.geojson",
    2: OUTPUT_DIR / "provinces.geojson",
    3: OUTPUT_DIR / "municipalities.geojson",
}

EXPECTED_COUNTS = {
    1: 19,
    2: 52,
    3: 8205,
}

SIMPLIFY_TOLERANCES = {
    1: 0.005,
    2: 0.001,
    3: 0.0015,
}

LOW_OVERLAP_THRESHOLD = 90.0

AUTONOMOUS_COMMUNITY_NAME_OVERRIDES = {
    "Cataluña/Catalunya": "Cataluña / Catalunya",
    "Ciudad Autónoma de Ceuta": "Ceuta",
    "Ciudad Autónoma de Melilla": "Melilla",
    "Comunidad Foral de Navarra": "Navarra",
    "Comunidad de Madrid": "Madrid",
    "País Vasco/Euskadi": "País Vasco / Euskadi",
    "Principado de Asturias": "Asturias",
    "Región de Murcia": "Murcia",
}

PROVINCE_NAME_OVERRIDES = {
    "Alava": "Álava",
    "Almeria": "Almería",
    "Avila": "Ávila",
    "Balears, Illes": "Illes Balears",
    "Caceres": "Cáceres",
    "Cadiz": "Cádiz",
    "Castellon": "Castellón",
    "Cordoba": "Córdoba",
    "Coruna": "A Coruña",
    "Jaen": "Jaén",
    "Leon": "León",
    "Malaga": "Málaga",
    "Palmas, Las": "Las Palmas",
    "Rioja, La": "La Rioja",
}

AUTONOMOUS_CITIES = {
    "Ceuta",
    "Melilla",
}

PROJECT = Transformer.from_crs(
    "EPSG:4326",
    "+proj=laea +lat_0=38 +lon_0=-5 "
    "+datum=WGS84 +units=m +no_defs",
    always_xy=True,
).transform


def read_features(path):
    """Stream features from a GeoJSON FeatureCollection."""

    with path.open("rb") as file:
        yield from ijson.items(
            file,
            "features.item",
            use_float=True,
        )


def normalize_name(name, level):
    """Normalize administrative division names."""

    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"Invalid administrative name: {name!r}")

    name = unicodedata.normalize("NFC", name.strip())

    if level == 1:
        return AUTONOMOUS_COMMUNITY_NAME_OVERRIDES.get(
            name,
            name,
        )

    if level == 2:
        return PROVINCE_NAME_OVERRIDES.get(
            name,
            name,
        )

    return name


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
    """Repair geometry and retain polygonal components."""

    if not geometry.is_valid:
        geometry = make_valid(geometry)

    if geometry.geom_type not in {
        "Polygon",
        "MultiPolygon",
    }:
        parts = polygon_parts(geometry)

        if not parts:
            raise ValueError("Geometry contains no polygons.")

        geometry = unary_union(parts)

    if geometry.is_empty or geometry.area <= 0:
        raise ValueError("Geometry contains no positive area.")

    if not geometry.is_valid:
        raise ValueError("Geometry remains invalid after repair.")

    if geometry.geom_type not in {
        "Polygon",
        "MultiPolygon",
    }:
        raise ValueError(
            f"Unexpected geometry type: {geometry.geom_type}"
        )

    return geometry


def project_geometry(geometry):
    """Project geometry for equal-area spatial matching."""

    return prepare_geometry(
        transform(PROJECT, geometry)
    )


def simplify_geometry(geometry, level):
    """Simplify geometry for the requested administrative level."""

    simplified = geometry.simplify(
        SIMPLIFY_TOLERANCES[level],
        preserve_topology=True,
    )

    return prepare_geometry(simplified)


def load_divisions(level):
    """Load original administrative division geometries."""

    divisions = []
    seen_ids = set()
    renamed_count = 0

    for feature in read_features(ADMIN_PATHS[level]):
        properties = feature["properties"]

        admin_id = properties["shapeID"]
        original_name = properties["shapeName"]

        if not isinstance(admin_id, str) or not admin_id:
            raise ValueError(
                f"Invalid ADM{level} identifier: {admin_id!r}"
            )

        if admin_id in seen_ids:
            raise ValueError(
                f"Duplicate ADM{level} identifier: {admin_id}"
            )

        seen_ids.add(admin_id)

        name = normalize_name(
            original_name,
            level,
        )

        if name != original_name:
            renamed_count += 1

        geometry = prepare_geometry(
            shape(feature["geometry"])
        )

        division = {
            "admin_id": admin_id,
            "name": name,
            "geometry": geometry,
        }

        if level == 1:
            division["type"] = (
                "Autonomous City"
                if name in AUTONOMOUS_CITIES
                else "Autonomous Community"
            )

        divisions.append(division)

        if len(divisions) % 500 == 0:
            print(
                f"  Loaded {len(divisions):,}/"
                f"{EXPECTED_COUNTS[level]:,} features"
            )

    if len(divisions) != EXPECTED_COUNTS[level]:
        raise ValueError(
            f"Expected {EXPECTED_COUNTS[level]:,} "
            f"ADM{level} features, "
            f"found {len(divisions):,}."
        )

    print(f"  Features: {len(divisions):,}")
    print(f"  Normalized names: {renamed_count:,}")

    return divisions


def build_parent_index(parents):
    """Build a spatial index of original parent geometries."""

    projected_geometries = [
        project_geometry(parent["geometry"])
        for parent in parents
    ]

    tree = STRtree(projected_geometries)

    return tree, projected_geometries


def find_parent(geometry, parents, tree, parent_geometries):
    """Find the parent with the greatest intersection area."""

    projected = project_geometry(geometry)

    best_index = None
    best_area = 0.0

    candidate_indices = sorted(
        int(index)
        for index in tree.query(
            projected,
            predicate="intersects",
        )
    )

    for index in candidate_indices:
        intersection_area = projected.intersection(
            parent_geometries[index]
        ).area

        if intersection_area > best_area:
            best_area = intersection_area
            best_index = index

    if best_index is None:
        return None, 0.0

    overlap = best_area / projected.area * 100

    return parents[best_index], overlap


def assign_parents(children, parents, parent_level):
    """Assign parent divisions using maximum intersection area."""

    tree, parent_geometries = build_parent_index(parents)

    low_overlap = []
    unmatched = []

    for index, child in enumerate(children, start=1):
        parent, overlap = find_parent(
            child["geometry"],
            parents,
            tree,
            parent_geometries,
        )

        if parent is None:
            unmatched.append(
                (child["admin_id"], child["name"])
            )

            continue

        if parent_level == 1:
            child["autonomous_community"] = parent["name"]
            child["autonomous_community_id"] = parent["admin_id"]

        elif parent_level == 2:
            child["province"] = parent["name"]
            child["province_id"] = parent["admin_id"]

            child["autonomous_community"] = (
                parent["autonomous_community"]
            )

            child["autonomous_community_id"] = (
                parent["autonomous_community_id"]
            )

        else:
            raise ValueError(
                f"Unsupported parent level: {parent_level}"
            )

        if overlap < LOW_OVERLAP_THRESHOLD:
            low_overlap.append({
                "admin_id": child["admin_id"],
                "name": child["name"],
                "parent": parent["name"],
                "overlap": overlap,
            })

        if index % 500 == 0:
            print(
                f"  Matched {index:,}/{len(children):,} features"
            )

    print(f"  Matched: {len(children) - len(unmatched):,}")
    print(f"  Unmatched: {len(unmatched):,}")
    print(
        f"  Assignments below "
        f"{LOW_OVERLAP_THRESHOLD:.0f}% overlap: "
        f"{len(low_overlap):,}"
    )

    if low_overlap:
        print("\n  Low-overlap assignments:")

        for item in sorted(
            low_overlap,
            key=lambda item: item["overlap"],
        ):
            print(
                f"    {item['admin_id']} | "
                f"{item['name']} -> {item['parent']} | "
                f"{item['overlap']:.2f}%"
            )

    if unmatched:
        print("\n  Unmatched divisions:")

        for admin_id, name in unmatched:
            print(f"    {admin_id} | {name}")

        raise ValueError(
            f"{len(unmatched):,} divisions could not "
            "be assigned a parent."
        )


def resolve_duplicate_municipality_names(municipalities):
    """Disambiguate duplicate municipality names using provinces."""

    name_groups = defaultdict(list)

    for municipality in municipalities:
        name_groups[municipality["name"]].append(
            municipality
        )

    duplicate_groups = {
        name: group
        for name, group in name_groups.items()
        if len(group) > 1
    }

    renamed_count = 0

    print(
        f"  Duplicate name groups: "
        f"{len(duplicate_groups):,}"
    )

    for name, group in sorted(
        duplicate_groups.items(),
        key=lambda item: item[0].casefold(),
    ):
        print(f"\n  {name}:")

        province_counts = Counter(
            municipality["province"]
            for municipality in group
        )

        for municipality in group:
            province = municipality["province"]

            if province_counts[province] > 1:
                raise ValueError(
                    f"Multiple municipalities named {name!r} "
                    f"within {province!r}. "
                    "Manual name inspection required.\n"
                    f"IDs: {[
                        item['admin_id']
                        for item in group
                        if item['province'] == province
                    ]}"
                )

            municipality["name"] = f"{name} ({province})"

            renamed_count += 1

            print(
                f"    {municipality['admin_id']} | "
                f"{municipality['name']}"
            )

    print(f"\n  Renamed municipalities: {renamed_count:,}")


def validate_divisions(divisions, level):
    """Validate administrative identifiers and display names."""

    ids = [
        division["admin_id"]
        for division in divisions
    ]

    names = [
        division["name"]
        for division in divisions
    ]

    if len(ids) != len(set(ids)):
        raise ValueError(
            f"ADM{level} contains duplicate identifiers."
        )

    if len(names) != len(set(names)):
        duplicates = [
            name
            for name, count in Counter(names).items()
            if count > 1
        ]

        raise ValueError(
            f"ADM{level} contains duplicate names: {duplicates}"
        )

    if len(divisions) != EXPECTED_COUNTS[level]:
        raise ValueError(
            f"Unexpected ADM{level} feature count."
        )


def validate_hierarchy(communities, provinces, municipalities):
    """Validate all parent references and inherited metadata."""

    communities_by_id = {
        community["admin_id"]: community
        for community in communities
    }

    provinces_by_id = {
        province["admin_id"]: province
        for province in provinces
    }

    for province in provinces:
        community = communities_by_id[
            province["autonomous_community_id"]
        ]

        if province["autonomous_community"] != community["name"]:
            raise ValueError(
                f"Invalid community name for {province['name']}"
            )

    for municipality in municipalities:
        province = provinces_by_id[
            municipality["province_id"]
        ]

        if municipality["province"] != province["name"]:
            raise ValueError(
                f"Invalid province name for "
                f"{municipality['name']}"
            )

        for property_name in (
            "autonomous_community",
            "autonomous_community_id",
        ):
            if municipality[property_name] != province[property_name]:
                raise ValueError(
                    f"Inconsistent hierarchy for "
                    f"{municipality['name']}"
                )

    print("  Administrative hierarchy validated.")


def build_feature(division, level):
    """Build a simplified GeoJSON feature."""

    geometry = simplify_geometry(
        division["geometry"],
        level,
    )

    properties = {
        "admin_id": division["admin_id"],
        "name": division["name"],
    }

    if level == 1:
        properties["type"] = division["type"]

    if level == 3:
        properties["province"] = division["province"]
        properties["province_id"] = division["province_id"]

    if level in (2, 3):
        properties["autonomous_community"] = (
            division["autonomous_community"]
        )

        properties["autonomous_community_id"] = (
            division["autonomous_community_id"]
        )

    return {
        "type": "Feature",
        "id": division["admin_id"],
        "properties": properties,
        "geometry": mapping(geometry),
    }


def write_geojson(divisions, level):
    """Write a compact GeoJSON FeatureCollection."""

    path = OUTPUT_PATHS[level]

    divisions = sorted(
        divisions,
        key=lambda division: (
            division["name"].casefold(),
            division["admin_id"],
        ),
    )

    # Stream the output to avoid constructing another large
    # in-memory collection of municipality coordinates.
    with path.open("w", encoding="utf-8") as file:
        file.write(
            '{"type":"FeatureCollection","features":['
        )

        for index, division in enumerate(divisions):
            feature = build_feature(
                division,
                level,
            )

            if index > 0:
                file.write(",")

            json.dump(
                feature,
                file,
                ensure_ascii=False,
                separators=(",", ":"),
            )

        file.write("]}")

    size_mb = path.stat().st_size / 1_000_000

    print(
        f"  {path.name}: "
        f"{len(divisions):,} features, "
        f"{size_mb:.2f} MB"
    )

    return size_mb


def report_hierarchy(communities, provinces, municipalities):
    """Report administrative division counts by parent."""

    provinces_by_community = Counter(
        province["autonomous_community_id"]
        for province in provinces
    )

    municipalities_by_community = Counter(
        municipality["autonomous_community_id"]
        for municipality in municipalities
    )

    municipalities_by_province = Counter(
        municipality["province_id"]
        for municipality in municipalities
    )

    print("\nAutonomous community breakdown")
    print("-" * 80)

    for community in sorted(
        communities,
        key=lambda item: item["name"].casefold(),
    ):
        admin_id = community["admin_id"]

        print(
            f"  {community['name']:25s} | "
            f"{provinces_by_community[admin_id]:2d} provinces | "
            f"{municipalities_by_community[admin_id]:5,} municipalities"
        )

    print("\nProvince breakdown")
    print("-" * 80)

    for province in sorted(
        provinces,
        key=lambda item: (
            item["autonomous_community"].casefold(),
            item["name"].casefold(),
        ),
    ):
        print(
            f"  {province['autonomous_community']:25s} | "
            f"{province['name']:25s} | "
            f"{municipalities_by_province[province['admin_id']]:4,} municipalities"
        )

    empty_communities = [
        community["name"]
        for community in communities
        if not provinces_by_community[community["admin_id"]]
    ]

    empty_provinces = [
        province["name"]
        for province in provinces
        if not municipalities_by_province[province["admin_id"]]
    ]

    print("\nHierarchy diagnostics:")
    print(
        f"  Communities without provinces: "
        f"{empty_communities or 'None'}"
    )
    print(
        f"  Provinces without municipalities: "
        f"{empty_provinces or 'None'}"
    )


def main():
    print("Processing Spain's administrative boundaries...")

    for path in ADMIN_PATHS.values():
        if not path.exists():
            raise FileNotFoundError(path)

    print("\nLoading autonomous communities and cities...")

    communities = load_divisions(1)

    print("\nLoading provinces...")

    provinces = load_divisions(2)

    print("\nAssigning provinces to autonomous communities...")

    assign_parents(
        provinces,
        communities,
        parent_level=1,
    )

    print("\nLoading municipalities...")

    municipalities = load_divisions(3)

    print("\nAssigning municipalities to provinces...")

    assign_parents(
        municipalities,
        provinces,
        parent_level=2,
    )

    print("\nResolving duplicate municipality names...")

    resolve_duplicate_municipality_names(
        municipalities
    )

    print("\nValidating administrative divisions...")

    datasets = {
        1: communities,
        2: provinces,
        3: municipalities,
    }

    for level, divisions in datasets.items():
        validate_divisions(
            divisions,
            level,
        )

        print(
            f"  ADM{level}: "
            f"{len(divisions):,} unique features"
        )

    validate_hierarchy(
        communities,
        provinces,
        municipalities,
    )

    report_hierarchy(
        communities,
        provinces,
        municipalities,
    )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("\nSimplifying and writing GeoJSON files...")

    total_size = 0.0

    for level, divisions in datasets.items():
        total_size += write_geojson(
            divisions,
            level,
        )

    print("\nProcessing complete.")
    print("-" * 80)

    print(
        f"  Autonomous communities and cities: "
        f"{len(communities):,}"
    )

    print(f"  Provinces: {len(provinces):,}")
    print(f"  Municipalities: {len(municipalities):,}")

    print(
        f"  Total administrative features: "
        f"{sum(len(items) for items in datasets.values()):,}"
    )

    print(f"  Total output size: {total_size:.2f} MB")


if __name__ == "__main__":
    main()