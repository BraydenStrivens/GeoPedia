"""
Inspect municipal district assignments to Irish local authorities.

Uses maximum spatial intersection area to propose local authority
assignments, with explicit handling of Cork City.

Also tests whether the original geoBoundaries datasets support
coverage-aware simplification.

Usage:
    python scripts/countries/europe/ireland/inspect/local-authority-assignments.py
"""

import importlib.util
import time
from collections import defaultdict
from pathlib import Path

from shapely import coverage_is_valid
from shapely.strtree import STRtree


# ---------------------------------------------------------------------------
# Load existing inspection utilities
# ---------------------------------------------------------------------------

MODULE_PATH = Path(__file__).with_name("admin-geometries.py")

spec = importlib.util.spec_from_file_location(
    "admin_geometries",
    MODULE_PATH,
)

admin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(admin)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

EXPECTED_LOCAL_AUTHORITY_COUNT = 31
EXPECTED_MUNICIPAL_DISTRICT_COUNT = 106

# Known incorrect spatial assignments caused by differences
# between the CSO and geoBoundaries boundary vintages.

LOCAL_AUTHORITY_OVERRIDES = {
    "Cork City": "Cork City",
}


# ---------------------------------------------------------------------------
# Local authority assignments
# ---------------------------------------------------------------------------

def inspect_assignments(districts, authorities):
    admin.print_heading("LOCAL AUTHORITY ASSIGNMENTS")

    authority_geometries = [
        record["geometry"]
        for record in authorities
    ]

    authorities_by_name = {
        record["name"]: record
        for record in authorities
    }

    tree = STRtree(authority_geometries)

    assignments = defaultdict(list)
    unmatched = []
    overrides_used = []
    low_overlap = []

    for district in districts:
        name = district["name"]
        geometry = district["geometry"]

        candidates = tree.query(
            geometry,
            predicate="intersects",
        )

        intersections = []

        for index in candidates:
            index = int(index)

            area = geometry.intersection(
                authority_geometries[index]
            ).area

            if area > 0:
                intersections.append((area, index))

        if not intersections:
            unmatched.append(name)
            continue

        best_area, best_index = max(intersections)

        spatial_parent = authorities[best_index]["name"]
        parent_name = LOCAL_AUTHORITY_OVERRIDES.get(
            name,
            spatial_parent,
        )

        if parent_name not in authorities_by_name:
            raise ValueError(
                f"Unknown local authority: {parent_name}"
            )

        parent = authorities_by_name[parent_name]

        overlap = (
            geometry.intersection(parent["geometry"]).area
            / geometry.area
            * 100
        )

        if parent_name != spatial_parent:
            overrides_used.append({
                "district": name,
                "original_parent": spatial_parent,
                "original_overlap": (
                    best_area / geometry.area * 100
                ),
                "new_parent": parent_name,
                "new_overlap": overlap,
            })

        assignments[parent_name].append({
            "name": name,
            "overlap": overlap,
            "properties": district["properties"],
        })

        if overlap < 95:
            low_overlap.append((
                overlap,
                name,
                parent_name,
            ))

    # Print every local authority and its assigned districts.

    for parent_name in sorted(assignments, key=str.casefold):
        children = sorted(
            assignments[parent_name],
            key=lambda child: child["name"].casefold(),
        )

        print(f"\n{parent_name} ({len(children)})")

        for child in children:
            print(
                f"  {child['name']:<35}"
                f"{child['overlap']:>8.3f}%"
            )

    # Assignment summary.

    assigned_count = sum(
        len(children)
        for children in assignments.values()
    )

    empty_authorities = sorted(
        authorities_by_name.keys() - assignments.keys()
    )

    admin.print_heading("ASSIGNMENT SUMMARY")

    print(f"Municipal districts: {len(districts)}")
    print(f"Assigned districts: {assigned_count}")
    print(f"Unmatched districts: {len(unmatched)}")

    print(f"Local authorities: {len(authorities)}")
    print(f"Represented authorities: {len(assignments)}")
    print(f"Empty authorities: {len(empty_authorities)}")

    for name in unmatched:
        print(f"  Unmatched: {name}")

    for name in empty_authorities:
        print(f"  Empty authority: {name}")

    print(f"\nOverrides used: {len(overrides_used)}")

    for override in overrides_used:
        print(
            f"  {override['district']}: "
            f"{override['original_parent']} "
            f"({override['original_overlap']:.3f}%) -> "
            f"{override['new_parent']} "
            f"({override['new_overlap']:.3f}%)"
        )

    print(f"\nAssignments below 95% overlap: {len(low_overlap)}")

    for overlap, district, parent in sorted(low_overlap):
        print(
            f"  {district} -> {parent}: "
            f"{overlap:.3f}%"
        )

    if (
        assigned_count != EXPECTED_MUNICIPAL_DISTRICT_COUNT
        or len(assignments) != EXPECTED_LOCAL_AUTHORITY_COUNT
        or unmatched
        or empty_authorities
    ):
        print("\nWARNING: Assignment counts do not match expectations.")

    else:
        print("\nAll expected assignment counts satisfied.")


# ---------------------------------------------------------------------------
# Coverage validation
# ---------------------------------------------------------------------------

def inspect_coverage_validity(dataset_name, records):
    geometries = [
        record["geometry"]
        for record in records
    ]

    valid = bool(coverage_is_valid(geometries))

    print(
        f"{dataset_name:<30}"
        f"{'Valid coverage' if valid else 'Invalid coverage'}"
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    started = time.perf_counter()

    dataset_names = (
        "cso_local_authorities",
        "gb_counties",
        "gb_municipal_districts",
        "gb_leas",
    )

    datasets = {
        name: admin.load_dataset(
            name,
            admin.DATASETS[name],
        )
        for name in dataset_names
    }

    inspect_assignments(
        datasets["gb_municipal_districts"],
        datasets["cso_local_authorities"],
    )

    admin.print_heading("COVERAGE VALIDITY")

    for name in (
        "gb_counties",
        "gb_municipal_districts",
        "gb_leas",
    ):
        inspect_coverage_validity(
            name,
            datasets[name],
        )

    admin.print_heading("INSPECTION COMPLETE")

    print(f"Elapsed: {time.perf_counter() - started:.2f}s")


if __name__ == "__main__":
    main()