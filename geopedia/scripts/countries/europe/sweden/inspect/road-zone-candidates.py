"""
Generate and compare Sweden road numbering zone candidates.

Zone borders in Sweden follow admin borders (the 3-digit blocks were given
out per pre-1997 county), so zones are built from whole districts (distrikt)
instead of smoothed raster cells:

    1. Roads are sampled every 250 m; samples outside Sweden are dropped.
    2. Per zone, sample lengths are summed on a 1 km grid and smoothed with a
       Gaussian (sigma per candidate).
    3. Every district gets the zone with the highest mean density over its
       cells (the cell at its representative point for districts smaller
       than a cell). Districts no density reaches get the zone of the nearest
       road sample.

Candidates (each built for both zone sets):
    S1: sigma 10 km
    S2: sigma 20 km
    S3: sigma 40 km

Inputs:
    data/intermediate/countries/sweden/road-numbering/
        filtered-numbered-roads.geojson

    public/data/countries/sweden/geojson/
        districts.geojson

Outputs:
    data/intermediate/countries/sweden/road-numbering/
        road-zone-candidates.csv
        district-road-km.csv
        candidates.png

Usage:
    python scripts/countries/europe/sweden/inspect/road-zone-candidates.py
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

DATA_DIR = ROOT / "data/intermediate/countries/sweden/road-numbering"

INPUT_PATH = DATA_DIR / "filtered-numbered-roads.geojson"
CANDIDATES_PATH = DATA_DIR / "road-zone-candidates.csv"
ROAD_KM_PATH = DATA_DIR / "district-road-km.csv"
PLOT_PATH = DATA_DIR / "candidates.png"

DISTRICTS_PATH = ROOT / "public/data/countries/sweden/geojson/districts.geojson"

DISTRIBUTION_PATH = Path(__file__).parent / "road-distribution.py"

SPEC = importlib.util.spec_from_file_location("road_distribution", DISTRIBUTION_PATH)
distribution = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(distribution)


ZONE_SETS = distribution.ZONE_SETS
TO_METRIC = distribution.TO_METRIC

DISTRICT_COUNT = 2523

GRID_SIZE = 1000
SAMPLE_INTERVAL = 250

CANDIDATES = {
    "S1": 10,
    "S2": 20,
    "S3": 40,
}

# Only used to keep the comparison plot fast.
PLOT_SIMPLIFICATION_M = 300


def print_heading(title):
    distribution.print_heading(title)


def load_districts():
    data = json.loads(DISTRICTS_PATH.read_text(encoding="utf-8"))

    districts = [
        {
            "name": feature["properties"]["name"],
            "metric": transform(TO_METRIC.transform, shape(feature["geometry"])),
        }
        for feature in data["features"]
    ]

    if len(districts) != DISTRICT_COUNT:
        raise ValueError(f"Expected {DISTRICT_COUNT} districts, found {len(districts)}.")

    print(f"Districts: {len(districts):,}")

    return districts


def sample_roads(districts):
    """Sample every road; keep samples inside a district, tagged with it."""
    print_heading("SAMPLING ROADS")

    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))

    points = []
    zone_sets = []
    zones = []
    lengths = []

    for feature in data["features"]:
        properties = feature["properties"]
        line = transform(
            TO_METRIC.transform,
            LineString(feature["geometry"]["coordinates"]),
        )

        count = max(1, math.ceil(line.length / SAMPLE_INTERVAL))
        step = line.length / count

        for index in range(count):
            points.append(line.interpolate((index + 0.5) * step))
            zone_sets.append(properties["zone_set"])
            zones.append(properties["zone"])
            lengths.append(step)

    points = np.array(points, dtype=object)

    tree = STRtree([district["metric"] for district in districts])
    point_indices, district_indices = tree.query(points, predicate="intersects")

    district_of = np.full(len(points), -1, dtype=np.int64)
    district_of[point_indices] = district_indices

    inside = district_of >= 0

    coordinates = shapely.get_coordinates(points)

    samples = {
        "coordinates": coordinates[inside],
        "zone_sets": np.asarray(zone_sets)[inside],
        "zones": np.asarray(zones)[inside],
        "lengths": np.asarray(lengths)[inside],
        "districts": district_of[inside],
    }

    print(f"Samples: {len(points):,}")
    print(
        f"Outside Sweden (dropped): {(~inside).sum():,} "
        f"({np.asarray(lengths)[~inside].sum() / 1000:,.1f} km)"
    )

    return samples


def create_grid(districts):
    print_heading("CREATING ANALYSIS GRID")

    bounds = np.array([district["metric"].bounds for district in districts])
    min_x, min_y = bounds[:, 0].min(), bounds[:, 1].min()
    max_x, max_y = bounds[:, 2].max(), bounds[:, 3].max()

    x_min = math.floor(min_x / GRID_SIZE) * GRID_SIZE - GRID_SIZE
    y_max = math.ceil(max_y / GRID_SIZE) * GRID_SIZE + GRID_SIZE
    width = int(math.ceil((max_x - x_min) / GRID_SIZE)) + 1
    height = int(math.ceil((y_max - min_y) / GRID_SIZE)) + 1

    affine = from_origin(x_min, y_max, GRID_SIZE, GRID_SIZE)

    # Cell value: district index + 1, 0 outside Sweden.
    district_grid = rasterize(
        [(district["metric"], index + 1) for index, district in enumerate(districts)],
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
        "district_grid": district_grid,
    }

    # Districts too small to own a cell are scored at their representative point.
    owned = np.bincount(district_grid.ravel(), minlength=len(districts) + 1)[1:]
    small = np.nonzero(owned == 0)[0]

    points = np.array(
        [shapely.get_coordinates(districts[index]["metric"].representative_point())[0] for index in small]
    ).reshape(-1, 2)

    rows, columns = to_cells(points, grid)
    grid["small_districts"] = small
    grid["small_cells"] = (rows, columns)

    print(f"Districts without a full cell: {len(small)}")

    return grid


def to_cells(coordinates, grid):
    columns = np.floor((coordinates[:, 0] - grid["x_min"]) / GRID_SIZE).astype(np.int64)
    rows = np.floor((grid["y_max"] - coordinates[:, 1]) / GRID_SIZE).astype(np.int64)

    return rows, columns


def score_districts(zone_set, sigma_km, samples, sample_cells, grid, district_count):
    """Mean smoothed density of every zone over every district."""
    labels = distribution.zone_labels(zone_set)
    mask = samples["zone_sets"] == zone_set
    sigma_cells = sigma_km * 1000 / GRID_SIZE

    district_grid = grid["district_grid"].ravel()
    owned = np.bincount(district_grid, minlength=district_count + 1)
    small_rows, small_columns = grid["small_cells"]

    scores = np.zeros((district_count, len(labels)), dtype=np.float64)

    for index, zone in enumerate(labels):
        zone_mask = mask & (samples["zones"] == zone)
        density = np.zeros((grid["height"], grid["width"]), dtype=np.float32)

        np.add.at(
            density,
            (sample_cells[0][zone_mask], sample_cells[1][zone_mask]),
            samples["lengths"][zone_mask],
        )

        smoothed = gaussian_filter(density, sigma=sigma_cells, mode="constant", cval=0, truncate=4.0)

        sums = np.bincount(district_grid, weights=smoothed.ravel(), minlength=district_count + 1)
        means = np.divide(sums, owned, out=np.zeros_like(sums), where=owned > 0)[1:]
        means[grid["small_districts"]] = smoothed[small_rows, small_columns]

        scores[:, index] = means

    return labels, scores


def assign_zones(labels, scores, nearest):
    best = np.argmax(scores, axis=1)
    unsupported = scores.max(axis=1) <= 1e-6

    assignment = np.asarray(labels, dtype=object)[best]
    assignment[unsupported] = nearest[unsupported]

    return assignment, unsupported


def nearest_zones(zone_set, samples, districts):
    mask = samples["zone_sets"] == zone_set
    tree = cKDTree(samples["coordinates"][mask])
    zones = samples["zones"][mask]

    points = np.array(
        [shapely.get_coordinates(district["metric"].representative_point())[0] for district in districts]
    )
    _, indices = tree.query(points, k=1)

    return zones[indices].astype(object)


def build_adjacency(districts):
    tree = STRtree([district["metric"] for district in districts])
    left, right = tree.query(
        np.array([district["metric"] for district in districts], dtype=object),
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


def evaluate(zone_set, assignment, samples):
    mask = samples["zone_sets"] == zone_set
    weights = samples["lengths"][mask]
    correct = assignment[samples["districts"][mask]] == samples["zones"][mask]

    return 100 * weights[correct].sum() / weights.sum()


def plot_candidates(results, districts):
    polygons = []
    owners = []

    for index, district in enumerate(districts):
        simplified = district["metric"].simplify(PLOT_SIMPLIFICATION_M)

        for part in shapely.get_parts(simplified):
            if part.is_empty:
                continue

            polygons.append(np.asarray(part.exterior.coords))
            owners.append(index)

    zone_set_names = list(ZONE_SETS)
    fig, axes = plt.subplots(
        len(zone_set_names), len(CANDIDATES), figsize=(5 * len(CANDIDATES), 9 * len(zone_set_names))
    )

    for row, zone_set in enumerate(zone_set_names):
        colors = distribution.zone_colors(zone_set)

        for column, name in enumerate(CANDIDATES):
            result = results[(zone_set, name)]
            ax = axes[row, column]

            facecolors = [colors[result["assignment"][owner]] for owner in owners]
            ax.add_collection(PolyCollection(polygons, facecolors=facecolors, edgecolors="none"))
            ax.autoscale()
            ax.set_aspect("equal")
            ax.axis("off")
            ax.set_title(
                f"{zone_set} {name}: sigma {CANDIDATES[name]} km\n"
                f"agreement {result['agreement']:.1f}%, "
                f"{sum(result['components'].values())} components",
                fontsize=11,
            )

        handles = [Patch(color=colors[zone], label=zone) for zone in distribution.zone_labels(zone_set)]
        axes[row, -1].legend(handles=handles, loc="lower right", fontsize=9, frameon=False)

    fig.tight_layout()
    fig.savefig(PLOT_PATH, dpi=110, facecolor="white")
    plt.close(fig)

    print(f"Wrote {PLOT_PATH.relative_to(ROOT)}")


def write_candidates(results, districts):
    columns = [f"{zone_set}_{name}" for zone_set in ZONE_SETS for name in CANDIDATES]

    with CANDIDATES_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["district", *columns])

        for index, district in enumerate(districts):
            writer.writerow([
                district["name"],
                *(results[tuple(column.split("_"))]["assignment"][index] for column in columns),
            ])

    print(f"Wrote {CANDIDATES_PATH.relative_to(ROOT)}")


def write_road_km(samples, districts):
    totals = defaultdict(float)

    for district, zone_set, zone, length in zip(
        samples["districts"], samples["zone_sets"], samples["zones"], samples["lengths"]
    ):
        totals[(int(district), zone_set, zone)] += length / 1000

    with ROAD_KM_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["district", "zone_set", "zone", "km"])

        for (district, zone_set, zone), km in sorted(totals.items()):
            writer.writerow([districts[district]["name"], zone_set, zone, f"{km:.3f}"])

    print(f"Wrote {ROAD_KM_PATH.relative_to(ROOT)}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("LOADING DISTRICTS")
    districts = load_districts()

    samples = sample_roads(districts)
    grid = create_grid(districts)
    sample_cells = to_cells(samples["coordinates"], grid)
    adjacency = build_adjacency(districts)

    print_heading("GENERATING CANDIDATES")

    results = {}

    for zone_set in ZONE_SETS:
        nearest = nearest_zones(zone_set, samples, districts)

        for name, sigma_km in CANDIDATES.items():
            labels, scores = score_districts(
                zone_set, sigma_km, samples, sample_cells, grid, len(districts)
            )
            assignment, unsupported = assign_zones(labels, scores, nearest)

            missing = set(labels) - set(assignment)

            if missing:
                raise ValueError(f"{zone_set} {name}: zones without districts: {sorted(missing)}")

            results[(zone_set, name)] = {
                "assignment": assignment,
                "unsupported": int(unsupported.sum()),
                "agreement": evaluate(zone_set, assignment, samples),
                "components": count_components(assignment, adjacency),
            }

    print_heading("CANDIDATE COMPARISON (length-weighted road agreement)")

    for zone_set in ZONE_SETS:
        labels = distribution.zone_labels(zone_set)

        print(f"\n{ZONE_SETS[zone_set]['title']}")
        print(f"{'Cand':<5} {'Sigma':>6} {'Agree':>7} {'Nearest':>8}  Components per zone")

        for name, sigma_km in CANDIDATES.items():
            result = results[(zone_set, name)]
            components = " ".join(f"{zone}:{result['components'][zone]}" for zone in labels)

            print(
                f"{name:<5} {sigma_km:>3} km {result['agreement']:>6.2f}% "
                f"{result['unsupported']:>8}  {components}"
            )

    print_heading("OUTPUT")
    write_candidates(results, districts)
    write_road_km(samples, districts)
    plot_candidates(results, districts)

    print_heading("INSPECTION SUMMARY")
    print(f"Candidates: {len(results)} ({len(ZONE_SETS)} zone sets x {len(CANDIDATES)} sigmas)")


if __name__ == "__main__":
    main()
