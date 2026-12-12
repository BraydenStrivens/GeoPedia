"""
Repair Germany's telephone area code coverage topology.

Applies a 10 cm precision grid and attempts localized
polygon reconstruction around invalid shared edges.

Writes an intermediate dataset only after successful
coverage validation.
"""

import json
from collections import defaultdict
from pathlib import Path
from time import perf_counter

import numpy as np
import shapely

from pyproj import Transformer
from shapely.geometry import shape, mapping
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT / "data/raw/countries/germany/onb.geojson"
)

OUTPUT_PATH = (
    ROOT
    / "data/intermediate/countries/germany/area-codes"
    / "repaired-area-codes.geojson"
)

PRECISION_GRID = 0.1
EXPECTED_FEATURE_COUNT = 5200

MAX_REPAIR_ITERATIONS = 5

# Maximum acceptable area-weighted geographic change
# relative to the original projected dataset.
MAX_GEOGRAPHIC_CHANGE_PERCENT = 0.05

TO_METRES = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
)


def print_section(title):
    print(f"\n{'=' * 70}")
    print(title)
    print("=" * 70)


def load_area_codes():
    with INPUT_PATH.open(
        "r",
        encoding="utf-8-sig",
    ) as file:
        data = json.load(file)

    groups = defaultdict(list)

    for feature in data["features"]:
        code = feature["properties"]["ONB_NUMMER"]

        groups[code].append(
            shape(feature["geometry"])
        )

    codes = []
    geometries = []

    for code, parts in sorted(groups.items()):
        geometry = (
            parts[0]
            if len(parts) == 1
            else unary_union(parts)
        )

        geometry = transform(
            TO_METRES.transform,
            geometry,
        )

        codes.append(code)
        geometries.append(geometry)

    if len(codes) != EXPECTED_FEATURE_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_FEATURE_COUNT:,} codes, "
            f"found {len(codes):,}"
        )

    return codes, np.asarray(
        geometries,
        dtype=object,
    )


def get_invalid_indices(geometries):
    invalid_edges = shapely.coverage_invalid_edges(
        geometries
    )

    indices = np.flatnonzero(
        ~shapely.is_empty(invalid_edges)
    )

    return indices, invalid_edges


def report_coverage(codes, geometries):
    indices, invalid_edges = get_invalid_indices(
        geometries
    )

    valid = bool(
        shapely.coverage_is_valid(geometries)
    )

    print(f"Valid coverage: {valid}")

    print(
        f"Features with invalid edges: "
        f"{len(indices):,}"
    )

    print(
        f"Invalid edge length: "
        f"{shapely.length(invalid_edges).sum():,.3f} m"
    )

    for index in indices[:30]:
        print(
            f"  {codes[index]}: "
            f"{invalid_edges[index].length:,.3f} m"
        )

    return valid


def get_repair_indices(
    geometries,
    invalid_indices,
    neighbor_depth,
):
    tree = STRtree(geometries)

    selected = {
        int(index)
        for index in invalid_indices
    }

    frontier = set(selected)

    for _ in range(neighbor_depth):
        neighbors = set()

        for index in frontier:
            candidates = tree.query(
                geometries[index],
                predicate="dwithin",
                distance=PRECISION_GRID * 2,
            )

            neighbors.update(
                int(candidate)
                for candidate in candidates
            )

        frontier = neighbors - selected
        selected.update(neighbors)

        if not frontier:
            break

    return sorted(selected)


def reconstruct_region(
    codes,
    geometries,
    repair_indices,
):
    local_geometries = geometries[repair_indices]

    local_tree = STRtree(local_geometries)

    boundaries = shapely.boundary(
        local_geometries
    )

    # Union the boundaries using a shared precision
    # grid to create a fully noded line network.
    network = shapely.union_all(
        boundaries,
        grid_size=PRECISION_GRID,
    )

    line_parts = shapely.get_parts(network)

    polygons, cuts, dangles, invalid_rings = (
        shapely.polygonize_full(line_parts)
    )

    faces = shapely.get_parts(polygons)

    print(f"Reconstructed faces: {len(faces):,}")

    print(
        f"Cut edge length: "
        f"{cuts.length:,.3f} m"
    )

    print(
        f"Dangling edge length: "
        f"{dangles.length:,.3f} m"
    )

    print(
        f"Invalid ring length: "
        f"{invalid_rings.length:,.3f} m"
    )

    if not invalid_rings.is_empty:
        raise RuntimeError(
            "Polygonization produced invalid rings."
        )

    assignments = defaultdict(list)

    unassigned_count = 0
    unassigned_area = 0.0

    for face in faces:
        if face.is_empty or face.area <= 0:
            continue

        candidates = local_tree.query(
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
                best_overlap = overlap
                best_index = candidate

        # Preserve gaps rather than assigning every
        # polygonized face to an area code.
        if (
            best_index is None
            or best_overlap < face.area * 0.5
        ):
            unassigned_count += 1
            unassigned_area += face.area
            continue

        assignments[best_index].append(face)

    print(
        f"Unassigned faces: "
        f"{unassigned_count:,}"
    )

    print(
        f"Unassigned face area: "
        f"{unassigned_area:,.3f} m²"
    )

    repaired = geometries.copy()

    for local_index, global_index in enumerate(
        repair_indices
    ):
        parts = assignments.get(local_index)

        if not parts:
            raise RuntimeError(
                f"Area code lost during reconstruction: "
                f"{codes[global_index]}"
            )

        geometry = shapely.union_all(
            parts,
            grid_size=PRECISION_GRID,
        )

        if geometry.is_empty:
            raise RuntimeError(
                f"Empty repaired geometry: "
                f"{codes[global_index]}"
            )

        if not geometry.is_valid:
            raise RuntimeError(
                f"Invalid repaired geometry: "
                f"{codes[global_index]}"
            )

        if geometry.geom_type not in (
            "Polygon",
            "MultiPolygon",
        ):
            raise RuntimeError(
                f"Unsupported repaired geometry: "
                f"{codes[global_index]}"
            )

        repaired[global_index] = geometry

    return repaired


def validate_geometries(codes, geometries):
    if len(geometries) != EXPECTED_FEATURE_COUNT:
        raise RuntimeError(
            "Unexpected feature count."
        )

    invalid_indices = np.flatnonzero(
        ~shapely.is_valid(geometries)
    )

    empty_indices = np.flatnonzero(
        shapely.is_empty(geometries)
    )

    print(
        f"Invalid geometries: "
        f"{len(invalid_indices):,}"
    )

    print(
        f"Empty geometries: "
        f"{len(empty_indices):,}"
    )

    if len(invalid_indices):
        raise RuntimeError(
            f"Invalid area codes: "
            f"{[codes[i] for i in invalid_indices]}"
        )

    if len(empty_indices):
        raise RuntimeError(
            f"Empty area codes: "
            f"{[codes[i] for i in empty_indices]}"
        )


def report_geographic_change(
    codes,
    original,
    repaired,
):
    original_areas = shapely.area(original)

    # Remove the precision model for accurate comparison
    # against the original unsnapped geometries.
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

    print(
        f"Area-weighted geographic change: "
        f"{weighted_change:.8f}%"
    )

    print(
        f"Mean individual geographic change: "
        f"{relative_changes.mean():.8f}%"
    )

    print(
        f"95th percentile geographic change: "
        f"{np.percentile(relative_changes, 95):.8f}%"
    )

    print("\nLargest individual geographic changes:")

    ranked_indices = np.argsort(
        relative_changes
    )[::-1][:10]

    for index in ranked_indices:
        print(
            f"  {codes[index]}: "
            f"{relative_changes[index]:.8f}%"
        )

    return weighted_change


def write_output(codes, geometries):
    features = []

    for code, geometry in zip(
        codes,
        geometries,
    ):
        features.append({
            "type": "Feature",
            "id": code,
            "properties": {
                "code": code,
            },
            "geometry": mapping(geometry),
        })

    data = {
        "type": "FeatureCollection",
        "name": "germany-repaired-area-codes",
        "crs": {
            "type": "name",
            "properties": {
                "name": "EPSG:3035",
            },
        },
        "features": features,
    }

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT_PATH.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            separators=(",", ":"),
        )

    print(f"Output: {OUTPUT_PATH}")

    print(
        f"File size: "
        f"{OUTPUT_PATH.stat().st_size / 1_000_000:.4f} MB"
    )


def main():
    start = perf_counter()

    print("Repairing Germany's area code topology...")

    codes, original = load_area_codes()

    print(f"Loaded area codes: {len(codes):,}")

    print_section("PRECISION ADJUSTMENT")

    snapped = shapely.set_precision(
        original,
        grid_size=PRECISION_GRID,
        mode="valid_output",
    )

    validate_geometries(codes, snapped)

    coverage_valid = report_coverage(
        codes,
        snapped,
    )

    repaired = snapped.copy()

    if not coverage_valid:
        invalid_indices, _ = get_invalid_indices(
            snapped
        )

        for iteration in range(
            1,
            MAX_REPAIR_ITERATIONS + 1,
        ):
            print_section(
                f"REPAIR ATTEMPT {iteration}"
            )

            repair_indices = get_repair_indices(
                snapped,
                invalid_indices,
                neighbor_depth=iteration,
            )

            print(
                f"Features included in repair: "
                f"{len(repair_indices):,}"
            )

            try:
                candidate = reconstruct_region(
                    codes,
                    snapped,
                    repair_indices,
                )

                validate_geometries(
                    codes,
                    candidate,
                )

                coverage_valid = report_coverage(
                    codes,
                    candidate,
                )

                if coverage_valid:
                    repaired = candidate
                    break

            except (
                shapely.errors.GEOSException,
                RuntimeError,
            ) as error:
                print(f"Repair attempt failed: {error}")

    if not coverage_valid:
        raise RuntimeError(
            "Localized reconstruction did not produce "
            "valid coverage. No output was written."
        )

    print_section("FINAL VALIDATION")

    validate_geometries(codes, repaired)

    report_coverage(codes, repaired)

    geographic_change = report_geographic_change(
        codes,
        original,
        repaired,
    )

    if (
        geographic_change
        > MAX_GEOGRAPHIC_CHANGE_PERCENT
    ):
        raise RuntimeError(
            "Geographic change exceeds the acceptable "
            "threshold. No output was written."
        )

    print(
        f"\nOriginal coordinates: "
        f"{shapely.get_num_coordinates(original).sum():,}"
    )

    print(
        f"Repaired coordinates: "
        f"{shapely.get_num_coordinates(repaired).sum():,}"
    )

    print_section("WRITE INTERMEDIATE DATASET")

    write_output(codes, repaired)

    print_section("REPAIR COMPLETE")

    print(
        f"Total time: "
        f"{perf_counter() - start:.2f} seconds"
    )


if __name__ == "__main__":
    main()