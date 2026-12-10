"""
Generate and evaluate Iceland road numbering zone candidates.

Inputs:
    data/intermediate/countries/iceland/road-numbering/
        filtered-numbered-roads.geojson

    data/raw/countries/iceland/humdata/
        isl_admin0.geojson

Outputs:
    data/intermediate/countries/iceland/road-numbering/
        road-zone-candidates.npz
        candidates-sigma-*.png
        candidates-distance-*.png

Dependencies:
    numpy
    scipy
    matplotlib
    shapely
    pyproj
    inspect/road-distribution.py

Usage:
    python scripts/countries/europe/iceland/inspect/road-zone-candidates.py
"""

import importlib.util
import json
import math
import time
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch

from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree

from shapely import intersects_xy
from shapely.geometry import shape
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = (
    ROOT
    / "data/intermediate/countries/iceland/road-numbering"
)

INPUT_PATH = DATA_DIR / "filtered-numbered-roads.geojson"

OUTPUT_PATH = DATA_DIR / "road-zone-candidates.npz"

DISTRIBUTION_PATH = (
    Path(__file__).parent / "road-distribution.py"
)

SPEC = importlib.util.spec_from_file_location(
    "road_distribution",
    DISTRIBUTION_PATH,
)

distribution = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(distribution)

inspection = distribution.inspection


PREFIXES = np.arange(2, 10, dtype=np.uint8)

GRID_SIZE = 500
SAMPLE_INTERVAL = 250

SIGMAS_KM = [2.5, 5, 7.5, 10, 15]

MAX_DISTANCES_KM = [5, 10, 15, 20, 25]

CATEGORY_WEIGHTS = {
    "ordinary": 1.0,
    "four_digit": 1.0,
    "f_roads": 1.0,
}

CATEGORY_NAMES = list(CATEGORY_WEIGHTS)

PREFIX_COLORS = distribution.PREFIX_COLORS

# Grid values:
#   0: outside Iceland
#   1: unassigned Icelandic territory
#   2–9: road numbering zones

COLORMAP = ListedColormap([
    "#FFFFFF",
    "#D5D5D5",
    *[
        PREFIX_COLORS[str(prefix)]
        for prefix in PREFIXES
    ],
])

COLOR_NORM = BoundaryNorm(
    np.arange(-0.5, 10.5, 1),
    COLORMAP.N,
)


def print_heading(title):
    inspection.print_heading(title)


def load_roads():
    print_heading("LOADING FILTERED ROADS")

    with INPUT_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        data = json.load(file)

    records = []

    for feature in data["features"]:
        properties = feature["properties"]

        geometry = transform(
            inspection.TRANSFORMER.transform,
            shape(feature["geometry"]),
        )

        prefix = int(properties["prefix"])
        category = properties["category"]

        if prefix not in PREFIXES:
            raise ValueError(
                f"Unexpected prefix: {prefix}"
            )

        if category not in CATEGORY_WEIGHTS:
            raise ValueError(
                f"Unexpected category: {category}"
            )

        for line in distribution.iter_lines(geometry):
            if line.length <= 0:
                continue

            records.append({
                "geometry": line,
                "prefix": prefix,
                "category": category,
                "ref": properties["ref"],
            })

    total_length = sum(
        record["geometry"].length
        for record in records
    )

    print(f"Line features: {len(records):,}")
    print(f"Road length: {total_length / 1000:,.3f} km")

    return records


def sample_roads(records):
    print_heading("SAMPLING NUMBERED ROADS")

    coordinates = []
    prefixes = []
    lengths = []
    weights = []
    categories = []

    for record in records:
        geometry = record["geometry"]

        sample_count = max(
            1,
            math.ceil(
                geometry.length / SAMPLE_INTERVAL
            ),
        )

        segment_length = (
            geometry.length / sample_count
        )

        category = record["category"]

        category_weight = CATEGORY_WEIGHTS[category]

        category_index = CATEGORY_NAMES.index(
            category
        )

        for index in range(sample_count):
            distance = (
                (index + 0.5) * segment_length
            )

            point = geometry.interpolate(distance)

            coordinates.append(
                (point.x, point.y)
            )

            prefixes.append(record["prefix"])

            lengths.append(segment_length)

            weights.append(
                segment_length * category_weight
            )

            categories.append(category_index)

    samples = {
        "coordinates": np.asarray(
            coordinates,
            dtype=np.float64,
        ),

        "prefixes": np.asarray(
            prefixes,
            dtype=np.uint8,
        ),

        "lengths": np.asarray(
            lengths,
            dtype=np.float64,
        ),

        "weights": np.asarray(
            weights,
            dtype=np.float64,
        ),

        "categories": np.asarray(
            categories,
            dtype=np.uint8,
        ),
    }

    print(
        f"Road samples: "
        f"{len(samples['coordinates']):,}"
    )

    print(
        f"Represented road length: "
        f"{samples['lengths'].sum() / 1000:,.3f} km"
    )

    print("\nSamples by prefix:")

    for prefix in PREFIXES:
        mask = samples["prefixes"] == prefix

        print(
            f"  {prefix}: "
            f"{mask.sum():>8,} samples | "
            f"{samples['lengths'][mask].sum() / 1000:>10,.3f} km"
        )

    return samples


def create_grid(national):
    print_heading("CREATING ANALYSIS GRID")

    min_x, min_y, max_x, max_y = national.bounds

    # Padding prevents the Gaussian kernel from
    # being artificially truncated at the grid edge.
    padding = (
        max(SIGMAS_KM) * 1000 * 4
    )

    x_min = (
        math.floor(
            (min_x - padding) / GRID_SIZE
        )
        * GRID_SIZE
    )

    y_min = (
        math.floor(
            (min_y - padding) / GRID_SIZE
        )
        * GRID_SIZE
    )

    x_max = (
        math.ceil(
            (max_x + padding) / GRID_SIZE
        )
        * GRID_SIZE
    )

    y_max = (
        math.ceil(
            (max_y + padding) / GRID_SIZE
        )
        * GRID_SIZE
    )

    width = int(
        (x_max - x_min) / GRID_SIZE
    )

    height = int(
        (y_max - y_min) / GRID_SIZE
    )

    x_centers = (
        x_min
        + (np.arange(width) + 0.5) * GRID_SIZE
    )

    y_centers = (
        y_min
        + (np.arange(height) + 0.5) * GRID_SIZE
    )

    xx, yy = np.meshgrid(
        x_centers,
        y_centers,
    )

    national_mask = intersects_xy(
        national,
        xx,
        yy,
    )

    cell_area_km2 = GRID_SIZE ** 2 / 1e6

    raster_area = (
        national_mask.sum() * cell_area_km2
    )

    print(f"Resolution: {GRID_SIZE} m")
    print(f"Width: {width:,}")
    print(f"Height: {height:,}")
    print(f"Total cells: {width * height:,}")
    print(f"National cells: {national_mask.sum():,}")

    print(
        f"Raster national area: "
        f"{raster_area:,.3f} km²"
    )

    print(
        f"Vector national area: "
        f"{national.area / 1e6:,.3f} km²"
    )

    return {
        "x_min": x_min,
        "y_min": y_min,
        "x_max": x_max,
        "y_max": y_max,
        "width": width,
        "height": height,
        "xx": xx,
        "yy": yy,
        "national_mask": national_mask,
    }


def coordinates_to_cells(coordinates, grid):
    columns = np.floor(
        (
            coordinates[:, 0]
            - grid["x_min"]
        )
        / GRID_SIZE
    ).astype(np.int64)

    rows = np.floor(
        (
            coordinates[:, 1]
            - grid["y_min"]
        )
        / GRID_SIZE
    ).astype(np.int64)

    valid = (
        (columns >= 0)
        & (columns < grid["width"])
        & (rows >= 0)
        & (rows < grid["height"])
    )

    if not np.all(valid):
        raise ValueError(
            "Some road samples fall outside the grid"
        )

    return rows, columns


def create_density_grids(samples, grid):
    print_heading("CREATING ROAD DENSITY GRIDS")

    density = np.zeros(
        (
            len(PREFIXES),
            grid["height"],
            grid["width"],
        ),
        dtype=np.float32,
    )

    rows, columns = coordinates_to_cells(
        samples["coordinates"],
        grid,
    )

    for index, prefix in enumerate(PREFIXES):
        mask = samples["prefixes"] == prefix

        np.add.at(
            density[index],
            (
                rows[mask],
                columns[mask],
            ),
            samples["weights"][mask],
        )

        print(
            f"Prefix {prefix}: "
            f"{density[index].sum() / 1000:,.3f} "
            "weighted km"
        )

    return density, rows, columns


def calculate_road_distances(samples, grid):
    print_heading("CALCULATING NEAREST ROAD DISTANCES")

    tree = cKDTree(
        samples["coordinates"]
    )

    grid_coordinates = np.column_stack([
        grid["xx"].ravel(),
        grid["yy"].ravel(),
    ])

    distances, indices = tree.query(
        grid_coordinates,
        k=1,
        workers=-1,
    )

    shape = (
        grid["height"],
        grid["width"],
    )

    distances = distances.reshape(shape)

    nearest_prefixes = (
        samples["prefixes"][indices]
        .reshape(shape)
    )

    national_distances = distances[
        grid["national_mask"]
    ]

    print(
        f"Mean distance: "
        f"{national_distances.mean() / 1000:.3f} km"
    )

    print(
        f"Median distance: "
        f"{np.median(national_distances) / 1000:.3f} km"
    )

    print(
        f"Maximum distance: "
        f"{national_distances.max() / 1000:.3f} km"
    )

    print("\nNational coverage by maximum distance:")

    for distance_km in MAX_DISTANCES_KM:
        coverage = (
            np.mean(
                national_distances
                <= distance_km * 1000
            )
            * 100
        )

        print(
            f"  {distance_km:>2} km: "
            f"{coverage:.4f}%"
        )

    return distances, nearest_prefixes


def classify_prefixes(
    density,
    sigma_km,
    nearest_prefixes,
):
    sigma_cells = (
        sigma_km * 1000 / GRID_SIZE
    )

    smoothed = np.empty_like(density)

    for index in range(len(PREFIXES)):
        smoothed[index] = gaussian_filter(
            density[index],
            sigma=sigma_cells,
            mode="constant",
            cval=0,
            truncate=4.0,
        )

    maximum_density = smoothed.max(axis=0)

    labels = PREFIXES[
        np.argmax(smoothed, axis=0)
    ]

    # A finite Gaussian kernel can leave distant
    # cells with no density. Use the nearest road
    # prefix rather than an arbitrary argmax.
    unsupported = maximum_density <= 0

    labels[unsupported] = (
        nearest_prefixes[unsupported]
    )

    return labels, unsupported


def create_candidate(
    labels,
    distances,
    national_mask,
    maximum_distance_km,
):
    candidate = np.zeros(
        labels.shape,
        dtype=np.uint8,
    )

    candidate[national_mask] = 1

    supported = (
        national_mask
        & (
            distances
            <= maximum_distance_km * 1000
        )
    )

    candidate[supported] = labels[supported]

    return candidate


def weighted_percentage(mask, weights):
    total = weights.sum()

    if total <= 0:
        return 0.0

    return (
        weights[mask].sum()
        / total
        * 100
    )


def evaluate_candidate(
    candidate,
    labels,
    distances,
    maximum_distance_km,
    samples,
    sample_rows,
    sample_columns,
    national_mask,
):
    cell_area_km2 = GRID_SIZE ** 2 / 1e6

    assigned = candidate >= 2

    assigned_cells = assigned.sum()

    assigned_area = (
        assigned_cells * cell_area_km2
    )

    national_cells = national_mask.sum()

    coverage = (
        assigned_cells / national_cells * 100
    )

    # Evaluate the underlying grid classification
    # at every road sample, including coastal samples
    # whose cell centers may fall outside Iceland.
    #
    # This avoids counting raster coastline artifacts
    # as incorrect road prefix classifications.
    predicted = labels[
        sample_rows,
        sample_columns,
    ]

    sample_distances = distances[
        sample_rows,
        sample_columns,
    ]

    supported_samples = (
        sample_distances
        <= maximum_distance_km * 1000
    )

    correct = (
        supported_samples
        & (
            predicted
            == samples["prefixes"]
        )
    )

    weights = samples["lengths"]

    agreement = weighted_percentage(
        correct,
        weights,
    )

    road_coverage = weighted_percentage(
        supported_samples,
        weights,
    )

    category_agreements = {}

    for index, category in enumerate(CATEGORY_NAMES):
        mask = samples["categories"] == index

        category_agreements[category] = (
            weighted_percentage(
                correct[mask],
                weights[mask],
            )
        )

    prefix_agreements = {}

    prefix_areas = {}

    for prefix in PREFIXES:
        mask = samples["prefixes"] == prefix

        prefix_agreements[str(prefix)] = (
            weighted_percentage(
                correct[mask],
                weights[mask],
            )
        )

        prefix_areas[str(prefix)] = (
            np.count_nonzero(
                candidate == prefix
            )
            * cell_area_km2
        )

    return {
        "assigned_area": assigned_area,

        "unassigned_area": (
            (national_cells - assigned_cells)
            * cell_area_km2
        ),

        "coverage": coverage,

        "agreement": agreement,

        "road_coverage": road_coverage,

        "category_agreements":
            category_agreements,

        "prefix_agreements":
            prefix_agreements,

        "prefix_areas": prefix_areas,
    }


def draw_candidate(
    ax,
    candidate,
    national,
    grid,
    title,
):
    extent = [
        grid["x_min"] / 1000,
        grid["x_max"] / 1000,
        grid["y_min"] / 1000,
        grid["y_max"] / 1000,
    ]

    ax.imshow(
        candidate,
        origin="lower",
        extent=extent,
        cmap=COLORMAP,
        norm=COLOR_NORM,
        interpolation="nearest",
    )

    # Overlay the true coastline for visual reference.
    boundaries = []

    for polygon in inspection.iter_polygons(national):
        boundaries.append(
            np.asarray(polygon.exterior.coords)
            / 1000
        )

        for interior in polygon.interiors:
            boundaries.append(
                np.asarray(interior.coords)
                / 1000
            )

    ax.add_collection(
        distribution.LineCollection(
            boundaries,
            colors="#777777",
            linewidths=0.25,
            alpha=0.7,
        )
    )

    min_x, min_y, max_x, max_y = (
        value / 1000
        for value in national.bounds
    )

    padding = 8

    ax.set_xlim(
        min_x - padding,
        max_x + padding,
    )

    ax.set_ylim(
        min_y - padding,
        max_y + padding,
    )

    ax.set_aspect("equal")
    ax.set_axis_off()
    ax.set_title(title, fontsize=11)


def create_comparison_plot(
    candidates,
    results,
    keys,
    national,
    grid,
    filename,
    title,
):
    fig, axes = plt.subplots(
        2,
        3,
        figsize=(19, 12),
    )

    axes = axes.ravel()

    for ax, key in zip(axes, keys):
        sigma_km, distance_km = key

        result = results[key]

        subtitle = (
            f"Sigma {sigma_km:g} km | "
            f"Distance {distance_km:g} km\n"
            f"Coverage: {result['coverage']:.2f}% | "
            f"Agreement: {result['agreement']:.2f}%"
        )

        draw_candidate(
            ax,
            candidates[key],
            national,
            grid,
            subtitle,
        )

    legend_ax = axes[-1]
    legend_ax.set_axis_off()

    handles = [
        Patch(
            facecolor=PREFIX_COLORS[str(prefix)],
            label=f"Prefix {prefix}",
        )

        for prefix in PREFIXES
    ]

    handles.append(
        Patch(
            facecolor="#D5D5D5",
            label="Unassigned",
        )
    )

    legend_ax.legend(
        handles=handles,
        loc="center",
        ncol=2,
        fontsize=14,
        frameon=False,
    )

    fig.suptitle(
        title,
        fontsize=20,
    )

    fig.tight_layout(
        rect=[0, 0, 1, 0.95]
    )

    path = DATA_DIR / filename

    fig.savefig(
        path,
        dpi=160,
        bbox_inches="tight",
        facecolor="white",
    )

    plt.close(fig)

    print(filename)


def print_results(results):
    print_heading("CANDIDATE COMPARISON")

    print(
        f"{'Sigma km':>9}"
        f"{'Dist. km':>10}"
        f"{'Area km²':>14}"
        f"{'Coverage %':>13}"
        f"{'Agreement %':>14}"
        f"{'Ordinary %':>13}"
        f"{'4-digit %':>12}"
        f"{'F-road %':>11}"
    )

    print("-" * 96)

    for (sigma, distance), result in results.items():
        agreements = result["category_agreements"]

        print(
            f"{sigma:>9g}"
            f"{distance:>10g}"
            f"{result['assigned_area']:>14,.2f}"
            f"{result['coverage']:>13.4f}"
            f"{result['agreement']:>14.4f}"
            f"{agreements['ordinary']:>13.4f}"
            f"{agreements['four_digit']:>12.4f}"
            f"{agreements['f_roads']:>11.4f}"
        )

    print_heading("AGREEMENT BY PREFIX")

    # Maximum distance does not change the underlying
    # density classification, so report one distance
    # per smoothing candidate.
    reference_distance = 15

    print(
        f"{'Sigma km':>10}"
        + "".join(
            f"{str(prefix):>10}"
            for prefix in PREFIXES
        )
    )

    for sigma in SIGMAS_KM:
        result = results[
            (sigma, reference_distance)
        ]

        agreements = result["prefix_agreements"]

        print(
            f"{sigma:>10g}"
            + "".join(
                f"{agreements[str(prefix)]:>10.3f}"
                for prefix in PREFIXES
            )
        )

    print_heading("ASSIGNED AREA BY PREFIX")

    for sigma in SIGMAS_KM:
        print(f"\nSigma: {sigma:g} km")

        print(
            f"{'Distance':>10}"
            + "".join(
                f"{str(prefix):>10}"
                for prefix in PREFIXES
            )
            + f"{'Unassigned':>14}"
        )

        for distance in MAX_DISTANCES_KM:
            result = results[(sigma, distance)]

            areas = result["prefix_areas"]

            print(
                f"{distance:>10g}"
                + "".join(
                    f"{areas[str(prefix)]:>10,.1f}"
                    for prefix in PREFIXES
                )
                + f"{result['unassigned_area']:>14,.1f}"
            )


def save_candidates(
    candidates,
    classifications,
    distances,
    nearest_prefixes,
    samples,
    grid,
):
    print_heading("SAVING CANDIDATE GRIDS")

    candidate_array = np.stack([
        np.stack([
            candidates[(sigma, distance)]
            for distance in MAX_DISTANCES_KM
        ])

        for sigma in SIGMAS_KM
    ])

    classification_array = np.stack([
        classifications[sigma]
        for sigma in SIGMAS_KM
    ])

    np.savez_compressed(
        OUTPUT_PATH,

        candidates=candidate_array,

        classifications=classification_array,

        sigmas_km=np.asarray(SIGMAS_KM),

        maximum_distances_km=np.asarray(
            MAX_DISTANCES_KM
        ),

        prefixes=PREFIXES,

        grid_size=np.asarray(GRID_SIZE),

        x_min=np.asarray(grid["x_min"]),
        y_min=np.asarray(grid["y_min"]),

        x_max=np.asarray(grid["x_max"]),
        y_max=np.asarray(grid["y_max"]),

        national_mask=grid["national_mask"],

        nearest_road_distances=distances.astype(
            np.float32
        ),

        nearest_road_prefixes=nearest_prefixes,

        sample_coordinates=samples["coordinates"],

        sample_prefixes=samples["prefixes"],

        sample_lengths=samples["lengths"],

        sample_weights=samples["weights"],

        sample_categories=samples["categories"],

        category_names=np.asarray(CATEGORY_NAMES),

        projected_crs=np.asarray(
            inspection.EQUAL_AREA_CRS.to_string()
        ),
    )

    print(f"Output: {OUTPUT_PATH.relative_to(ROOT)}")

    print(
        f"Candidate array shape: "
        f"{candidate_array.shape}"
    )

    print(
        f"File size: "
        f"{OUTPUT_PATH.stat().st_size / 1e6:.4f} MB"
    )


def main():
    start_time = time.perf_counter()

    print_heading("ICELAND ROAD ZONE CANDIDATES")

    national = distribution.load_national_boundary()

    records = load_roads()

    samples = sample_roads(records)

    grid = create_grid(national)

    density, sample_rows, sample_columns = (
        create_density_grids(samples, grid)
    )

    distances, nearest_prefixes = (
        calculate_road_distances(samples, grid)
    )

    print_heading("GENERATING CANDIDATES")

    candidates = {}
    classifications = {}
    results = {}

    for sigma in SIGMAS_KM:
        labels, fallback = classify_prefixes(
            density,
            sigma,
            nearest_prefixes,
        )

        classifications[sigma] = labels

        fallback_count = np.count_nonzero(
            fallback
            & grid["national_mask"]
            & (
                distances
                <= max(MAX_DISTANCES_KM) * 1000
            )
        )

        print(
            f"\nSigma {sigma:g} km | "
            f"Fallback cells within maximum support: "
            f"{fallback_count:,}"
        )

        for distance in MAX_DISTANCES_KM:
            key = (sigma, distance)

            candidate = create_candidate(
                labels,
                distances,
                grid["national_mask"],
                distance,
            )

            candidates[key] = candidate

            result = evaluate_candidate(
                candidate,
                labels,
                distances,
                distance,
                samples,
                sample_rows,
                sample_columns,
                grid["national_mask"],
            )

            results[key] = result

            print(
                f"  Distance {distance:>2g} km | "
                f"Coverage {result['coverage']:>8.4f}% | "
                f"Agreement {result['agreement']:>8.4f}%"
            )

    print_results(results)

    print_heading("CREATING COMPARISON PLOTS")

    for sigma in SIGMAS_KM:
        keys = [
            (sigma, distance)
            for distance in MAX_DISTANCES_KM
        ]

        sigma_label = str(sigma).replace(".", "-")

        create_comparison_plot(
            candidates,
            results,
            keys,
            national,
            grid,
            f"candidates-sigma-{sigma_label}.png",
            (
                "Iceland — Road Distance Comparison "
                f"(Sigma {sigma:g} km)"
            ),
        )

    for distance in MAX_DISTANCES_KM:
        keys = [
            (sigma, distance)
            for sigma in SIGMAS_KM
        ]

        create_comparison_plot(
            candidates,
            results,
            keys,
            national,
            grid,
            f"candidates-distance-{distance}.png",
            (
                "Iceland — Smoothing Comparison "
                f"(Maximum Distance {distance:g} km)"
            ),
        )

    save_candidates(
        candidates,
        classifications,
        distances,
        nearest_prefixes,
        samples,
        grid,
    )

    print_heading("INSPECTION COMPLETE")

    print(f"Candidates generated: {len(candidates)}")
    print("No final GeoJSON files were written.")
    print("No raw source files were modified.")

    print(
        f"Elapsed: "
        f"{time.perf_counter() - start_time:.2f}s"
    )


if __name__ == "__main__":
    main()