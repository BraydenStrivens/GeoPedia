"""
Filter Finland's numbered roads and inspect how each numbering zone is spread.

Finnish regional roads (seututiet, 3 digits) and connecting roads
(yhdystiet, 4 digits) take their first digit from nine zones, from the
south coast (1) to Lapland (9) (Plonkit reference:
data/raw/countries/finland/Finland-road-numbering3.png). The zone of a road
is its first digit. Main roads (1-2 digits) and 5-digit connecting roads
don't follow the zones and are left out.

Roads are kept when they are on an allowed highway type and their midpoint
is inside mainland Finland. That drops Swedish, Norwegian and Russian roads
along the borders and Åland, which has its own numbering.

Inputs:
    data/intermediate/countries/finland/road-numbering/
        raw-numbered-roads.geojson

    public/data/countries/finland/geojson/
        regions.geojson

Outputs:
    data/intermediate/countries/finland/road-numbering/
        filtered-numbered-roads.geojson
        distribution.png

Usage:
    python scripts/countries/europe/finland/inspect/road-distribution.py
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from pyproj import Transformer
from shapely.geometry import LineString, shape
from shapely.ops import transform, unary_union
from shapely.prepared import prep


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/finland/road-numbering"

INPUT_PATH = DATA_DIR / "raw-numbered-roads.geojson"
OUTPUT_PATH = DATA_DIR / "filtered-numbered-roads.geojson"
PLOT_PATH = DATA_DIR / "distribution.png"

REGIONS_PATH = ROOT / "public/data/countries/finland/geojson/regions.geojson"

EXCLUDED_REGIONS = {"Åland"}

DIGITS = (3, 4)

ZONES = [str(digit) for digit in range(1, 10)]

ALLOWED_HIGHWAYS = {
    "motorway",
    "trunk",
    "primary",
    "secondary",
    "tertiary",
    "unclassified",
    "motorway_link",
    "trunk_link",
    "primary_link",
    "secondary_link",
    "tertiary_link",
}

BOUNDARY_BUFFER_M = 250

TO_METRIC = Transformer.from_crs("EPSG:4326", "EPSG:3035", always_xy=True)


def print_heading(title):
    print()
    print("=" * 70)
    print(title)
    print("=" * 70)


def zone_colors():
    rng = np.random.default_rng(7)

    palette = plt.get_cmap("turbo")(np.linspace(0.05, 0.95, len(ZONES)))
    palette = palette[rng.permutation(len(palette))]

    return dict(zip(ZONES, palette))


def load_mainland():
    data = json.loads(REGIONS_PATH.read_text(encoding="utf-8"))

    regions = [
        transform(TO_METRIC.transform, shape(feature["geometry"]))
        for feature in data["features"]
        if feature["properties"]["name"] not in EXCLUDED_REGIONS
    ]

    if len(regions) != len(data["features"]) - len(EXCLUDED_REGIONS):
        raise ValueError("Excluded region not found.")

    return unary_union(regions).buffer(BOUNDARY_BUFFER_M)


def filter_roads(mainland):
    print_heading("FILTERING ROADS")

    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))

    boundary = prep(mainland)

    statistics = Counter()
    kept = []

    for feature in data["features"]:
        properties = feature["properties"]

        if properties["digits"] not in DIGITS:
            statistics["other_length"] += 1
            continue

        if properties["highway"] not in ALLOWED_HIGHWAYS:
            statistics[f"highway_{properties['highway']}"] += 1
            continue

        line = transform(TO_METRIC.transform, LineString(feature["geometry"]["coordinates"]))

        if not boundary.contains(line.interpolate(0.5, normalized=True)):
            statistics["outside_mainland"] += 1
            continue

        statistics["kept"] += 1

        kept.append({
            "type": "Feature",
            "id": feature["id"],
            "properties": {
                **properties,
                "zone": properties["prefix"],
            },
            "geometry": feature["geometry"],
        })

    for key, count in statistics.most_common():
        print(f"  {key:<30} {count:>8,}")

    return kept


def print_zone_summary(features):
    print_heading("ZONES (length-weighted centre and latitude spread)")

    groups = defaultdict(lambda: {"km": defaultdict(float), "refs": set(), "lats": [], "lon": 0.0, "lat": 0.0})

    for feature in features:
        properties = feature["properties"]
        coordinates = feature["geometry"]["coordinates"]
        lon, lat = coordinates[len(coordinates) // 2]
        km = properties["length_km"]

        group = groups[properties["zone"]]
        group["km"][properties["digits"]] += km
        group["refs"].add(properties["ref"])
        group["lats"].append(lat)
        group["lon"] += lon * km
        group["lat"] += lat * km

    print(f"{'Zone':>4} {'Refs':>6} {'3-digit km':>11} {'4-digit km':>11} {'Lon':>7} {'Lat':>7} {'Lat 5-95%':>13}")

    for zone in ZONES:
        group = groups[zone]
        total = sum(group["km"].values())
        low, high = np.percentile(group["lats"], [5, 95])

        print(
            f"{zone:>4} {len(group['refs']):>6,} {group['km'][3]:>11,.0f} {group['km'][4]:>11,.0f} "
            f"{group['lon'] / total:>7.2f} {group['lat'] / total:>7.2f} {low:>6.2f}-{high:<6.2f}"
        )


def plot_distribution(features, mainland):
    colors = zone_colors()

    fig, ax = plt.subplots(figsize=(8, 14), dpi=150)

    for polygon in getattr(mainland, "geoms", [mainland]):
        x, y = polygon.exterior.xy
        ax.fill(x, y, color="#eeeeee", linewidth=0)

    segments = []
    segment_colors = []

    for feature in features:
        xs, ys = TO_METRIC.transform(*zip(*feature["geometry"]["coordinates"]))
        segments.append(np.column_stack([xs, ys]))
        segment_colors.append(colors[feature["properties"]["zone"]])

    ax.add_collection(LineCollection(segments, colors=segment_colors, linewidths=0.6))

    handles = [Line2D([0], [0], color=colors[zone], linewidth=3, label=zone) for zone in ZONES]
    ax.legend(handles=handles, loc="lower right", frameon=False, title="First digit")

    ax.autoscale()
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title("Finland - 3- and 4-digit roads by first digit", fontsize=14)

    fig.tight_layout()
    fig.savefig(PLOT_PATH, dpi=150, facecolor="white")
    plt.close(fig)

    print(f"Wrote {PLOT_PATH.relative_to(ROOT)}")


def write_geojson(features):
    OUTPUT_PATH.write_text(
        json.dumps(
            {"type": "FeatureCollection", "features": features},
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(f"Wrote {len(features):,} features to {OUTPUT_PATH.relative_to(ROOT)}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    mainland = load_mainland()

    features = filter_roads(mainland)

    print_zone_summary(features)

    print_heading("OUTPUT")

    write_geojson(features)
    plot_distribution(features, mainland)

    print_heading("INSPECTION SUMMARY")

    km = sum(feature["properties"]["length_km"] for feature in features)

    print(f"Filtered roads: {len(features):,} ({km:,.0f} km)")


if __name__ == "__main__":
    main()
