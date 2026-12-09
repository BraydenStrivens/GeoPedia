"""
Generate initial Irish regional road numbering polygons
from the selected Gaussian density candidate.

Inputs:
    data/intermediate/countries/ireland/road-numbering/
        road-numbering-candidates.npz

    public/data/countries/ireland/geojson/
        counties.geojson

Outputs:
    data/intermediate/countries/ireland/road-numbering/
        initial-road-numbering-zones.geojson
        road-numbering-components.csv
        initial-road-numbering-zones.png

Usage:
    python scripts/countries/europe/ireland/process/generate-road-numbering-regions.py
"""

import csv
import importlib.util
import json
import time

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from matplotlib.patches import Patch
from pyproj import Transformer
from shapely import (
    box,
    make_valid,
    union_all,
    points,
    STRtree,
    normalize,
)
from shapely.geometry import mapping
from shapely.ops import transform


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = (
    ROOT
    / "data/intermediate/countries/ireland/road-numbering"
)

INPUT_PATH = (
    DATA_DIR / "road-numbering-candidates.npz"
)

OUTPUT_PATH = (
    DATA_DIR / "initial-road-numbering-zones.geojson"
)

COMPONENT_REPORT_PATH = (
    DATA_DIR / "road-numbering-components.csv"
)

VISUALIZATION_PATH = (
    DATA_DIR / "initial-road-numbering-zones.png"
)

SELECTED_CANDIDATE = "S2"

ZONES = tuple(range(1, 8))

ZONE_COLORS = {
    1: "#d73027",
    2: "#984ea3",
    3: "#377eb8",
    4: "#4daf4a",
    5: "#e6ab02",
    6: "#756bb1",
    7: "#ff7f00",
}

AREA_TOLERANCE_M2 = 1.0
EDGE_TOLERANCE_M = 0.001

TO_WGS84 = Transformer.from_crs(
    "EPSG:2157",
    "EPSG:4326",
    always_xy=True,
)


# ---------------------------------------------------------------------------
# Existing inspection utilities
# ---------------------------------------------------------------------------

MODULE_PATH = (
    Path(__file__).resolve().parent.parent
    / "inspect/regional-roads.py"
)

spec = importlib.util.spec_from_file_location(
    "regional_roads",
    MODULE_PATH,
)

inspection = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inspection)

print_heading = inspection.print_heading
load_boundary = inspection.load_boundary


# ---------------------------------------------------------------------------
# Geometry utilities
# ---------------------------------------------------------------------------

def iter_polygons(geometry):
    if geometry.is_empty:
        return

    if geometry.geom_type == "Polygon":
        yield geometry

    elif geometry.geom_type in {
        "MultiPolygon",
        "GeometryCollection",
    }:
        for part in geometry.geoms:
            yield from iter_polygons(part)


def polygonal_geometry(geometry):
    if not geometry.is_valid:
        geometry = make_valid(geometry)

    polygons = list(iter_polygons(geometry))

    if not polygons:
        raise ValueError("No polygonal geometry")

    result = union_all(polygons)

    if not result.is_valid:
        raise ValueError("Invalid polygonal geometry")

    return result


def sorted_components(geometry):
    return sorted(
        iter_polygons(geometry),
        key=lambda polygon: (
            -polygon.area,
            polygon.bounds,
            normalize(polygon).wkb,
        ),
    )


def coordinate_count(geometry):
    total = 0

    for polygon in iter_polygons(geometry):
        total += len(polygon.exterior.coords)

        total += sum(
            len(ring.coords)
            for ring in polygon.interiors
        )

    return total


# ---------------------------------------------------------------------------
# Load selected candidate
# ---------------------------------------------------------------------------

def load_candidate():
    print_heading("LOADING SELECTED CANDIDATE")

    with np.load(
        INPUT_PATH,
        allow_pickle=False,
    ) as data:
        candidate = {
            "zones": data[
                f"{SELECTED_CANDIDATE}_zones"
            ],
            "sigma_km": float(
                data[f"{SELECTED_CANDIDATE}_sigma_km"]
            ),
            "grid_size_m": float(data["grid_size_m"]),
            "x_edges": data["x_edges"],
            "y_edges": data["y_edges"],
            "sample_x": data["sample_x"],
            "sample_y": data["sample_y"],
            "sample_zone": data["sample_zone"],
            "sample_weight": data["sample_weight"],
        }

    zone_grid = candidate["zones"]

    expected_shape = (
        len(candidate["y_edges"]) - 1,
        len(candidate["x_edges"]) - 1,
    )

    if zone_grid.shape != expected_shape:
        raise ValueError("Unexpected grid dimensions")

    if set(np.unique(zone_grid)) != set(ZONES):
        raise ValueError("Unexpected zone values")

    print(f"Candidate: {SELECTED_CANDIDATE}")

    print(
        f"Gaussian sigma: "
        f"{candidate['sigma_km']:g} km"
    )

    print(
        f"Grid resolution: "
        f"{candidate['grid_size_m']:g} m"
    )

    print(
        f"Grid dimensions: "
        f"{zone_grid.shape[1]:,} × "
        f"{zone_grid.shape[0]:,}"
    )

    print(
        f"Road samples: "
        f"{len(candidate['sample_x']):,}"
    )

    print(
        f"Weighted road length: "
        f"{candidate['sample_weight'].sum() / 1000:,.3f} km"
    )

    return candidate


# ---------------------------------------------------------------------------
# Convert raster grid to polygons
# ---------------------------------------------------------------------------

def generate_regions(candidate, boundary):
    print_heading("VECTORIZING NUMBERING ZONES")

    zone_grid = candidate["zones"]

    x_edges = candidate["x_edges"]
    y_edges = candidate["y_edges"]

    rectangles = {
        zone: []
        for zone in ZONES
    }

    # Convert contiguous horizontal runs into rectangles.
    # This is substantially more efficient than generating
    # a separate polygon for every individual grid cell.
    #
    # The complete grid is vectorized, not just cells whose
    # centers lie inside the national boundary.

    for row_index, row in enumerate(zone_grid):
        changes = (
            np.flatnonzero(
                row[1:] != row[:-1]
            ) + 1
        )

        starts = np.concatenate((
            [0],
            changes,
        ))

        ends = np.concatenate((
            changes,
            [len(row)],
        ))

        for start, end in zip(starts, ends):
            zone = int(row[start])

            rectangle = box(
                x_edges[start],
                y_edges[row_index],
                x_edges[end],
                y_edges[row_index + 1],
            )

            rectangles[zone].append(rectangle)

    regions = {}

    for zone in ZONES:
        started = time.perf_counter()

        raster_geometry = union_all(
            rectangles[zone]
        )

        clipped_geometry = (
            raster_geometry.intersection(boundary)
        )

        geometry = polygonal_geometry(
            clipped_geometry
        )

        regions[zone] = geometry

        print(
            f"Zone {zone}: "
            f"{len(rectangles[zone]):,} rectangles | "
            f"{len(list(iter_polygons(geometry))):,} components | "
            f"{geometry.area / 1e6:,.3f} km² | "
            f"{time.perf_counter() - started:.2f}s"
        )

    return regions


# ---------------------------------------------------------------------------
# Validate national coverage
# ---------------------------------------------------------------------------

def validate_coverage(regions, boundary):
    print_heading("NATIONAL COVERAGE VALIDATION")

    geometries = list(regions.values())

    combined = union_all(geometries)

    total_area = sum(
        geometry.area
        for geometry in geometries
    )

    overlap = max(
        0.0,
        total_area - combined.area,
    )

    missing = boundary.difference(
        combined
    ).area

    outside = combined.difference(
        boundary
    ).area

    symmetric_difference = missing + outside

    invalid_count = sum(
        not geometry.is_valid
        for geometry in geometries
    )

    component_count = sum(
        len(list(iter_polygons(geometry)))
        for geometry in geometries
    )

    coordinates = sum(
        coordinate_count(geometry)
        for geometry in geometries
    )

    coverage = (
        (boundary.area - missing)
        / boundary.area
    )

    print(f"Regions: {len(regions)}")

    print(
        f"Polygon components: "
        f"{component_count:,}"
    )

    print(f"Coordinates: {coordinates:,}")
    print(f"Invalid regions: {invalid_count}")

    print(
        f"National reference area: "
        f"{boundary.area / 1e6:,.6f} km²"
    )

    print(
        f"Coverage area: "
        f"{combined.area / 1e6:,.6f} km²"
    )

    print(
        f"Internal overlap: "
        f"{overlap / 1e6:.9f} km²"
    )

    print(
        f"Missing national coverage: "
        f"{missing / 1e6:.9f} km²"
    )

    print(
        f"Outside national coverage: "
        f"{outside / 1e6:.9f} km²"
    )

    print(
        f"Symmetric difference: "
        f"{symmetric_difference / 1e6:.9f} km²"
    )

    print(
        f"National coverage: "
        f"{coverage * 100:.8f}%"
    )

    if (
        invalid_count > 0
        or overlap > AREA_TOLERANCE_M2
        or symmetric_difference > AREA_TOLERANCE_M2
    ):
        raise ValueError(
            "National coverage validation failed"
        )

    print("Coverage validation passed.")


# ---------------------------------------------------------------------------
# Inspect polygon components
# ---------------------------------------------------------------------------

def inspect_components(
    regions,
    boundary,
    candidate,
):
    print_heading("INDEXING POLYGON COMPONENTS")

    records = []

    for zone in ZONES:
        components = sorted_components(
            regions[zone]
        )

        for component_id, geometry in enumerate(
            components,
            start=1,
        ):
            records.append({
                "zone": zone,
                "component": component_id,
                "geometry": geometry,
                "area_km2": geometry.area / 1e6,
            })

    geometries = [
        record["geometry"]
        for record in records
    ]

    component_tree = STRtree(geometries)

    print(
        f"Indexed components: "
        f"{len(records):,}"
    )

    # Index the original length-weighted road samples.

    sample_points = points(
        candidate["sample_x"],
        candidate["sample_y"],
    )

    sample_tree = STRtree(sample_points)

    sample_zones = candidate["sample_zone"]
    sample_weights = candidate["sample_weight"]

    # Index national exterior and interior boundary rings
    # separately from the road numbering boundaries.

    national_edges = [
        polygon.boundary
        for polygon in iter_polygons(boundary)
    ]

    national_edge_tree = STRtree(
        national_edges
    )

    print_heading("INSPECTING COMPONENT SUPPORT")

    report = []

    for index, record in enumerate(records):
        geometry = record["geometry"]
        zone = record["zone"]

        sample_indices = sample_tree.query(
            geometry,
            predicate="covers",
        )

        component_sample_zones = (
            sample_zones[sample_indices]
        )

        component_sample_weights = (
            sample_weights[sample_indices]
        )

        own_mask = (
            component_sample_zones == zone
        )

        own_length = float(
            component_sample_weights[
                own_mask
            ].sum()
        )

        competing_length = float(
            component_sample_weights[
                ~own_mask
            ].sum()
        )

        competing_lengths = {}

        for other_zone in ZONES:
            if other_zone == zone:
                continue

            length = float(
                component_sample_weights[
                    component_sample_zones
                    == other_zone
                ].sum()
            )

            if length > 0:
                competing_lengths[other_zone] = length

        strongest_competing_zone = (
            max(
                competing_lengths,
                key=competing_lengths.get,
            )
            if competing_lengths
            else None
        )

        component_boundary = geometry.boundary

        # Measure contact with the national boundary.
        # This includes coastlines, the Northern Ireland
        # border, and holes in the national geometry.

        edge_indices = national_edge_tree.query(
            component_boundary,
            predicate="dwithin",
            distance=EDGE_TOLERANCE_M,
        )

        national_edge_length = sum(
            component_boundary.intersection(
                national_edges[edge_index]
            ).length
            for edge_index in edge_indices
        )

        touches_national_edge = (
            len(edge_indices) > 0
        )

        # Determine neighboring zones by shared boundary
        # length, ignoring point-only contacts.

        neighboring_indices = (
            component_tree.query(
                geometry,
                predicate="intersects",
            )
        )

        shared_lengths = {}

        for neighbor_index in neighboring_indices:
            neighbor_index = int(neighbor_index)

            if neighbor_index == index:
                continue

            neighbor = records[neighbor_index]

            neighbor_zone = neighbor["zone"]

            if neighbor_zone == zone:
                continue

            shared_length = (
                component_boundary.intersection(
                    neighbor["geometry"].boundary
                ).length
            )

            if shared_length <= 0:
                continue

            shared_lengths[neighbor_zone] = (
                shared_lengths.get(
                    neighbor_zone,
                    0.0,
                )
                + shared_length
            )

        longest_boundary_neighbor = (
            max(
                shared_lengths,
                key=shared_lengths.get,
            )
            if shared_lengths
            else None
        )

        longest_shared_boundary = (
            shared_lengths[
                longest_boundary_neighbor
            ]
            if longest_boundary_neighbor is not None
            else 0.0
        )

        if record["component"] == 1:
            classification = "primary"

        elif not touches_national_edge:
            classification = "inland"

        elif longest_boundary_neighbor is not None:
            classification = "national_edge_shared"

        else:
            classification = "national_edge_isolated"

        report.append({
            "zone": zone,
            "component": record["component"],
            "classification": classification,
            "area_km2": record["area_km2"],
            "samples": len(sample_indices),
            "own_samples": int(own_mask.sum()),
            "own_road_km": own_length / 1000,
            "competing_road_km": competing_length / 1000,
            "strongest_competing_zone": (
                strongest_competing_zone
            ),
            "strongest_competing_road_km": (
                competing_lengths.get(
                    strongest_competing_zone,
                    0.0,
                ) / 1000
            ),
            "national_edge_km": (
                national_edge_length / 1000
            ),
            "longest_boundary_neighbor": (
                longest_boundary_neighbor
            ),
            "longest_shared_boundary_km": (
                longest_shared_boundary / 1000
            ),
        })

        if (index + 1) % 1000 == 0:
            print(
                f"Inspected "
                f"{index + 1:,} / "
                f"{len(records):,} components"
            )

    return report


# ---------------------------------------------------------------------------
# Print component inspection results
# ---------------------------------------------------------------------------

def print_component_summary(report):
    print_heading("COMPONENT CLASSIFICATION")

    classifications = (
        "primary",
        "inland",
        "national_edge_shared",
        "national_edge_isolated",
    )

    for classification in classifications:
        matching = [
            row
            for row in report
            if row["classification"] == classification
        ]

        total_area = sum(
            row["area_km2"]
            for row in matching
        )

        print(
            f"{classification:<28}"
            f"{len(matching):>8,} components | "
            f"{total_area:>12,.6f} km²"
        )

    print_heading("COMPONENT COUNTS BY ZONE")

    print(
        f"{'Zone':<8}"
        f"{'Total':>10}"
        f"{'Inland':>10}"
        f"{'Shared edge':>15}"
        f"{'Isolated edge':>16}"
    )

    print("-" * 59)

    for zone in ZONES:
        matching = [
            row
            for row in report
            if row["zone"] == zone
        ]

        inland = sum(
            row["classification"] == "inland"
            for row in matching
        )

        shared = sum(
            row["classification"]
            == "national_edge_shared"
            for row in matching
        )

        isolated = sum(
            row["classification"]
            == "national_edge_isolated"
            for row in matching
        )

        print(
            f"{zone:<8}"
            f"{len(matching):>10,}"
            f"{inland:>10,}"
            f"{shared:>15,}"
            f"{isolated:>16,}"
        )

    print_heading("INLAND SECONDARY COMPONENTS")

    inland = sorted(
        (
            row
            for row in report
            if row["classification"] == "inland"
        ),
        key=lambda row: -row["area_km2"],
    )

    print_component_rows(inland[:50])

    if len(inland) > 50:
        print(
            f"\nAdditional inland components: "
            f"{len(inland) - 50:,}"
        )

    print_heading("LARGEST SHARED-EDGE SECONDARY COMPONENTS")

    shared = sorted(
        (
            row
            for row in report
            if row["classification"]
            == "national_edge_shared"
        ),
        key=lambda row: -row["area_km2"],
    )

    print_component_rows(shared[:30])


def print_component_rows(rows):
    print(
        f"{'Zone':<6}"
        f"{'Comp.':>7}"
        f"{'Area km²':>14}"
        f"{'Own km':>12}"
        f"{'Other km':>12}"
        f"{'Neighbor':>11}"
        f"{'Shared km':>12}"
    )

    print("-" * 74)

    for row in rows:
        neighbor = (
            row["longest_boundary_neighbor"]
            if row["longest_boundary_neighbor"]
            is not None
            else "-"
        )

        print(
            f"{row['zone']:<6}"
            f"{row['component']:>7}"
            f"{row['area_km2']:>14.6f}"
            f"{row['own_road_km']:>12.3f}"
            f"{row['competing_road_km']:>12.3f}"
            f"{neighbor:>11}"
            f"{row['longest_shared_boundary_km']:>12.3f}"
        )

    if not rows:
        print("None")


# ---------------------------------------------------------------------------
# Road agreement validation
# ---------------------------------------------------------------------------

def evaluate_agreement(regions, candidate):
    print_heading("VECTOR ROAD LENGTH AGREEMENT")

    sample_points = points(
        candidate["sample_x"],
        candidate["sample_y"],
    )

    sample_tree = STRtree(sample_points)

    sample_zones = candidate["sample_zone"]
    sample_weights = candidate["sample_weight"]

    matched = np.zeros(
        len(sample_points),
        dtype=bool,
    )

    print(
        f"{'Zone':<8}"
        f"{'Total km':>14}"
        f"{'Matched km':>14}"
        f"{'Agreement':>14}"
    )

    print("-" * 50)

    for zone in ZONES:
        indices = sample_tree.query(
            regions[zone],
            predicate="covers",
        )

        matching_indices = indices[
            sample_zones[indices] == zone
        ]

        matched[matching_indices] = True

        total_length = float(
            sample_weights[
                sample_zones == zone
            ].sum()
        )

        matched_length = float(
            sample_weights[
                matching_indices
            ].sum()
        )

        agreement = (
            matched_length / total_length
        )

        print(
            f"{zone:<8}"
            f"{total_length / 1000:>14,.3f}"
            f"{matched_length / 1000:>14,.3f}"
            f"{agreement * 100:>13.3f}%"
        )

    total_length = sample_weights.sum()

    matched_length = (
        sample_weights[matched].sum()
    )

    agreement = (
        matched_length / total_length
    )

    print("-" * 50)

    print(
        f"{'TOTAL':<8}"
        f"{total_length / 1000:>14,.3f}"
        f"{matched_length / 1000:>14,.3f}"
        f"{agreement * 100:>13.3f}%"
    )

    print(
        f"\nUnmatched road length: "
        f"{(total_length - matched_length) / 1000:,.3f} km"
    )


# ---------------------------------------------------------------------------
# Write intermediate outputs
# ---------------------------------------------------------------------------

def write_geojson(regions):
    print_heading("WRITING INITIAL GEOJSON")

    features = []

    for zone in ZONES:
        geographic_geometry = transform(
            TO_WGS84.transform,
            regions[zone],
        )

        features.append({
            "type": "Feature",
            "id": str(zone),
            "properties": {
                "zone": str(zone),
            },
            "geometry": mapping(
                geographic_geometry
            ),
        })

    collection = {
        "type": "FeatureCollection",
        "features": features,
    }

    with OUTPUT_PATH.open(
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

    print(
        f"Output: "
        f"{OUTPUT_PATH.relative_to(ROOT)}"
    )

    print(f"Features: {len(features)}")

    print(
        f"File size: "
        f"{OUTPUT_PATH.stat().st_size / 1e6:,.4f} MB"
    )


def write_component_report(report):
    print_heading("WRITING COMPONENT REPORT")

    fieldnames = list(report[0].keys())

    with COMPONENT_REPORT_PATH.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=fieldnames,
        )

        writer.writeheader()

        for row in report:
            formatted = {
                key: (
                    round(value, 9)
                    if isinstance(value, float)
                    else value
                )
                for key, value in row.items()
            }

            writer.writerow(formatted)

    print(
        f"Output: "
        f"{COMPONENT_REPORT_PATH.relative_to(ROOT)}"
    )

    print(f"Components: {len(report):,}")


# ---------------------------------------------------------------------------
# Visualization
# ---------------------------------------------------------------------------

def draw_polygon(ax, polygon, color):
    from matplotlib.path import Path as MplPath
    from matplotlib.patches import PathPatch
    from shapely.geometry.polygon import orient

    polygon = orient(polygon, sign=1.0)

    vertices = []
    codes = []

    for ring in [
        polygon.exterior,
        *polygon.interiors,
    ]:
        coordinates = np.asarray(ring.coords)

        ring_codes = np.full(
            len(coordinates),
            MplPath.LINETO,
            dtype=np.uint8,
        )

        ring_codes[0] = MplPath.MOVETO
        ring_codes[-1] = MplPath.CLOSEPOLY

        vertices.extend(coordinates)
        codes.extend(ring_codes)

    path = MplPath(
        np.asarray(vertices),
        np.asarray(codes),
    )

    patch = PathPatch(
        path,
        facecolor=color,
        edgecolor="none",
    )

    ax.add_patch(patch)


def save_visualization(
    regions,
    boundary,
    candidate,
):
    print_heading("SAVING VISUALIZATION")

    figure, axes = plt.subplots(
        1,
        2,
        figsize=(15, 10),
    )

    figure.suptitle(
        "Ireland - Initial Regional Road Numbering Zones",
        fontsize=17,
    )

    for ax in axes:
        for zone in ZONES:
            for polygon in iter_polygons(
                regions[zone]
            ):
                draw_polygon(
                    ax,
                    polygon,
                    ZONE_COLORS[zone],
                )

        min_x, min_y, max_x, max_y = (
            boundary.bounds
        )

        ax.set_xlim(
            min_x - 5000,
            max_x + 5000,
        )

        ax.set_ylim(
            min_y - 5000,
            max_y + 5000,
        )

        ax.set_aspect("equal")
        ax.axis("off")

    axes[0].set_title(
        f"Initial zones — {SELECTED_CANDIDATE}\n"
        f"Sigma {candidate['sigma_km']:g} km"
    )

    for zone in ZONES:
        components = sorted_components(
            regions[zone]
        )

        point = (
            components[0].representative_point()
        )

        axes[0].text(
            point.x,
            point.y,
            f"R{zone}xx",
            ha="center",
            va="center",
            fontsize=12,
            fontweight="bold",
            bbox={
                "facecolor": "white",
                "edgecolor": "none",
                "alpha": 0.8,
                "pad": 2,
            },
        )

    axes[1].set_title(
        "Initial zones with road observations"
    )

    for zone in ZONES:
        mask = candidate["sample_zone"] == zone

        axes[1].scatter(
            candidate["sample_x"][mask],
            candidate["sample_y"][mask],
            s=0.3,
            color=ZONE_COLORS[zone],
            edgecolors="black",
            linewidths=0.08,
            alpha=0.9,
        )

    legend = [
        Patch(
            facecolor=ZONE_COLORS[zone],
            label=f"R{zone}xx",
        )
        for zone in ZONES
    ]

    figure.legend(
        handles=legend,
        loc="lower center",
        ncol=7,
        frameon=False,
        fontsize=12,
    )

    figure.tight_layout(
        rect=(0, 0.05, 1, 0.95)
    )

    figure.savefig(
        VISUALIZATION_PATH,
        dpi=180,
        bbox_inches="tight",
        facecolor="white",
    )

    plt.close(figure)

    print(
        f"Output: "
        f"{VISUALIZATION_PATH.relative_to(ROOT)}"
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    started = time.perf_counter()

    candidate = load_candidate()

    boundary = load_boundary()

    regions = generate_regions(
        candidate,
        boundary,
    )

    validate_coverage(
        regions,
        boundary,
    )

    report = inspect_components(
        regions,
        boundary,
        candidate,
    )

    print_component_summary(report)

    evaluate_agreement(
        regions,
        candidate,
    )

    write_geojson(regions)

    write_component_report(report)

    save_visualization(
        regions,
        boundary,
        candidate,
    )

    print_heading("PROCESSING COMPLETE")

    print(
        f"Selected candidate: "
        f"{SELECTED_CANDIDATE}"
    )

    print(f"Numbering zones: {len(regions)}")
    print(f"Polygon components: {len(report):,}")

    print("No components have been reassigned.")
    print("No geometry simplification was performed.")
    print("No files were written to the public directory.")

    print(
        f"Elapsed: "
        f"{time.perf_counter() - started:.2f}s"
    )


if __name__ == "__main__":
    main()