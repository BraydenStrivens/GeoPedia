"""
Clean disconnected inland telephone area code components in Ireland.

Preserves:
    - The largest component of every area code.
    - Geographically disconnected islands.
    - Components touching the national boundary.

Reassigns:
    - Inland secondary components with neighboring area codes,
      using the longest shared boundary.

No geometry simplification is performed.

Inputs:
    data/intermediate/countries/ireland/area-codes/
        initial-area-codes.geojson
        component-inspection.csv
        spatial-filter-candidates.csv

Outputs:
    data/intermediate/countries/ireland/area-codes/
        cleaned-area-codes.geojson
        cleaned-area-code-prefixes.geojson
        cleaned-area-code-regions.png
        component-reassignments.csv

Usage:
    python scripts/countries/europe/ireland/process/clean-area-code-regions.py
"""

import csv
import importlib.util
import json
import time

from collections import defaultdict
from pathlib import Path

from shapely.geometry import Point, shape
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = (
    ROOT
    / "data/intermediate/countries/ireland/area-codes"
)

INPUT_PATH = DATA_DIR / "initial-area-codes.geojson"

COMPONENT_REPORT_PATH = (
    DATA_DIR / "component-inspection.csv"
)

AREA_CODES_PATH = (
    DATA_DIR / "cleaned-area-codes.geojson"
)

PREFIXES_PATH = (
    DATA_DIR / "cleaned-area-code-prefixes.geojson"
)

VISUALIZATION_PATH = (
    DATA_DIR / "cleaned-area-code-regions.png"
)

REASSIGNMENTS_PATH = (
    DATA_DIR / "component-reassignments.csv"
)

EXPECTED_AREA_CODES = 49
EXPECTED_PREFIXES = 7
EXPECTED_REASSIGNMENTS = 19

MAX_COVERAGE_DIFFERENCE_KM2 = 0.001
MAX_INTERNAL_OVERLAP_KM2 = 0.001

MIN_OBSERVATION_AGREEMENT = 0.995


# ---------------------------------------------------------------------------
# Existing utilities
# ---------------------------------------------------------------------------

MODULE_PATH = (
    Path(__file__).resolve().parent
    / "generate-area-code-regions.py"
)

spec = importlib.util.spec_from_file_location(
    "generate_area_code_regions",
    MODULE_PATH,
)

generator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generator)

admin = generator.admin

print_heading = generator.print_heading

TO_METRIC = generator.TO_METRIC


# ---------------------------------------------------------------------------
# Load initial regions
# ---------------------------------------------------------------------------

def load_regions():
    print_heading("LOADING INITIAL AREA CODE REGIONS")

    with INPUT_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        dataset = json.load(file)

    regions = {}

    for feature in dataset["features"]:
        code = feature["properties"]["area_code"]

        geometry = shape(feature["geometry"])

        geometry = transform(
            TO_METRIC.transform,
            geometry,
        )

        geometry = admin.polygonal_geometry(
            geometry
        )

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(
                f"Invalid initial region: {code}"
            )

        if code in regions:
            raise ValueError(
                f"Duplicate area code: {code}"
            )

        regions[code] = geometry

    if len(regions) != EXPECTED_AREA_CODES:
        raise ValueError(
            f"Expected {EXPECTED_AREA_CODES} regions, "
            f"found {len(regions)}"
        )

    print(f"Area codes: {len(regions)}")

    return regions


# ---------------------------------------------------------------------------
# Load component report
# ---------------------------------------------------------------------------

def load_component_report():
    print_heading("LOADING COMPONENT INSPECTION REPORT")

    with COMPONENT_REPORT_PATH.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as file:
        rows = list(csv.DictReader(file))

    candidates = []

    for row in rows:
        if row["is_main"] == "1":
            continue

        if int(row["neighbor_count"]) == 0:
            continue

        if float(row["national_edge_km"]) > 0:
            continue

        candidates.append(row)

    print(f"Reported components: {len(rows):,}")
    print(f"Reassignment candidates: {len(candidates)}")

    if len(candidates) != EXPECTED_REASSIGNMENTS:
        raise ValueError(
            f"Expected {EXPECTED_REASSIGNMENTS} "
            f"reassignment candidates, "
            f"found {len(candidates)}"
        )

    return candidates


# ---------------------------------------------------------------------------
# Index polygon components
# ---------------------------------------------------------------------------

def index_components(regions):
    print_heading("INDEXING POLYGON COMPONENTS")

    components = []
    indices_by_code = defaultdict(list)

    for code, geometry in sorted(regions.items()):
        polygons = sorted(
            admin.iter_polygons(geometry),
            key=lambda polygon: polygon.area,
            reverse=True,
        )

        for rank, polygon in enumerate(
            polygons,
            start=1,
        ):
            index = len(components)

            components.append({
                "area_code": code,
                "rank": rank,
                "is_main": rank == 1,
                "geometry": polygon,
            })

            indices_by_code[code].append(index)

    print(f"Indexed components: {len(components):,}")

    return components, indices_by_code


# ---------------------------------------------------------------------------
# Match reported components
# ---------------------------------------------------------------------------

def match_reported_components(
    candidates,
    components,
    indices_by_code,
):
    print_heading("MATCHING REASSIGNMENT CANDIDATES")

    matched = {}

    for row in candidates:
        code = row["area_code"]

        longitude = float(row["longitude"])
        latitude = float(row["latitude"])

        x, y = TO_METRIC.transform(
            longitude,
            latitude,
        )

        point = Point(x, y)

        expected_area = (
            float(row["area_km2"]) * 1e6
        )

        matches = []

        for index in indices_by_code[code]:
            component = components[index]

            if component["is_main"]:
                continue

            geometry = component["geometry"]

            area_difference = abs(
                geometry.area - expected_area
            )

            # Allow small differences caused by the
            # report's rounding and CRS round trip.
            area_tolerance = max(
                0.05,
                expected_area * 0.00001,
            )

            if area_difference > area_tolerance:
                continue

            if geometry.distance(point) > 0.05:
                continue

            matches.append(index)

        if len(matches) != 1:
            raise ValueError(
                f"Could not uniquely identify "
                f"{code} component {row['component']}: "
                f"{len(matches)} matches"
            )

        index = matches[0]

        if index in matched:
            raise ValueError(
                f"Component matched more than once: "
                f"{code} {row['component']}"
            )

        matched[index] = row

    print(f"Matched candidates: {len(matched)}")

    return matched


# ---------------------------------------------------------------------------
# Select destination components
# ---------------------------------------------------------------------------

def select_destinations(
    components,
    matched,
):
    print_heading("SELECTING DESTINATION COMPONENTS")

    geometries = [
        component["geometry"]
        for component in components
    ]

    tree = STRtree(geometries)

    destinations = {}

    # The initial GeoJSON was written in EPSG:4326.
    # Transforming it back to EPSG:2157 can introduce
    # microscopic differences along shared boundaries.
    boundary_tolerance = 0.001

    for index, row in matched.items():
        source = components[index]

        geometry = source["geometry"]

        destination_code = (
            row["longest_boundary_neighbor"]
        )

        if not destination_code:
            raise ValueError(
                "Missing destination area code"
            )

        candidates = []

        nearby = tree.query(
            geometry.buffer(boundary_tolerance),
            predicate="intersects",
        )

        for candidate_index in nearby:
            candidate_index = int(candidate_index)

            candidate = components[candidate_index]

            if candidate["area_code"] != destination_code:
                continue

            candidate_geometry = candidate["geometry"]

            shared_length = (
                geometry.boundary.intersection(
                    candidate_geometry.boundary.buffer(
                        boundary_tolerance
                    )
                ).length
            )

            if shared_length <= boundary_tolerance:
                continue

            candidates.append((
                candidate_index,
                shared_length,
            ))

        if not candidates:
            raise ValueError(
                f"No neighboring destination found for "
                f"{source['area_code']} "
                f"component {row['component']} "
                f"-> {destination_code}"
            )

        candidates.sort(
            key=lambda item: item[1],
            reverse=True,
        )

        destinations[index] = candidates[0][0]

    print(f"Selected destinations: {len(destinations)}")

    return destinations


# ---------------------------------------------------------------------------
# Resolve reassignment chains
# ---------------------------------------------------------------------------

def resolve_destination(
    source_index,
    destinations,
):
    visited = set()

    current = source_index

    while current in destinations:
        if current in visited:
            raise ValueError(
                f"Circular component reassignment "
                f"detected at index {current}"
            )

        visited.add(current)

        current = destinations[current]

    return current


# ---------------------------------------------------------------------------
# Reassign components
# ---------------------------------------------------------------------------

def reassign_components(
    components,
    matched,
    destinations,
):
    print_heading("REASSIGNING INLAND COMPONENTS")

    grouped = defaultdict(list)

    report = []

    print(
        f"{'Source':<8}"
        f"{'Component':>11}"
        f"{'Destination':>14}"
        f"{'Area km²':>14}"
        f"{'Obs.':>8}"
    )

    print("-" * 60)

    for index, component in enumerate(components):
        source_code = component["area_code"]

        geometry = component["geometry"]

        if index not in destinations:
            grouped[source_code].append(geometry)
            continue

        destination_index = resolve_destination(
            index,
            destinations,
        )

        destination_code = (
            components[destination_index]["area_code"]
        )

        if destination_code == source_code:
            raise ValueError(
                f"Reassignment chain returned to "
                f"source code: {source_code}"
            )

        grouped[destination_code].append(geometry)

        row = matched[index]

        area_km2 = geometry.area / 1e6

        report.append({
            "source_area_code": source_code,
            "source_component": row["component"],
            "destination_area_code": destination_code,
            "area_km2": round(area_km2, 8),
            "observations": int(row["observations"]),
            "longitude": row["longitude"],
            "latitude": row["latitude"],
        })

        print(
            f"{source_code:<8}"
            f"{row['component']:>11}"
            f"{destination_code:>14}"
            f"{area_km2:>14,.6f}"
            f"{row['observations']:>8}"
        )

    print("\nDissolving cleaned regions...")

    regions = {}

    for code, geometries in sorted(grouped.items()):
        geometry = unary_union(geometries)

        geometry = admin.polygonal_geometry(
            geometry
        )

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(
                f"Invalid cleaned region: {code}"
            )

        regions[code] = geometry

    if len(regions) != EXPECTED_AREA_CODES:
        raise ValueError(
            "One or more area codes were lost"
        )

    print_heading("REASSIGNMENT SUMMARY")

    print(f"Reassigned components: {len(report)}")

    print(
        f"Reassigned area: "
        f"{sum(row['area_km2'] for row in report):,.6f} km²"
    )

    print(
        f"Observations in reassigned components: "
        f"{sum(row['observations'] for row in report):,}"
    )

    print(f"Remaining area codes: {len(regions)}")

    return regions, report


# ---------------------------------------------------------------------------
# Coverage validation
# ---------------------------------------------------------------------------

def validate_coverage(
    title,
    regions,
    boundary,
):
    generator.inspect_coverage(
        title,
        regions,
        boundary,
    )

    geometries = list(regions.values())

    coverage = unary_union(geometries)

    overlap_km2 = max(
        0,
        sum(
            geometry.area
            for geometry in geometries
        ) - coverage.area,
    ) / 1e6

    difference_km2 = (
        coverage.symmetric_difference(boundary).area
        / 1e6
    )

    if overlap_km2 > MAX_INTERNAL_OVERLAP_KM2:
        raise ValueError(
            f"Excessive internal overlap: "
            f"{overlap_km2:.9f} km²"
        )

    if difference_km2 > MAX_COVERAGE_DIFFERENCE_KM2:
        raise ValueError(
            f"Excessive national coverage difference: "
            f"{difference_km2:.9f} km²"
        )

    print(
        f"Symmetric difference: "
        f"{difference_km2:.9f} km²"
    )

    print("Coverage validation passed.")


# ---------------------------------------------------------------------------
# Observation validation
# ---------------------------------------------------------------------------

def validate_observations(records, regions):
    generator.inspect_observation_agreement(
        records,
        regions,
    )

    matched = 0

    for record in records:
        point = Point(
            record["x"],
            record["y"],
        )

        geometry = regions[record["area_code"]]

        # Allow microscopic CRS round-trip differences.
        if geometry.distance(point) <= 0.001:
            matched += 1

    agreement = matched / len(records)

    print(
        f"\nAgreement with 1 mm numerical tolerance: "
        f"{agreement * 100:.6f}%"
    )

    if agreement < MIN_OBSERVATION_AGREEMENT:
        raise ValueError(
            "Observation agreement fell below "
            f"{MIN_OBSERVATION_AGREEMENT * 100:.2f}%"
        )

    print("Observation validation passed.")


# ---------------------------------------------------------------------------
# Reassignment report
# ---------------------------------------------------------------------------

def write_reassignment_report(report):
    with REASSIGNMENTS_PATH.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(report[0]),
        )

        writer.writeheader()
        writer.writerows(report)

    print(
        f"Report: "
        f"{REASSIGNMENTS_PATH.relative_to(ROOT)}"
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    started = time.perf_counter()

    records = generator.load_observations()

    boundary = generator.load_boundary()

    initial_regions = load_regions()

    candidates = load_component_report()

    components, indices_by_code = (
        index_components(initial_regions)
    )

    matched = match_reported_components(
        candidates,
        components,
        indices_by_code,
    )

    destinations = select_destinations(
        components,
        matched,
    )

    regions, report = reassign_components(
        components,
        matched,
        destinations,
    )

    prefixes = generator.generate_prefix_regions(
        regions
    )

    if len(prefixes) != EXPECTED_PREFIXES:
        raise ValueError(
            "Unexpected prefix count"
        )

    validate_coverage(
        "CLEANED AREA CODE COVERAGE VALIDATION",
        regions,
        boundary,
    )

    validate_coverage(
        "CLEANED PREFIX COVERAGE VALIDATION",
        prefixes,
        boundary,
    )

    validate_observations(
        records,
        regions,
    )

    print_heading("WRITING CLEANED GEOJSON")

    generator.write_geojson(
        AREA_CODES_PATH,
        regions,
        "area_code",
    )

    generator.write_geojson(
        PREFIXES_PATH,
        prefixes,
        "prefix",
    )

    write_reassignment_report(report)

    generator.VISUALIZATION_PATH = (
        VISUALIZATION_PATH
    )

    generator.save_visualization(
        regions,
        prefixes,
    )

    print_heading("PROCESSING COMPLETE")

    print(f"Area codes: {len(regions)}")
    print(f"Prefixes: {len(prefixes)}")
    print(f"Reassigned components: {len(report)}")

    print(
        "\nNo geometry simplification was performed."
    )

    print(
        "No files were written to the public directory."
    )

    print(
        f"Elapsed: "
        f"{time.perf_counter() - started:.2f}s"
    )


if __name__ == "__main__":
    main()