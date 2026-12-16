"""
Filter Sweden's numbered roads and inspect how each numbering zone is spread.

Swedish road numbers follow regional blocks rather than first digits, so the
zones are number ranges (after Plonkit's road region approximations, data/raw/
countries/sweden/plonkit-road-region-approximations.webp):

    National roads (riksvägar, 2 digits):
        9-24, 25-29, 30-37, 40-47, 49-57, 60-68, 69-77, 83-87, 90-92, 94-99
        (Plonkit lists 25-30 and 30-37; road 30 runs Jönköping-Växjö and
        is kept in 30-37 so the ranges don't overlap.)

    Primary county roads (primära länsvägar, 3 digits):
        100-119, 120-139, 140-149, 150-159, 160-179, 180-199,
        200-229, 230-249, 250-299, 300-349, 350-404

Roads are kept when they are on an allowed highway type, their number falls in
a zone range, and their midpoint is inside Sweden (this drops Finnish road 21,
which runs along the Torne border).

Inputs:
    data/intermediate/countries/sweden/road-numbering/
        raw-numbered-roads.geojson

    public/data/countries/sweden/geojson/
        counties.geojson

Outputs:
    data/intermediate/countries/sweden/road-numbering/
        filtered-numbered-roads.geojson
        distribution-national.png
        distribution-regional.png

Usage:
    python scripts/countries/europe/sweden/inspect/road-distribution.py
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
from shapely import STRtree, get_parts
from shapely.geometry import LineString, shape
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/sweden/road-numbering"

INPUT_PATH = DATA_DIR / "raw-numbered-roads.geojson"
OUTPUT_PATH = DATA_DIR / "filtered-numbered-roads.geojson"

COUNTIES_PATH = ROOT / "public/data/countries/sweden/geojson/counties.geojson"

ZONE_SETS = {
    "national": {
        "title": "National roads (riksvägar)",
        "digits": (1, 2),
        "ranges": [
            (9, 24),
            (25, 29),
            (30, 37),
            (40, 47),
            (49, 57),
            (60, 68),
            (69, 77),
            (83, 87),
            (90, 92),
            (94, 99),
        ],
    },
    "regional": {
        "title": "Primary county roads (primära länsvägar)",
        "digits": (3,),
        "ranges": [
            (100, 119),
            (120, 139),
            (140, 149),
            (150, 159),
            (160, 179),
            (180, 199),
            (200, 229),
            (230, 249),
            (250, 299),
            (300, 349),
            (350, 404),
        ],
    },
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
}

# Bridges and quays can sit just off the land-clipped coastline; the Finnish
# road along the Torne border is further out than this.
BOUNDARY_BUFFER_M = 250

TO_METRIC = Transformer.from_crs("EPSG:4326", "EPSG:3035", always_xy=True)


def print_heading(title):
    print()
    print("=" * 70)
    print(title)
    print("=" * 70)


def zone_label(low, high):
    return f"{low}-{high}"


def zone_labels(zone_set):
    return [zone_label(low, high) for low, high in ZONE_SETS[zone_set]["ranges"]]


def zone_colors(zone_set):
    """Shuffled turbo palette, fixed per zone set."""
    labels = zone_labels(zone_set)
    rng = np.random.default_rng(7)

    palette = plt.get_cmap("turbo")(np.linspace(0.05, 0.95, len(labels)))
    palette = palette[rng.permutation(len(palette))]

    return dict(zip(labels, palette))


def find_zone(number):
    """Return (zone set, zone label) for a road number, or (None, None)."""
    for zone_set, config in ZONE_SETS.items():
        for low, high in config["ranges"]:
            if low <= number <= high:
                return zone_set, zone_label(low, high)

    return None, None


def load_counties():
    data = json.loads(COUNTIES_PATH.read_text(encoding="utf-8"))

    counties = [
        {
            "name": feature["properties"]["name"],
            "geometry": transform(TO_METRIC.transform, shape(feature["geometry"])),
        }
        for feature in data["features"]
    ]

    print(f"Counties: {len(counties)}")

    return counties


def filter_roads(features, counties):
    print_heading("FILTERING ROADS")

    tree = STRtree([county["geometry"] for county in counties])

    kept = []
    rejected = Counter()
    rejected_km = defaultdict(float)
    out_of_range = defaultdict(float)

    for feature in features:
        properties = feature["properties"]
        number = int(properties["ref"])
        km = properties["length_km"]

        if properties["highway"] not in ALLOWED_HIGHWAYS:
            reason = "highway type"
        else:
            zone_set, zone = find_zone(number)

            if zone_set is None:
                reason = "number outside the zone ranges"
                out_of_range[number] += km
            else:
                line = transform(
                    TO_METRIC.transform,
                    LineString(feature["geometry"]["coordinates"]),
                )
                midpoint = line.interpolate(0.5, normalized=True)
                counties_hit = tree.query(
                    midpoint, predicate="dwithin", distance=BOUNDARY_BUFFER_M
                )

                if len(counties_hit) == 0:
                    reason = "outside Sweden"
                else:
                    reason = None

        if reason:
            rejected[reason] += 1
            rejected_km[reason] += km
            continue

        kept.append({
            "type": "Feature",
            "id": feature["id"],
            "properties": {
                "osm_id": properties["osm_id"],
                "ref": properties["ref"],
                "highway": properties["highway"],
                "length_km": km,
                "zone_set": zone_set,
                "zone": zone,
            },
            "geometry": feature["geometry"],
        })

    print(f"Input rows: {len(features):,}")
    print(f"Kept rows:  {len(kept):,}")

    for reason, count in rejected.most_common():
        print(f"Rejected ({reason}): {count:,} rows, {rejected_km[reason]:,.1f} km")

    print("\nNumbers outside the zone ranges (allowed highway types, km):")
    print(
        "  "
        + ", ".join(
            f"{number} {km:.1f}"
            for number, km in sorted(out_of_range.items())
            if km >= 0.5
        )
    )

    return kept


def county_shares(kept, counties):
    """Length share of each zone per county, from road midpoints."""
    tree = STRtree([county["geometry"] for county in counties])
    shares = defaultdict(Counter)

    for feature in kept:
        properties = feature["properties"]
        line = transform(
            TO_METRIC.transform,
            LineString(feature["geometry"]["coordinates"]),
        )
        indices = tree.query(line.interpolate(0.5, normalized=True), predicate="dwithin", distance=BOUNDARY_BUFFER_M)
        county = counties[int(indices[0])]["name"]
        shares[(properties["zone_set"], properties["zone"])][county] += properties["length_km"]

    return shares


def print_zone_summary(kept, shares):
    for zone_set, config in ZONE_SETS.items():
        print_heading(f"{config['title'].upper()} BY ZONE")

        refs = defaultdict(set)
        km = defaultdict(float)

        for feature in kept:
            properties = feature["properties"]

            if properties["zone_set"] == zone_set:
                refs[properties["zone"]].add(int(properties["ref"]))
                km[properties["zone"]] += properties["length_km"]

        for zone in zone_labels(zone_set):
            counties = shares[(zone_set, zone)]
            total = sum(counties.values())
            top = ", ".join(
                f"{name.replace(' län', '')} {value / total:.0%}"
                for name, value in counties.most_common(3)
            )

            print(
                f"{zone:>8}: {len(refs[zone]):>3} refs, {km[zone]:>7,.0f} km | {top}"
            )

            if not refs[zone]:
                raise ValueError(f"Zone {zone} has no roads.")


def plot_distribution(kept, counties, zone_set):
    colors = zone_colors(zone_set)
    path = DATA_DIR / f"distribution-{zone_set}.png"

    fig, ax = plt.subplots(figsize=(8, 14))

    for county in counties:
        for polygon in get_parts(county["geometry"]):
            x, y = polygon.exterior.xy
            ax.fill(x, y, color="#F2F2F2", linewidth=0)
            ax.plot(x, y, color="#999999", linewidth=0.2)

    segments = defaultdict(list)

    for feature in kept:
        properties = feature["properties"]

        if properties["zone_set"] != zone_set:
            continue

        line = transform(
            TO_METRIC.transform,
            LineString(feature["geometry"]["coordinates"]),
        )
        segments[properties["zone"]].append(np.asarray(line.coords))

    for zone, lines in segments.items():
        ax.add_collection(LineCollection(lines, colors=[colors[zone]], linewidths=1.0))

    handles = [
        Line2D([0], [0], color=colors[zone], linewidth=3, label=zone)
        for zone in zone_labels(zone_set)
    ]

    ax.set_title(ZONE_SETS[zone_set]["title"], fontsize=13)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.legend(handles=handles, loc="lower right", fontsize=9, frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=160, facecolor="white")
    plt.close(fig)

    print(f"Wrote {path.relative_to(ROOT)}")


def write_geojson(kept):
    OUTPUT_PATH.write_text(
        json.dumps(
            {"type": "FeatureCollection", "features": kept},
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    size_mb = OUTPUT_PATH.stat().st_size / (1024 * 1024)
    print(f"Wrote {len(kept):,} features to {OUTPUT_PATH.relative_to(ROOT)} ({size_mb:,.2f} MB)")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("LOADING")

    raw = json.loads(INPUT_PATH.read_text(encoding="utf-8"))
    counties = load_counties()

    kept = filter_roads(raw["features"], counties)
    shares = county_shares(kept, counties)
    print_zone_summary(kept, shares)

    print_heading("OUTPUT")
    write_geojson(kept)

    for zone_set in ZONE_SETS:
        plot_distribution(kept, counties, zone_set)

    print_heading("INSPECTION SUMMARY")

    for zone_set in ZONE_SETS:
        rows = [feature for feature in kept if feature["properties"]["zone_set"] == zone_set]
        km = sum(feature["properties"]["length_km"] for feature in rows)
        print(f"{zone_set}: {len(ZONE_SETS[zone_set]['ranges'])} zones, {len(rows):,} rows, {km:,.0f} km")


if __name__ == "__main__":
    main()
