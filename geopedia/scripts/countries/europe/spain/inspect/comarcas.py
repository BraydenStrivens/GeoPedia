"""
Inspect Spain's IGN and INE comarca datasets.

Reports:
    - Feature counts and property schemas.
    - Identifier uniqueness and missing values.
    - Comarca names and duplicate names.
    - Province and autonomous community relationships.
    - Geometry validity and coordinate counts.
    - Geographic coverage relative to existing provinces.
    - Complete comarca listings grouped by parent divisions.

Inputs:
    data/raw/countries/spain/mapspain/comarcas-ign.geojson
    data/raw/countries/spain/mapspain/comarcas-ine.geojson
    public/data/countries/spain/geojson/provinces.geojson

Output:
    data/raw/countries/spain/comarcas-inspection.txt

Usage:
    python scripts/countries/europe/spain/inspect/comarcas.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import json
import statistics

from pyproj import Transformer
from shapely import get_num_coordinates, make_valid
from shapely.geometry import shape
from shapely.ops import transform, unary_union


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/spain"

MAPSPAIN_DIR = RAW_DIR / "mapspain"

PROVINCES_PATH = (
    ROOT / "public/data/countries/spain/geojson/provinces.geojson"
)

REPORT_PATH = RAW_DIR / "comarcas-inspection.txt"

DATASETS = {
    "IGN": MAPSPAIN_DIR / "comarcas-ign.geojson",
    "INE": MAPSPAIN_DIR / "comarcas-ine.geojson",
}

IDENTIFIER_PROPERTIES = {
    "IGN": ["OBJECTID", "rotulo"],
    "INE": ["OBJECTID", "COMAGR", "COMARCA99"],
}

PARENT_PROPERTIES = [
    "cpro",
    "codauto",
    "ine.prov.name",
    "ine.ccaa.name",
]

PROJECT = Transformer.from_crs(
    "EPSG:4326",
    (
        "+proj=laea +lat_0=38 +lon_0=-5 "
        "+datum=WGS84 +units=m +no_defs"
    ),
    always_xy=True,
).transform


def load_features(path):
    """Load features from a GeoJSON FeatureCollection."""

    with path.open("r", encoding="utf-8") as file:
        collection = json.load(file)

    if collection.get("type") != "FeatureCollection":
        raise ValueError(f"Invalid FeatureCollection: {path}")

    return collection["features"]


def is_missing(value):
    """Determine whether a property value is missing."""

    return (
        value is None
        or (
            isinstance(value, str)
            and not value.strip()
        )
    )


def polygon_parts(geometry):
    """Extract polygonal components from a geometry."""

    if geometry.is_empty:
        return []

    if geometry.geom_type == "Polygon":
        return [geometry]

    if geometry.geom_type in (
        "MultiPolygon",
        "GeometryCollection",
    ):
        return [
            polygon
            for part in geometry.geoms
            for polygon in polygon_parts(part)
        ]

    return []


def prepare_geometry(geometry):
    """Repair a geometry and retain polygonal components."""

    if not geometry.is_valid:
        geometry = make_valid(geometry)

    parts = polygon_parts(geometry)

    if not parts:
        raise ValueError("Geometry has no polygonal components")

    return unary_union(parts)


def project_geometry(geometry):
    """Project a geometry for area-based comparisons."""

    geometry = prepare_geometry(geometry)

    projected = transform(PROJECT, geometry)

    return prepare_geometry(projected)


def load_provinces():
    """Load projected provincial geometries and parent properties."""

    provinces = []

    for feature in load_features(PROVINCES_PATH):
        properties = feature["properties"]

        provinces.append({
            "name": properties["name"],
            "autonomous_community": properties[
                "autonomous_community"
            ],
            "geometry": project_geometry(
                shape(feature["geometry"])
            ),
        })

    return provinces


def inspect_properties(features, report):
    """Report property names, types, and missing values."""

    report("\nPROPERTY SCHEMA")
    report("-" * 70)

    property_names = sorted({
        key
        for feature in features
        for key in feature["properties"]
    })

    for key in property_names:
        values = [
            feature["properties"].get(key)
            for feature in features
        ]

        missing = sum(
            is_missing(value)
            for value in values
        )

        types = Counter(
            type(value).__name__
            for value in values
            if not is_missing(value)
        )

        report(
            f"  {key}: "
            f"types={dict(types)}, "
            f"missing={missing}"
        )


def inspect_identifiers(features, classification, report):
    """Inspect candidate identifiers for uniqueness."""

    report("\nIDENTIFIERS")
    report("-" * 70)

    for key in IDENTIFIER_PROPERTIES[classification]:
        values = [
            feature["properties"].get(key)
            for feature in features
        ]

        valid_values = [
            str(value)
            for value in values
            if not is_missing(value)
        ]

        counts = Counter(valid_values)

        duplicates = {
            value: count
            for value, count in counts.items()
            if count > 1
        }

        report(f"\n  {key}")
        report(f"    Nonempty: {len(valid_values)}")
        report(f"    Unique: {len(counts)}")
        report(
            f"    Missing: "
            f"{len(values) - len(valid_values)}"
        )
        report(f"    Duplicate values: {len(duplicates)}")

        for value, count in sorted(duplicates.items()):
            report(f"      {value}: {count}")


def inspect_names(features, report):
    """Inspect comarca names and duplicate name groups."""

    report("\nCOMARCA NAMES")
    report("-" * 70)

    groups = defaultdict(list)

    missing = 0

    for feature in features:
        properties = feature["properties"]

        name = properties.get("name")

        if is_missing(name):
            missing += 1
            continue

        groups[name].append(properties)

    duplicates = {
        name: members
        for name, members in groups.items()
        if len(members) > 1
    }

    report(f"  Unique names: {len(groups)}")
    report(f"  Missing names: {missing}")
    report(f"  Duplicate name groups: {len(duplicates)}")

    for name, members in sorted(
        duplicates.items(),
        key=lambda item: item[0].casefold(),
    ):
        report(f"\n    {name} ({len(members)} features)")

        for properties in members:
            report(
                f"      "
                f"{properties.get('ine.prov.name')} | "
                f"{properties.get('ine.ccaa.name')} | "
                f"OBJECTID={properties.get('OBJECTID')}"
            )


def inspect_parents(features, report):
    """Inspect parent codes, names, and their consistency."""

    report("\nPARENT RELATIONSHIPS")
    report("-" * 70)

    for key in PARENT_PROPERTIES:
        values = [
            feature["properties"].get(key)
            for feature in features
        ]

        valid_values = [
            str(value)
            for value in values
            if not is_missing(value)
        ]

        counts = Counter(valid_values)

        report(f"\n  {key}")
        report(f"    Unique values: {len(counts)}")
        report(
            f"    Missing: "
            f"{len(values) - len(valid_values)}"
        )

        for value, count in sorted(counts.items()):
            report(f"      {value}: {count}")

    province_names_by_code = defaultdict(set)
    community_names_by_code = defaultdict(set)
    communities_by_province = defaultdict(set)

    for feature in features:
        properties = feature["properties"]

        province_code = properties.get("cpro")
        province_name = properties.get("ine.prov.name")

        community_code = properties.get("codauto")
        community_name = properties.get("ine.ccaa.name")

        province_names_by_code[province_code].add(
            province_name
        )

        community_names_by_code[community_code].add(
            community_name
        )

        communities_by_province[province_code].add(
            community_code
        )

    report("\n  Parent consistency issues:")

    issue_count = 0

    checks = [
        (
            "Province code with multiple names",
            province_names_by_code,
        ),
        (
            "Community code with multiple names",
            community_names_by_code,
        ),
        (
            "Province code with multiple communities",
            communities_by_province,
        ),
    ]

    for label, mapping in checks:
        for code, values in mapping.items():
            if len(values) > 1:
                issue_count += 1

                report(
                    f"    {label}: {code} -> "
                    f"{sorted(map(str, values))}"
                )

    if issue_count == 0:
        report("    None")


def inspect_geometries(features, report):
    """Inspect geometry types, validity, and complexity."""

    report("\nGEOMETRY STATISTICS")
    report("-" * 70)

    geometries = [
        shape(feature["geometry"])
        for feature in features
    ]

    types = Counter(
        geometry.geom_type
        for geometry in geometries
    )

    coordinate_counts = [
        get_num_coordinates(geometry)
        for geometry in geometries
    ]

    invalid = [
        index
        for index, geometry in enumerate(geometries)
        if not geometry.is_valid
    ]

    empty = sum(
        geometry.is_empty
        for geometry in geometries
    )

    report(f"  Geometry types: {dict(types)}")
    report(f"  Valid geometries: {len(geometries) - len(invalid)}")
    report(f"  Invalid geometries: {len(invalid)}")
    report(f"  Empty geometries: {empty}")

    report(f"  Total coordinates: {sum(coordinate_counts):,}")
    report(f"  Minimum coordinates: {min(coordinate_counts):,}")
    report(f"  Maximum coordinates: {max(coordinate_counts):,}")

    report(
        f"  Mean coordinates: "
        f"{statistics.mean(coordinate_counts):,.2f}"
    )

    report(
        f"  Median coordinates: "
        f"{statistics.median(coordinate_counts):,.2f}"
    )

    for index in invalid:
        properties = features[index]["properties"]

        report(
            f"    Invalid: {properties.get('name')} "
            f"(OBJECTID={properties.get('OBJECTID')})"
        )

    nonempty = [
        geometry
        for geometry in geometries
        if not geometry.is_empty
    ]

    bounds = (
        min(geometry.bounds[0] for geometry in nonempty),
        min(geometry.bounds[1] for geometry in nonempty),
        max(geometry.bounds[2] for geometry in nonempty),
        max(geometry.bounds[3] for geometry in nonempty),
    )

    report(f"  Bounds: {bounds}")

    return geometries


def inspect_coverage(geometries, provinces, report):
    """Compare comarca coverage against existing provinces."""

    report("\nGEOGRAPHIC COVERAGE")
    report("-" * 70)

    projected = [
        project_geometry(geometry)
        for geometry in geometries
        if not geometry.is_empty
    ]

    comarca_union = unary_union(projected)

    province_union = unary_union([
        province["geometry"]
        for province in provinces
    ])

    intersection = comarca_union.intersection(
        province_union
    )

    coverage = (
        intersection.area
        / province_union.area
        * 100
    )

    outside = comarca_union.difference(
        province_union
    )

    overlap_area = max(
        0,
        sum(geometry.area for geometry in projected)
        - comarca_union.area,
    )

    report(f"  National coverage: {coverage:.4f}%")

    report(
        f"  Comarca union area: "
        f"{comarca_union.area / 1_000_000:,.2f} km²"
    )

    report(
        f"  Uncovered provincial area: "
        f"{(province_union.area - intersection.area) / 1_000_000:,.2f} km²"
    )

    report(
        f"  Area outside existing provinces: "
        f"{outside.area / 1_000_000:,.2f} km²"
    )

    report(
        f"  Excess overlapping comarca area: "
        f"{overlap_area / 1_000_000:,.4f} km²"
    )

    report("\n  Coverage by province:")

    for province in sorted(
        provinces,
        key=lambda item: item["name"].casefold(),
    ):
        geometry = province["geometry"]

        intersection = geometry.intersection(
            comarca_union
        )

        coverage = (
            intersection.area
            / geometry.area
            * 100
        )

        report(
            f"    {province['name']}: "
            f"{coverage:.4f}%"
        )


def inspect_samples(features, report):
    """Report complete sample property dictionaries."""

    report("\nSAMPLE PROPERTIES")
    report("-" * 70)

    for feature in features[:5]:
        report(
            json.dumps(
                feature["properties"],
                ensure_ascii=False,
                indent=2,
            )
        )


def inspect_classifications(features, report):
    """Report optional comarca classification properties."""

    report("\nCOMARCA CLASSIFICATIONS")
    report("-" * 70)

    for key in ("t_comarca", "fecha_baja"):
        if not any(
            key in feature["properties"]
            for feature in features
        ):
            continue

        counts = Counter(
            str(feature["properties"].get(key))
            for feature in features
        )

        report(f"\n  {key}")

        for value, count in sorted(counts.items()):
            report(f"    {value}: {count}")


def list_comarcas(features, classification, report):
    """List every comarca grouped by its parent divisions."""

    report("\nCOMPLETE COMARCA LIST")
    report("-" * 70)

    groups = defaultdict(
        lambda: defaultdict(list)
    )

    for feature in features:
        properties = feature["properties"]

        community = (
            properties.get("ine.ccaa.name")
            or "Unknown Community"
        )

        province = (
            properties.get("ine.prov.name")
            or "Unknown Province"
        )

        groups[community][province].append(
            properties
        )

    for community, provinces in sorted(
        groups.items(),
        key=lambda item: item[0].casefold(),
    ):
        count = sum(
            len(members)
            for members in provinces.values()
        )

        report(f"\n{community} ({count})")

        for province, members in sorted(
            provinces.items(),
            key=lambda item: item[0].casefold(),
        ):
            report(
                f"\n  {province} ({len(members)})"
            )

            for properties in sorted(
                members,
                key=lambda item: str(
                    item.get("name") or ""
                ).casefold(),
            ):
                identifiers = " | ".join(
                    f"{key}={properties.get(key)}"
                    for key in IDENTIFIER_PROPERTIES[
                        classification
                    ]
                )

                report(
                    f"    {properties.get('name')} "
                    f"| {identifiers}"
                )


def inspect_dataset(
    classification,
    path,
    provinces,
    report,
):
    """Generate a complete inspection for one dataset."""

    features = load_features(path)

    report("\n" + "=" * 70)
    report(f"{classification} COMARCAS")
    report("=" * 70)

    report(f"Source: {path.relative_to(ROOT)}")
    report(f"File size: {path.stat().st_size / 1_000_000:.2f} MB")
    report(f"Features: {len(features):,}")

    inspect_properties(features, report)

    inspect_identifiers(
        features,
        classification,
        report,
    )

    inspect_names(features, report)
    inspect_parents(features, report)

    geometries = inspect_geometries(
        features,
        report,
    )

    inspect_coverage(
        geometries,
        provinces,
        report,
    )

    inspect_samples(features, report)
    inspect_classifications(features, report)

    list_comarcas(
        features,
        classification,
        report,
    )


def main():
    print("Inspecting Spain's comarca datasets...")

    provinces = load_provinces()

    print(f"Loaded {len(provinces)} reference provinces.")

    with REPORT_PATH.open(
        "w",
        encoding="utf-8",
    ) as file:

        def report(message=""):
            file.write(message + "\n")

        report("SPAIN COMARCA DATASET INSPECTION")

        for classification, path in DATASETS.items():
            print(f"Inspecting {classification} comarcas...")

            inspect_dataset(
                classification,
                path,
                provinces,
                report,
            )

    print("\nInspection complete.")
    print(f"Report: {REPORT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()