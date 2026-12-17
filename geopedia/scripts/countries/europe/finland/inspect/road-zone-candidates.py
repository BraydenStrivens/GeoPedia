"""
Generate and compare Finland road numbering zone candidates.

Zones are built from the postal-area units of process/build-road-units.py:

    1. Roads are sampled every 250 m; samples outside a unit are dropped.
    2. Per zone (first digit), sample lengths are summed on a 1 km grid and
       smoothed with a Gaussian (sigma per candidate).
    3. Every unit gets the zone with the highest mean density over its
       cells (the cell at its representative point for units smaller than a
       cell). Units no density reaches get the zone of the nearest road
       sample.

Candidates:
    S1: sigma 5 km
    S2: sigma 10 km
    S3: sigma 20 km

Inputs:
    data/intermediate/countries/finland/road-numbering/
        filtered-numbered-roads.geojson
        road-units.geojson

Outputs:
    data/intermediate/countries/finland/road-numbering/
        road-zone-candidates.csv
        unit-road-km.csv
        candidates.png

Usage:
    python scripts/countries/europe/finland/inspect/road-zone-candidates.py
"""

import csv
import importlib.util
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import shapely
from matplotlib.collections import PolyCollection
from matplotlib.patches import Patch
from rasterio.features import rasterize
from rasterio.transform import from_origin
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree
from shapely import STRtree
from shapely.geometry import LineString, shape
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/finland/road-numbering"

INPUT_PATH = DATA_DIR / "filtered-numbered-roads.geojson"
UNITS_PATH = DATA_DIR / "road-units.geojson"
CANDIDATES_PATH = DATA_DIR / "road-zone-candidates.csv"
ROAD_KM_PATH = DATA_DIR / "unit-road-km.csv"
PLOT_PATH = DATA_DIR / "candidates.png"

DISTRIBUTION_PATH = Path(__file__).parent / "road-distribution.py"

SPEC = importlib.util.spec_from_file_location("road_distribution", DISTRIBUTION_PATH)
distribution = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(distribution)


ZONES = distribution.ZONES
TO_METRIC = distribution.TO_METRIC

UNIT_COUNT = 2986

GRID_SIZE = 1000
SAMPLE_INTERVAL = 250

CANDIDATES = {
    "S1": 5,
    "S2": 10,
    "S3": 20,
}

# Only used to keep the comparison plot fast.
PLOT_SIMPLIFICATION_M = 300


print_heading = distribution.print_heading


def load_units():
    data = json.loads(UNITS_PATH.read_text(encoding="utf-8"))

    units = [
        {
            "unit": feature["properties"]["unit"],
            "metric": transform(TO_METRIC.transform, shape(feature["geometry"])),
        }
        for feature in data["features"]
    ]

    if len(units) != UNIT_COUNT:
        raise ValueError(f"Expected {UNIT_COUNT} units, found {len(units)}.")

    print(f"Units: {len(units):,}")

    return units


def sample_roads(units):
    """Sample every road; keep samples inside a unit, tagged with it."""
    print_heading("SAMPLING ROADS")

    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))

    points = []
    zones = []
    lengths = []

    for feature in data["features"]:
        line = transform(
            TO_METRIC.transform,
            LineString(feature["geometry"]["coordinates"]),
        )

        count = max(1, math.ceil(line.length / SAMPLE_INTERVAL))
        step = line.length / count

        for index in range(count):
            points.append(line.interpolate((index + 0.5) * step))
            zones.append(feature["properties"]["zone"])
            lengths.append(step)

    points = np.array(points, dtype=object)

    tree = STRtree([unit["metric"] for unit in units])
    point_indices, unit_indices = tree.query(points, predicate="intersects")

    unit_of = np.full(len(points), -1, dtype=np.int64)
    unit_of[point_indices] = unit_indices

    inside = unit_of >= 0

    samples = {
        "coordinates": shapely.get_coordinates(points)[inside],
        "zones": np.asarray(zones)[inside],
        "lengths": np.asarray(lengths)[inside],
        "units": unit_of[inside],
    }

    print(f"Samples: {len(points):,}")
    print(
        f"Outside units (dropped): {(~inside).sum():,} "
        f"({np.asarray(lengths)[~inside].sum() / 1000:,.1f} km)"
    )

    return samples


def to_cells(coordinates, grid):
    columns = np.floor((coordinates[:, 0] - grid["x_min"]) / GRID_SIZE).astype(np.int64)
    rows = np.floor((grid["y_max"] - coordinates[:, 1]) / GRID_SIZE).astype(np.int64)

    return rows, columns


def create_grid(units):
    print_heading("CREATING ANALYSIS GRID")

    bounds = np.array([unit["metric"].bounds for unit in units])
    min_x, min_y = bounds[:, 0].min(), bounds[:, 1].min()
    max_x, max_y = bounds[:, 2].max(), bounds[:, 3].max()

    x_min = math.floor(min_x / GRID_SIZE) * GRID_SIZE - GRID_SIZE
    y_max = math.ceil(max_y / GRID_SIZE) * GRID_SIZE + GRID_SIZE
    width = int(math.ceil((max_x - x_min) / GRID_SIZE)) + 1
    height = int(math.ceil((y_max - min_y) / GRID_SIZE)) + 1

    affine = from_origin(x_min, y_max, GRID_SIZE, GRID_SIZE)

    # Cell value: unit index + 1, 0 outside.
    unit_grid = rasterize(
        [(unit["metric"], index + 1) for index, unit in enumerate(units)],
        out_shape=(height, width),
        transform=affine,
        fill=0,
        dtype="int32",
    )

    print(f"Resolution: {GRID_SIZE} m")
    print(f"Grid: {width:,} x {height:,} ({width * height:,} cells)")

    grid = {
        "x_min": x_min,
        "y_max": y_max,
        "width": width,
        "height": height,
        "unit_grid": unit_grid,
    }

    # Units too small to own a cell are scored at their representative point.
    owned = np.bincount(unit_grid.ravel(), minlength=len(units) + 1)[1:]
    small = np.nonzero(owned == 0)[0]

    points = np.array(
        [shapely.get_coordinates(units[index]["metric"].representative_point())[0] for index in small]
    ).reshape(-1, 2)

    grid["small_units"] = small
    grid["small_cells"] = to_cells(points, grid)

    print(f"Units without a full cell: {len(small)}")

    return grid


def score_units(sigma_km, samples, sample_cells, grid, unit_count):
    """Mean smoothed density of every zone over every unit."""
    sigma_cells = sigma_km * 1000 / GRID_SIZE

    unit_grid = grid["unit_grid"].ravel()
    owned = np.bincount(unit_grid, minlength=unit_count + 1)
    small_rows, small_columns = grid["small_cells"]

    scores = np.zeros((unit_count, len(ZONES)), dtype=np.float64)

    for index, zone in enumerate(ZONES):
        mask = samples["zones"] == zone
        density = np.zeros((grid["height"], grid["width"]), dtype=np.float32)

        np.add.at(
            density,
            (sample_cells[0][mask], sample_cells[1][mask]),
            samples["lengths"][mask],
        )

        smoothed = gaussian_filter(density, sigma=sigma_cells, mode="constant", cval=0, truncate=4.0)

        sums = np.bincount(unit_grid, weights=smoothed.ravel(), minlength=unit_count + 1)
        means = np.divide(sums, owned, out=np.zeros_like(sums), where=owned > 0)[1:]
        means[grid["small_units"]] = smoothed[small_rows, small_columns]

        scores[:, index] = means

    return scores


def assign_zones(scores, nearest):
    best = np.argmax(scores, axis=1)
    unsupported = scores.max(axis=1) <= 1e-6

    assignment = np.asarray(ZONES, dtype=object)[best]
    assignment[unsupported] = nearest[unsupported]

    return assignment, unsupported


def nearest_zones(samples, units):
    tree = cKDTree(samples["coordinates"])

    points = np.array(
        [shapely.get_coordinates(unit["metric"].representative_point())[0] for unit in units]
    )
    _, indices = tree.query(points, k=1)

    return samples["zones"][indices].astype(object)


def build_adjacency(units):
    tree = STRtree([unit["metric"] for unit in units])
    left, right = tree.query(
        np.array([unit["metric"] for unit in units], dtype=object),
        predicate="touches",
    )

    adjacency = defaultdict(set)

    for a, b in zip(left, right):
        if a != b:
            adjacency[int(a)].add(int(b))

    return adjacency


def count_components(assignment, adjacency):
    seen = set()
    counts = defaultdict(int)

    for start in range(len(assignment)):
        if start in seen:
            continue

        zone = assignment[start]
        stack = [start]
        seen.add(start)

        while stack:
            index = stack.pop()

            for neighbor in adjacency[index]:
                if neighbor not in seen and assignment[neighbor] == zone:
                    seen.add(neighbor)
                    stack.append(neighbor)

        counts[zone] += 1

    return counts


def evaluate(assignment, samples):
    correct = assignment[samples["units"]] == samples["zones"]

    return 100 * samples["lengths"][correct].sum() / samples["lengths"].sum()


def plot_candidates(results, units):
    polygons = []
    owners = []

    for index, unit in enumerate(units):
        simplified = unit["metric"].simplify(PLOT_SIMPLIFICATION_M)

        for part in shapely.get_parts(simplified):
            if part.is_empty:
                continue

            polygons.append(np.asarray(part.exterior.coords))
            owners.append(index)

    colors = distribution.zone_colors()

    fig, axes = plt.subplots(1, len(CANDIDATES), figsize=(5 * len(CANDIDATES), 9))

    for ax, name in zip(axes, CANDIDATES):
        result = results[name]

        facecolors = [colors[result["assignment"][owner]] for owner in owners]
        ax.add_collection(PolyCollection(polygons, facecolors=facecolors, edgecolors="none"))
        ax.autoscale()
        ax.set_aspect("equal")
        ax.axis("off")
        ax.set_title(
            f"{name}: sigma {CANDIDATES[name]} km\n"
            f"agreement {result['agreement']:.1f}%, "
            f"{sum(result['components'].values())} components",
            fontsize=11,
        )

    handles = [Patch(color=colors[zone], label=zone) for zone in ZONES]
    axes[-1].legend(handles=handles, loc="lower right", fontsize=9, frameon=False)

    fig.tight_layout()
    fig.savefig(PLOT_PATH, dpi=110, facecolor="white")
    plt.close(fig)

    print(f"Wrote {PLOT_PATH.relative_to(ROOT)}")


def write_candidates(results, units):
    with CANDIDATES_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["unit", *CANDIDATES])

        for index, unit in enumerate(units):
            writer.writerow([
                unit["unit"],
                *(results[name]["assignment"][index] for name in CANDIDATES),
            ])

    print(f"Wrote {CANDIDATES_PATH.relative_to(ROOT)}")


def write_road_km(samples, units):
    totals = defaultdict(float)

    for unit, zone, length in zip(samples["units"], samples["zones"], samples["lengths"]):
        totals[(int(unit), zone)] += length / 1000

    with ROAD_KM_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["unit", "zone", "km"])

        for (unit, zone), km in sorted(totals.items()):
            writer.writerow([units[unit]["unit"], zone, f"{km:.3f}"])

    print(f"Wrote {ROAD_KM_PATH.relative_to(ROOT)}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("LOADING UNITS")
    units = load_units()

    samples = sample_roads(units)
    grid = create_grid(units)
    sample_cells = to_cells(samples["coordinates"], grid)
    adjacency = build_adjacency(units)
    nearest = nearest_zones(samples, units)

    print_heading("GENERATING CANDIDATES")

    results = {}

    for name, sigma_km in CANDIDATES.items():
        scores = score_units(sigma_km, samples, sample_cells, grid, len(units))
        assignment, unsupported = assign_zones(scores, nearest)

        missing = set(ZONES) - set(assignment)

        if missing:
            raise ValueError(f"{name}: zones without units: {sorted(missing)}")

        results[name] = {
            "assignment": assignment,
            "unsupported": int(unsupported.sum()),
            "agreement": evaluate(assignment, samples),
            "components": count_components(assignment, adjacency),
        }

    print_heading("CANDIDATE COMPARISON (length-weighted road agreement)")

    print(f"{'Cand':<5} {'Sigma':>6} {'Agree':>7} {'Nearest':>8}  Components per zone")

    for name, sigma_km in CANDIDATES.items():
        result = results[name]
        components = " ".join(f"{zone}:{result['components'][zone]}" for zone in ZONES)

        print(
            f"{name:<5} {sigma_km:>3} km {result['agreement']:>6.2f}% "
            f"{result['unsupported']:>8}  {components}"
        )

    print_heading("OUTPUT")
    write_candidates(results, units)
    write_road_km(samples, units)
    plot_candidates(results, units)

    print_heading("INSPECTION SUMMARY")
    print(f"Candidates: {len(results)}")


if __name__ == "__main__":
    main()
