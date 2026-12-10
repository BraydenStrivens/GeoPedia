"""
Clean and simplify Iceland's road numbering zones.

Reconstructs the selected raster candidate using the original
vectorization pipeline, reassigns unsupported shared-edge
components, repairs coverage topology, and evaluates multiple
coverage-aware simplification tolerances.

Inputs:
    data/intermediate/countries/iceland/road-numbering/
        road-zone-candidates.npz
        filtered-numbered-roads.geojson

    data/raw/countries/iceland/humdata/
        isl_admin0.geojson

Outputs:
    data/intermediate/countries/iceland/road-numbering/
        cleaned-road-numbering-zones.geojson
        cleaned-road-numbering-zones.png
        simplification-10m.geojson
        simplification-25m.geojson
        simplification-50m.geojson
        simplification-100m.geojson
        simplification-comparison.png

Dependencies:
    process/vectorize-road-numbering-zones.py
    shapely >= 2.1
    GEOS >= 3.12
    numpy
    matplotlib
    pyproj

Usage:
    python scripts/countries/europe/iceland/process/clean-road-numbering-zones.py
"""

import importlib.util
import json
import time

from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import shapely

from matplotlib.patches import Patch

from pyproj import Transformer

from shapely.geometry import mapping
from shapely.ops import polygonize, transform, unary_union
from shapely.strtree import STRtree


# ---------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = (
    ROOT
    / "data/intermediate/countries/iceland/road-numbering"
)

VECTORIZATION_PATH = (
    Path(__file__).resolve().parent
    / "vectorize-road-numbering-zones.py"
)

CLEANED_PATH = (
    DATA_DIR / "cleaned-road-numbering-zones.geojson"
)

CLEANED_PLOT_PATH = (
    DATA_DIR / "cleaned-road-numbering-zones.png"
)

COMPARISON_PLOT_PATH = (
    DATA_DIR / "simplification-comparison.png"
)

SIMPLIFICATION_TOLERANCES = [
    10,
    25,
    50,
    100,
]

EXPECTED_SHARED_EDGE_COMPONENTS = 11

AREA_TOLERANCE_M2 = 1.0
LENGTH_EPSILON = 1e-6


# ---------------------------------------------------------------------
# Existing vectorization pipeline
# ---------------------------------------------------------------------

SPEC = importlib.util.spec_from_file_location(
    "road_vectorization",
    VECTORIZATION_PATH,
)

vectorization = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(vectorization)

inspection = vectorization.inspection

PREFIXES = vectorization.PREFIXES
PREFIX_COLORS = vectorization.PREFIX_COLORS

print_heading = vectorization.print_heading
count_coordinates = vectorization.count_coordinates
polygonal_geometry = vectorization.polygonal_geometry
iter_polygons = inspection.iter_polygons


# ---------------------------------------------------------------------
# Component cleanup
# ---------------------------------------------------------------------

def component_label(component):
    """Return a readable component identifier."""

    return (
        f"{component['prefix']}/"
        f"{component['component']}"
    )


def choose_reassignments(components):
    """
    Select unsupported shared-edge components for reassignment.

    Destinations are individual neighboring components rather
    than entire zones, allowing reassignment chains and cycles
    to be resolved correctly.
    """

    print_heading("SELECTING COMPONENT REASSIGNMENTS")

    geometries = [
        component["geometry"]
        for component in components
    ]

    tree = STRtree(geometries)

    candidates = [
        index
        for index, component in enumerate(components)
        if component["category"] == "unsupported_shared_edge"
    ]

    print(f"Reassignment candidates: {len(candidates)}")

    if len(candidates) != EXPECTED_SHARED_EDGE_COMPONENTS:
        raise ValueError(
            f"Expected {EXPECTED_SHARED_EDGE_COMPONENTS} "
            f"shared-edge components, found {len(candidates)}"
        )

    destinations = {}

    for index in candidates:
        component = components[index]
        geometry = component["geometry"]

        neighbors = []

        for other_index in tree.query(
            geometry,
            predicate="intersects",
        ):
            other_index = int(other_index)

            if other_index == index:
                continue

            other = components[other_index]

            if other["prefix"] == component["prefix"]:
                continue

            shared_length = (
                geometry.boundary.intersection(
                    other["geometry"].boundary
                ).length
            )

            if shared_length <= LENGTH_EPSILON:
                continue

            neighbors.append((
                other_index,
                shared_length,
            ))

        if not neighbors:
            raise ValueError(
                f"No neighboring component found for "
                f"{component_label(component)}"
            )

        # Prefer the longest shared boundary.
        # Larger neighboring components break ties.
        # Prefix and component number provide deterministic
        # final tie-breakers.
        destination, shared_length = max(
            neighbors,
            key=lambda item: (
                item[1],
                components[item[0]]["area"],
                -components[item[0]]["prefix"],
                -components[item[0]]["component"],
            ),
        )

        destinations[index] = destination

        print(
            f"  {component_label(component)} -> "
            f"{component_label(components[destination])} | "
            f"Area: {component['area'] / 1e6:,.6f} km² | "
            f"Shared edge: {shared_length / 1000:,.6f} km"
        )

    return destinations


def resolve_reassignment_cycles(components, destinations):
    """
    Break directed reassignment cycles by preserving the
    largest component in each cycle.
    """

    print_heading("RESOLVING REASSIGNMENT CYCLES")

    destinations = dict(destinations)

    cycles = []

    for start in list(destinations):
        path = []
        positions = {}

        current = start

        while current in destinations:
            if current in positions:
                cycle = path[positions[current]:]

                anchor = max(
                    cycle,
                    key=lambda index: (
                        components[index]["area"],
                        -components[index]["prefix"],
                        -components[index]["component"],
                    ),
                )

                del destinations[anchor]

                cycles.append({
                    "members": cycle,
                    "anchor": anchor,
                })

                labels = [
                    component_label(components[index])
                    for index in cycle
                ]

                print(
                    f"Cycle: "
                    f"{' -> '.join(labels + [labels[0]])}"
                )

                print(
                    f"  Preserving "
                    f"{component_label(components[anchor])} "
                    f"({components[anchor]['area'] / 1e6:,.6f} km²)"
                )

                break

            positions[current] = len(path)
            path.append(current)

            current = destinations[current]

    print(f"Cycles resolved: {len(cycles)}")

    return destinations


def resolve_destination(index, destinations):
    """Follow a reassignment chain to its final component."""

    visited = set()

    while index in destinations:
        if index in visited:
            raise ValueError(
                "Unresolved reassignment cycle"
            )

        visited.add(index)
        index = destinations[index]

    return index


def reassign_components(components, destinations):
    """Rebuild the zones using resolved component assignments."""

    print_heading("REASSIGNING COMPONENTS")

    groups = defaultdict(list)

    reassigned = []

    for index, component in enumerate(components):
        destination_index = resolve_destination(
            index,
            destinations,
        )

        destination = components[destination_index]

        original_prefix = component["prefix"]
        final_prefix = destination["prefix"]

        if original_prefix != final_prefix:
            if component["category"] != "unsupported_shared_edge":
                raise ValueError(
                    "Attempted to reassign protected component "
                    f"{component_label(component)}"
                )

            reassigned.append(component)

            print(
                f"  {component_label(component)}: "
                f"{original_prefix} -> {final_prefix} | "
                f"{component['area'] / 1e6:,.6f} km²"
            )

        groups[final_prefix].append(
            component["geometry"]
        )

    records = []

    for prefix in PREFIXES:
        if not groups[prefix]:
            raise ValueError(
                f"Prefix {prefix} has no remaining geometry"
            )

        geometry = polygonal_geometry(
            unary_union(groups[prefix])
        )

        records.append({
            "prefix": prefix,
            "geometry": geometry,
        })

    print(f"\nComponents reassigned: {len(reassigned)}")

    print(
        f"Area reassigned: "
        f"{sum(c['area'] for c in reassigned) / 1e6:,.6f} km²"
    )

    print(
        f"Matching road length reassigned: "
        f"{sum(c['matching_length'] for c in reassigned) / 1000:,.6f} km"
    )

    print(
        f"Competing road length reassigned: "
        f"{sum(c['competing_length'] for c in reassigned) / 1000:,.6f} km"
    )

    return records


# ---------------------------------------------------------------------
# Coverage topology repair
# ---------------------------------------------------------------------

def geometry_array(records):
    """Return the zone geometries as a NumPy object array."""

    return np.asarray(
        [
            record["geometry"]
            for record in records
        ],
        dtype=object,
    )


def repair_coverage(records):
    """
    Repair non-matching shared edges without intentionally
    modifying the assigned footprint.

    Node all polygon boundaries together, polygonize the
    resulting linework, and assign each face to its original
    zone using an interior representative point.

    Faces belonging to unassigned territory are excluded.
    """

    print_heading("REPAIRING COVERAGE TOPOLOGY")

    geometries = geometry_array(records)

    if shapely.coverage_is_valid(geometries):
        print("Coverage is already valid.")

        return records

    original_union = unary_union(geometries)

    print("Noding polygon boundaries...")

    boundaries = [
        geometry.boundary
        for geometry in geometries
    ]

    noded_boundaries = unary_union(boundaries)

    print("Polygonizing noded boundaries...")

    faces = list(
        polygonize(noded_boundaries)
    )

    print(f"Polygonized faces: {len(faces):,}")

    tree = STRtree(geometries)

    groups = defaultdict(list)

    unassigned_faces = 0
    unassigned_area = 0.0
    ambiguous_faces = 0

    for face in faces:
        if face.is_empty or face.area <= 0:
            continue

        point = face.representative_point()

        indices = tree.query(
            point,
            predicate="within",
        )

        if len(indices) == 0:
            # A polygonized hole can represent genuinely
            # unassigned territory rather than a road zone.
            if original_union.covers(point):
                raise ValueError(
                    "Assigned face could not be matched "
                    "to an original zone"
                )

            unassigned_faces += 1
            unassigned_area += face.area

            continue

        if len(indices) > 1:
            ambiguous_faces += 1

            raise ValueError(
                "Polygonized face belongs to multiple zones"
            )

        index = int(indices[0])

        prefix = records[index]["prefix"]

        groups[prefix].append(face)

    repaired = []

    for prefix in PREFIXES:
        if not groups[prefix]:
            raise ValueError(
                f"No polygonized faces for prefix {prefix}"
            )

        geometry = polygonal_geometry(
            unary_union(groups[prefix])
        )

        repaired.append({
            "prefix": prefix,
            "geometry": geometry,
        })

    print(f"Excluded unassigned faces: {unassigned_faces:,}")

    print(
        f"Excluded unassigned face area: "
        f"{unassigned_area / 1e6:,.6f} km²"
    )

    print(f"Ambiguous faces: {ambiguous_faces}")

    valid = bool(
        shapely.coverage_is_valid(
            geometry_array(repaired)
        )
    )

    print(f"Repaired coverage valid: {valid}")

    if not valid:
        raise ValueError(
            "Coverage remains invalid after topology repair"
        )

    validate_footprint(
        repaired,
        original_union,
        "Topology repair footprint",
    )

    return repaired


# ---------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------

def validate_footprint(records, reference, label):
    """Ensure that assigned territory has not changed."""

    print(f"\n{label}:")

    geometries = geometry_array(records)

    combined = unary_union(geometries)

    missing = reference.difference(combined).area
    outside = combined.difference(reference).area

    overlap = max(
        0.0,
        sum(geometry.area for geometry in geometries)
        - combined.area,
    )

    symmetric_difference = (
        reference.symmetric_difference(combined).area
    )

    metrics = {
        "Missing assigned area": missing,
        "Additional assigned area": outside,
        "Internal overlap": overlap,
        "Symmetric difference": symmetric_difference,
    }

    for name, area in metrics.items():
        print(
            f"  {name}: "
            f"{area / 1e6:,.9f} km²"
        )

        if area > AREA_TOLERANCE_M2:
            raise ValueError(
                f"{label}: {name} exceeds "
                f"{AREA_TOLERANCE_M2} m²"
            )

    return combined


def calculate_road_metrics(records, candidate):
    """
    Calculate weighted road coverage and agreement using the
    same sample-based methodology as the vectorization script.
    """

    sample_points = shapely.points(
        candidate["sample_coordinates"]
    )

    sample_prefixes = candidate["sample_prefixes"]
    sample_lengths = candidate["sample_lengths"]

    tree = STRtree(
        geometry_array(records)
    )

    matches = tree.query(
        sample_points,
        predicate="intersects",
    )

    sample_indices = matches[0]
    zone_indices = matches[1]

    zone_prefixes = np.asarray([
        record["prefix"]
        for record in records
    ])

    covered = np.zeros(
        len(sample_points),
        dtype=bool,
    )

    correct = np.zeros(
        len(sample_points),
        dtype=bool,
    )

    match_counts = np.zeros(
        len(sample_points),
        dtype=np.int32,
    )

    covered[sample_indices] = True

    np.add.at(
        match_counts,
        sample_indices,
        1,
    )

    correct_indices = sample_indices[
        zone_prefixes[zone_indices]
        == sample_prefixes[sample_indices]
    ]

    correct[correct_indices] = True

    total_length = float(
        sample_lengths.sum()
    )

    covered_length = float(
        sample_lengths[covered].sum()
    )

    correct_length = float(
        sample_lengths[correct].sum()
    )

    return {
        "coverage": covered_length / total_length * 100,

        "agreement": correct_length / total_length * 100,

        "unassigned_length":
            total_length - covered_length,

        "incorrect_length":
            covered_length - correct_length,

        "multiple_matches":
            int(np.count_nonzero(match_counts > 1)),
    }


def calculate_metrics(records, national, candidate):
    """Calculate geometry and road agreement metrics."""

    geometries = geometry_array(records)

    combined = unary_union(geometries)

    metrics = {
        "features": len(records),

        "components": sum(
            len(list(iter_polygons(geometry)))
            for geometry in geometries
        ),

        "coordinates": sum(
            count_coordinates(geometry)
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

        "valid_coverage": bool(
            shapely.coverage_is_valid(geometries)
        ),

        "assigned_area": combined.area,

        "national_coverage":
            combined.area / national.area * 100,

        "overlap": max(
            0.0,
            sum(geometry.area for geometry in geometries)
            - combined.area,
        ),

        "outside":
            combined.difference(national).area,
    }

    metrics.update(
        calculate_road_metrics(records, candidate)
    )

    return metrics


def validate_protected_components(records, components):
    """
    Confirm that each original primary and supported secondary
    component still substantially belongs to its original zone.

    Internal simplification may move shared boundaries, so this
    reports the retained area rather than requiring identical
    component geometry.
    """

    geometries = {
        record["prefix"]: record["geometry"]
        for record in records
    }

    protected = [
        component
        for component in components
        if component["category"] in {
            "primary",
            "supported_secondary",
        }
    ]

    retained_fractions = []

    for component in protected:
        geometry = component["geometry"]

        retained = geometry.intersection(
            geometries[component["prefix"]]
        ).area

        fraction = retained / geometry.area

        retained_fractions.append(fraction)

        if fraction < 0.99:
            raise ValueError(
                f"Protected component "
                f"{component_label(component)} "
                f"retains only {fraction * 100:.6f}% "
                "of its original area"
            )

    print(
        f"Protected components checked: "
        f"{len(protected)}"
    )

    print(
        f"Minimum retained protected area: "
        f"{min(retained_fractions) * 100:.6f}%"
    )


# ---------------------------------------------------------------------
# GeoJSON export
# ---------------------------------------------------------------------

def export_geojson(records, projected_crs, output_path):
    """
    Export a candidate using the existing zone property schema.

    Validate coverage again after conversion to WGS84.
    """

    transformer = Transformer.from_crs(
        projected_crs,
        "EPSG:4326",
        always_xy=True,
    )

    features = []
    exported_geometries = []

    for record in records:
        prefix = str(record["prefix"])

        geometry = transform(
            transformer.transform,
            record["geometry"],
        )

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(
                f"Invalid exported geometry for prefix {prefix}"
            )

        exported_geometries.append(geometry)

        features.append({
            "type": "Feature",
            "id": prefix,

            "properties": {
                "zone": prefix,
            },

            "geometry": mapping(geometry),
        })

    valid_coverage = bool(
        shapely.coverage_is_valid(
            np.asarray(
                exported_geometries,
                dtype=object,
            )
        )
    )

    if not valid_coverage:
        raise ValueError(
            f"Invalid WGS84 coverage: {output_path.name}"
        )

    collection = {
        "type": "FeatureCollection",
        "features": features,
    }

    with output_path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            collection,
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    size_mb = output_path.stat().st_size / 1e6

    print(
        f"Output: {output_path.relative_to(ROOT)}"
    )

    print(f"File size: {size_mb:.4f} MB")
    print(f"Valid WGS84 coverage: {valid_coverage}")

    return size_mb


# ---------------------------------------------------------------------
# Coverage-aware simplification
# ---------------------------------------------------------------------

def simplify_records(records, tolerance):
    """
    Simplify internal shared boundaries while preserving the
    external assigned footprint.

    Each tolerance is applied independently to the cleaned
    coverage rather than to a previously simplified candidate.
    """

    geometries = geometry_array(records)

    if not shapely.coverage_is_valid(geometries):
        raise ValueError(
            "Cannot simplify invalid coverage"
        )

    simplified = shapely.coverage_simplify(
        geometries,
        tolerance=tolerance,
        simplify_boundary=False,
    )

    results = []

    for record, geometry in zip(records, simplified):
        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(
                f"Invalid simplified geometry for "
                f"prefix {record['prefix']}"
            )

        results.append({
            "prefix": record["prefix"],
            "geometry": geometry,
        })

    if not shapely.coverage_is_valid(
        geometry_array(results)
    ):
        raise ValueError(
            "Simplification produced invalid coverage"
        )

    return results


def evaluate_simplification(
    records,
    cleaned,
    components,
    national,
    candidate,
    reference,
    tolerance,
):
    """Validate and export one simplification candidate."""

    print_heading(
        f"EVALUATING {tolerance} M SIMPLIFICATION"
    )

    simplified = simplify_records(
        records,
        tolerance,
    )

    validate_footprint(
        simplified,
        reference,
        f"{tolerance} m simplification footprint",
    )

    validate_protected_components(
        simplified,
        components,
    )

    metrics = calculate_metrics(
        simplified,
        national,
        candidate,
    )

    cleaned_by_prefix = {
        record["prefix"]: record["geometry"]
        for record in cleaned
    }

    area_changes = []
    changed_area = 0.0

    for record in simplified:
        prefix = record["prefix"]

        original = cleaned_by_prefix[prefix]
        geometry = record["geometry"]

        area_change = (
            abs(geometry.area - original.area)
            / original.area
            * 100
        )

        area_changes.append(area_change)

        changed_area += (
            geometry.symmetric_difference(original).area
        )

    # A transfer between two zones is counted twice when
    # summing their individual symmetric differences.
    metrics["changed_area"] = changed_area / 2

    metrics["max_area_change"] = max(area_changes)

    print(
        f"Maximum zone area change: "
        f"{metrics['max_area_change']:.6f}%"
    )

    print(
        f"Territory changing zone assignment: "
        f"{metrics['changed_area'] / 1e6:,.6f} km²"
    )

    print(
        f"Polygon components: "
        f"{metrics['components']:,}"
    )

    print(
        f"Coordinates: "
        f"{metrics['coordinates']:,}"
    )

    print(
        f"Road coverage: "
        f"{metrics['coverage']:.6f}%"
    )

    print(
        f"Road agreement: "
        f"{metrics['agreement']:.6f}%"
    )

    print(
        f"Samples intersecting multiple zones: "
        f"{metrics['multiple_matches']:,}"
    )

    output_path = (
        DATA_DIR
        / f"simplification-{tolerance}m.geojson"
    )

    metrics["file_size"] = export_geojson(
        simplified,
        candidate["projected_crs"],
        output_path,
    )

    return {
        "label": f"{tolerance} m",
        "records": simplified,
        "metrics": metrics,
    }


# ---------------------------------------------------------------------
# Plotting
# ---------------------------------------------------------------------

def draw_zones(ax, records, national):
    """Draw road zones over the unassigned national territory."""

    for polygon in iter_polygons(national):
        ax.add_patch(
            vectorization.create_polygon_patch(
                polygon,
                facecolor="#D5D5D5",
            )
        )

    for record in records:
        color = PREFIX_COLORS[
            str(record["prefix"])
        ]

        for polygon in iter_polygons(
            record["geometry"]
        ):
            ax.add_patch(
                vectorization.create_polygon_patch(
                    polygon,
                    facecolor=color,
                )
            )

    min_x, min_y, max_x, max_y = (
        value / 1000
        for value in national.bounds
    )

    ax.set_xlim(
        min_x - 8,
        max_x + 8,
    )

    ax.set_ylim(
        min_y - 8,
        max_y + 8,
    )

    ax.set_aspect("equal")
    ax.set_axis_off()


def add_legend(fig):
    """Add a shared numbering zone legend."""

    handles = [
        Patch(
            facecolor=PREFIX_COLORS[str(prefix)],
            label=str(prefix),
        )
        for prefix in PREFIXES
    ]

    handles.append(
        Patch(
            facecolor="#D5D5D5",
            label="Unassigned",
        )
    )

    fig.legend(
        handles=handles,
        loc="lower center",
        ncol=9,
        frameon=False,
        fontsize=12,
    )


def create_cleanup_plot(
    original,
    cleaned,
    national,
    original_metrics,
    cleaned_metrics,
):
    """Compare the initial and cleaned zone geometries."""

    print_heading("CREATING CLEANUP COMPARISON PLOT")

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(22, 10),
    )

    for ax, records, metrics, title in [
        (
            axes[0],
            original,
            original_metrics,
            "Initial vector regions",
        ),
        (
            axes[1],
            cleaned,
            cleaned_metrics,
            "Cleaned vector regions",
        ),
    ]:
        draw_zones(
            ax,
            records,
            national,
        )

        ax.set_title(
            f"{title}\n"
            f"{metrics['components']:,} components | "
            f"{metrics['agreement']:.4f}% agreement",
            fontsize=15,
        )

    add_legend(fig)

    fig.suptitle(
        "Iceland — Road Numbering Zone Cleanup",
        fontsize=20,
    )

    fig.tight_layout(
        rect=[0, 0.05, 1, 0.94]
    )

    fig.savefig(
        CLEANED_PLOT_PATH,
        dpi=180,
        bbox_inches="tight",
        facecolor="white",
    )

    plt.close(fig)

    print(
        f"Plot: "
        f"{CLEANED_PLOT_PATH.relative_to(ROOT)}"
    )


def create_simplification_plot(results, national):
    """Compare all simplification candidates visually."""

    print_heading("CREATING SIMPLIFICATION COMPARISON PLOT")

    fig, axes = plt.subplots(
        2,
        2,
        figsize=(20, 16),
    )

    for ax, result in zip(
        axes.flat,
        results,
    ):
        metrics = result["metrics"]

        draw_zones(
            ax,
            result["records"],
            national,
        )

        ax.set_title(
            f"{result['label']} simplification\n"
            f"{metrics['coordinates']:,} coordinates | "
            f"{metrics['file_size']:.3f} MB\n"
            f"{metrics['agreement']:.4f}% agreement",
            fontsize=14,
        )

    add_legend(fig)

    fig.suptitle(
        "Iceland — Road Numbering Zone Simplification",
        fontsize=20,
    )

    fig.tight_layout(
        rect=[0, 0.05, 1, 0.95]
    )

    fig.savefig(
        COMPARISON_PLOT_PATH,
        dpi=180,
        bbox_inches="tight",
        facecolor="white",
    )

    plt.close(fig)

    print(
        f"Plot: "
        f"{COMPARISON_PLOT_PATH.relative_to(ROOT)}"
    )


# ---------------------------------------------------------------------
# Comparison report
# ---------------------------------------------------------------------

def print_comparison(
    original_metrics,
    cleaned_metrics,
    results,
):
    """Print concise geometry and agreement comparison tables."""

    print_heading("FINAL CANDIDATE COMPARISON")

    rows = [
        ("Initial", original_metrics),
        ("Cleaned", cleaned_metrics),
    ]

    rows.extend(
        (
            result["label"],
            result["metrics"],
        )
        for result in results
    )

    print(
        f"{'Candidate':<12}"
        f"{'Components':>12}"
        f"{'Coordinates':>14}"
        f"{'Reduction':>12}"
        f"{'Size MB':>12}"
        f"{'Valid':>10}"
    )

    print("-" * 72)

    for label, metrics in rows:
        reduction = (
            1
            - metrics["coordinates"]
            / original_metrics["coordinates"]
        ) * 100

        print(
            f"{label:<12}"
            f"{metrics['components']:>12,}"
            f"{metrics['coordinates']:>14,}"
            f"{reduction:>11.3f}%"
            f"{metrics['file_size']:>12.4f}"
            f"{str(metrics['valid_coverage']):>10}"
        )

    print()

    print(
        f"{'Candidate':<12}"
        f"{'National %':>14}"
        f"{'Road cov. %':>14}"
        f"{'Agreement %':>14}"
        f"{'Change pp':>12}"
    )

    print("-" * 66)

    for label, metrics in rows:
        agreement_change = (
            metrics["agreement"]
            - original_metrics["agreement"]
        )

        print(
            f"{label:<12}"
            f"{metrics['national_coverage']:>14.6f}"
            f"{metrics['coverage']:>14.6f}"
            f"{metrics['agreement']:>14.6f}"
            f"{agreement_change:>+12.6f}"
        )

    print()

    print(
        f"{'Candidate':<12}"
        f"{'Invalid':>10}"
        f"{'Overlap km²':>16}"
        f"{'Outside km²':>16}"
        f"{'Multi-match':>14}"
    )

    print("-" * 68)

    for label, metrics in rows:
        print(
            f"{label:<12}"
            f"{metrics['invalid']:>10}"
            f"{metrics['overlap'] / 1e6:>16.9f}"
            f"{metrics['outside'] / 1e6:>16.9f}"
            f"{metrics['multiple_matches']:>14,}"
        )

    print()

    print(
        f"{'Tolerance':<12}"
        f"{'Changed km²':>16}"
        f"{'Max area change':>20}"
    )

    print("-" * 48)

    for result in results:
        metrics = result["metrics"]

        print(
            f"{result['label']:<12}"
            f"{metrics['changed_area'] / 1e6:>16.6f}"
            f"{metrics['max_area_change']:>19.6f}%"
        )


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main():
    start_time = time.perf_counter()

    print_heading(
        "ICELAND ROAD NUMBERING ZONE CLEANUP"
    )

    print(f"Shapely: {shapely.__version__}")
    print(f"GEOS: {shapely.geos_version_string}")

    # Reconstruct the original projected geometries.
    national = (
        vectorization.distribution.load_national_boundary()
    )

    candidate = vectorization.load_candidate()

    original = vectorization.vectorize_candidate(
        candidate,
        national,
    )

    assigned, unassigned = (
        vectorization.validate_geometries(
            original,
            national,
        )
    )

    original_metrics = calculate_metrics(
        original,
        national,
        candidate,
    )

    original_metrics["file_size"] = (
        vectorization.OUTPUT_PATH.stat().st_size / 1e6
    )

    roads = vectorization.load_roads(
        candidate["projected_crs"]
    )

    components = vectorization.inspect_components(
        original,
        national,
        unassigned,
        roads,
    )

    # Select and resolve unsupported component transfers.
    destinations = choose_reassignments(
        components
    )

    destinations = resolve_reassignment_cycles(
        components,
        destinations,
    )

    cleaned = reassign_components(
        components,
        destinations,
    )

    validate_footprint(
        cleaned,
        assigned,
        "Component cleanup footprint",
    )

    # Repair shared-edge topology.
    cleaned = repair_coverage(cleaned)

    cleaned_union = validate_footprint(
        cleaned,
        assigned,
        "Final cleaned footprint",
    )

    validate_protected_components(
        cleaned,
        components,
    )

    vectorization.validate_geometries(
        cleaned,
        national,
    )

    vectorization.evaluate_road_agreement(
        cleaned,
        candidate,
    )

    cleaned_metrics = calculate_metrics(
        cleaned,
        national,
        candidate,
    )

    print_heading("EXPORTING CLEANED ROAD NUMBERING ZONES")

    cleaned_metrics["file_size"] = export_geojson(
        cleaned,
        candidate["projected_crs"],
        CLEANED_PATH,
    )

    create_cleanup_plot(
        original,
        cleaned,
        national,
        original_metrics,
        cleaned_metrics,
    )

    # Evaluate each simplification independently.
    results = []

    for tolerance in SIMPLIFICATION_TOLERANCES:
        try:
            result = evaluate_simplification(
                cleaned,
                cleaned,
                components,
                national,
                candidate,
                cleaned_union,
                tolerance,
            )

        except ValueError as error:
            print(
                f"REJECTED {tolerance} m candidate: "
                f"{error}"
            )

            continue

        results.append(result)

    if results:
        create_simplification_plot(
            results,
            national,
        )

    print_comparison(
        original_metrics,
        cleaned_metrics,
        results,
    )

    print_heading("CLEANUP AND SIMPLIFICATION COMPLETE")

    print(f"Road numbering zones: {len(cleaned)}")

    print(
        f"Successful simplification candidates: "
        f"{len(results)}/{len(SIMPLIFICATION_TOLERANCES)}"
    )

    print("No unassigned territory was intentionally filled.")
    print("No coastline simplification was applied.")
    print("No raw source files were modified.")
    print("No initial vectorization outputs were modified.")
    print("No public GeoJSON files were written.")
    print("No final simplification tolerance was selected.")

    print(
        f"Elapsed: "
        f"{time.perf_counter() - start_time:.2f}s"
    )


if __name__ == "__main__":
    main()