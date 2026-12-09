"""
Generate initial Voronoi-based telephone area code regions for Ireland.

Uses the selected spatially filtered telephone observations to
construct geographic area code regions, clipped to the Republic
of Ireland's national boundary.

No component reassignment or simplification is performed.

Inputs:
    data/intermediate/countries/ireland/area-codes/
        spatial-filter-candidates.csv

    public/data/countries/ireland/geojson/
        counties.geojson

Outputs:
    data/intermediate/countries/ireland/area-codes/
        initial-area-codes.geojson
        initial-area-code-prefixes.geojson
        initial-area-code-regions.png
        component-inspection.csv

Usage:
    python scripts/countries/europe/ireland/process/generate-area-code-regions.py
"""

import csv
import importlib.util
import json
import time

from collections import Counter, defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from pyproj import Transformer

from shapely import (
    get_num_coordinates,
    intersects_xy,
    prepare,
    voronoi_polygons,
)

from shapely.geometry import MultiPoint, mapping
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

INPUT_PATH = DATA_DIR / "spatial-filter-candidates.csv"

AREA_CODES_PATH = DATA_DIR / "initial-area-codes.geojson"

PREFIXES_PATH = (
    DATA_DIR / "initial-area-code-prefixes.geojson"
)

VISUALIZATION_PATH = (
    DATA_DIR / "initial-area-code-regions.png"
)

COMPONENT_REPORT_PATH = (
    DATA_DIR / "component-inspection.csv"
)

SELECTED_FILTER = "F5"

EXPECTED_AREA_CODES = 49
EXPECTED_PREFIXES = 7

METRIC_CRS = 2157
OUTPUT_CRS = 4326

PREFIX_COLORS = {
    "01": "#946b32",
    "02": "#7777e8",
    "04": "#a5ad19",
    "05": "#8749ad",
    "06": "#75ad45",
    "07": "#246a39",
    "09": "#bd4135",
}

TO_METRIC = Transformer.from_crs(
    OUTPUT_CRS,
    METRIC_CRS,
    always_xy=True,
)

TO_WGS84 = Transformer.from_crs(
    METRIC_CRS,
    OUTPUT_CRS,
    always_xy=True,
)


# ---------------------------------------------------------------------------
# Existing utilities
# ---------------------------------------------------------------------------

def load_module(name, path):
    spec = importlib.util.spec_from_file_location(
        name,
        path,
    )

    module = importlib.util.module_from_spec(spec)

    spec.loader.exec_module(module)

    return module


INSPECT_DIR = (
    Path(__file__).resolve().parents[1]
    / "inspect"
)

inspection = load_module(
    "phone_observations",
    INSPECT_DIR / "phone-observations.py",
)

admin = load_module(
    "admin_geometries",
    INSPECT_DIR / "admin-geometries.py",
)

print_heading = inspection.print_heading


# ---------------------------------------------------------------------------
# Observation loading
# ---------------------------------------------------------------------------

def load_observations():
    print_heading("LOADING FILTERED OBSERVATIONS")

    records = []
    seen_coordinates = set()

    with INPUT_PATH.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            if row[SELECTED_FILTER] != "1":
                continue

            x = float(row["x"])
            y = float(row["y"])

            coordinates = (x, y)

            if coordinates in seen_coordinates:
                raise ValueError(
                    f"Duplicate coordinates: {coordinates}"
                )

            seen_coordinates.add(coordinates)

            records.append({
                "area_code": row["area_code"],
                "x": x,
                "y": y,
            })

    codes = {
        record["area_code"]
        for record in records
    }

    prefixes = {
        code[:2]
        for code in codes
    }

    if len(codes) != EXPECTED_AREA_CODES:
        raise ValueError(
            f"Expected {EXPECTED_AREA_CODES} area codes, "
            f"found {len(codes)}"
        )

    if len(prefixes) != EXPECTED_PREFIXES:
        raise ValueError(
            f"Expected {EXPECTED_PREFIXES} prefixes, "
            f"found {len(prefixes)}"
        )

    print(f"Selected filter: {SELECTED_FILTER}")
    print(f"Locations: {len(records):,}")
    print(f"Area codes: {len(codes)}")
    print(f"Prefixes: {len(prefixes)}")

    return records


# ---------------------------------------------------------------------------
# National boundary
# ---------------------------------------------------------------------------

def load_boundary():
    print_heading("LOADING NATIONAL BOUNDARY")

    boundary = inspection.load_national_boundary()

    boundary = transform(
        TO_METRIC.transform,
        boundary,
    )

    boundary = admin.polygonal_geometry(
        boundary
    )

    print(
        f"National area: "
        f"{boundary.area / 1e6:,.6f} km²"
    )

    print(
        f"Polygon components: "
        f"{sum(1 for _ in admin.iter_polygons(boundary)):,}"
    )

    print(
        f"Coordinates: "
        f"{get_num_coordinates(boundary):,}"
    )

    return boundary


# ---------------------------------------------------------------------------
# Voronoi generation
# ---------------------------------------------------------------------------

def generate_voronoi_regions(records, boundary):
    print_heading("GENERATING VORONOI CELLS")

    coordinates = [
        (record["x"], record["y"])
        for record in records
    ]

    points = MultiPoint(coordinates)

    started = time.perf_counter()

    # Requires Shapely 2.1+ and GEOS 3.12+.
    # Ordered output guarantees that each cell corresponds
    # to the observation at the same index.
    voronoi = voronoi_polygons(
        points,
        extend_to=boundary.envelope,
        ordered=True,
    )

    cells = list(voronoi.geoms)

    if len(cells) != len(records):
        raise ValueError(
            f"Expected {len(records)} Voronoi cells, "
            f"found {len(cells)}"
        )

    print(f"Generated cells: {len(cells):,}")

    print(
        f"Generation time: "
        f"{time.perf_counter() - started:.2f}s"
    )

    print_heading("CLIPPING VORONOI CELLS")

    grouped_cells = defaultdict(list)

    empty_cells = 0

    started = time.perf_counter()

    for index, (record, cell) in enumerate(
        zip(records, cells),
        start=1,
    ):
        clipped = cell.intersection(boundary)

        polygons = list(
            admin.iter_polygons(clipped)
        )

        if not polygons:
            empty_cells += 1
            continue

        grouped_cells[
            record["area_code"]
        ].extend(polygons)

        if index % 2_000 == 0:
            print(
                f"Processed {index:,}/{len(cells):,} cells",
                flush=True,
            )

    print(f"Empty clipped cells: {empty_cells:,}")

    print(
        f"Clipping time: "
        f"{time.perf_counter() - started:.2f}s"
    )

    print_heading("DISSOLVING AREA CODE REGIONS")

    regions = {}

    for code, polygons in sorted(
        grouped_cells.items()
    ):
        geometry = unary_union(polygons)

        geometry = admin.polygonal_geometry(
            geometry
        )

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(
                f"Invalid area code region: {code}"
            )

        regions[code] = geometry

    if len(regions) != EXPECTED_AREA_CODES:
        raise ValueError(
            "One or more area code regions were lost"
        )

    print(f"Generated regions: {len(regions)}")

    return regions


# ---------------------------------------------------------------------------
# Prefix regions
# ---------------------------------------------------------------------------

def generate_prefix_regions(regions):
    print_heading("DISSOLVING PREFIX REGIONS")

    grouped = defaultdict(list)

    for code, geometry in regions.items():
        grouped[code[:2]].append(geometry)

    prefixes = {}

    for prefix, geometries in sorted(grouped.items()):
        geometry = unary_union(geometries)

        geometry = admin.polygonal_geometry(
            geometry
        )

        prefixes[prefix] = geometry

        print(
            f"  {prefix}: "
            f"{len(geometries):>2} area codes | "
            f"{geometry.area / 1e6:>10,.3f} km²"
        )

    if len(prefixes) != EXPECTED_PREFIXES:
        raise ValueError(
            "Unexpected prefix region count"
        )

    return prefixes


# ---------------------------------------------------------------------------
# Coverage validation
# ---------------------------------------------------------------------------

def inspect_coverage(
    title,
    regions,
    boundary,
):
    print_heading(title)

    geometries = list(regions.values())

    coverage = unary_union(geometries)

    total_area = sum(
        geometry.area
        for geometry in geometries
    )

    overlap = max(
        0,
        total_area - coverage.area,
    )

    missing = boundary.difference(
        coverage
    ).area

    outside = coverage.difference(
        boundary
    ).area

    invalid = [
        code
        for code, geometry in regions.items()
        if not geometry.is_valid
    ]

    print(f"Regions: {len(regions)}")

    print(
        f"Polygon components: "
        f"{sum(len(list(admin.iter_polygons(g))) for g in geometries):,}"
    )

    print(
        f"Coordinates: "
        f"{sum(get_num_coordinates(g) for g in geometries):,}"
    )

    print(f"Invalid regions: {len(invalid)}")

    print(
        f"Coverage area: "
        f"{coverage.area / 1e6:,.6f} km²"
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
        f"National coverage: "
        f"{boundary.intersection(coverage).area / boundary.area * 100:.8f}%"
    )

    if invalid:
        raise ValueError(
            f"Invalid regions: {invalid}"
        )


# ---------------------------------------------------------------------------
# Observation agreement
# ---------------------------------------------------------------------------

def inspect_observation_agreement(records, regions):
    print_heading("OBSERVATION AGREEMENT")

    grouped = defaultdict(list)

    for record in records:
        grouped[record["area_code"]].append(record)

    total = 0
    matched = 0

    mismatches = Counter()

    for code, observations in sorted(grouped.items()):
        geometry = regions[code]

        prepare(geometry)

        x = np.array([
            record["x"]
            for record in observations
        ])

        y = np.array([
            record["y"]
            for record in observations
        ])

        matches = intersects_xy(
            geometry,
            x,
            y,
        )

        count = int(matches.sum())

        total += len(observations)
        matched += count

        if count != len(observations):
            mismatches[code] = (
                len(observations) - count
            )

    print(f"Observations: {total:,}")
    print(f"Matched: {matched:,}")
    print(f"Unmatched: {total - matched:,}")

    print(
        f"Agreement: "
        f"{matched / total * 100:.6f}%"
    )

    if mismatches:
        print("\nUnmatched observations by code:")

        for code, count in sorted(
            mismatches.items()
        ):
            print(f"  {code}: {count}")


# ---------------------------------------------------------------------------
# Component inspection
# ---------------------------------------------------------------------------

def inspect_components(records, regions, boundary):
    print_heading("AREA CODE COMPONENT INSPECTION")

    points_by_code = defaultdict(list)

    for record in records:
        points_by_code[
            record["area_code"]
        ].append(record)

    region_codes = sorted(regions)

    region_geometries = [
        regions[code]
        for code in region_codes
    ]

    tree = STRtree(region_geometries)

    national_edge = boundary.boundary

    report = []

    print(
        f"{'Code':<8}"
        f"{'Components':>12}"
        f"{'Main km²':>14}"
        f"{'Other km²':>14}"
        f"{'Total km²':>14}"
    )

    print("-" * 65)

    for code in region_codes:
        geometry = regions[code]

        components = sorted(
            admin.iter_polygons(geometry),
            key=lambda polygon: polygon.area,
            reverse=True,
        )

        observations = points_by_code[code]

        x = np.array([
            record["x"]
            for record in observations
        ])

        y = np.array([
            record["y"]
            for record in observations
        ])

        main_area = components[0].area

        print(
            f"{code:<8}"
            f"{len(components):>12,}"
            f"{main_area / 1e6:>14,.3f}"
            f"{(geometry.area - main_area) / 1e6:>14,.3f}"
            f"{geometry.area / 1e6:>14,.3f}"
        )

        for index, component in enumerate(
            components,
            start=1,
        ):
            prepare(component)

            observation_count = int(
                intersects_xy(
                    component,
                    x,
                    y,
                ).sum()
            )

            edge_length = (
                component.boundary
                .intersection(national_edge)
                .length
            )

            neighbors = []

            for candidate in tree.query(
                component,
                predicate="intersects",
            ):
                candidate = int(candidate)

                neighbor_code = region_codes[candidate]

                if neighbor_code == code:
                    continue

                shared_length = (
                    component.boundary.intersection(
                        region_geometries[candidate].boundary
                    ).length
                )

                if shared_length > 0:
                    neighbors.append((
                        neighbor_code,
                        shared_length,
                    ))

            neighbors.sort(
                key=lambda item: item[1],
                reverse=True,
            )

            representative = (
                component.representative_point()
            )

            longitude, latitude = TO_WGS84.transform(
                representative.x,
                representative.y,
            )

            report.append({
                "area_code": code,
                "component": index,
                "is_main": int(index == 1),
                "area_km2": round(
                    component.area / 1e6,
                    8,
                ),
                "observations": observation_count,
                "national_edge_km": round(
                    edge_length / 1000,
                    6,
                ),
                "neighbor_count": len(neighbors),
                "longest_boundary_neighbor": (
                    neighbors[0][0]
                    if neighbors
                    else ""
                ),
                "shared_boundary_km": round(
                    neighbors[0][1] / 1000,
                    6,
                ) if neighbors else 0,
                "neighbors": ";".join(
                    f"{neighbor}:{length / 1000:.6f}"
                    for neighbor, length in neighbors
                ),
                "longitude": round(longitude, 7),
                "latitude": round(latitude, 7),
            })

    secondary = [
        row
        for row in report
        if not row["is_main"]
    ]

    inland = [
        row
        for row in secondary
        if row["national_edge_km"] == 0
    ]

    edge = [
        row
        for row in secondary
        if row["national_edge_km"] > 0
    ]

    isolated = [
        row
        for row in secondary
        if row["neighbor_count"] == 0
    ]

    print_heading("SECONDARY COMPONENT SUMMARY")

    print(f"Total components: {len(report):,}")
    print(f"Main components: {len(regions):,}")
    print(f"Secondary components: {len(secondary):,}")

    print(f"Inland secondary components: {len(inland):,}")
    print(f"National-edge components: {len(edge):,}")
    print(f"Components without neighbors: {len(isolated):,}")

    print(
        f"Secondary components without observations: "
        f"{sum(row['observations'] == 0 for row in secondary):,}"
    )

    print(
        f"Secondary components with one observation: "
        f"{sum(row['observations'] == 1 for row in secondary):,}"
    )

    print(
        f"Secondary components with multiple observations: "
        f"{sum(row['observations'] > 1 for row in secondary):,}"
    )

    print(
        f"Total secondary component area: "
        f"{sum(row['area_km2'] for row in secondary):,.6f} km²"
    )

    print_heading("LARGEST SECONDARY COMPONENTS")

    print(
        f"{'Code':<8}"
        f"{'Component':>11}"
        f"{'Area km²':>13}"
        f"{'Obs.':>8}"
        f"{'Edge km':>12}"
        f"{'Neighbor':>11}"
    )

    print("-" * 65)

    for row in sorted(
        secondary,
        key=lambda item: item["area_km2"],
        reverse=True,
    )[:30]:
        print(
            f"{row['area_code']:<8}"
            f"{row['component']:>11}"
            f"{row['area_km2']:>13,.3f}"
            f"{row['observations']:>8}"
            f"{row['national_edge_km']:>12,.3f}"
            f"{row['longest_boundary_neighbor']:>11}"
        )

    with COMPONENT_REPORT_PATH.open(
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
        f"\nComponent report: "
        f"{COMPONENT_REPORT_PATH.relative_to(ROOT)}"
    )


# ---------------------------------------------------------------------------
# GeoJSON output
# ---------------------------------------------------------------------------

def write_geojson(path, regions, property_name):
    features = []

    for value, geometry in sorted(regions.items()):
        geographic = transform(
            TO_WGS84.transform,
            geometry,
        )

        geographic = admin.polygonal_geometry(
            geographic
        )

        if geographic.is_empty or not geographic.is_valid:
            raise ValueError(
                f"Invalid output geometry: {value}"
            )

        properties = {
            property_name: value,
        }

        if property_name == "area_code":
            properties["prefix"] = value[:2]

        features.append({
            "type": "Feature",
            "id": value,
            "properties": properties,
            "geometry": mapping(geographic),
        })

    with path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            {
                "type": "FeatureCollection",
                "features": features,
            },
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    print(f"Output: {path.relative_to(ROOT)}")
    print(f"Features: {len(features)}")

    print(
        f"File size: "
        f"{path.stat().st_size / 1e6:.4f} MB"
    )


# ---------------------------------------------------------------------------
# Visualization
# ---------------------------------------------------------------------------

def draw_regions(
    ax,
    regions,
    colors,
    label_size,
):
    for value, geometry in sorted(regions.items()):
        polygons = list(
            admin.iter_polygons(geometry)
        )

        for polygon in polygons:
            x, y = polygon.exterior.xy

            ax.fill(
                x,
                y,
                facecolor=colors[value],
                edgecolor="#333333",
                linewidth=0.35,
            )

            for interior in polygon.interiors:
                x, y = interior.xy

                ax.fill(
                    x,
                    y,
                    facecolor="white",
                    edgecolor="#333333",
                    linewidth=0.25,
                )

        main = max(
            polygons,
            key=lambda polygon: polygon.area,
        )

        label_point = main.representative_point()

        ax.text(
            label_point.x,
            label_point.y,
            value,
            fontsize=label_size,
            ha="center",
            va="center",
            fontweight="bold",
            bbox={
                "facecolor": "white",
                "edgecolor": "none",
                "alpha": 0.65,
                "pad": 1,
            },
        )

    ax.set_aspect("equal")
    ax.axis("off")


def save_visualization(regions, prefixes):
    print_heading("SAVING VISUALIZATION")

    codes = sorted(regions)

    rng = np.random.default_rng(42)

    palette = plt.get_cmap("turbo")(
        np.linspace(0.03, 0.97, len(codes))
    )

    palette = palette[
        rng.permutation(len(palette))
    ]

    code_colors = dict(zip(codes, palette))

    grouped_colors = {
        code: PREFIX_COLORS[code[:2]]
        for code in codes
    }

    fig, axes = plt.subplots(
        1,
        3,
        figsize=(24, 12),
    )

    draw_regions(
        axes[0],
        regions,
        code_colors,
        label_size=7,
    )

    axes[0].set_title(
        f"Individual area codes\n"
        f"{len(regions)} regions",
        fontsize=15,
    )

    draw_regions(
        axes[1],
        regions,
        grouped_colors,
        label_size=7,
    )

    axes[1].set_title(
        "Area codes colored by prefix",
        fontsize=15,
    )

    draw_regions(
        axes[2],
        prefixes,
        PREFIX_COLORS,
        label_size=13,
    )

    axes[2].set_title(
        f"Dissolved prefix regions\n"
        f"{len(prefixes)} regions",
        fontsize=15,
    )

    fig.suptitle(
        f"Ireland - Initial telephone area code regions "
        f"({SELECTED_FILTER})",
        fontsize=18,
    )

    fig.tight_layout()

    fig.savefig(
        VISUALIZATION_PATH,
        dpi=180,
        bbox_inches="tight",
    )

    plt.close(fig)

    print(
        f"Output: "
        f"{VISUALIZATION_PATH.relative_to(ROOT)}"
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    started = time.perf_counter()

    records = load_observations()

    boundary = load_boundary()

    regions = generate_voronoi_regions(
        records,
        boundary,
    )

    prefixes = generate_prefix_regions(
        regions
    )

    inspect_coverage(
        "AREA CODE COVERAGE VALIDATION",
        regions,
        boundary,
    )

    inspect_coverage(
        "PREFIX COVERAGE VALIDATION",
        prefixes,
        boundary,
    )

    inspect_observation_agreement(
        records,
        regions,
    )

    inspect_components(
        records,
        regions,
        boundary,
    )

    print_heading("WRITING INTERMEDIATE GEOJSON")

    write_geojson(
        AREA_CODES_PATH,
        regions,
        "area_code",
    )

    write_geojson(
        PREFIXES_PATH,
        prefixes,
        "prefix",
    )

    save_visualization(
        regions,
        prefixes,
    )

    print_heading("PROCESSING COMPLETE")

    print(f"Area codes: {len(regions)}")
    print(f"Prefixes: {len(prefixes)}")
    print(f"Observations: {len(records):,}")

    print(
        "\nNo component cleanup or simplification "
        "has been performed."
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