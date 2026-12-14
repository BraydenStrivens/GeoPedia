"""
Inspect the geographic distribution of Norway's numbered roads.

Keeps 2-, 3- and 4-digit references on allowed highway types inside mainland
Norway (Svalbard and Jan Mayen are in the OSM extract but not in the admin
boundary), then reports how each first digit is spread over the
post-reform counties and draws distribution maps.

Inputs:
    data/intermediate/countries/norway/road-numbering/
        raw-numbered-roads.geojson

    public/data/countries/norway/geojson/
        post-reform-counties.geojson

Outputs:
    data/intermediate/countries/norway/road-numbering/
        filtered-numbered-roads.geojson
        distribution-two-digit.png
        distribution-three-digit.png
        distribution-four-digit.png
        distribution-all.png

Usage:
    python scripts/countries/europe/norway/inspect/road-distribution.py
"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from pyproj import Transformer
from shapely import STRtree
from shapely.geometry import LineString, Point, shape
from shapely.ops import transform, unary_union
from shapely.prepared import prep


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/norway/road-numbering"

INPUT_PATH = DATA_DIR / "raw-numbered-roads.geojson"
OUTPUT_PATH = DATA_DIR / "filtered-numbered-roads.geojson"

COUNTIES_PATH = (
    ROOT / "public/data/countries/norway/geojson/post-reform-counties.geojson"
)

PREFIXES = tuple("123456789")

PREFIX_COLORS = {
    "1": "#E0C928",
    "2": "#7168CC",
    "3": "#59C34D",
    "4": "#E85ACD",
    "5": "#45DDA0",
    "6": "#F2A64B",
    "7": "#28C5E5",
    "8": "#F45E65",
    "9": "#8B5A2B",
}

CATEGORIES = {
    "two_digit": "2-digit roads",
    "three_digit": "3-digit county roads",
    "four_digit": "4-digit county roads",
}

DIGIT_CATEGORIES = {2: "two_digit", 3: "three_digit", 4: "four_digit"}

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
    "road",
}

# Roads on bridges and ferry quays can sit just outside the simplified coastline.
BOUNDARY_BUFFER_M = 1000

TO_METRIC = Transformer.from_crs("EPSG:4326", "EPSG:3035", always_xy=True)


def print_heading(title):
    print()
    print("=" * 70)
    print(title)
    print("=" * 70)


def load_counties():
    data = json.loads(COUNTIES_PATH.read_text(encoding="utf-8"))

    counties = [
        {
            "name": feature["properties"]["name"],
            "geometry": transform(
                TO_METRIC.transform,
                shape(feature["geometry"]),
            ),
        }
        for feature in data["features"]
    ]

    national = unary_union([county["geometry"] for county in counties])

    if national.is_empty or not national.is_valid:
        raise ValueError("Invalid national boundary")

    print(f"Counties: {len(counties)}")
    print(f"National area: {national.area / 1e6:,.1f} km²")

    return counties, national


def get_rejection_reason(properties, midpoint, boundary):
    if properties["digits"] not in DIGIT_CATEGORIES:
        return f"{properties['digits']}-digit reference"

    if properties["highway"] not in ALLOWED_HIGHWAYS:
        return f"Excluded highway: {properties['highway']}"

    if not boundary.contains(midpoint):
        return "Outside mainland Norway"

    return None


def load_and_filter_roads(counties, national):
    print_heading("LOADING AND FILTERING ROADS")

    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))
    boundary = prep(national.buffer(BOUNDARY_BUFFER_M))

    county_geometries = [county["geometry"] for county in counties]
    county_tree = STRtree(county_geometries)

    records = []
    rejections = Counter()
    rejected_km = Counter()

    for feature in data["features"]:
        properties = feature["properties"]
        geometry = transform(
            TO_METRIC.transform,
            LineString(feature["geometry"]["coordinates"]),
        )
        midpoint = geometry.interpolate(0.5, normalized=True)

        reason = get_rejection_reason(properties, midpoint, boundary)

        if reason:
            rejections[reason] += 1
            rejected_km[reason] += properties["length_km"]
            continue

        county = nearest_county(midpoint, county_tree, counties)

        records.append({
            "feature": feature,
            "geometry": geometry,
            "category": DIGIT_CATEGORIES[properties["digits"]],
            "county": county,
        })

    print(f"Input rows:    {len(data['features']):,}")
    print(f"Accepted rows: {len(records):,}")
    print()

    for reason, count in rejections.most_common():
        print(f"{reason:<40} {count:>7,} rows {rejected_km[reason]:>10,.1f} km")

    return records


def nearest_county(point, tree, counties):
    index = tree.nearest(point)
    return counties[int(index)]["name"]


def print_category_statistics(records):
    print_heading("CATEGORY STATISTICS")

    for category, label in CATEGORIES.items():
        selected = [record for record in records if record["category"] == category]
        references = {record["feature"]["properties"]["ref"] for record in selected}
        km = sum(record["geometry"].length for record in selected) / 1000

        print(f"{label:<24} {len(selected):>7,} rows {len(references):>6,} refs {km:>10,.1f} km")


def print_prefix_counties(records):
    """For each category and first digit, show which counties hold its length."""
    for category, label in CATEGORIES.items():
        print_heading(f"FIRST DIGIT BY COUNTY: {label.upper()} (share of length)")

        lengths = defaultdict(lambda: defaultdict(float))
        references = defaultdict(set)

        for record in records:
            if record["category"] != category:
                continue

            prefix = record["feature"]["properties"]["prefix"]
            lengths[prefix][record["county"]] += record["geometry"].length / 1000
            references[prefix].add(record["feature"]["properties"]["ref"])

        for prefix in PREFIXES:
            if prefix not in lengths:
                print(f"{prefix}: none")
                continue

            total = sum(lengths[prefix].values())
            shares = sorted(
                lengths[prefix].items(),
                key=lambda item: item[1],
                reverse=True,
            )

            listed = ", ".join(
                f"{county} {km / total:.1%}"
                for county, km in shares
                if km / total >= 0.005
            )

            print(
                f"{prefix}: {len(references[prefix]):>4} refs "
                f"{total:>8,.0f} km | {listed}"
            )


def print_two_digit_references(records):
    """List every 2-digit road with its length and main counties."""
    print_heading("2-DIGIT ROADS (length and main counties)")

    lengths = defaultdict(lambda: defaultdict(float))

    for record in records:
        if record["category"] != "two_digit":
            continue

        ref = record["feature"]["properties"]["ref"]
        lengths[ref][record["county"]] += record["geometry"].length / 1000

    for ref in sorted(lengths, key=int):
        total = sum(lengths[ref].values())
        shares = sorted(lengths[ref].items(), key=lambda item: item[1], reverse=True)
        listed = ", ".join(
            f"{county} {km / total:.0%}"
            for county, km in shares
            if km / total >= 0.05
        )

        print(f"{ref:>3}: {total:>7,.0f} km | {listed}")


def print_county_prefixes(records):
    """For each county, show which first digits its 4-digit roads use."""
    print_heading("COUNTY BY FIRST DIGIT: 4-DIGIT COUNTY ROADS (share of length)")

    lengths = defaultdict(lambda: defaultdict(float))

    for record in records:
        if record["category"] != "four_digit":
            continue

        prefix = record["feature"]["properties"]["prefix"]
        lengths[record["county"]][prefix] += record["geometry"].length / 1000

    for county in sorted(lengths, key=str.casefold):
        total = sum(lengths[county].values())
        shares = sorted(
            lengths[county].items(),
            key=lambda item: item[1],
            reverse=True,
        )

        listed = ", ".join(
            f"{prefix} {km / total:.1%}"
            for prefix, km in shares
            if km / total >= 0.005
        )

        print(f"{county:<18} {total:>8,.0f} km | {listed}")


def draw_counties(ax, counties):
    for county in counties:
        geometry = county["geometry"]
        polygons = (
            geometry.geoms
            if geometry.geom_type == "MultiPolygon"
            else [geometry]
        )

        for polygon in polygons:
            if polygon.area < 5e6:
                continue

            x, y = polygon.exterior.xy
            ax.fill(x, y, color="#F2F2F2", linewidth=0)
            ax.plot(x, y, color="#B0B0B0", linewidth=0.3)


def draw_roads(ax, records, title):
    segments = defaultdict(list)

    for record in records:
        prefix = record["feature"]["properties"]["prefix"]
        segments[prefix].append(list(record["geometry"].coords))

    for prefix in PREFIXES:
        if not segments[prefix]:
            continue

        ax.add_collection(LineCollection(
            segments[prefix],
            colors=PREFIX_COLORS[prefix],
            linewidths=0.6,
        ))

    ax.set_title(title, fontsize=12)
    ax.set_aspect("equal")
    ax.axis("off")


def add_legend(fig):
    handles = [
        Line2D([0], [0], color=PREFIX_COLORS[prefix], linewidth=3, label=f"{prefix}-")
        for prefix in PREFIXES
    ]

    fig.legend(handles=handles, loc="lower center", ncol=len(PREFIXES), frameon=False)


def create_distribution_plot(records, counties, national, category, output_path):
    selected = [
        record
        for record in records
        if category is None or record["category"] == category
    ]

    title = CATEGORIES.get(category, "2-, 3- and 4-digit roads")

    fig, ax = plt.subplots(figsize=(10, 12))

    draw_counties(ax, counties)
    draw_roads(ax, selected, title)

    minx, miny, maxx, maxy = national.bounds
    ax.set_xlim(minx, maxx)
    ax.set_ylim(miny, maxy)

    add_legend(fig)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(output_path, dpi=180)
    plt.close(fig)

    print(f"Wrote {output_path.relative_to(ROOT)}")


def write_filtered_roads(records):
    features = []

    for record in records:
        feature = dict(record["feature"])
        feature["properties"] = {
            **feature["properties"],
            "category": record["category"],
            "county": record["county"],
        }
        features.append(feature)

    OUTPUT_PATH.write_text(
        json.dumps(
            {"type": "FeatureCollection", "features": features},
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    size_mb = OUTPUT_PATH.stat().st_size / (1024 * 1024)
    print(f"Wrote {len(features):,} features to {OUTPUT_PATH.relative_to(ROOT)} ({size_mb:,.2f} MB)")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("LOADING COUNTIES")
    counties, national = load_counties()

    records = load_and_filter_roads(counties, national)

    print_category_statistics(records)
    print_prefix_counties(records)
    print_two_digit_references(records)
    print_county_prefixes(records)

    print_heading("OUTPUT")
    write_filtered_roads(records)

    create_distribution_plot(
        records, counties, national, "two_digit",
        DATA_DIR / "distribution-two-digit.png",
    )
    create_distribution_plot(
        records, counties, national, "three_digit",
        DATA_DIR / "distribution-three-digit.png",
    )
    create_distribution_plot(
        records, counties, national, "four_digit",
        DATA_DIR / "distribution-four-digit.png",
    )
    create_distribution_plot(
        records, counties, national, None,
        DATA_DIR / "distribution-all.png",
    )

    print_heading("INSPECTION SUMMARY")
    print(f"Filtered rows: {len(records):,}")


if __name__ == "__main__":
    main()
