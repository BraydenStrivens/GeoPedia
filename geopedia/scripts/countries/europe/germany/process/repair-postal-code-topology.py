"""
Repair Germany's postal code coverage topology.

Preserves all 8,175 unique postal codes, resolves
contained and overlapping geometries, and reconstructs
problematic shared boundaries.

The intermediate output uses EPSG:3035 coordinates.
It is not intended for direct use by MapLibre.
"""

import importlib.util
import json

from collections import defaultdict
from pathlib import Path
from time import perf_counter

import numpy as np
import shapely

from shapely.geometry import mapping
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

ALIGNMENT_SCRIPT = (
    ROOT
    / "scripts/countries/europe/germany/inspect"
    / "postal-code-alignment.py"
)

OUTPUT_PATH = (
    ROOT
    / "data/intermediate/countries/germany/postal-codes"
    / "repaired-postal-codes.geojson"
)

EXPECTED_COUNT = 8175

PRECISION_GRID = 0.1

MIN_FACE_COVERAGE = 0.5

CONTAINED_CODE = "60255"
CONTAINING_CODE = "60311"

MAX_WEIGHTED_CHANGE = 0.01
MAX_INDIVIDUAL_CHANGE = 2.0


def print_section(title):
    print(f"\n{'=' * 70}")
    print(title)
    print("=" * 70)


def load_alignment_module():
    spec = importlib.util.spec_from_file_location(
        "postal_code_alignment",
        ALIGNMENT_SCRIPT,
    )

    module = importlib.util.module_from_spec(spec)

    spec.loader.exec_module(module)

    return module


def inspect_coverage(codes, geometries):
    invalid = ~shapely.is_valid(geometries)
    empty = shapely.is_empty(geometries)

    invalid_edges = shapely.coverage_invalid_edges(
        geometries
    )

    invalid_edge_indices = np.flatnonzero(
        ~shapely.is_empty(invalid_edges)
    )

    coverage_valid = bool(
        shapely.coverage_is_valid(geometries)
    )

    print(f"Features: {len(geometries):,}")

    print(
        f"Invalid geometries: "
        f"{np.count_nonzero(invalid):,}"
    )

    print(
        f"Empty geometries: "
        f"{np.count_nonzero(empty):,}"
    )

    print(f"Valid coverage: {coverage_valid}")

    print(
        f"Features with invalid edges: "
        f"{len(invalid_edge_indices):,}"
    )

    print(
        f"Invalid edge length: "
        f"{shapely.length(invalid_edges).sum():,.6f} m"
    )

    if len(invalid_edge_indices):
        print("\nProblematic postal codes:")

        for index in invalid_edge_indices:
            print(
                f"  {codes[index]}: "
                f"{invalid_edges[index].length:,.6f} m"
            )

    return coverage_valid, invalid_edge_indices


def apply_precision(codes, geometries):
    print_section("APPLY PRECISION GRID")

    print(f"Precision grid: {PRECISION_GRID} m")

    adjusted = shapely.set_precision(
        geometries,
        grid_size=PRECISION_GRID,
        mode="valid_output",
    )

    if np.any(~shapely.is_valid(adjusted)):
        raise RuntimeError(
            "Precision adjustment produced invalid geometries."
        )

    if np.any(shapely.is_empty(adjusted)):
        raise RuntimeError(
            "Precision adjustment produced empty geometries."
        )

    inspect_coverage(codes, adjusted)

    return adjusted


def resolve_containment(codes, geometries):
    print_section("RESOLVE CONTAINED POSTAL CODE")

    index_by_code = {
        code: index
        for index, code in enumerate(codes)
    }

    inner_index = index_by_code[CONTAINED_CODE]
    outer_index = index_by_code[CONTAINING_CODE]

    inner = geometries[inner_index]
    outer = geometries[outer_index]

    overlap = shapely.intersection(
        inner,
        outer,
    )

    overlap_percentage = (
        overlap.area / inner.area * 100
    )

    print(f"Contained postal code: {CONTAINED_CODE}")
    print(f"Containing postal code: {CONTAINING_CODE}")

    print(
        f"Contained area: "
        f"{inner.area:,.6f} m2"
    )

    print(
        f"Overlapping area: "
        f"{overlap.area:,.6f} m2"
    )

    print(
        f"Containment percentage: "
        f"{overlap_percentage:.8f}%"
    )

    if overlap_percentage < 99.9:
        raise RuntimeError(
            "Expected nearly complete containment."
        )

    repaired_outer = shapely.difference(
        outer,
        inner,
        grid_size=PRECISION_GRID,
    )

    if (
        repaired_outer.is_empty
        or not repaired_outer.is_valid
        or repaired_outer.geom_type not in (
            "Polygon",
            "MultiPolygon",
        )
    ):
        raise RuntimeError(
            "Containment repair produced an invalid geometry."
        )

    geometries = geometries.copy()

    geometries[outer_index] = repaired_outer

    remaining_overlap = shapely.intersection(
        geometries[inner_index],
        geometries[outer_index],
    ).area

    print(
        f"Containing area before repair: "
        f"{outer.area:,.6f} m2"
    )

    print(
        f"Containing area after repair: "
        f"{repaired_outer.area:,.6f} m2"
    )

    print(
        f"Remaining overlap: "
        f"{remaining_overlap:,.9f} m2"
    )

    inspect_coverage(codes, geometries)

    return geometries


def find_repair_indices(geometries):
    invalid_edges = shapely.coverage_invalid_edges(
        geometries
    )

    invalid_indices = np.flatnonzero(
        ~shapely.is_empty(invalid_edges)
    )

    tree = STRtree(geometries)

    repair_indices = set()

    for index in invalid_indices:
        index = int(index)

        repair_indices.add(index)

        neighbors = tree.query(
            geometries[index],
            predicate="intersects",
        )

        repair_indices.update(
            int(neighbor)
            for neighbor in neighbors
        )

    return sorted(repair_indices)


def reconstruct_coverage(codes, geometries):
    print_section("LOCALIZED TOPOLOGY RECONSTRUCTION")

    repair_indices = find_repair_indices(
        geometries
    )

    if not repair_indices:
        print("No remaining topology problems.")
        return geometries

    local_geometries = geometries[
        repair_indices
    ]

    local_codes = [
        codes[index]
        for index in repair_indices
    ]

    print(
        f"Features selected for reconstruction: "
        f"{len(repair_indices):,}"
    )

    print(
        f"Postal codes: "
        f"{', '.join(local_codes)}"
    )

    boundaries = shapely.boundary(
        local_geometries
    )

    noded_boundaries = shapely.union_all(
        boundaries,
        grid_size=PRECISION_GRID,
    )

    linework = shapely.get_parts(
        noded_boundaries
    )

    (
        polygons,
        cut_edges,
        dangles,
        invalid_rings,
    ) = shapely.polygonize_full(linework)

    faces = shapely.get_parts(polygons)

    print(f"\nPolygonized faces: {len(faces):,}")

    print(
        f"Cut edges: "
        f"{shapely.get_num_geometries(cut_edges):,}"
    )

    print(
        f"Dangles: "
        f"{shapely.get_num_geometries(dangles):,}"
    )

    print(
        f"Invalid rings: "
        f"{shapely.get_num_geometries(invalid_rings):,}"
    )

    if not invalid_rings.is_empty:
        raise RuntimeError(
            "Polygonization produced invalid rings."
        )

    tree = STRtree(local_geometries)

    assigned_faces = defaultdict(list)

    unassigned_faces = []

    for face in faces:
        if face.is_empty or face.area <= 0:
            continue

        candidates = tree.query(
            face,
            predicate="intersects",
        )

        best_index = None
        best_overlap = 0.0

        for candidate in candidates:
            candidate = int(candidate)

            overlap = shapely.intersection(
                face,
                local_geometries[candidate],
                grid_size=PRECISION_GRID,
            ).area

            if overlap > best_overlap:
                best_index = candidate
                best_overlap = overlap

            elif (
                overlap == best_overlap
                and overlap > 0
                and best_index is not None
            ):
                # Resolve tied overlap areas
                # deterministically.
                if (
                    local_codes[candidate]
                    < local_codes[best_index]
                ):
                    best_index = candidate

        if (
            best_index is None
            or best_overlap / face.area
            < MIN_FACE_COVERAGE
        ):
            # Preserve existing uncovered areas.
            unassigned_faces.append(face)
            continue

        assigned_faces[best_index].append(
            face
        )

    print(
        f"Assigned faces: "
        f"{sum(map(len, assigned_faces.values())):,}"
    )

    print(
        f"Unassigned faces: "
        f"{len(unassigned_faces):,}"
    )

    print(
        f"Unassigned area: "
        f"{sum(face.area for face in unassigned_faces):,.6f} m2"
    )

    repaired = geometries.copy()

    for local_index, global_index in enumerate(
        repair_indices
    ):
        parts = assigned_faces.get(
            local_index,
            [],
        )

        if not parts:
            raise RuntimeError(
                f"Reconstruction eliminated postal code "
                f"{codes[global_index]}."
            )

        geometry = shapely.union_all(
            parts,
            grid_size=PRECISION_GRID,
        )

        if (
            geometry.is_empty
            or not geometry.is_valid
            or geometry.geom_type not in (
                "Polygon",
                "MultiPolygon",
            )
        ):
            raise RuntimeError(
                f"Invalid reconstructed geometry: "
                f"{codes[global_index]}"
            )

        repaired[global_index] = geometry

    return repaired


def validate_final_coverage(codes, geometries):
    print_section("FINAL COVERAGE VALIDATION")

    coverage_valid, _ = inspect_coverage(
        codes,
        geometries,
    )

    unsupported = sum(
        geometry.geom_type not in (
            "Polygon",
            "MultiPolygon",
        )
        for geometry in geometries
    )

    print(
        f"Unsupported geometries: "
        f"{unsupported:,}"
    )

    print(
        f"Coordinates: "
        f"{shapely.get_num_coordinates(geometries).sum():,}"
    )

    if (
        len(geometries) != EXPECTED_COUNT
        or len(set(codes)) != EXPECTED_COUNT
        or np.any(~shapely.is_valid(geometries))
        or np.any(shapely.is_empty(geometries))
        or unsupported
        or not coverage_valid
    ):
        raise RuntimeError(
            "Final coverage validation failed."
        )


def inspect_geographic_changes(
    codes,
    original,
    repaired,
):
    print_section("GEOGRAPHIC CHANGE VALIDATION")

    original_areas = shapely.area(original)

    comparison = shapely.set_precision(
        repaired,
        grid_size=0,
    )

    changed_areas = shapely.area(
        shapely.symmetric_difference(
            original,
            comparison,
        )
    )

    relative_changes = (
        changed_areas / original_areas * 100
    )

    weighted_change = (
        changed_areas.sum()
        / original_areas.sum()
        * 100
    )

    worst_index = int(
        np.argmax(relative_changes)
    )

    print(
        f"Area-weighted geographic change: "
        f"{weighted_change:.8f}%"
    )

    print(
        f"Mean geographic change: "
        f"{relative_changes.mean():.8f}%"
    )

    print(
        f"95th percentile geographic change: "
        f"{np.percentile(relative_changes, 95):.8f}%"
    )

    print(
        f"Maximum geographic change: "
        f"{relative_changes[worst_index]:.8f}% "
        f"({codes[worst_index]})"
    )

    print("\nLargest individual changes:")

    ranked = np.argsort(
        relative_changes
    )[::-1]

    for index in ranked[:20]:
        print(
            f"  {codes[index]}: "
            f"{relative_changes[index]:.8f}% "
            f"({changed_areas[index]:,.6f} m2)"
        )

    original_union = shapely.union_all(
        original
    )

    repaired_union = shapely.union_all(
        comparison
    )

    lost_area = shapely.difference(
        original_union,
        repaired_union,
    ).area

    added_area = shapely.difference(
        repaired_union,
        original_union,
    ).area

    print(
        f"\nNational coverage area lost: "
        f"{lost_area:,.6f} m2"
    )

    print(
        f"National coverage area added: "
        f"{added_area:,.6f} m2"
    )

    if weighted_change > MAX_WEIGHTED_CHANGE:
        raise RuntimeError(
            "Weighted geographic change exceeds threshold."
        )

    if relative_changes.max() > MAX_INDIVIDUAL_CHANGE:
        raise RuntimeError(
            "Individual geographic change exceeds threshold."
        )


def write_intermediate(codes, geometries):
    print_section("WRITE INTERMEDIATE DATASET")

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Write incrementally to avoid building another
    # large copy of the entire dataset in memory.
    with OUTPUT_PATH.open(
        "w",
        encoding="utf-8",
    ) as file:
        file.write(
            '{"type":"FeatureCollection","features":['
        )

        for index, (code, geometry) in enumerate(
            zip(codes, geometries)
        ):
            if index:
                file.write(",")

            feature = {
                "type": "Feature",
                "id": code,
                "properties": {
                    "code": code,
                },
                "geometry": mapping(geometry),
            }

            json.dump(
                feature,
                file,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )

        file.write("]}")

    print(f"Output: {OUTPUT_PATH}")
    print("Coordinate system: EPSG:3035")

    print(
        f"File size: "
        f"{OUTPUT_PATH.stat().st_size / 1_000_000:.4f} MB"
    )


def main():
    start = perf_counter()

    alignment = load_alignment_module()

    groups = alignment.load_postal_codes()

    codes, original = (
        alignment.dissolve_duplicates(groups)
    )

    del groups

    repaired = apply_precision(
        codes,
        original,
    )

    repaired = resolve_containment(
        codes,
        repaired,
    )

    repaired = reconstruct_coverage(
        codes,
        repaired,
    )

    validate_final_coverage(
        codes,
        repaired,
    )

    inspect_geographic_changes(
        codes,
        original,
        repaired,
    )

    write_intermediate(
        codes,
        repaired,
    )

    print_section("PROCESSING COMPLETE")

    print(
        f"Total time: "
        f"{perf_counter() - start:.2f} seconds"
    )


if __name__ == "__main__":
    main()