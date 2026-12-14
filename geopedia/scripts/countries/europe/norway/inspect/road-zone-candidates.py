"""
Generate and compare Norway road numbering zone candidates.

The zones follow the classic Norwegian scheme, where the first digit of a
road number marks the region (Plonkit reference: data/raw/countries/norway/
no_roadnumbers.webp). That scheme is followed by the 3-digit roads and, with
some exceptions, the 2-digit roads. The 4-digit county roads renumbered in
2020 use a different regional scheme and are left out.

Each candidate combines a road set with a Gaussian sigma. Road samples are
taken along each road, summed per first digit on a grid, smoothed, and every
grid cell inside Norway is given the digit with the highest density (or the
digit of the nearest road where no density reaches it), so the zones cover
the whole country.

Road sets:
    A: 3-digit roads only
    B: 2- and 3-digit roads, without 2-digit roads starting with 1
    C: 2- and 3-digit roads

Inputs:
    data/intermediate/countries/norway/road-numbering/
        filtered-numbered-roads.geojson

    public/data/countries/norway/geojson/
        post-reform-counties.geojson

Outputs:
    data/intermediate/countries/norway/road-numbering/
        road-zone-candidates.npz
        candidates.png

Usage:
    python scripts/countries/europe/norway/inspect/road-zone-candidates.py
"""

import importlib.util
import json
import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy.ndimage import gaussian_filter, label
from scipy.spatial import cKDTree
from shapely.geometry import LineString
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/norway/road-numbering"

INPUT_PATH = DATA_DIR / "filtered-numbered-roads.geojson"
OUTPUT_PATH = DATA_DIR / "road-zone-candidates.npz"
PLOT_PATH = DATA_DIR / "candidates.png"

DISTRIBUTION_PATH = Path(__file__).parent / "road-distribution.py"

SPEC = importlib.util.spec_from_file_location("road_distribution", DISTRIBUTION_PATH)
distribution = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(distribution)


PREFIXES = np.arange(1, 10, dtype=np.uint8)
PREFIX_COLORS = distribution.PREFIX_COLORS

GRID_SIZE = 1000
SAMPLE_INTERVAL = 250

ROAD_SETS = {
    "A": "3-digit",
    "B": "2- and 3-digit, no 1x",
    "C": "2- and 3-digit",
}

SIGMAS_KM = [10, 20, 40]

# Candidates S1..S9: road sets by row, sigmas by column.
CANDIDATES = [
    {
        "name": f"S{index + 1}",
        "road_set": road_set,
        "sigma_km": sigma_km,
    }
    for index, (road_set, sigma_km) in enumerate(
        (road_set, sigma_km)
        for road_set in ROAD_SETS
        for sigma_km in SIGMAS_KM
    )
]

# Grid values: 0 outside Norway, 1-9 road numbering zones.
COLORMAP = ListedColormap(
    ["#FFFFFF", *[PREFIX_COLORS[str(prefix)] for prefix in PREFIXES]]
)
COLOR_NORM = BoundaryNorm(np.arange(-0.5, 10.5, 1), COLORMAP.N)


def print_heading(title):
    distribution.print_heading(title)


def in_road_set(properties, road_set):
    digits = properties["digits"]

    if road_set == "A":
        return digits == 3

    if road_set == "B":
        return digits == 3 or (digits == 2 and properties["prefix"] != "1")

    return digits in (2, 3)


def load_roads():
    print_heading("LOADING FILTERED ROADS")

    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))

    records = []

    for feature in data["features"]:
        properties = feature["properties"]

        if properties["digits"] not in (2, 3):
            continue

        records.append({
            "properties": properties,
            "prefix": int(properties["prefix"]),
            "geometry": transform(
                distribution.TO_METRIC.transform,
                LineString(feature["geometry"]["coordinates"]),
            ),
        })

    print(f"2- and 3-digit road rows: {len(records):,}")

    return records


def sample_roads(records):
    print_heading("SAMPLING ROADS")

    coordinates = []
    prefixes = []
    lengths = []
    road_sets = {road_set: [] for road_set in ROAD_SETS}

    for record in records:
        geometry = record["geometry"]
        sample_count = max(1, math.ceil(geometry.length / SAMPLE_INTERVAL))
        segment_length = geometry.length / sample_count
        memberships = {
            road_set: in_road_set(record["properties"], road_set)
            for road_set in ROAD_SETS
        }

        for index in range(sample_count):
            point = geometry.interpolate((index + 0.5) * segment_length)

            coordinates.append((point.x, point.y))
            prefixes.append(record["prefix"])
            lengths.append(segment_length)

            for road_set, member in memberships.items():
                road_sets[road_set].append(member)

    samples = {
        "coordinates": np.asarray(coordinates, dtype=np.float64),
        "prefixes": np.asarray(prefixes, dtype=np.uint8),
        "lengths": np.asarray(lengths, dtype=np.float64),
        "road_sets": {
            road_set: np.asarray(mask, dtype=bool)
            for road_set, mask in road_sets.items()
        },
    }

    print(f"Samples: {len(coordinates):,}")

    for road_set, label in ROAD_SETS.items():
        mask = samples["road_sets"][road_set]
        print(
            f"Road set {road_set} ({label}): {mask.sum():,} samples, "
            f"{samples['lengths'][mask].sum() / 1000:,.1f} km"
        )

    return samples


def create_grid(national):
    print_heading("CREATING ANALYSIS GRID")

    min_x, min_y, max_x, max_y = national.bounds

    x_min = math.floor(min_x / GRID_SIZE) * GRID_SIZE - GRID_SIZE
    y_max = math.ceil(max_y / GRID_SIZE) * GRID_SIZE + GRID_SIZE
    width = int(math.ceil((max_x - x_min) / GRID_SIZE)) + 1
    height = int(math.ceil((y_max - min_y) / GRID_SIZE)) + 1

    affine = from_origin(x_min, y_max, GRID_SIZE, GRID_SIZE)

    national_mask = rasterize(
        [(national, 1)],
        out_shape=(height, width),
        transform=affine,
        fill=0,
        all_touched=True,
        dtype="uint8",
    ).astype(bool)

    print(f"Resolution: {GRID_SIZE} m")
    print(f"Grid: {width:,} x {height:,} ({width * height:,} cells)")
    print(f"National cells: {national_mask.sum():,}")

    return {
        "x_min": x_min,
        "y_max": y_max,
        "width": width,
        "height": height,
        "transform": affine,
        "national_mask": national_mask,
    }


def coordinates_to_cells(coordinates, grid):
    columns = np.floor((coordinates[:, 0] - grid["x_min"]) / GRID_SIZE).astype(np.int64)
    rows = np.floor((grid["y_max"] - coordinates[:, 1]) / GRID_SIZE).astype(np.int64)

    valid = (
        (columns >= 0) & (columns < grid["width"])
        & (rows >= 0) & (rows < grid["height"])
    )

    if not np.all(valid):
        raise ValueError(f"{(~valid).sum()} road samples fall outside the grid")

    return rows, columns


def nearest_prefix_grid(samples, mask, grid):
    """Prefix of the nearest road sample for every national cell."""
    tree = cKDTree(samples["coordinates"][mask])
    prefixes = samples["prefixes"][mask]

    rows, columns = np.nonzero(grid["national_mask"])
    xs = grid["x_min"] + (columns + 0.5) * GRID_SIZE
    ys = grid["y_max"] - (rows + 0.5) * GRID_SIZE

    _, indices = tree.query(np.column_stack([xs, ys]), k=1, workers=-1)

    nearest = np.zeros((grid["height"], grid["width"]), dtype=np.uint8)
    nearest[rows, columns] = prefixes[indices]

    return nearest


def create_candidate(candidate, samples, sample_rows, sample_columns, grid, nearest):
    mask = samples["road_sets"][candidate["road_set"]]
    sigma_cells = candidate["sigma_km"] * 1000 / GRID_SIZE

    smoothed = np.zeros(
        (len(PREFIXES), grid["height"], grid["width"]),
        dtype=np.float32,
    )

    for index, prefix in enumerate(PREFIXES):
        prefix_mask = mask & (samples["prefixes"] == prefix)
        density = np.zeros((grid["height"], grid["width"]), dtype=np.float32)

        np.add.at(
            density,
            (sample_rows[prefix_mask], sample_columns[prefix_mask]),
            samples["lengths"][prefix_mask],
        )

        smoothed[index] = gaussian_filter(
            density,
            sigma=sigma_cells,
            mode="constant",
            cval=0,
            truncate=4.0,
        )

    labels = PREFIXES[np.argmax(smoothed, axis=0)]
    unsupported = smoothed.max(axis=0) <= 1e-6
    labels[unsupported] = nearest[unsupported]

    zones = np.zeros_like(labels)
    zones[grid["national_mask"]] = labels[grid["national_mask"]]

    return zones, labels, unsupported


def evaluate_candidate(candidate, labels, unsupported, samples, sample_rows, sample_columns, grid):
    mask = samples["road_sets"][candidate["road_set"]]
    weights = samples["lengths"]
    correct = labels[sample_rows, sample_columns] == samples["prefixes"]

    def agreement(selection):
        total = weights[selection].sum()
        return 100 * weights[selection & correct].sum() / total if total else 0.0

    national = grid["national_mask"]
    cell_km2 = GRID_SIZE ** 2 / 1e6

    return {
        "agreement": agreement(mask),
        "three_digit_agreement": agreement(samples["road_sets"]["A"]),
        "all_agreement": agreement(np.ones_like(mask)),
        "nearest_fill_km2": (unsupported & national).sum() * cell_km2,
        "prefix_agreements": {
            int(prefix): agreement(mask & (samples["prefixes"] == prefix))
            for prefix in PREFIXES
        },
    }


def count_components(zones, prefix):
    return label(zones == prefix)[1]


def print_results(results):
    print_heading("CANDIDATE COMPARISON (length-weighted road agreement)")

    print(
        f"{'Cand':<5} {'Roads':<24} {'Sigma':>6} {'Own set':>8} "
        f"{'3-digit':>8} {'2+3 all':>8} {'Nearest km²':>12}"
    )

    for result in results:
        candidate = result["candidate"]
        metrics = result["metrics"]

        print(
            f"{candidate['name']:<5} {ROAD_SETS[candidate['road_set']]:<24} "
            f"{candidate['sigma_km']:>4} km {metrics['agreement']:>7.2f}% "
            f"{metrics['three_digit_agreement']:>7.2f}% {metrics['all_agreement']:>7.2f}% "
            f"{metrics['nearest_fill_km2']:>12,.0f}"
        )

    print_heading("AGREEMENT AND RASTER COMPONENTS BY FIRST DIGIT")

    header = " ".join(f"{prefix:>12}" for prefix in PREFIXES)
    print(f"{'Cand':<5} {header}")

    for result in results:
        cells = []

        for prefix in PREFIXES:
            agreement = result["metrics"]["prefix_agreements"][int(prefix)]
            components = count_components(result["zones"], prefix)
            cells.append(f"{agreement:>6.1f}%/{components:<4}")

        print(f"{result['candidate']['name']:<5} " + " ".join(f"{cell:>12}" for cell in cells))


def create_comparison_plot(results, grid):
    rows = len(ROAD_SETS)
    columns = len(SIGMAS_KM)

    fig, axes = plt.subplots(rows, columns, figsize=(6 * columns, 7 * rows))

    national_rows, national_columns = np.nonzero(grid["national_mask"])
    row_min, row_max = national_rows.min(), national_rows.max()
    column_min, column_max = national_columns.min(), national_columns.max()

    for ax, result in zip(axes.ravel(), results):
        candidate = result["candidate"]
        zones = result["zones"][row_min:row_max + 1, column_min:column_max + 1]

        ax.imshow(zones, cmap=COLORMAP, norm=COLOR_NORM, interpolation="nearest")
        ax.set_title(
            f"{candidate['name']}: {ROAD_SETS[candidate['road_set']]}, "
            f"sigma {candidate['sigma_km']} km\n"
            f"agreement {result['metrics']['agreement']:.1f}%",
            fontsize=11,
        )
        ax.axis("off")

    handles = [
        Patch(color=PREFIX_COLORS[str(prefix)], label=f"{prefix}-")
        for prefix in PREFIXES
    ]

    fig.legend(handles=handles, loc="lower center", ncol=len(PREFIXES), frameon=False, fontsize=12)
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    fig.savefig(PLOT_PATH, dpi=110)
    plt.close(fig)

    print(f"Wrote {PLOT_PATH.relative_to(ROOT)}")


def save_candidates(results, grid):
    arrays = {
        result["candidate"]["name"]: result["zones"]
        for result in results
    }

    np.savez_compressed(
        OUTPUT_PATH,
        **arrays,
        national_mask=grid["national_mask"],
        transform=np.asarray(grid["transform"])[:6],
        grid_size=GRID_SIZE,
        names=np.asarray([result["candidate"]["name"] for result in results]),
    )

    print(f"Wrote {OUTPUT_PATH.relative_to(ROOT)}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("LOADING COUNTIES")
    _, national = distribution.load_counties()

    records = load_roads()
    samples = sample_roads(records)
    grid = create_grid(national)
    sample_rows, sample_columns = coordinates_to_cells(samples["coordinates"], grid)

    print_heading("GENERATING CANDIDATES")

    nearest_grids = {}
    results = []

    for candidate in CANDIDATES:
        road_set = candidate["road_set"]

        if road_set not in nearest_grids:
            nearest_grids[road_set] = nearest_prefix_grid(
                samples, samples["road_sets"][road_set], grid
            )

        zones, labels, unsupported = create_candidate(
            candidate, samples, sample_rows, sample_columns, grid, nearest_grids[road_set]
        )

        metrics = evaluate_candidate(
            candidate, labels, unsupported, samples, sample_rows, sample_columns, grid
        )

        results.append({"candidate": candidate, "zones": zones, "metrics": metrics})
        print(f"{candidate['name']} done")

    print_results(results)

    print_heading("OUTPUT")
    create_comparison_plot(results, grid)
    save_candidates(results, grid)

    print_heading("INSPECTION SUMMARY")
    print(f"Candidates: {len(results)}")


if __name__ == "__main__":
    main()
