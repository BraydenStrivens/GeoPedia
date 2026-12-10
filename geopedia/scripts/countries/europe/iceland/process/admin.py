"""
Process Iceland's administrative boundaries for GeoPedia.

Inputs:
    data/raw/countries/iceland/humdata/isl_admin0.geojson
    data/raw/countries/iceland/humdata/isl_admin1.geojson
    data/raw/countries/iceland/humdata/isl_admin2.geojson

Dependencies:
    inspect/humdata-coverage.py
    inspect/admin-simplification.py

Outputs:
    public/data/countries/iceland/geojson/regions.geojson
    public/data/countries/iceland/geojson/municipalities.geojson

Processing:
    - Correct statistical region assignments.
    - Normalize municipality names.
    - Preserve original HumData P-codes.
    - Simplify municipal coverage at 50 metres.
    - Dissolve municipalities into corrected regions.
    - Validate geometry, coverage, and administrative hierarchy.
    - Export compact WGS84 GeoJSON.

Usage:
    python scripts/countries/europe/iceland/process/admin.py
"""

import importlib.util
import json
import time
from collections import Counter
from pathlib import Path

from shapely import coverage_is_valid, get_num_coordinates
from shapely.geometry import mapping, shape
from shapely.ops import transform, unary_union


ROOT = Path(__file__).resolve().parents[5]

OUTPUT_DIR = (
    ROOT / "public/data/countries/iceland/geojson"
)

SIMPLIFICATION_PATH = (
    Path(__file__).resolve().parent.parent
    / "inspect/admin-simplification.py"
)

SPEC = importlib.util.spec_from_file_location(
    "admin_simplification",
    SIMPLIFICATION_PATH,
)

simplification = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(simplification)

inspection = simplification.inspection


SIMPLIFICATION_TOLERANCE = 50

EXPECTED_REGION_COUNT = 8
EXPECTED_MUNICIPALITY_COUNT = 62

EXPECTED_REGION_COUNTS = {
    "Austurland": 4,
    "Höfuðborgarsvæðið": 7,
    "Norðurland eystra": 11,
    "Norðurland vestra": 4,
    "Suðurland": 15,
    "Suðurnes": 4,
    "Vestfirðir": 8,
    "Vesturland": 9,
}

EXPECTED_NATIONAL_COMPONENTS = 6245

MAX_FEATURE_AREA_CHANGE_PERCENT = 1.0
MAX_NATIONAL_DIFFERENCE_PERCENT = 0.1

# Allow negligible floating-point differences.
MAX_OVERLAP_KM2 = 0.000001
MAX_HIERARCHY_DIFFERENCE_KM2 = 0.000001


def print_heading(title):
    inspection.print_heading(title)


def validate_records(records, expected_count, label):
    if len(records) != expected_count:
        raise ValueError(
            f"{label}: expected {expected_count} features, "
            f"found {len(records)}"
        )

    ids = [
        record["id"]
        for record in records
    ]

    names = [
        record["name"].casefold()
        for record in records
    ]

    if len(set(ids)) != len(ids):
        raise ValueError(
            f"{label}: duplicate IDs"
        )

    if len(set(names)) != len(names):
        raise ValueError(
            f"{label}: duplicate names"
        )

    for record in records:
        geometry = record["geometry"]

        if not record["id"] or not record["name"]:
            raise ValueError(
                f"{label}: missing ID or name"
            )

        if geometry.is_empty:
            raise ValueError(
                f"Empty geometry: {record['name']}"
            )

        if not geometry.is_valid:
            raise ValueError(
                f"Invalid geometry: {record['name']}"
            )

        if geometry.geom_type not in (
            "Polygon",
            "MultiPolygon",
        ):
            raise ValueError(
                f"Unexpected geometry type: "
                f"{record['name']} "
                f"({geometry.geom_type})"
            )

    geometries = simplification.get_geometries(
        records
    )

    if not coverage_is_valid(geometries):
        raise ValueError(
            f"{label}: invalid polygonal coverage"
        )

    print(
        f"{label}: {len(records):,} valid features, "
        "unique IDs and names, valid coverage"
    )


def validate_hierarchy(regions, municipalities):
    print_heading("ADMINISTRATIVE HIERARCHY VALIDATION")

    regions_by_id = {
        region["id"]: region
        for region in regions
    }

    counts = Counter()

    for municipality in municipalities:
        region_id = municipality["region_id"]

        if region_id not in regions_by_id:
            raise ValueError(
                f"Unknown parent region: {region_id}"
            )

        region = regions_by_id[region_id]

        if municipality["region"] != region["name"]:
            raise ValueError(
                f"Parent name mismatch: "
                f"{municipality['name']}"
            )

        counts[region["name"]] += 1

    if dict(counts) != EXPECTED_REGION_COUNTS:
        raise ValueError(
            f"Unexpected regional counts: {dict(counts)}"
        )

    maximum_difference = 0

    for region in sorted(
        regions,
        key=lambda record: record["name"].casefold(),
    ):
        children = [
            municipality["geometry"]
            for municipality in municipalities
            if municipality["region_id"] == region["id"]
        ]

        dissolved = unary_union(children)

        difference = (
            region["geometry"]
            .symmetric_difference(dissolved)
            .area
            / 1e6
        )

        maximum_difference = max(
            maximum_difference,
            difference,
        )

        if difference > MAX_HIERARCHY_DIFFERENCE_KM2:
            raise ValueError(
                f"Region dissolve mismatch: "
                f"{region['name']} "
                f"({difference:.9f} km²)"
            )

        print(
            f"  {region['name']:<25} "
            f"{len(children):>3} municipalities | "
            f"{difference:.9f} km² difference"
        )

    print(
        f"\nMaximum hierarchy difference: "
        f"{maximum_difference:.9f} km²"
    )

    print("Administrative hierarchy validated.")


def validate_geometry_changes(
    original,
    processed,
    label,
):
    comparison = simplification.compare_features(
        original,
        processed,
    )

    simplification.print_comparison(
        label,
        comparison,
    )

    if comparison["component_changes"]:
        raise ValueError(
            f"{label}: polygon component counts changed"
        )

    if (
        comparison["max_area_change"]
        > MAX_FEATURE_AREA_CHANGE_PERCENT
    ):
        raise ValueError(
            f"{label}: maximum area change exceeded"
        )


def validate_national_coverage(
    national,
    municipalities,
):
    comparison = (
        simplification.compare_national_coverage(
            national,
            municipalities,
        )
    )

    simplification.print_national_comparison(
        comparison
    )

    if (
        comparison["overlap_km2"]
        > MAX_OVERLAP_KM2
    ):
        raise ValueError(
            "Municipality coverage contains overlaps"
        )

    if (
        comparison["relative_difference"]
        > MAX_NATIONAL_DIFFERENCE_PERCENT
    ):
        raise ValueError(
            "National boundary difference exceeded"
        )

    if (
        comparison["components"]
        != EXPECTED_NATIONAL_COMPONENTS
    ):
        raise ValueError(
            "National polygon component count changed"
        )


def create_feature_collection(records):
    features = []

    for record in sorted(
        records,
        key=lambda record: record["name"].casefold(),
    ):
        geometry = transform(
            simplification.INVERSE_TRANSFORMER.transform,
            record["geometry"],
        )

        properties = {
            "admin_id": record["id"],
            "name": record["name"],
        }

        if "region_id" in record:
            properties["region"] = record["region"]
            properties["region_id"] = record["region_id"]

        features.append({
            "type": "Feature",
            "id": record["id"],
            "properties": properties,
            "geometry": mapping(geometry),
        })

    return {
        "type": "FeatureCollection",
        "features": features,
    }


def validate_feature_collection(
    data,
    expected_count,
    label,
):
    features = data["features"]

    if len(features) != expected_count:
        raise ValueError(
            f"{label}: incorrect exported feature count"
        )

    geometries = []
    coordinate_count = 0
    polygon_count = 0

    for feature in features:
        properties = feature["properties"]

        if feature["id"] != properties["admin_id"]:
            raise ValueError(
                f"Exported feature ID mismatch: "
                f"{properties['name']}"
            )

        geometry = shape(feature["geometry"])

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(
                f"Invalid exported geometry: "
                f"{properties['name']}"
            )

        min_x, min_y, max_x, max_y = geometry.bounds

        if not (
            -180 <= min_x <= max_x <= 180
            and -90 <= min_y <= max_y <= 90
        ):
            raise ValueError(
                f"Invalid WGS84 bounds: "
                f"{properties['name']}"
            )

        geometries.append(geometry)

        coordinate_count += get_num_coordinates(
            geometry
        )

        polygon_count += (
            simplification.count_polygons(geometry)
        )

    if not coverage_is_valid(geometries):
        raise ValueError(
            f"{label}: invalid exported WGS84 coverage"
        )

    print(f"\n{label}")
    print(f"  Features: {len(features):,}")
    print(f"  Coordinates: {coordinate_count:,}")
    print(f"  Polygon components: {polygon_count:,}")
    print("  Invalid geometries: 0")
    print("  Empty geometries: 0")
    print("  Valid WGS84 coverage: True")

    return geometries


def validate_exported_hierarchy(
    region_data,
    municipality_data,
):
    print_heading("EXPORTED HIERARCHY VALIDATION")

    municipality_features = (
        municipality_data["features"]
    )

    for region in region_data["features"]:
        region_id = region["id"]
        region_name = region["properties"]["name"]

        region_geometry = shape(region["geometry"])

        children = [
            shape(feature["geometry"])
            for feature in municipality_features
            if feature["properties"]["region_id"]
            == region_id
        ]

        dissolved = unary_union(children)

        difference = region_geometry.symmetric_difference(
            dissolved
        )

        projected_difference = transform(
            inspection.TRANSFORMER.transform,
            difference,
        )

        difference_km2 = (
            projected_difference.area / 1e6
        )

        if (
            difference_km2
            > MAX_HIERARCHY_DIFFERENCE_KM2
        ):
            raise ValueError(
                f"Exported hierarchy mismatch: "
                f"{region_name} "
                f"({difference_km2:.9f} km²)"
            )

        print(
            f"  {region_name:<25} "
            f"{difference_km2:.9f} km² difference"
        )

    print("\nExported hierarchy validated.")


def write_geojson(filename, data):
    path = OUTPUT_DIR / filename

    serialized = json.dumps(
        data,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    )

    path.write_text(
        serialized,
        encoding="utf-8",
    )

    size_mb = path.stat().st_size / 1e6

    print(
        f"{path.relative_to(ROOT)}\n"
        f"  Features: {len(data['features']):,}\n"
        f"  Size: {size_mb:.4f} MB"
    )

    return size_mb


def main():
    start_time = time.perf_counter()

    print_heading("LOADING ADMINISTRATIVE DATASETS")

    adm0 = inspection.load_dataset(0)
    adm1 = inspection.load_dataset(1)
    adm2 = inspection.load_dataset(2)

    national = unary_union(
        simplification.get_geometries(adm0)
    )

    original_municipalities = (
        simplification.apply_corrections(
            adm1,
            adm2,
        )
    )

    original_regions = (
        simplification.dissolve_regions(
            adm1,
            original_municipalities,
        )
    )

    print_heading("ORIGINAL GEOMETRY VALIDATION")

    validate_records(
        original_regions,
        EXPECTED_REGION_COUNT,
        "Regions",
    )

    validate_records(
        original_municipalities,
        EXPECTED_MUNICIPALITY_COUNT,
        "Municipalities",
    )

    print_heading("SIMPLIFYING MUNICIPAL COVERAGE")

    print(
        f"Simplification tolerance: "
        f"{SIMPLIFICATION_TOLERANCE} metres"
    )

    municipalities = (
        simplification.simplify_municipalities(
            original_municipalities,
            SIMPLIFICATION_TOLERANCE,
        )
    )

    regions = simplification.dissolve_regions(
        original_regions,
        municipalities,
    )

    print_heading("PROCESSED GEOMETRY VALIDATION")

    validate_records(
        regions,
        EXPECTED_REGION_COUNT,
        "Regions",
    )

    validate_records(
        municipalities,
        EXPECTED_MUNICIPALITY_COUNT,
        "Municipalities",
    )

    validate_hierarchy(
        regions,
        municipalities,
    )

    print_heading("GEOMETRY CHANGE VALIDATION")

    validate_geometry_changes(
        original_regions,
        regions,
        "Regions",
    )

    validate_geometry_changes(
        original_municipalities,
        municipalities,
        "Municipalities",
    )

    validate_national_coverage(
        national,
        municipalities,
    )

    print_heading("CREATING WGS84 FEATURE COLLECTIONS")

    region_data = create_feature_collection(
        regions
    )

    municipality_data = create_feature_collection(
        municipalities
    )

    print_heading("EXPORTED GEOMETRY VALIDATION")

    validate_feature_collection(
        region_data,
        EXPECTED_REGION_COUNT,
        "Regions",
    )

    validate_feature_collection(
        municipality_data,
        EXPECTED_MUNICIPALITY_COUNT,
        "Municipalities",
    )

    validate_exported_hierarchy(
        region_data,
        municipality_data,
    )

    print_heading("WRITING GEOJSON FILES")

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    region_size = write_geojson(
        "regions.geojson",
        region_data,
    )

    municipality_size = write_geojson(
        "municipalities.geojson",
        municipality_data,
    )

    print_heading("PROCESSING COMPLETE")

    print(f"Regions: {len(regions):,}")
    print(f"Municipalities: {len(municipalities):,}")

    print(
        f"Total features: "
        f"{len(regions) + len(municipalities):,}"
    )

    print(
        f"Combined file size: "
        f"{region_size + municipality_size:.4f} MB"
    )

    print(
        f"Simplification tolerance: "
        f"{SIMPLIFICATION_TOLERANCE} metres"
    )

    print("All geometry validations passed.")
    print("No raw source files were modified.")

    print(
        f"Elapsed: "
        f"{time.perf_counter() - start_time:.2f}s"
    )


if __name__ == "__main__":
    main()