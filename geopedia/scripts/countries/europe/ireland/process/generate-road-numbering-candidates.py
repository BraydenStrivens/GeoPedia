"""
Generate candidate regional road numbering zones for Ireland.

Uses length-weighted Gaussian density estimation to compare
five smoothing distances for regional roads R100–R799.

Inputs:
    data/intermediate/countries/ireland/road-numbering/
        regional-roads.csv

    public/data/countries/ireland/geojson/
        counties.geojson

Outputs:
    data/intermediate/countries/ireland/road-numbering/
        road-numbering-candidates.npz
        road-numbering-candidates.png

Usage:
    python scripts/countries/europe/ireland/process/generate-road-numbering-candidates.py
"""

import csv
import importlib.util
import time

from collections import Counter, defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.patches import Patch
from scipy.ndimage import gaussian_filter, label
from scipy.spatial import cKDTree
from shapely import from_wkb, intersects_xy, line_interpolate_point


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = (
    ROOT
    / "data/intermediate/countries/ireland/road-numbering"
)

INPUT_PATH = DATA_DIR / "regional-roads.csv"

CANDIDATES_PATH = (
    DATA_DIR / "road-numbering-candidates.npz"
)

VISUALIZATION_PATH = (
    DATA_DIR / "road-numbering-candidates.png"
)

GRID_SIZE_M = 500
SAMPLE_INTERVAL_M = 250

GRID_PADDING_M = 20_000

ZONES = tuple(range(1, 8))

SIGMA_VALUES_KM = {
    "S1": 2.5,
    "S2": 5.0,
    "S3": 7.5,
    "S4": 10.0,
    "S5": 15.0,
}

ALLOWED_HIGHWAYS = {
    "motorway",
    "motorway_link",
    "trunk",
    "trunk_link",
    "primary",
    "primary_link",
    "secondary",
    "secondary_link",
    "tertiary",
    "tertiary_link",
    "unclassified",
    "residential",
    "living_street",
    "service",
}

ZONE_COLORS = {
    1: "#d73027",
    2: "#984ea3",
    3: "#377eb8",
    4: "#4daf4a",
    5: "#e6ab02",
    6: "#756bb1",
    7: "#ff7f00",
}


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
draw_boundary = inspection.draw_boundary


# ---------------------------------------------------------------------------
# Load eligible road geometries
# ---------------------------------------------------------------------------

def load_roads():
    print_heading("LOADING REGIONAL ROAD GEOMETRIES")

    roads = []

    excluded_counts = Counter()
    excluded_lengths = defaultdict(float)

    total_rows = 0
    total_length_m = 0.0

    with INPUT_PATH.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            total_rows += 1

            length_m = float(row["length_m"])

            total_length_m += length_m

            if int(row["digit_count"]) != 3:
                reason = "non_three_digit"

            elif int(row["prefix"]) not in ZONES:
                reason = "excluded_prefix"

            elif row["highway"] not in ALLOWED_HIGHWAYS:
                reason = "excluded_highway"

            else:
                reason = None

            if reason is not None:
                excluded_counts[reason] += 1
                excluded_lengths[reason] += length_m
                continue

            geometry = from_wkb(
                bytes.fromhex(row["geometry_wkb"])
            )

            if (
                geometry.is_empty
                or geometry.geom_type != "LineString"
                or geometry.length <= 0
            ):
                raise ValueError(
                    f"Invalid road geometry: "
                    f"{row['osm_way_id']}"
                )

            roads.append({
                "osm_way_id": row["osm_way_id"],
                "road_ref": row["road_ref"],
                "zone": int(row["prefix"]),
                "geometry": geometry,
                "length_m": geometry.length,
            })

    print(f"Input rows: {total_rows:,}")
    print(f"Retained rows: {len(roads):,}")

    print(
        f"Input reference length: "
        f"{total_length_m / 1000:,.3f} km"
    )

    print(
        f"Retained reference length: "
        f"{sum(r['length_m'] for r in roads) / 1000:,.3f} km"
    )

    print("\nExcluded rows:")

    for reason, count in excluded_counts.items():
        print(
            f"  {reason:<24}"
            f"{count:>8,} rows | "
            f"{excluded_lengths[reason] / 1000:>10,.3f} km"
        )

    represented = {
        road["zone"]
        for road in roads
    }

    if represented != set(ZONES):
        raise ValueError(
            f"Unexpected represented zones: {represented}"
        )

    return roads


# ---------------------------------------------------------------------------
# Road sampling
# ---------------------------------------------------------------------------

def sample_roads(roads):
    print_heading("SAMPLING REGIONAL ROADS")

    x_parts = []
    y_parts = []
    zone_parts = []
    weight_parts = []

    zone_lengths = defaultdict(float)
    zone_refs = defaultdict(set)
    zone_samples = Counter()

    # Identical geometries with multiple eligible references
    # share their physical length rather than multiplying it.
    geometry_counts = Counter(
        (
            road["osm_way_id"],
            road["geometry"].wkb,
        )
        for road in roads
    )

    for road in roads:
        geometry = road["geometry"]
        length_m = road["length_m"]
        zone = road["zone"]

        sample_count = max(
            1,
            int(np.ceil(length_m / SAMPLE_INTERVAL_M)),
        )

        interval = length_m / sample_count

        distances = (
            np.arange(sample_count, dtype=float) + 0.5
        ) * interval

        points = line_interpolate_point(
            geometry,
            distances,
        )

        x = np.array(
            [point.x for point in points],
            dtype=np.float64,
        )

        y = np.array(
            [point.y for point in points],
            dtype=np.float64,
        )

        multiplicity = geometry_counts[
            (
                road["osm_way_id"],
                geometry.wkb,
            )
        ]

        weight = interval / multiplicity

        x_parts.append(x)
        y_parts.append(y)

        zone_parts.append(
            np.full(
                sample_count,
                zone,
                dtype=np.uint8,
            )
        )

        weight_parts.append(
            np.full(
                sample_count,
                weight,
                dtype=np.float64,
            )
        )

        zone_lengths[zone] += weight * sample_count
        zone_refs[zone].add(road["road_ref"])
        zone_samples[zone] += sample_count

    samples = {
        "x": np.concatenate(x_parts),
        "y": np.concatenate(y_parts),
        "zone": np.concatenate(zone_parts),
        "weight": np.concatenate(weight_parts),
    }

    print(
        f"{'Zone':<10}"
        f"{'References':>12}"
        f"{'Samples':>14}"
        f"{'Length km':>16}"
    )

    print("-" * 52)

    for zone in ZONES:
        print(
            f"{zone:<10}"
            f"{len(zone_refs[zone]):>12,}"
            f"{zone_samples[zone]:>14,}"
            f"{zone_lengths[zone] / 1000:>16,.3f}"
        )

    print(
        f"\nTotal samples: "
        f"{len(samples['x']):,}"
    )

    print(
        f"Total weighted road length: "
        f"{samples['weight'].sum() / 1000:,.3f} km"
    )

    return samples


# ---------------------------------------------------------------------------
# Grid construction
# ---------------------------------------------------------------------------

def create_grid(boundary):
    print_heading("CREATING DENSITY GRID")

    min_x, min_y, max_x, max_y = boundary.bounds

    x_min = (
        np.floor(
            (min_x - GRID_PADDING_M) / GRID_SIZE_M
        ) * GRID_SIZE_M
    )

    y_min = (
        np.floor(
            (min_y - GRID_PADDING_M) / GRID_SIZE_M
        ) * GRID_SIZE_M
    )

    x_max = (
        np.ceil(
            (max_x + GRID_PADDING_M) / GRID_SIZE_M
        ) * GRID_SIZE_M
    )

    y_max = (
        np.ceil(
            (max_y + GRID_PADDING_M) / GRID_SIZE_M
        ) * GRID_SIZE_M
    )

    x_edges = np.arange(
        x_min,
        x_max + GRID_SIZE_M,
        GRID_SIZE_M,
    )

    y_edges = np.arange(
        y_min,
        y_max + GRID_SIZE_M,
        GRID_SIZE_M,
    )

    x_centers = (
        x_edges[:-1] + GRID_SIZE_M / 2
    )

    y_centers = (
        y_edges[:-1] + GRID_SIZE_M / 2
    )

    grid_x, grid_y = np.meshgrid(
        x_centers,
        y_centers,
    )

    national_mask = intersects_xy(
        boundary,
        grid_x,
        grid_y,
    )

    print(
        f"Grid dimensions: "
        f"{len(x_centers):,} × {len(y_centers):,}"
    )

    print(f"Grid cells: {grid_x.size:,}")

    print(
        f"National center cells: "
        f"{national_mask.sum():,}"
    )

    print(
        f"Grid resolution: {GRID_SIZE_M} m"
    )

    return {
        "x_edges": x_edges,
        "y_edges": y_edges,
        "x_centers": x_centers,
        "y_centers": y_centers,
        "grid_x": grid_x,
        "grid_y": grid_y,
        "national_mask": national_mask,
    }


# ---------------------------------------------------------------------------
# Length-weighted road histograms
# ---------------------------------------------------------------------------

def generate_histograms(samples, grid):
    print_heading("GENERATING ROAD LENGTH HISTOGRAMS")

    histograms = []

    for zone in ZONES:
        mask = samples["zone"] == zone

        histogram, _, _ = np.histogram2d(
            samples["y"][mask],
            samples["x"][mask],
            bins=(
                grid["y_edges"],
                grid["x_edges"],
            ),
            weights=samples["weight"][mask],
        )

        expected_length = (
            samples["weight"][mask].sum()
        )

        if not np.isclose(
            histogram.sum(),
            expected_length,
        ):
            raise ValueError(
                f"Road length lost from grid: {zone}"
            )

        histograms.append(histogram)

        print(
            f"Zone {zone}: "
            f"{histogram.sum() / 1000:,.3f} km | "
            f"{np.count_nonzero(histogram):,} occupied cells"
        )

    return np.stack(histograms)


# ---------------------------------------------------------------------------
# Generate candidate zone grids
# ---------------------------------------------------------------------------

def generate_candidate(
    histograms,
    sigma_km,
    samples,
    grid,
):
    sigma_cells = (
        sigma_km * 1000 / GRID_SIZE_M
    )

    densities = np.stack([
        gaussian_filter(
            histogram,
            sigma=sigma_cells,
            mode="constant",
            cval=0,
            truncate=4.0,
        )
        for histogram in histograms
    ])

    total_density = densities.sum(axis=0)

    zone_grid = (
        np.argmax(densities, axis=0) + 1
    ).astype(np.uint8)

    # Gaussian kernels have finite support. Remote cells
    # without any density use the nearest road sample.
    empty_mask = total_density <= 0

    fallback_count = int(
        np.count_nonzero(
            empty_mask & grid["national_mask"]
        )
    )

    if np.any(empty_mask):
        tree = cKDTree(
            np.column_stack((
                samples["x"],
                samples["y"],
            ))
        )

        empty_coordinates = np.column_stack((
            grid["grid_x"][empty_mask],
            grid["grid_y"][empty_mask],
        ))

        _, indices = tree.query(
            empty_coordinates
        )

        zone_grid[empty_mask] = (
            samples["zone"][indices]
        )

    confidence = np.divide(
        densities.max(axis=0),
        total_density,
        out=np.zeros_like(total_density),
        where=total_density > 0,
    )

    return {
        "zones": zone_grid,
        "confidence": confidence,
        "fallback_count": fallback_count,
    }


# ---------------------------------------------------------------------------
# Candidate evaluation
# ---------------------------------------------------------------------------

def evaluate_candidate(candidate, samples, grid):
    zone_grid = candidate["zones"]

    column_indices = np.floor(
        (
            samples["x"] - grid["x_edges"][0]
        ) / GRID_SIZE_M
    ).astype(int)

    row_indices = np.floor(
        (
            samples["y"] - grid["y_edges"][0]
        ) / GRID_SIZE_M
    ).astype(int)

    if (
        np.any(column_indices < 0)
        or np.any(row_indices < 0)
        or np.any(column_indices >= zone_grid.shape[1])
        or np.any(row_indices >= zone_grid.shape[0])
    ):
        raise ValueError("Road sample outside grid")

    predicted = zone_grid[
        row_indices,
        column_indices,
    ]

    matches = predicted == samples["zone"]

    agreement = (
        samples["weight"][matches].sum()
        / samples["weight"].sum()
    )

    national_mask = grid["national_mask"]

    statistics = {}

    connectivity = np.array([
        [0, 1, 0],
        [1, 1, 1],
        [0, 1, 0],
    ])

    for zone in ZONES:
        sample_mask = samples["zone"] == zone

        total_weight = (
            samples["weight"][sample_mask].sum()
        )

        matched_weight = (
            samples["weight"][
                sample_mask & matches
            ].sum()
        )

        zone_mask = (
            (zone_grid == zone) & national_mask
        )

        _, component_count = label(
            zone_mask,
            structure=connectivity,
        )

        statistics[zone] = {
            "agreement": matched_weight / total_weight,
            "area_km2": (
                zone_mask.sum()
                * GRID_SIZE_M ** 2
                / 1e6
            ),
            "components": component_count,
        }

    return {
        "agreement": agreement,
        "zones": statistics,
        "components": sum(
            item["components"]
            for item in statistics.values()
        ),
        "mean_confidence": float(
            candidate["confidence"][
                national_mask
            ].mean()
        ),
    }


def print_candidate_summary(candidates):
    print_heading("CANDIDATE COMPARISON")

    print(
        f"{'Candidate':<12}"
        f"{'Sigma km':>10}"
        f"{'Agreement':>14}"
        f"{'Components':>14}"
        f"{'Fallback':>12}"
    )

    print("-" * 62)

    for name, candidate in candidates.items():
        stats = candidate["statistics"]

        print(
            f"{name:<12}"
            f"{candidate['sigma_km']:>10.1f}"
            f"{stats['agreement'] * 100:>13.3f}%"
            f"{stats['components']:>14,}"
            f"{candidate['fallback_count']:>12,}"
        )

    print_heading("ROAD LENGTH AGREEMENT BY ZONE")

    print(
        f"{'Zone':<8}"
        + "".join(
            f"{name:>12}"
            for name in candidates
        )
    )

    print("-" * 68)

    for zone in ZONES:
        values = [
            candidate["statistics"]["zones"][zone][
                "agreement"
            ]
            for candidate in candidates.values()
        ]

        print(
            f"{zone:<8}"
            + "".join(
                f"{value * 100:>11.3f}%"
                for value in values
            )
        )

    print_heading("APPROXIMATE GRID AREA BY ZONE")

    print(
        f"{'Zone':<8}"
        + "".join(
            f"{name:>12}"
            for name in candidates
        )
    )

    print("-" * 68)

    for zone in ZONES:
        values = [
            candidate["statistics"]["zones"][zone][
                "area_km2"
            ]
            for candidate in candidates.values()
        ]

        print(
            f"{zone:<8}"
            + "".join(
                f"{value:>12,.1f}"
                for value in values
            )
        )

    print_heading("GRID COMPONENTS BY ZONE")

    print(
        f"{'Zone':<8}"
        + "".join(
            f"{name:>12}"
            for name in candidates
        )
    )

    print("-" * 68)

    for zone in ZONES:
        values = [
            candidate["statistics"]["zones"][zone][
                "components"
            ]
            for candidate in candidates.values()
        ]

        print(
            f"{zone:<8}"
            + "".join(
                f"{value:>12,}"
                for value in values
            )
        )


# ---------------------------------------------------------------------------
# Save candidate grids
# ---------------------------------------------------------------------------

def save_candidates(candidates, samples, grid):
    print_heading("SAVING CANDIDATE GRIDS")

    arrays = {
        "grid_size_m": np.array(GRID_SIZE_M),
        "x_edges": grid["x_edges"],
        "y_edges": grid["y_edges"],
        "national_mask": grid["national_mask"],
        "sample_x": samples["x"],
        "sample_y": samples["y"],
        "sample_zone": samples["zone"],
        "sample_weight": samples["weight"],
    }

    for name, candidate in candidates.items():
        arrays[f"{name}_zones"] = candidate["zones"]

        arrays[f"{name}_sigma_km"] = np.array(
            candidate["sigma_km"]
        )

    np.savez_compressed(
        CANDIDATES_PATH,
        **arrays,
    )

    print(
        f"Output: "
        f"{CANDIDATES_PATH.relative_to(ROOT)}"
    )

    print(
        f"File size: "
        f"{CANDIDATES_PATH.stat().st_size / 1e6:,.4f} MB"
    )


# ---------------------------------------------------------------------------
# Visualization
# ---------------------------------------------------------------------------

def save_visualization(
    candidates,
    samples,
    grid,
    boundary,
):
    print_heading("SAVING VISUALIZATION")

    figure, axes = plt.subplots(
        2,
        3,
        figsize=(21, 16),
    )

    figure.suptitle(
        "Ireland - Regional Road Numbering Candidates",
        fontsize=18,
    )

    axes = axes.ravel()

    colors = [
        ZONE_COLORS[zone]
        for zone in ZONES
    ]

    cmap = ListedColormap(colors)

    norm = BoundaryNorm(
        np.arange(0.5, 8.5, 1),
        cmap.N,
    )

    # Original road observations.
    ax = axes[0]

    draw_boundary(ax, boundary)

    for zone in ZONES:
        mask = samples["zone"] == zone

        ax.scatter(
            samples["x"][mask],
            samples["y"][mask],
            s=0.15,
            color=ZONE_COLORS[zone],
            alpha=0.8,
            linewidths=0,
            zorder=2,
        )

    ax.set_title(
        "Original R1xx–R7xx road samples",
        fontsize=13,
    )

    extent = [
        grid["x_edges"][0],
        grid["x_edges"][-1],
        grid["y_edges"][0],
        grid["y_edges"][-1],
    ]

    for ax, (name, candidate) in zip(
        axes[1:],
        candidates.items(),
    ):
        masked_zones = np.ma.masked_where(
            ~grid["national_mask"],
            candidate["zones"],
        )

        ax.imshow(
            masked_zones,
            origin="lower",
            extent=extent,
            cmap=cmap,
            norm=norm,
            interpolation="nearest",
            zorder=1,
        )

        draw_boundary(ax, boundary)

        stats = candidate["statistics"]

        ax.set_title(
            f"{name} — Sigma {candidate['sigma_km']:g} km\n"
            f"Agreement: {stats['agreement'] * 100:.3f}% | "
            f"Components: {stats['components']}",
            fontsize=13,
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
        fontsize=13,
    )

    figure.tight_layout(
        rect=(0, 0.04, 1, 0.95)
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

    boundary = load_boundary()

    roads = load_roads()

    samples = sample_roads(roads)

    grid = create_grid(boundary)

    histograms = generate_histograms(
        samples,
        grid,
    )

    print_heading("GENERATING NUMBERING CANDIDATES")

    candidates = {}

    for name, sigma_km in SIGMA_VALUES_KM.items():
        candidate_started = time.perf_counter()

        candidate = generate_candidate(
            histograms,
            sigma_km,
            samples,
            grid,
        )

        candidate["sigma_km"] = sigma_km

        candidate["statistics"] = evaluate_candidate(
            candidate,
            samples,
            grid,
        )

        candidates[name] = candidate

        print(
            f"{name}: "
            f"Sigma {sigma_km:g} km | "
            f"Agreement "
            f"{candidate['statistics']['agreement'] * 100:.3f}% | "
            f"Elapsed "
            f"{time.perf_counter() - candidate_started:.2f}s"
        )

    print_candidate_summary(candidates)

    save_candidates(
        candidates,
        samples,
        grid,
    )

    save_visualization(
        candidates,
        samples,
        grid,
        boundary,
    )

    print_heading("PROCESSING COMPLETE")

    print(f"Candidates generated: {len(candidates)}")
    print(f"Numbering zones: {len(ZONES)}")

    print(
        "No final smoothing distance has been selected."
    )

    print("No vector geometries have been generated.")
    print("No files were written to the public directory.")

    print(
        f"Elapsed: "
        f"{time.perf_counter() - started:.2f}s"
    )


if __name__ == "__main__":
    main()