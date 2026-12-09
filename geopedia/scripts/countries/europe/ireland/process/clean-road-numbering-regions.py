"""
Clean disconnected components from Ireland's regional road
numbering zones.

Inputs:
    data/intermediate/countries/ireland/road-numbering/
        road-numbering-candidates.npz
        road-numbering-components.csv

    public/data/countries/ireland/geojson/
        counties.geojson

Outputs:
    data/intermediate/countries/ireland/road-numbering/
        cleaned-road-numbering-zones.geojson
        road-numbering-component-reassignments.csv
        cleaned-road-numbering-zones.png

Usage:
    python scripts/countries/europe/ireland/process/clean-road-numbering-regions.py
"""

import csv
import importlib.util
import time

from pathlib import Path

from shapely import STRtree, union_all


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = (
    ROOT
    / "data/intermediate/countries/ireland/road-numbering"
)

COMPONENT_REPORT_PATH = (
    DATA_DIR / "road-numbering-components.csv"
)

OUTPUT_PATH = (
    DATA_DIR / "cleaned-road-numbering-zones.geojson"
)

REASSIGNMENT_REPORT_PATH = (
    DATA_DIR / "road-numbering-component-reassignments.csv"
)

VISUALIZATION_PATH = (
    DATA_DIR / "cleaned-road-numbering-zones.png"
)

EXPECTED_REASSIGNMENTS = 23

PRESERVED_COMPONENTS = {
    (1, 2),
}


# ---------------------------------------------------------------------------
# Existing generation utilities
# ---------------------------------------------------------------------------

MODULE_PATH = (
    Path(__file__).resolve().parent
    / "generate-road-numbering-regions.py"
)

spec = importlib.util.spec_from_file_location(
    "road_numbering_regions",
    MODULE_PATH,
)

generator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(generator)

ZONES = generator.ZONES

print_heading = generator.print_heading
load_candidate = generator.load_candidate
load_boundary = generator.load_boundary
generate_regions = generator.generate_regions
validate_coverage = generator.validate_coverage
evaluate_agreement = generator.evaluate_agreement
sorted_components = generator.sorted_components
polygonal_geometry = generator.polygonal_geometry
iter_polygons = generator.iter_polygons


# ---------------------------------------------------------------------------
# Load component inspection report
# ---------------------------------------------------------------------------

def load_component_report():
    print_heading("LOADING COMPONENT REPORT")

    with COMPONENT_REPORT_PATH.open(
        encoding="utf-8",
        newline="",
    ) as file:
        report = list(csv.DictReader(file))

    candidates = []
    preserved = []

    for row in report:
        zone = int(row["zone"])
        component = int(row["component"])

        key = (zone, component)

        classification = row["classification"]

        if key in PRESERVED_COMPONENTS:
            preserved.append(row)
            continue

        if classification == "inland":
            candidates.append(row)

        elif (
            classification == "national_edge_shared"
            and int(row["samples"]) == 0
        ):
            candidates.append(row)

    print(f"Reported components: {len(report):,}")
    print(f"Reassignment candidates: {len(candidates):,}")

    print("\nExplicitly preserved components:")

    for row in preserved:
        print(
            f"  Zone {row['zone']}, "
            f"component {row['component']} | "
            f"{float(row['area_km2']):.6f} km² | "
            f"{float(row['own_road_km']):.3f} road km"
        )

    if len(candidates) != EXPECTED_REASSIGNMENTS:
        raise ValueError(
            f"Expected {EXPECTED_REASSIGNMENTS} "
            f"reassignments, found {len(candidates)}"
        )

    return report, candidates


# ---------------------------------------------------------------------------
# Index original polygon components
# ---------------------------------------------------------------------------

def index_components(regions, report):
    print_heading("INDEXING POLYGON COMPONENTS")

    records = []
    component_lookup = {}

    for zone in ZONES:
        components = sorted_components(
            regions[zone]
        )

        for component_id, geometry in enumerate(
            components,
            start=1,
        ):
            key = (zone, component_id)

            component_lookup[key] = len(records)

            records.append({
                "key": key,
                "zone": zone,
                "component": component_id,
                "geometry": geometry,
            })

    if len(records) != len(report):
        raise ValueError(
            "Component count differs from inspection report"
        )

    # Verify that regenerated components match the
    # component numbering in the inspection report.

    for row in report:
        key = (
            int(row["zone"]),
            int(row["component"]),
        )

        if key not in component_lookup:
            raise ValueError(
                f"Missing component: {key}"
            )

        record = records[
            component_lookup[key]
        ]

        expected_area = (
            float(row["area_km2"]) * 1e6
        )

        actual_area = record["geometry"].area

        if abs(actual_area - expected_area) > 1.0:
            raise ValueError(
                f"Component area mismatch: {key}"
            )

    geometries = [
        record["geometry"]
        for record in records
    ]

    tree = STRtree(geometries)

    print(f"Indexed components: {len(records):,}")
    print("Component report validation passed.")

    return records, component_lookup, tree


# ---------------------------------------------------------------------------
# Select destination components
# ---------------------------------------------------------------------------

def select_destinations(
    candidates,
    records,
    component_lookup,
    tree,
):
    print_heading("SELECTING DESTINATION COMPONENTS")

    destinations = {}

    for row in candidates:
        source_key = (
            int(row["zone"]),
            int(row["component"]),
        )

        source_index = component_lookup[source_key]

        source = records[source_index]

        neighbor_value = row[
            "longest_boundary_neighbor"
        ]

        if not neighbor_value:
            raise ValueError(
                f"No destination zone for {source_key}"
            )

        destination_zone = int(neighbor_value)

        geometry = source["geometry"]

        neighbor_indices = tree.query(
            geometry,
            predicate="intersects",
        )

        best_index = None
        best_length = 0.0

        for neighbor_index in neighbor_indices:
            neighbor_index = int(neighbor_index)

            if neighbor_index == source_index:
                continue

            neighbor = records[neighbor_index]

            if neighbor["zone"] != destination_zone:
                continue

            shared_length = (
                geometry.boundary.intersection(
                    neighbor["geometry"].boundary
                ).length
            )

            if shared_length > best_length:
                best_length = shared_length
                best_index = neighbor_index

        if best_index is None:
            raise ValueError(
                f"No shared-boundary destination "
                f"for {source_key}"
            )

        destinations[source_index] = best_index

    print(
        f"Selected destinations: "
        f"{len(destinations):,}"
    )

    return destinations
  
  
def resolve_reassignment_cycles(records, destinations):
    print_heading("RESOLVING REASSIGNMENT CYCLES")

    resolved_cycles = 0

    for source_index in list(destinations):
        path = []
        visited = {}

        current_index = source_index

        while current_index in destinations:
            if current_index in visited:
                cycle = path[visited[current_index]:]

                # Preserve the largest component in the cycle.
                # Use road numbering zone and component ID
                # as deterministic tie-breakers.
                anchor_index = max(
                    cycle,
                    key=lambda index: (
                        records[index]["geometry"].area,
                        -records[index]["zone"],
                        -records[index]["component"],
                    ),
                )

                anchor = records[anchor_index]

                print("\nCircular reassignment detected:")

                for index in cycle:
                    record = records[index]

                    print(
                        f"  Zone {record['zone']}, "
                        f"component {record['component']} | "
                        f"{record['geometry'].area / 1e6:.6f} km²"
                    )

                print(
                    f"Preserving zone {anchor['zone']}, "
                    f"component {anchor['component']}"
                )

                # Removing the anchor's destination breaks
                # the cycle and preserves its original zone.
                del destinations[anchor_index]

                resolved_cycles += 1

                break

            visited[current_index] = len(path)
            path.append(current_index)

            current_index = destinations[current_index]

    print(f"\nResolved cycles: {resolved_cycles}")
    print(f"Remaining reassignments: {len(destinations)}")

    return destinations


# ---------------------------------------------------------------------------
# Resolve reassignment chains
# ---------------------------------------------------------------------------

def resolve_destination(
    source_index,
    destinations,
):
    visited = set()

    current_index = source_index

    while current_index in destinations:
        if current_index in visited:
            raise ValueError(
                "Circular component reassignment detected"
            )

        visited.add(current_index)

        current_index = destinations[current_index]

    return current_index


# ---------------------------------------------------------------------------
# Reassign disconnected components
# ---------------------------------------------------------------------------

def reassign_components(
    records,
    component_lookup,
    candidates,
    destinations,
):
    print_heading("REASSIGNING DISCONNECTED COMPONENTS")

    final_assignments = {}

    for index, record in enumerate(records):
        destination_index = resolve_destination(
            index,
            destinations,
        )

        final_assignments[index] = (
            records[destination_index]["zone"]
        )

    reassignment_report = []

    print(
        f"{'Source':<8}"
        f"{'Component':>11}"
        f"{'Destination':>14}"
        f"{'Area km²':>14}"
        f"{'Own km':>12}"
        f"{'Other km':>12}"
    )

    print("-" * 71)

    for row in candidates:
        source_key = (
            int(row["zone"]),
            int(row["component"]),
        )

        source_index = component_lookup[source_key]

        source = records[source_index]

        destination_zone = (
            final_assignments[source_index]
        )

        if destination_zone == source["zone"]:
            print(
                f"Preserving zone {source['zone']}, "
                f"component {source['component']} "
                f"after cycle resolution"
            )

            continue

        area_km2 = (
            source["geometry"].area / 1e6
        )

        own_road_km = float(
            row["own_road_km"]
        )

        competing_road_km = float(
            row["competing_road_km"]
        )

        reassignment_report.append({
            "source_zone": source["zone"],
            "source_component": source["component"],
            "destination_zone": destination_zone,
            "classification": row["classification"],
            "area_km2": area_km2,
            "own_road_km": own_road_km,
            "competing_road_km": competing_road_km,
        })

        print(
            f"{source['zone']:<8}"
            f"{source['component']:>11}"
            f"{destination_zone:>14}"
            f"{area_km2:>14.6f}"
            f"{own_road_km:>12.3f}"
            f"{competing_road_km:>12.3f}"
        )

    grouped_geometries = {
        zone: []
        for zone in ZONES
    }

    for index, record in enumerate(records):
        destination_zone = (
            final_assignments[index]
        )

        grouped_geometries[
            destination_zone
        ].append(record["geometry"])

    print("\nDissolving cleaned numbering zones...")

    cleaned_regions = {}

    for zone in ZONES:
        cleaned_regions[zone] = polygonal_geometry(
            union_all(grouped_geometries[zone])
        )

    print_heading("REASSIGNMENT SUMMARY")

    total_area = sum(
        row["area_km2"]
        for row in reassignment_report
    )

    total_own_road_length = sum(
        row["own_road_km"]
        for row in reassignment_report
    )

    print(
        f"Reassigned components: "
        f"{len(reassignment_report):,}"
    )

    print(
        f"Reassigned area: "
        f"{total_area:,.6f} km²"
    )

    print(
        f"Original matching road length "
        f"in reassigned components: "
        f"{total_own_road_length:,.3f} km"
    )

    print(
        f"Remaining numbering zones: "
        f"{len(cleaned_regions)}"
    )

    return cleaned_regions, reassignment_report


# ---------------------------------------------------------------------------
# Compare initial and cleaned regions
# ---------------------------------------------------------------------------

def compare_regions(
    initial_regions,
    cleaned_regions,
):
    print_heading("NUMBERING ZONE COMPARISON")

    print(
        f"{'Zone':<8}"
        f"{'Initial km²':>15}"
        f"{'Cleaned km²':>15}"
        f"{'Change km²':>15}"
        f"{'Initial parts':>16}"
        f"{'Cleaned parts':>16}"
    )

    print("-" * 85)

    for zone in ZONES:
        initial = initial_regions[zone]
        cleaned = cleaned_regions[zone]

        initial_area = initial.area / 1e6
        cleaned_area = cleaned.area / 1e6

        initial_components = len(
            list(iter_polygons(initial))
        )

        cleaned_components = len(
            list(iter_polygons(cleaned))
        )

        print(
            f"{zone:<8}"
            f"{initial_area:>15,.3f}"
            f"{cleaned_area:>15,.3f}"
            f"{cleaned_area - initial_area:>+15,.3f}"
            f"{initial_components:>16,}"
            f"{cleaned_components:>16,}"
        )


# ---------------------------------------------------------------------------
# Write cleaned outputs
# ---------------------------------------------------------------------------

def write_outputs(
    cleaned_regions,
    reassignment_report,
):
    # Reuse the existing GeoJSON writer.

    generator.OUTPUT_PATH = OUTPUT_PATH

    generator.write_geojson(
        cleaned_regions
    )

    print_heading("WRITING REASSIGNMENT REPORT")

    with REASSIGNMENT_REPORT_PATH.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=list(
                reassignment_report[0].keys()
            ),
        )

        writer.writeheader()

        for row in reassignment_report:
            writer.writerow({
                key: (
                    round(value, 9)
                    if isinstance(value, float)
                    else value
                )
                for key, value in row.items()
            })

    print(
        f"Output: "
        f"{REASSIGNMENT_REPORT_PATH.relative_to(ROOT)}"
    )


# ---------------------------------------------------------------------------
# Visualization
# ---------------------------------------------------------------------------

def save_visualization(
    initial_regions,
    cleaned_regions,
    boundary,
    candidate,
):
    import matplotlib.pyplot as plt

    from matplotlib.patches import Patch

    print_heading("SAVING VISUALIZATION")

    figure, axes = plt.subplots(
        1,
        3,
        figsize=(21, 10),
    )

    figure.suptitle(
        "Ireland - Cleaned Regional Road Numbering Zones",
        fontsize=18,
    )

    panels = (
        (
            initial_regions,
            "Initial zones — S2",
        ),
        (
            cleaned_regions,
            "Cleaned numbering zones",
        ),
        (
            cleaned_regions,
            "Cleaned zones with road observations",
        ),
    )

    min_x, min_y, max_x, max_y = boundary.bounds

    for ax, (regions, title) in zip(
        axes,
        panels,
    ):
        for zone in ZONES:
            color = generator.ZONE_COLORS[zone]

            for polygon in iter_polygons(
                regions[zone]
            ):
                generator.draw_polygon(
                    ax,
                    polygon,
                    color,
                )

        ax.set_xlim(
            min_x - 5000,
            max_x + 5000,
        )

        ax.set_ylim(
            min_y - 5000,
            max_y + 5000,
        )

        ax.set_title(title)
        ax.set_aspect("equal")
        ax.axis("off")

    # Label the initial and cleaned zones.

    for ax, regions in (
        (axes[0], initial_regions),
        (axes[1], cleaned_regions),
    ):
        for zone in ZONES:
            primary = sorted_components(
                regions[zone]
            )[0]

            point = primary.representative_point()

            ax.text(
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

    # Overlay the original road observations.

    for zone in ZONES:
        mask = candidate["sample_zone"] == zone

        axes[2].scatter(
            candidate["sample_x"][mask],
            candidate["sample_y"][mask],
            s=0.3,
            color=generator.ZONE_COLORS[zone],
            edgecolors="black",
            linewidths=0.08,
            alpha=0.9,
        )

    legend = [
        Patch(
            facecolor=generator.ZONE_COLORS[zone],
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

    initial_regions = generate_regions(
        candidate,
        boundary,
    )

    report, candidates = load_component_report()

    records, component_lookup, tree = (
        index_components(
            initial_regions,
            report,
        )
    )

    destinations = select_destinations(
        candidates,
        records,
        component_lookup,
        tree,
    )
    
    destinations = resolve_reassignment_cycles(
        records,
        destinations,
    )

    cleaned_regions, reassignment_report = (
        reassign_components(
            records,
            component_lookup,
            candidates,
            destinations,
        )
    )

    compare_regions(
        initial_regions,
        cleaned_regions,
    )

    validate_coverage(
        cleaned_regions,
        boundary,
    )

    evaluate_agreement(
        cleaned_regions,
        candidate,
    )

    write_outputs(
        cleaned_regions,
        reassignment_report,
    )

    save_visualization(
        initial_regions,
        cleaned_regions,
        boundary,
        candidate,
    )

    print_heading("PROCESSING COMPLETE")

    print(
        f"Numbering zones: "
        f"{len(cleaned_regions)}"
    )

    print(
        f"Reassigned components: "
        f"{len(reassignment_report)}"
    )

    print(
        f"Polygon components: "
        f"{sum(len(list(iter_polygons(g))) for g in cleaned_regions.values()):,}"
    )

    print("No geometry simplification was performed.")
    print("No files were written to the public directory.")

    print(
        f"Elapsed: "
        f"{time.perf_counter() - started:.2f}s"
    )


if __name__ == "__main__":
    main()