"""
Evaluate coverage-preserving simplification of Iceland's
administrative boundaries.

Inputs:
    data/raw/countries/iceland/humdata/isl_admin0.geojson
    data/raw/countries/iceland/humdata/isl_admin1.geojson
    data/raw/countries/iceland/humdata/isl_admin2.geojson

Dependencies:
    inspect/humdata-coverage.py

Outputs:
    Console simplification comparison report.

Usage:
    python scripts/countries/europe/iceland/inspect/admin-simplification.py
"""

import importlib.util
import json
import time
from collections import Counter
from pathlib import Path

import numpy as np

from pyproj import Transformer
from shapely import (
    coverage_is_valid,
    coverage_simplify,
    get_num_coordinates,
)
from shapely.geometry import mapping
from shapely.ops import transform, unary_union


ROOT = Path(__file__).resolve().parents[5]

INSPECTION_PATH = (
    Path(__file__).parent / "admin-coverage.py"
)

SPEC = importlib.util.spec_from_file_location(
    "humdata_coverage",
    INSPECTION_PATH,
)

inspection = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(inspection)


TOLERANCES = [10, 25, 50, 100]

REGION_OVERRIDES = {
    "Garðabær": "ISL.002",
    "Hafnarfjarðarkaupstaður": "ISL.002",
    "Kópavogsbær": "ISL.002",
    "Sveitarfélagið Hornafjörður": "ISL.005",
}

NAME_OVERRIDES = {
    "Eyja- Og Miklaholtshreppur":
        "Eyja- og Miklaholtshreppur",

    "Grímsnes- Og Grafningshreppur":
        "Grímsnes- og Grafningshreppur",

    "Skeiða- Og Gnúpverjahreppur":
        "Skeiða- og Gnúpverjahreppur",

    "Húnaþing Vestra":
        "Húnaþing vestra",

    "Rangárþing Eystra":
        "Rangárþing eystra",

    "Rangárþing Ytra":
        "Rangárþing ytra",
}

INVERSE_TRANSFORMER = Transformer.from_crs(
    inspection.EQUAL_AREA_CRS,
    "EPSG:4326",
    always_xy=True,
)


def print_heading(title):
    inspection.print_heading(title)


def km2(area):
    return area / 1_000_000


def count_polygons(geometry):
    return sum(
        1 for _ in inspection.iter_polygons(geometry)
    )


def get_geometries(records):
    return [
        record["geometry"]
        for record in records
    ]


def apply_corrections(regions, municipalities):
    print_heading("ADMINISTRATIVE CORRECTIONS")

    regions_by_id = {
        region["id"]: region
        for region in regions
    }

    municipality_names = {
        municipality["name"]
        for municipality in municipalities
    }

    unknown_overrides = (
        set(REGION_OVERRIDES) - municipality_names
    )

    if unknown_overrides:
        raise ValueError(
            f"Unknown region overrides: {unknown_overrides}"
        )

    unknown_names = (
        set(NAME_OVERRIDES) - municipality_names
    )

    if unknown_names:
        raise ValueError(
            f"Unknown name overrides: {unknown_names}"
        )

    corrected = []

    for municipality in municipalities:
        original_name = municipality["name"]

        original_region_id = (
            municipality["properties"]["adm1_pcode"]
        )

        region_id = REGION_OVERRIDES.get(
            original_name,
            original_region_id,
        )

        if region_id not in regions_by_id:
            raise ValueError(
                f"Unknown region ID: {region_id}"
            )

        region = regions_by_id[region_id]

        name = NAME_OVERRIDES.get(
            original_name,
            original_name,
        )

        if region_id != original_region_id:
            original_region = regions_by_id[
                original_region_id
            ]

            print(
                f"{original_name}: "
                f"{original_region['name']} -> "
                f"{region['name']}"
            )

        if name != original_name:
            print(
                f"Name: {original_name} -> {name}"
            )

        corrected.append({
            "id": municipality["id"],
            "name": name,
            "region": region["name"],
            "region_id": region_id,
            "geometry": municipality["geometry"],
        })

    ids = {
        record["id"]
        for record in corrected
    }

    names = {
        record["name"].casefold()
        for record in corrected
    }

    if len(ids) != len(corrected):
        raise ValueError("Duplicate municipality IDs")

    if len(names) != len(corrected):
        raise ValueError("Duplicate municipality names")

    counts = Counter(
        record["region"]
        for record in corrected
    )

    print("\nCorrected region counts:")

    for region in sorted(
        regions,
        key=lambda record: record["name"].casefold(),
    ):
        name = region["name"]

        print(f"  {name:<25} {counts[name]:>3}")

    return corrected


def dissolve_regions(regions, municipalities):
    dissolved_regions = []

    for region in regions:
        children = [
            municipality["geometry"]
            for municipality in municipalities
            if municipality["region_id"] == region["id"]
        ]

        if not children:
            raise ValueError(
                f"No municipalities in {region['name']}"
            )

        geometry = unary_union(children)

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(
                f"Invalid dissolved region: {region['name']}"
            )

        dissolved_regions.append({
            "id": region["id"],
            "name": region["name"],
            "geometry": geometry,
        })

    return dissolved_regions


def estimate_geojson_size(records):
    features = []

    for record in records:
        geometry = transform(
            INVERSE_TRANSFORMER.transform,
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

    data = {
        "type": "FeatureCollection",
        "features": features,
    }

    serialized = json.dumps(
        data,
        ensure_ascii=False,
        separators=(",", ":"),
    )

    return len(serialized.encode("utf-8")) / 1e6


def get_statistics(records):
    geometries = get_geometries(records)

    return {
        "features": len(records),

        "coordinates": sum(
            get_num_coordinates(geometry)
            for geometry in geometries
        ),

        "polygons": sum(
            count_polygons(geometry)
            for geometry in geometries
        ),

        "invalid": sum(
            not geometry.is_valid
            for geometry in geometries
        ),

        "empty": sum(
            geometry.is_empty
            for geometry in geometries
        ),

        "coverage_valid": bool(
            coverage_is_valid(geometries)
        ),

        "size_mb": estimate_geojson_size(records),
    }


def print_statistics(label, statistics):
    print(f"\n{label}")
    print(f"  Features: {statistics['features']:,}")
    print(f"  Coordinates: {statistics['coordinates']:,}")
    print(f"  Polygons: {statistics['polygons']:,}")
    print(f"  Invalid: {statistics['invalid']:,}")
    print(f"  Empty: {statistics['empty']:,}")
    print(f"  Valid coverage: {statistics['coverage_valid']}")
    print(f"  Estimated size: {statistics['size_mb']:.4f} MB")


def compare_features(original, simplified):
    original_by_id = {
        record["id"]: record
        for record in original
    }

    area_changes = []
    component_changes = []

    for record in simplified:
        original_record = original_by_id[record["id"]]

        original_geometry = original_record["geometry"]
        simplified_geometry = record["geometry"]

        area_change = (
            abs(
                simplified_geometry.area
                - original_geometry.area
            )
            / original_geometry.area
            * 100
        )

        area_changes.append({
            "name": record["name"],
            "percentage": area_change,
        })

        original_components = count_polygons(
            original_geometry
        )

        simplified_components = count_polygons(
            simplified_geometry
        )

        if original_components != simplified_components:
            component_changes.append({
                "name": record["name"],
                "original": original_components,
                "simplified": simplified_components,
            })

    worst = max(
        area_changes,
        key=lambda entry: entry["percentage"],
    )

    mean_change = (
        sum(
            entry["percentage"]
            for entry in area_changes
        )
        / len(area_changes)
    )

    return {
        "mean_area_change": mean_change,
        "max_area_change": worst["percentage"],
        "max_area_change_name": worst["name"],
        "component_changes": component_changes,
    }


def print_comparison(label, comparison):
    print(f"\n{label}")

    print(
        f"  Mean absolute area change: "
        f"{comparison['mean_area_change']:.6f}%"
    )

    print(
        f"  Maximum absolute area change: "
        f"{comparison['max_area_change']:.6f}% "
        f"({comparison['max_area_change_name']})"
    )

    changes = comparison["component_changes"]

    print(
        f"  Features with changed component counts: "
        f"{len(changes):,}"
    )

    for change in changes:
        print(
            f"    {change['name']}: "
            f"{change['original']:,} -> "
            f"{change['simplified']:,}"
        )


def simplify_municipalities(municipalities, tolerance):
    geometries = np.array(
        get_geometries(municipalities),
        dtype=object,
    )

    simplified_geometries = coverage_simplify(
        geometries,
        tolerance=tolerance,
        simplify_boundary=True,
    )

    return [
        {
            **municipality,
            "geometry": geometry,
        }
        for municipality, geometry in zip(
            municipalities,
            simplified_geometries,
        )
    ]


def compare_national_coverage(national, municipalities):
    geometries = get_geometries(municipalities)

    coverage = unary_union(geometries)

    summed_area = sum(
        geometry.area
        for geometry in geometries
    )

    overlap = max(
        0,
        summed_area - coverage.area,
    )

    missing = national.difference(coverage).area
    outside = coverage.difference(national).area

    symmetric_difference = missing + outside

    net_area_change = (
        (coverage.area - national.area)
        / national.area
        * 100
    )

    relative_difference = (
        symmetric_difference
        / national.area
        * 100
    )

    return {
        "area_km2": km2(coverage.area),
        "overlap_km2": km2(overlap),
        "missing_km2": km2(missing),
        "outside_km2": km2(outside),
        "symmetric_difference_km2":
            km2(symmetric_difference),
        "relative_difference": relative_difference,
        "net_area_change": net_area_change,
        "components": count_polygons(coverage),
    }


def print_national_comparison(comparison):
    print("\nNational coverage comparison")

    print(
        f"  Coverage area: "
        f"{comparison['area_km2']:,.6f} km²"
    )

    print(
        f"  Internal overlap: "
        f"{comparison['overlap_km2']:,.6f} km²"
    )

    print(
        f"  Missing relative to ADM0: "
        f"{comparison['missing_km2']:,.6f} km²"
    )

    print(
        f"  Outside relative to ADM0: "
        f"{comparison['outside_km2']:,.6f} km²"
    )

    print(
        f"  Symmetric difference: "
        f"{comparison['symmetric_difference_km2']:,.6f} km²"
    )

    print(
        f"  Relative symmetric difference: "
        f"{comparison['relative_difference']:.6f}%"
    )

    print(
        f"  Net area change: "
        f"{comparison['net_area_change']:+.6f}%"
    )

    print(
        f"  National polygon components: "
        f"{comparison['components']:,}"
    )


def evaluate_candidate(
    tolerance,
    national,
    original_regions,
    original_municipalities,
    original_region_stats,
    original_municipality_stats,
):
    print_heading(
        f"SIMPLIFICATION CANDIDATE - {tolerance} METRES"
    )

    start_time = time.perf_counter()

    municipalities = simplify_municipalities(
        original_municipalities,
        tolerance,
    )

    municipality_stats = get_statistics(
        municipalities
    )

    print_statistics(
        "Municipalities",
        municipality_stats,
    )

    if (
        municipality_stats["invalid"]
        or municipality_stats["empty"]
        or not municipality_stats["coverage_valid"]
    ):
        print("\nCandidate rejected: invalid coverage.")
        return None

    regions = dissolve_regions(
        original_regions,
        municipalities,
    )

    region_stats = get_statistics(regions)

    print_statistics(
        "Regions",
        region_stats,
    )

    municipality_comparison = compare_features(
        original_municipalities,
        municipalities,
    )

    region_comparison = compare_features(
        original_regions,
        regions,
    )

    print_comparison(
        "Municipality geometry changes",
        municipality_comparison,
    )

    print_comparison(
        "Region geometry changes",
        region_comparison,
    )

    national_comparison = compare_national_coverage(
        national,
        municipalities,
    )

    print_national_comparison(
        national_comparison
    )

    original_coordinates = (
        original_region_stats["coordinates"]
        + original_municipality_stats["coordinates"]
    )

    simplified_coordinates = (
        region_stats["coordinates"]
        + municipality_stats["coordinates"]
    )

    coordinate_reduction = (
        1
        - simplified_coordinates / original_coordinates
    ) * 100

    total_size = (
        region_stats["size_mb"]
        + municipality_stats["size_mb"]
    )

    print("\nCombined results")

    print(
        f"  Coordinates: "
        f"{simplified_coordinates:,}"
    )

    print(
        f"  Coordinate reduction: "
        f"{coordinate_reduction:.4f}%"
    )

    print(
        f"  Estimated total size: "
        f"{total_size:.4f} MB"
    )

    print(
        f"  Elapsed: "
        f"{time.perf_counter() - start_time:.2f}s"
    )

    return {
        "tolerance": tolerance,
        "coordinates": simplified_coordinates,
        "reduction": coordinate_reduction,
        "size_mb": total_size,

        "max_municipality_change":
            municipality_comparison["max_area_change"],

        "max_region_change":
            region_comparison["max_area_change"],

        "national_difference":
            national_comparison["relative_difference"],

        "component_changes": (
            len(municipality_comparison["component_changes"])
            + len(region_comparison["component_changes"])
        ),

        "valid": (
            municipality_stats["coverage_valid"]
            and region_stats["coverage_valid"]
            and region_stats["invalid"] == 0
            and region_stats["empty"] == 0
        ),
    }


def print_summary(
    candidates,
    original_region_stats,
    original_municipality_stats,
):
    print_heading("SIMPLIFICATION SUMMARY")

    original_coordinates = (
        original_region_stats["coordinates"]
        + original_municipality_stats["coordinates"]
    )

    original_size = (
        original_region_stats["size_mb"]
        + original_municipality_stats["size_mb"]
    )

    print(
        f"{'Tolerance':<12}"
        f"{'Coordinates':>14}"
        f"{'Reduction':>12}"
        f"{'Size MB':>12}"
        f"{'Max mun. %':>13}"
        f"{'Max reg. %':>13}"
        f"{'Nat. diff %':>13}"
        f"{'Comp. chg.':>12}"
        f"{'Valid':>8}"
    )

    print(
        f"{'Original':<12}"
        f"{original_coordinates:>14,}"
        f"{0:>11.2f}%"
        f"{original_size:>12.4f}"
        f"{0:>13.6f}"
        f"{0:>13.6f}"
        f"{0:>13.6f}"
        f"{0:>12}"
        f"{'Yes':>8}"
    )

    for candidate in candidates:
        tolerance = f"{candidate['tolerance']} m"

        valid = (
            "Yes" if candidate["valid"] else "No"
        )

        print(
            f"{tolerance:<12}"
            f"{candidate['coordinates']:>14,}"
            f"{candidate['reduction']:>11.2f}%"
            f"{candidate['size_mb']:>12.4f}"
            f"{candidate['max_municipality_change']:>13.6f}"
            f"{candidate['max_region_change']:>13.6f}"
            f"{candidate['national_difference']:>13.6f}"
            f"{candidate['component_changes']:>12}"
            f"{valid:>8}"
        )


def main():
    start_time = time.perf_counter()

    print_heading("LOADING ADMINISTRATIVE DATASETS")

    adm0 = inspection.load_dataset(0)
    adm1 = inspection.load_dataset(1)
    adm2 = inspection.load_dataset(2)

    national = unary_union(
        get_geometries(adm0)
    )

    municipalities = apply_corrections(
        adm1,
        adm2,
    )

    regions = dissolve_regions(
        adm1,
        municipalities,
    )

    print_heading("CORRECTED ORIGINAL GEOMETRIES")

    original_municipality_stats = get_statistics(
        municipalities
    )

    original_region_stats = get_statistics(
        regions
    )

    print_statistics(
        "Municipalities",
        original_municipality_stats,
    )

    print_statistics(
        "Regions",
        original_region_stats,
    )

    if not original_municipality_stats["coverage_valid"]:
        raise ValueError(
            "Original municipality coverage is invalid"
        )

    if not original_region_stats["coverage_valid"]:
        raise ValueError(
            "Corrected region coverage is invalid"
        )

    original_national_comparison = (
        compare_national_coverage(
            national,
            municipalities,
        )
    )

    print_national_comparison(
        original_national_comparison
    )

    candidates = []

    for tolerance in TOLERANCES:
        candidate = evaluate_candidate(
            tolerance,
            national,
            regions,
            municipalities,
            original_region_stats,
            original_municipality_stats,
        )

        if candidate is not None:
            candidates.append(candidate)

    print_summary(
        candidates,
        original_region_stats,
        original_municipality_stats,
    )

    print_heading("INSPECTION COMPLETE")

    print("No source files were modified.")
    print("No output files were written.")

    print(
        f"Total elapsed: "
        f"{time.perf_counter() - start_time:.2f}s"
    )


if __name__ == "__main__":
    main()