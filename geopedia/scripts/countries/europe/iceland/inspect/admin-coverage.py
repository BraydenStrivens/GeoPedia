"""
Inspect Iceland's HumData administrative coverage and hierarchy.

Inputs:
    data/raw/countries/iceland/humdata/isl_admin0.geojson
    data/raw/countries/iceland/humdata/isl_admin1.geojson
    data/raw/countries/iceland/humdata/isl_admin2.geojson

Outputs:
    Console coverage and hierarchy report.

Usage:
    python scripts/countries/europe/iceland/inspect/humdata-coverage.py
"""

import json
import time
from collections import Counter
from pathlib import Path

from pyproj import CRS, Transformer
from shapely import make_valid
from shapely.geometry import shape
from shapely.ops import transform, unary_union


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/iceland/humdata"

EQUAL_AREA_CRS = CRS.from_proj4(
    "+proj=laea +lat_0=65 +lon_0=-19 "
    "+datum=WGS84 +units=m +no_defs"
)

TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    EQUAL_AREA_CRS,
    always_xy=True,
)


def print_heading(title):
    print()
    print("=" * 80)
    print(title)
    print("=" * 80)


def km2(area):
    return area / 1_000_000


def iter_polygons(geometry):
    if geometry.is_empty:
        return

    if geometry.geom_type == "Polygon":
        yield geometry

    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from iter_polygons(part)


def polygonal_geometry(geometry):
    if not geometry.is_valid:
        geometry = make_valid(geometry)

    polygons = list(iter_polygons(geometry))

    if not polygons:
        raise ValueError("No polygonal geometry")

    result = unary_union(polygons)

    if result.is_empty or not result.is_valid:
        raise ValueError("Invalid polygonal geometry")

    return result


def load_dataset(level):
    path = RAW_DIR / f"isl_admin{level}.geojson"

    with path.open("r", encoding="utf-8-sig") as file:
        data = json.load(file)

    records = []
    repaired = 0

    for feature in data["features"]:
        properties = feature["properties"]

        geometry = transform(
            TRANSFORMER.transform,
            shape(feature["geometry"]),
        )

        if not geometry.is_valid:
            repaired += 1

        geometry = polygonal_geometry(geometry)

        records.append({
            "id": properties[f"adm{level}_pcode"],
            "name": properties[f"adm{level}_name"],
            "properties": properties,
            "geometry": geometry,
        })

    print(
        f"ADM{level}: {len(records):,} features | "
        f"{repaired:,} projected geometries repaired"
    )

    return records


def inspect_coverage(label, records, national):
    print_heading(f"{label} - NATIONAL COVERAGE")

    geometries = [
        record["geometry"]
        for record in records
    ]

    summed_area = sum(
        geometry.area
        for geometry in geometries
    )

    coverage = unary_union(geometries)

    overlap = max(
        0,
        summed_area - coverage.area,
    )

    missing = national.difference(coverage)
    outside = coverage.difference(national)

    covered_area = national.intersection(coverage).area

    print(f"Features: {len(records):,}")
    print(f"Summed area: {km2(summed_area):,.6f} km²")
    print(f"Union area: {km2(coverage.area):,.6f} km²")
    print(f"Internal overlap: {km2(overlap):,.6f} km²")
    print(f"Missing coverage: {km2(missing.area):,.6f} km²")
    print(f"Outside coverage: {km2(outside.area):,.6f} km²")

    print(
        f"National coverage: "
        f"{covered_area / national.area * 100:.8f}%"
    )

    return coverage


def inspect_hierarchy(regions, municipalities):
    print_heading("MUNICIPALITY-TO-REGION HIERARCHY")

    regions_by_id = {
        region["id"]: region
        for region in regions
    }

    declared_counts = Counter()
    spatial_counts = Counter()

    mismatches = []
    low_overlap = []
    best_percentages = []

    for municipality in municipalities:
        geometry = municipality["geometry"]

        declared_id = municipality["properties"]["adm1_pcode"]

        declared_region = regions_by_id.get(declared_id)

        if declared_region is None:
            raise ValueError(
                f"Unknown parent code: {declared_id}"
            )

        overlaps = [
            (
                region,
                geometry.intersection(
                    region["geometry"]
                ).area,
            )
            for region in regions
        ]

        best_region, best_area = max(
            overlaps,
            key=lambda item: item[1],
        )

        declared_area = next(
            area
            for region, area in overlaps
            if region["id"] == declared_id
        )

        declared_percentage = (
            declared_area / geometry.area * 100
        )

        best_percentage = (
            best_area / geometry.area * 100
        )

        declared_counts[declared_region["name"]] += 1
        spatial_counts[best_region["name"]] += 1

        best_percentages.append(best_percentage)

        result = {
            "name": municipality["name"],
            "declared": declared_region["name"],
            "declared_percentage": declared_percentage,
            "spatial": best_region["name"],
            "spatial_percentage": best_percentage,
        }

        if declared_id != best_region["id"]:
            mismatches.append(result)

        if best_percentage < 99.9:
            low_overlap.append(result)

    print(
        f"Municipalities inspected: "
        f"{len(municipalities):,}"
    )

    print(f"Parent mismatches: {len(mismatches):,}")

    print(
        f"Mean best overlap: "
        f"{sum(best_percentages) / len(best_percentages):.6f}%"
    )

    print(
        f"Minimum best overlap: "
        f"{min(best_percentages):.6f}%"
    )

    print("\nDeclared versus spatial parent counts:")

    print(
        f"{'Region':<25}"
        f"{'Declared':>12}"
        f"{'Spatial':>12}"
    )

    for region in sorted(
        regions,
        key=lambda record: record["name"],
    ):
        name = region["name"]

        print(
            f"{name:<25}"
            f"{declared_counts[name]:>12}"
            f"{spatial_counts[name]:>12}"
        )

    print("\nParent mismatches:")

    if not mismatches:
        print("  None")

    for result in mismatches:
        print(f"\n  {result['name']}")

        print(
            f"    Declared: {result['declared']} "
            f"({result['declared_percentage']:.6f}%)"
        )

        print(
            f"    Spatial:  {result['spatial']} "
            f"({result['spatial_percentage']:.6f}%)"
        )

    print("\nMunicipalities with best overlap below 99.9%:")

    if not low_overlap:
        print("  None")

    for result in low_overlap:
        print(
            f"  {result['name']}: "
            f"{result['spatial']} "
            f"({result['spatial_percentage']:.6f}%)"
        )


def inspect_region_dissolves(regions, municipalities):
    print_heading("REGIONS VS DECLARED MUNICIPALITY DISSOLVES")

    print(
        f"{'Region':<25}"
        f"{'Children':>9}"
        f"{'Missing km²':>15}"
        f"{'Outside km²':>15}"
        f"{'Agreement':>12}"
    )

    for region in sorted(
        regions,
        key=lambda record: record["name"],
    ):
        children = [
            municipality["geometry"]
            for municipality in municipalities
            if municipality["properties"]["adm1_pcode"]
            == region["id"]
        ]

        dissolved = unary_union(children)

        geometry = region["geometry"]

        missing = geometry.difference(dissolved).area
        outside = dissolved.difference(geometry).area

        intersection = geometry.intersection(dissolved).area
        union = geometry.union(dissolved).area

        agreement = (
            intersection / union * 100
            if union > 0
            else 0
        )

        print(
            f"{region['name']:<25}"
            f"{len(children):>9}"
            f"{km2(missing):>15.6f}"
            f"{km2(outside):>15.6f}"
            f"{agreement:>11.6f}%"
        )


def inspect_suspect_municipalities(regions, municipalities):
    print_heading("CAPITAL REGION ASSIGNMENT INSPECTION")

    suspect_names = {
        "Garðabær",
        "Hafnarfjarðarkaupstaður",
        "Kópavogsbær",
    }

    for municipality in municipalities:
        if municipality["name"] not in suspect_names:
            continue

        geometry = municipality["geometry"]

        print(f"\n{municipality['name']}")
        print(f"  Area: {km2(geometry.area):,.6f} km²")

        for region in regions:
            overlap = geometry.intersection(
                region["geometry"]
            ).area

            if overlap <= 0:
                continue

            print(
                f"  {region['name']}: "
                f"{km2(overlap):,.6f} km² "
                f"({overlap / geometry.area * 100:.6f}%)"
            )


def main():
    start_time = time.perf_counter()

    print_heading("LOADING ADMINISTRATIVE DATASETS")

    adm0 = load_dataset(0)
    adm1 = load_dataset(1)
    adm2 = load_dataset(2)

    national = unary_union([
        record["geometry"]
        for record in adm0
    ])

    print_heading("NATIONAL REFERENCE")

    print(f"Area: {km2(national.area):,.6f} km²")

    print(
        f"Polygon components: "
        f"{len(list(iter_polygons(national))):,}"
    )

    adm1_coverage = inspect_coverage(
        "ADM1",
        adm1,
        national,
    )

    adm2_coverage = inspect_coverage(
        "ADM2",
        adm2,
        national,
    )

    print_heading("ADM1 VS ADM2 COVERAGE")

    print(
        f"ADM1-only area: "
        f"{km2(adm1_coverage.difference(adm2_coverage).area):,.6f} km²"
    )

    print(
        f"ADM2-only area: "
        f"{km2(adm2_coverage.difference(adm1_coverage).area):,.6f} km²"
    )

    print(
        f"Symmetric difference: "
        f"{km2(adm1_coverage.symmetric_difference(adm2_coverage).area):,.6f} km²"
    )

    inspect_hierarchy(adm1, adm2)

    inspect_region_dissolves(adm1, adm2)

    inspect_suspect_municipalities(adm1, adm2)

    print_heading("INSPECTION COMPLETE")

    print("No source geometries were modified.")
    print("No files were written.")

    print(
        f"Elapsed: "
        f"{time.perf_counter() - start_time:.2f}s"
    )


if __name__ == "__main__":
    main()