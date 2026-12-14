"""
Clean Norway's area code regions and write the production GeoJSON.

Rebuilds the Voronoi regions from the generate step, then reassigns
secondary components that share a border with another code and hold at
most MAX_FRAGMENT_OBSERVATIONS observations (stray numbers and coastal
Voronoi slivers cut off by water). Each goes to the neighbouring code it
shares the longest border with. Passes repeat until no such component is
left, so a fragment is never merged into another fragment that is itself
being moved. Islands and secondary components with more observations
(e.g. 72 on Fosen, 67 in both Bærum and Romerike) are kept.

The 1-digit dataset is dissolved from the cleaned codes, so both levels
share their borders.

Inputs:
    process/generate-area-code-regions.py (and its inputs)

Outputs:
    data/intermediate/countries/norway/area-codes/
        cleaned-area-codes.png

    public/data/countries/norway/geojson/
        area-codes.geojson
        area-codes-1-digit.geojson

Usage:
    python scripts/countries/europe/norway/process/clean-area-code-regions.py
"""

import importlib.util
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from shapely import STRtree, coverage_union_all, intersects_xy, prepare
from shapely.ops import unary_union


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/norway/area-codes"
GEOJSON_DIR = ROOT / "public/data/countries/norway/geojson"

VISUALIZATION_PATH = DATA_DIR / "cleaned-area-codes.png"
AREA_CODES_PATH = GEOJSON_DIR / "area-codes.geojson"
ONE_DIGIT_PATH = GEOJSON_DIR / "area-codes-1-digit.geojson"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


generator = load_module(
    "generate_area_code_regions",
    Path(__file__).parent / "generate-area-code-regions.py",
)

print_heading = generator.print_heading

MAX_FRAGMENT_OBSERVATIONS = 3

EXPECTED_REASSIGNMENTS = 466

# Share of observations inside the coastline that lie in their own code's region.
# Lower than Ireland's 99.5%: Norway has many scattered stray numbers (1-3 in
# another code's territory), and those are exactly what the cleaning removes.
MIN_OBSERVATION_AGREEMENT = 0.975

EXPECTED_ONE_DIGIT_CODES = ["2", "3", "5", "6", "7"]


def list_components(regions, points):
    """Every polygon component, marking the fragments to reassign."""
    components = []

    for code in sorted(regions):
        polygons = sorted(
            generator.iter_polygons(regions[code]),
            key=lambda polygon: polygon.area,
            reverse=True,
        )

        xy = points[code]

        for index, polygon in enumerate(polygons):
            observations = None

            if index > 0:
                prepare(polygon)
                observations = int(intersects_xy(polygon, xy[:, 0], xy[:, 1]).sum())

            components.append({
                "code": code,
                "geometry": polygon,
                "observations": observations,
                "candidate": index > 0 and observations <= MAX_FRAGMENT_OBSERVATIONS,
            })

    tree = STRtree([component["geometry"] for component in components])

    for component in components:
        component["destination"] = None

        if not component["candidate"]:
            continue

        borders = []

        for candidate in tree.query(component["geometry"], predicate="intersects"):
            other = components[int(candidate)]

            if other["code"] == component["code"]:
                continue

            shared = component["geometry"].boundary.intersection(other["geometry"].boundary).length

            if shared > 0:
                borders.append((shared, int(candidate)))

        # Islands (no shared border) are kept.
        if borders:
            component["destination"] = max(borders)[1]

    return components


def resolve_destination(components, index):
    """Follow fragment-to-fragment chains to a kept component."""
    visited = []

    while components[index]["destination"] is not None:
        if index in visited:
            # Break a cycle at its largest member, which is kept.
            cycle = visited[visited.index(index):]
            return max(cycle, key=lambda item: components[item]["geometry"].area)

        visited.append(index)
        index = components[index]["destination"]

    return index


def reassign_fragments(regions, records):
    print_heading("REASSIGNING FRAGMENTS")

    points = defaultdict(list)

    for record in records:
        points[record["area_code"]].append((record["x"], record["y"]))

    points = {code: np.array(values) for code, values in points.items()}

    total = 0
    moved_km2 = 0.0
    iteration = 0

    while True:
        iteration += 1
        components = list_components(regions, points)

        final_codes = []
        moved = 0
        moved_observations = 0

        for index, component in enumerate(components):
            code = component["code"]

            if component["destination"] is not None:
                target = resolve_destination(components, index)

                if target != index:
                    code = components[target]["code"]

            if code != component["code"]:
                moved += 1
                moved_observations += component["observations"]
                moved_km2 += component["geometry"].area / 1e6

            final_codes.append(code)

        print(f"Iteration {iteration}: {moved} fragments moved ({moved_observations} observations)")

        if moved == 0:
            break

        grouped = defaultdict(list)

        for component, code in zip(components, final_codes):
            grouped[code].append(component["geometry"])

        regions = {
            code: generator.polygonal(unary_union(polygons))
            for code, polygons in sorted(grouped.items())
        }

        total += moved

    print(f"\nReassigned components: {total} ({moved_km2:,.1f} km²)")

    if total != EXPECTED_REASSIGNMENTS:
        raise ValueError(f"Expected {EXPECTED_REASSIGNMENTS} reassignments, found {total}")

    return regions, total


def validate(regions, records, boundary):
    print_heading("VALIDATION")

    if len(regions) != generator.EXPECTED_AREA_CODES:
        raise ValueError("Unexpected area code count")

    covered = unary_union(list(regions.values()))
    uncovered_km2 = boundary.difference(covered).area / 1e6
    overlap_km2 = (sum(geometry.area for geometry in regions.values()) - covered.area) / 1e6

    print(f"Uncovered area: {uncovered_km2:.6f} km²")
    print(f"Overlap area:   {overlap_km2:.6f} km²")

    if uncovered_km2 > 0.01 or overlap_km2 > 0.01:
        raise ValueError("Cleaned regions do not cover Norway exactly")

    agreeing = 0
    prepare(boundary)
    inside = [
        record
        for record in records
        if intersects_xy(boundary, record["x"], record["y"])
    ]

    print(f"Observations outside the coastline (not counted): {len(records) - len(inside):,}")

    for code, geometry in regions.items():
        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(f"Invalid geometry for {code}")

        prepare(geometry)
        xy = np.array([(record["x"], record["y"]) for record in inside if record["area_code"] == code])
        agreeing += int(intersects_xy(geometry, xy[:, 0], xy[:, 1]).sum())

    agreement = agreeing / len(inside)
    print(f"Observation agreement: {agreement:.4%}")

    if agreement < MIN_OBSERVATION_AGREEMENT:
        raise ValueError(f"Observation agreement below {MIN_OBSERVATION_AGREEMENT:.1%}")

    return agreement


def dissolve_one_digit(regions):
    grouped = defaultdict(list)

    for code, geometry in regions.items():
        grouped[code[0]].append(geometry)

    one_digit = {
        prefix: generator.polygonal(coverage_union_all(geometries))
        for prefix, geometries in grouped.items()
    }

    if sorted(one_digit) != EXPECTED_ONE_DIGIT_CODES:
        raise ValueError(f"Unexpected 1-digit codes: {sorted(one_digit)}")

    return one_digit


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    _, boundary = generator.inspection.load_counties()

    records = generator.load_observations()
    regions = generator.generate_regions(records, boundary)
    regions, reassigned = reassign_fragments(regions, records)
    agreement = validate(regions, records, boundary)
    one_digit = dissolve_one_digit(regions)

    print_heading("OUTPUT")
    generator.write_geojson(AREA_CODES_PATH, regions)
    generator.write_geojson(ONE_DIGIT_PATH, one_digit)
    generator.save_visualization(VISUALIZATION_PATH, regions, records, "Cleaned area codes")

    print_heading("PROCESSING SUMMARY")
    print(f"Area codes: {len(regions)}")
    print(f"1-digit codes: {len(one_digit)}")
    print(f"Reassigned components: {reassigned}")
    print(f"Observation agreement: {agreement:.4%}")
    print("Geometry: Voronoi regions clipped to the post-reform coastline, rounded to 6 decimals")


if __name__ == "__main__":
    main()
