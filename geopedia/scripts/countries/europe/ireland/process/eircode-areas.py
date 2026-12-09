"""
Process Ireland's CSO Eircode routing key areas for GeoPedia.

Repairs invalid geometries, converts Irish Grid coordinates to
WGS84, and assigns administrative grouping properties using
maximum geographic intersection area.

Only the Republic of Ireland is included.

Inputs:
    data/raw/countries/ireland/cso/eircode_area.json
    public/data/countries/ireland/geojson/provinces.geojson
    public/data/countries/ireland/geojson/counties.geojson
    public/data/countries/ireland/geojson/local-authorities.geojson

Output:
    public/data/countries/ireland/geojson/eircode-routing-keys.geojson

Usage:
    python scripts/countries/europe/ireland/process/eircode-areas.py
"""

import importlib.util
import json
import re
import time

from collections import Counter
from pathlib import Path

from pyproj import Transformer

from shapely import (
    coverage_is_valid,
    get_num_coordinates,
)

from shapely.geometry import mapping, shape
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/raw/countries/ireland/cso/eircode_area.json"
)

GEOJSON_DIR = (
    ROOT
    / "public/data/countries/ireland/geojson"
)

OUTPUT_PATH = (
    GEOJSON_DIR / "eircode-routing-keys.geojson"
)

SOURCE_CRS = 29903
METRIC_CRS = 2157
OUTPUT_CRS = 4326

EXPECTED_COUNT = 139

ROUTING_KEY_PATTERN = re.compile(
    r"^(?:[AC-FHKNPRTVWXY]\d{2}|D6W)$"
)

ADMIN_DATASETS = {
    "province": ("provinces.geojson", 4),
    "county": ("counties.geojson", 26),
    "local_authority": ("local-authorities.geojson", 31),
}


# ---------------------------------------------------------------------------
# Existing geometry utilities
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
# Coordinate transformations
# ---------------------------------------------------------------------------

SOURCE_TO_METRIC = Transformer.from_crs(
    SOURCE_CRS,
    METRIC_CRS,
    always_xy=True,
)

WGS84_TO_METRIC = Transformer.from_crs(
    OUTPUT_CRS,
    METRIC_CRS,
    always_xy=True,
)

METRIC_TO_WGS84 = Transformer.from_crs(
    METRIC_CRS,
    OUTPUT_CRS,
    always_xy=True,
)


# ---------------------------------------------------------------------------
# Geometry utilities
# ---------------------------------------------------------------------------

def validate_geographic_bounds(geometry):
    min_lon, min_lat, max_lon, max_lat = geometry.bounds

    if not (
        -12 <= min_lon <= max_lon <= -4
        and 50 <= min_lat <= max_lat <= 57
    ):
        raise ValueError(
            f"Unexpected geographic bounds: {geometry.bounds}"
        )


def polygon_count(geometry):
    return sum(
        1 for _ in admin.iter_polygons(geometry)
    )


def print_geometry_statistics(records):
    geometries = [
        record["geometry"]
        for record in records
    ]

    coverage = unary_union(geometries)

    total_area = sum(
        geometry.area
        for geometry in geometries
    )

    overlap_area = max(
        0,
        total_area - coverage.area,
    )

    print(f"Features: {len(records):,}")

    print(
        f"Polygons: "
        f"{sum(polygon_count(g) for g in geometries):,}"
    )

    print(
        f"Coordinates: "
        f"{sum(get_num_coordinates(g) for g in geometries):,}"
    )

    print(
        f"Coverage area: "
        f"{coverage.area / 1e6:,.6f} km²"
    )

    print(
        f"Internal overlap: "
        f"{overlap_area / 1e6:.6f} km²"
    )

    print(
        f"Valid coverage: "
        f"{bool(coverage_is_valid(geometries))}"
    )

    geographic_coverage = transform(
        METRIC_TO_WGS84.transform,
        coverage,
    )

    validate_geographic_bounds(
        geographic_coverage
    )

    print(
        "Geographic bounds: "
        f"{[round(value, 6) for value in geographic_coverage.bounds]}"
    )

    return coverage


# ---------------------------------------------------------------------------
# Eircode source loading
# ---------------------------------------------------------------------------

def load_eircode_areas():
    admin.print_heading("LOADING EIRCODE AREAS")

    with INPUT_PATH.open(
        "r",
        encoding="utf-8-sig",
    ) as file:
        collection = json.load(file)

    if collection.get("type") != "FeatureCollection":
        raise ValueError(
            "Expected a GeoJSON FeatureCollection"
        )

    records = []
    excluded_features = []
    repaired_features = []

    seen_codes = set()

    for feature in collection["features"]:
        properties = feature["properties"]

        routing_key = (
            str(properties["AREA_ID"])
            .strip()
            .upper()
        )

        if not ROUTING_KEY_PATTERN.fullmatch(
            routing_key
        ):
            excluded_features.append(properties)
            continue

        if routing_key in seen_codes:
            raise ValueError(
                f"Duplicate routing key: {routing_key}"
            )

        seen_codes.add(routing_key)

        area_name = str(
            properties["AREA_NAME"]
        ).strip()

        code, separator, postal_area = (
            area_name.partition(":")
        )

        postal_area = postal_area.strip()

        if (
            not separator
            or code.strip().upper() != routing_key
            or not postal_area
        ):
            raise ValueError(
                f"Unexpected AREA_NAME: {area_name}"
            )

        original = shape(feature["geometry"])

        if original.is_empty:
            raise ValueError(
                f"Empty geometry: {routing_key}"
            )

        if not original.is_valid:
            repaired_features.append(routing_key)

        geometry = admin.polygonal_geometry(
            original
        )

        geometry = transform(
            SOURCE_TO_METRIC.transform,
            geometry,
        )

        geometry = admin.polygonal_geometry(
            geometry
        )

        records.append({
            "geometry": geometry,
            "properties": {
                "routing_key": routing_key,
                "postal_area": postal_area,
                "label": f"{routing_key} - {postal_area}",
                "prefix": routing_key[0],
            },
        })

    print(
        f"Source features: "
        f"{len(collection['features']):,}"
    )

    print(
        f"Retained routing keys: "
        f"{len(records):,}"
    )

    print(
        f"Excluded features: "
        f"{len(excluded_features):,}"
    )

    for properties in excluded_features:
        print(f"  {properties}")

    print(
        f"Invalid source geometries repaired: "
        f"{len(repaired_features):,}"
    )

    if repaired_features:
        print(
            "  " + ", ".join(
                sorted(repaired_features)
            )
        )

    if len(records) != EXPECTED_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_COUNT} routing keys, "
            f"found {len(records)}"
        )

    return records


# ---------------------------------------------------------------------------
# Administrative dataset loading
# ---------------------------------------------------------------------------

def load_admin_dataset(filename, expected_count):
    path = GEOJSON_DIR / filename

    with path.open(
        "r",
        encoding="utf-8",
    ) as file:
        collection = json.load(file)

    records = []

    for feature in collection["features"]:
        geometry = shape(feature["geometry"])

        geometry = transform(
            WGS84_TO_METRIC.transform,
            geometry,
        )

        geometry = admin.polygonal_geometry(
            geometry
        )

        records.append({
            "geometry": geometry,
            "properties": feature["properties"],
        })

    if len(records) != expected_count:
        raise ValueError(
            f"{filename}: expected {expected_count} features, "
            f"found {len(records)}"
        )

    return records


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

        self.tree = STRtree(
            self.geometries
        )

    def match(self, geometry):
        candidates = self.tree.query(
            geometry,
            predicate="intersects",
        )

        intersections = []

        for index in candidates:
            index = int(index)

            intersection_area = (
                geometry.intersection(
                    self.geometries[index]
                ).area
            )

            if intersection_area > 0:
                intersections.append(
                    (intersection_area, index)
                )

        if not intersections:
            raise ValueError(
                "No intersecting administrative area"
            )

        best_area, best_index = max(
            intersections,
            key=lambda item: (
                item[0],
                self.records[item[1]]["properties"]["admin_id"],
            ),
        )

        return (
            self.records[best_index]["properties"],
            best_area / geometry.area * 100,
        )


# ---------------------------------------------------------------------------
# Administrative grouping assignment
# ---------------------------------------------------------------------------

def assign_admin_groupings(records, admin_datasets):
    admin.print_heading("ADMINISTRATIVE GROUPINGS")

    for parent_type, parents in admin_datasets.items():
        matcher = SpatialMatcher(parents)

        assignments = []
        counts = Counter()

        for record in records:
            properties = record["properties"]

            parent, overlap = matcher.match(
                record["geometry"]
            )

            properties[parent_type] = parent["name"]

            properties[f"{parent_type}_id"] = (
                parent["admin_id"]
            )

            counts[parent["name"]] += 1

            assignments.append({
                "routing_key": properties["routing_key"],
                "postal_area": properties["postal_area"],
                "parent": parent["name"],
                "overlap": overlap,
            })

        overlaps = [
            assignment["overlap"]
            for assignment in assignments
        ]

        print(f"\n{parent_type.upper()}")

        print(f"Assigned routing keys: {len(assignments)}")
        print(f"Represented areas: {len(counts)}")

        print(
            f"Mean overlap: "
            f"{sum(overlaps) / len(overlaps):.4f}%"
        )

        print(
            f"Minimum overlap: "
            f"{min(overlaps):.4f}%"
        )

        print("\nGrouping counts:")

        for name, count in sorted(counts.items()):
            print(f"  {name:<30} {count:>3}")

        low_overlap = [
            assignment
            for assignment in assignments
            if assignment["overlap"] < 75
        ]

        print(
            f"\nAssignments below 75% overlap: "
            f"{len(low_overlap)}"
        )

        for assignment in sorted(
            low_overlap,
            key=lambda item: item["overlap"],
        ):
            print(
                f"  {assignment['routing_key']} "
                f"({assignment['postal_area']}) -> "
                f"{assignment['parent']}: "
                f"{assignment['overlap']:.3f}%"
            )


def inspect_grouping_consistency(
    records,
    admin_datasets,
):
    admin.print_heading("GROUPING CONSISTENCY")

    counties = {
        record["properties"]["admin_id"]: record["properties"]
        for record in admin_datasets["county"]
    }

    authorities = {
        record["properties"]["admin_id"]: record["properties"]
        for record in admin_datasets["local_authority"]
    }

    province_mismatches = []
    county_mismatches = []

    for record in records:
        properties = record["properties"]

        county = counties[
            properties["county_id"]
        ]

        authority = authorities[
            properties["local_authority_id"]
        ]

        if (
            county["province_id"]
            != properties["province_id"]
        ):
            province_mismatches.append(
                properties["routing_key"]
            )

        if (
            authority["county_id"]
            != properties["county_id"]
        ):
            county_mismatches.append(
                properties["routing_key"]
            )

    print(
        f"County/province grouping differences: "
        f"{len(province_mismatches)}"
    )

    if province_mismatches:
        print(
            "  " + ", ".join(
                sorted(province_mismatches)
            )
        )

    print(
        f"Local authority/county grouping differences: "
        f"{len(county_mismatches)}"
    )

    if county_mismatches:
        print(
            "  " + ", ".join(
                sorted(county_mismatches)
            )
        )

    print(
        "\nGrouping properties are assigned independently "
        "using maximum geographic overlap."
    )


# ---------------------------------------------------------------------------
# Geographic coverage comparison
# ---------------------------------------------------------------------------

def inspect_national_coverage(
    eircode_coverage,
    counties,
):
    admin.print_heading("NATIONAL COVERAGE COMPARISON")

    national_coverage = unary_union([
        record["geometry"]
        for record in counties
    ])

    missing_area = national_coverage.difference(
        eircode_coverage
    ).area

    outside_area = eircode_coverage.difference(
        national_coverage
    ).area

    symmetric_difference = (
        missing_area + outside_area
    )

    print(
        f"National reference area: "
        f"{national_coverage.area / 1e6:,.6f} km²"
    )

    print(
        f"Eircode coverage area: "
        f"{eircode_coverage.area / 1e6:,.6f} km²"
    )

    print(
        f"Missing national coverage: "
        f"{missing_area / 1e6:.6f} km²"
    )

    print(
        f"Outside national coverage: "
        f"{outside_area / 1e6:.6f} km²"
    )

    print(
        f"Symmetric difference: "
        f"{symmetric_difference / 1e6:.6f} km²"
    )

    print(
        f"Relative difference: "
        f"{symmetric_difference / national_coverage.area * 100:.6f}%"
    )

    print(
        "\nSource boundaries are retained without clipping "
        "or simplification."
    )


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def write_geojson(records):
    admin.print_heading("WRITING GEOJSON")

    features = []

    for record in sorted(
        records,
        key=lambda record: (
            record["properties"]["routing_key"]
        ),
    ):
        properties = record["properties"]

        geometry = transform(
            METRIC_TO_WGS84.transform,
            record["geometry"],
        )

        geometry = admin.polygonal_geometry(
            geometry
        )

        validate_geographic_bounds(
            geometry
        )

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(
                f"Invalid output geometry: "
                f"{properties['routing_key']}"
            )

        features.append({
            "type": "Feature",
            "id": properties["routing_key"],
            "properties": properties,
            "geometry": mapping(geometry),
        })

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT_PATH.open(
        "w",
        encoding="utf-8",
    ) as file:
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

    print(f"Output: {OUTPUT_PATH.relative_to(ROOT)}")
    print(f"Features: {len(features):,}")

    print(
        f"File size: "
        f"{OUTPUT_PATH.stat().st_size / 1e6:.4f} MB"
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    started = time.perf_counter()

    records = load_eircode_areas()

    admin.print_heading("GEOMETRY STATISTICS")

    eircode_coverage = print_geometry_statistics(
        records
    )

    admin.print_heading("LOADING ADMINISTRATIVE DATASETS")

    admin_datasets = {}

    for parent_type, (
        filename,
        expected_count,
    ) in ADMIN_DATASETS.items():
        admin_datasets[parent_type] = (
            load_admin_dataset(
                filename,
                expected_count,
            )
        )

        print(
            f"{filename:<30} "
            f"{len(admin_datasets[parent_type]):>3} features"
        )

    assign_admin_groupings(
        records,
        admin_datasets,
    )

    inspect_grouping_consistency(
        records,
        admin_datasets,
    )

    inspect_national_coverage(
        eircode_coverage,
        admin_datasets["county"],
    )

    admin.print_heading("PREFIX DISTRIBUTION")

    prefix_counts = Counter(
        record["properties"]["prefix"]
        for record in records
    )

    for prefix, count in sorted(
        prefix_counts.items()
    ):
        print(f"  {prefix}: {count}")

    write_geojson(records)

    admin.print_heading("PROCESSING COMPLETE")

    print(f"Routing keys: {len(records):,}")
    print(f"Unique prefixes: {len(prefix_counts)}")

    print(
        f"Elapsed: "
        f"{time.perf_counter() - started:.2f}s"
    )


if __name__ == "__main__":
    main()