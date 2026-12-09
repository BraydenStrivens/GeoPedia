"""
Inspect the geographic distribution of numbered A and B roads
in Great Britain.

Inputs:
    data/intermediate/countries/united-kingdom/roads/
        osm-numbered-roads.geojson

    data/raw/countries/united-kingdom/geoportal/
        Countries_December_2025_Boundaries_UK_BUC_-918771479078180128.geojson

Outputs:
    data/intermediate/countries/united-kingdom/roads/
        road-numbering-distribution.png
        principal-roads.png

Usage:
    python scripts/countries/europe/united-kingdom/inspect/road-numbering.py
"""

import json
import time
from collections import Counter, defaultdict
from pathlib import Path

import ijson
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from pyproj import Transformer
from shapely import union_all, line_merge
from shapely.geometry import shape
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[5]

ROADS_PATH = (
    ROOT
    / "data/intermediate/countries/united-kingdom/roads"
    / "osm-numbered-roads.geojson"
)

BOUNDARIES_PATH = (
    ROOT
    / "data/raw/countries/united-kingdom/geoportal"
    / "Countries_December_2025_Boundaries_UK_BUC_-918771479078180128.geojson"
)

OUTPUT_DIR = ROADS_PATH.parent

COUNTRIES = {
    "E92000001": "England",
    "S92000003": "Scotland",
    "W92000004": "Wales",
}

ZONES = tuple("123456789")

ZONE_COLORS = {
    "1": "#e41a1c",
    "2": "#377eb8",
    "3": "#4daf4a",
    "4": "#984ea3",
    "5": "#ff7f00",
    "6": "#a65628",
    "7": "#f781bf",
    "8": "#00bfc4",
    "9": "#808000",
}

TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
)


def project_geometry(geometry):
    """Project WGS84 geometry into metric coordinates."""
    return transform(TRANSFORMER.transform, geometry)


def load_boundaries():
    """Load projected Great Britain constituent country boundaries."""
    with BOUNDARIES_PATH.open("r", encoding="utf-8") as file:
        collection = json.load(file)

    boundaries = {}

    for feature in collection["features"]:
        country_id = feature["properties"]["CTRY25CD"]

        if country_id not in COUNTRIES:
            continue

        boundaries[COUNTRIES[country_id]] = project_geometry(
            shape(feature["geometry"])
        )

    if len(boundaries) != len(COUNTRIES):
        raise ValueError("Missing constituent country boundaries")

    return boundaries


def iter_lines(geometry):
    """Yield individual LineStrings from a geometry."""
    if geometry.is_empty:
        return

    if geometry.geom_type == "LineString":
        yield geometry

    elif geometry.geom_type in {
        "MultiLineString",
        "GeometryCollection",
    }:
        for part in geometry.geoms:
            yield from iter_lines(part)


def iter_polygons(geometry):
    """Yield individual polygons from a polygonal geometry."""
    if geometry.is_empty:
        return

    if geometry.geom_type == "Polygon":
        yield geometry

    elif geometry.geom_type in {
        "MultiPolygon",
        "GeometryCollection",
    }:
        for part in geometry.geoms:
            yield from iter_polygons(part)


def draw_boundaries(ax, boundaries):
    """Draw constituent country boundaries."""
    for geometry in boundaries.values():
        for polygon in iter_polygons(geometry):
            x, y = polygon.exterior.xy

            ax.fill(
                x,
                y,
                color="#eeeeee",
                zorder=0,
            )

            ax.plot(
                x,
                y,
                color="#888888",
                linewidth=0.4,
                zorder=1,
            )


def configure_map(ax, boundary):
    """Configure consistent map extent and aspect ratio."""
    min_x, min_y, max_x, max_y = boundary.bounds

    padding = 30_000

    ax.set_xlim(min_x - padding, max_x + padding)
    ax.set_ylim(min_y - padding, max_y + padding)

    ax.set_aspect("equal")
    ax.set_axis_off()


def save_distribution_map(
    boundaries,
    boundary,
    zone_segments,
):
    """Visualize all numbered roads by their first digit."""
    fig, ax = plt.subplots(figsize=(12, 16))

    draw_boundaries(ax, boundaries)

    for zone in ZONES:
        collection = LineCollection(
            zone_segments[zone],
            colors=ZONE_COLORS[zone],
            linewidths=0.3,
            alpha=0.8,
            zorder=2,
        )

        ax.add_collection(collection)

    legend = [
        Line2D(
            [0],
            [0],
            color=ZONE_COLORS[zone],
            linewidth=3,
            label=f"Zone {zone}",
        )
        for zone in ZONES
    ]

    ax.legend(handles=legend, loc="upper left")
    ax.set_title("Great Britain - Road Numbering Distribution")

    configure_map(ax, boundary)

    output_path = OUTPUT_DIR / "road-numbering-distribution.png"

    fig.savefig(
        output_path,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)

    return output_path


def save_principal_roads_map(
    boundaries,
    boundary,
    principal_roads,
):
    """Visualize the principal A1-A9 roads."""
    fig, ax = plt.subplots(figsize=(12, 16))

    draw_boundaries(ax, boundaries)

    for zone in ZONES:
        ref = f"A{zone}"

        segments = [
            list(line.coords)
            for line in principal_roads[ref]
        ]

        collection = LineCollection(
            segments,
            colors=ZONE_COLORS[zone],
            linewidths=1.5,
            zorder=2,
        )

        ax.add_collection(collection)

    legend = [
        Line2D(
            [0],
            [0],
            color=ZONE_COLORS[zone],
            linewidth=3,
            label=f"A{zone}",
        )
        for zone in ZONES
    ]

    ax.legend(handles=legend, loc="upper left")
    ax.set_title("Great Britain - Principal A Roads")

    configure_map(ax, boundary)

    output_path = OUTPUT_DIR / "principal-roads.png"

    fig.savefig(
        output_path,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)

    return output_path


def main():
    start_time = time.perf_counter()

    boundaries = load_boundaries()
    boundary = union_all(list(boundaries.values()))

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    zone_counts = Counter()
    zone_lengths = Counter()
    class_lengths = Counter()

    country_zone_lengths = defaultdict(Counter)

    zone_refs = defaultdict(set)
    zone_segments = defaultdict(list)
    principal_roads = defaultdict(list)

    principal_refs = {
        f"A{zone}"
        for zone in ZONES
    }

    total_features = 0
    retained_features = 0
    excluded_features = 0
    partially_clipped_features = 0

    print("Inspecting Great Britain road numbering")
    print(f"Input: {ROADS_PATH.relative_to(ROOT)}")
    print()

    with ROADS_PATH.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            total_features += 1

            properties = feature["properties"]

            ref = properties["ref"]
            zone = properties["zone"]
            road_class = properties["road_class"]

            geometry = project_geometry(
                shape(feature["geometry"])
            )

            if not boundary.intersects(geometry):
                excluded_features += 1
                continue

            if boundary.covers(geometry):
                clipped = geometry
            else:
                clipped = geometry.intersection(boundary)
                partially_clipped_features += 1

            lines = list(iter_lines(clipped))

            if not lines:
                excluded_features += 1
                continue

            length_km = sum(
                line.length
                for line in lines
            ) / 1000

            if length_km <= 0:
                excluded_features += 1
                continue

            retained_features += 1

            zone_counts[zone] += 1
            zone_lengths[zone] += length_km
            class_lengths[road_class] += length_km

            zone_refs[zone].add(ref)

            for country, country_boundary in boundaries.items():
                if not country_boundary.intersects(clipped):
                    continue

                country_length = (
                    clipped.intersection(country_boundary).length
                    / 1000
                )

                country_zone_lengths[country][zone] += (
                    country_length
                )

            for line in lines:
                simplified = line.simplify(20)

                zone_segments[zone].append(
                    list(simplified.coords)
                )

                if ref in principal_refs:
                    principal_roads[ref].append(line)

            if total_features % 50_000 == 0:
                print(
                    f"Processed {total_features:,} features..."
                )

    print("\nGEOGRAPHIC FILTERING")
    print("=" * 70)

    print(f"Total features:             {total_features:,}")
    print(f"Retained features:          {retained_features:,}")
    print(f"Excluded features:          {excluded_features:,}")
    print(
        f"Partially clipped features: "
        f"{partially_clipped_features:,}"
    )

    print("\nROAD CLASS LENGTHS")
    print("=" * 70)

    for road_class in ("A", "B"):
        print(
            f"{road_class} roads: "
            f"{class_lengths[road_class]:,.2f} km"
        )

    print("\nNUMBERING ZONE DISTRIBUTION")
    print("=" * 70)

    print(
        f"{'Zone':<8}"
        f"{'Features':>12}"
        f"{'Unique refs':>15}"
        f"{'Length (km)':>18}"
    )

    for zone in ZONES:
        print(
            f"{zone:<8}"
            f"{zone_counts[zone]:>12,}"
            f"{len(zone_refs[zone]):>15,}"
            f"{zone_lengths[zone]:>18,.2f}"
        )

    print("\nROAD LENGTH BY CONSTITUENT COUNTRY")
    print("=" * 70)

    print(
        f"{'Zone':<8}"
        f"{'England':>18}"
        f"{'Scotland':>18}"
        f"{'Wales':>18}"
    )

    for zone in ZONES:
        print(
            f"{zone:<8}"
            f"{country_zone_lengths['England'][zone]:>18,.2f}"
            f"{country_zone_lengths['Scotland'][zone]:>18,.2f}"
            f"{country_zone_lengths['Wales'][zone]:>18,.2f}"
        )

    print("\nZONE DISTRIBUTION BY COUNTRY (%)")
    print("=" * 70)

    print(
        f"{'Zone':<8}"
        f"{'England':>18}"
        f"{'Scotland':>18}"
        f"{'Wales':>18}"
    )

    country_totals = {
        country: sum(lengths.values())
        for country, lengths in country_zone_lengths.items()
    }

    for zone in ZONES:
        row = f"{zone:<8}"

        for country in ("England", "Scotland", "Wales"):
            total = country_totals.get(country, 0)

            percentage = (
                country_zone_lengths[country][zone]
                / total
                * 100
                if total > 0
                else 0
            )

            row += f"{percentage:>17.2f}%"

        print(row)

    print("\nPRINCIPAL ROAD CONTINUITY")
    print("=" * 70)

    for zone in ZONES:
        ref = f"A{zone}"
        roads = principal_roads[ref]

        if not roads:
            print(f"\n{ref}: No geometry")
            continue

        dissolved = union_all(roads)
        merged = line_merge(dissolved)

        components = sorted(
            iter_lines(merged),
            key=lambda line: line.length,
            reverse=True,
        )

        total_length = sum(
            line.length
            for line in components
        ) / 1000

        longest_length = (
            components[0].length / 1000
            if components
            else 0
        )

        significant_components = [
            line
            for line in components
            if line.length >= 1000
        ]

        print(f"\n{ref}")
        print(f"  Original segments:     {len(roads):,}")
        print(f"  Merged components:     {len(components):,}")
        print(
            f"  Components >= 1 km:    "
            f"{len(significant_components):,}"
        )
        print(f"  Total length:          {total_length:,.2f} km")
        print(f"  Longest component:     {longest_length:,.2f} km")

        if total_length > 0:
            print(
                f"  Longest component %:   "
                f"{longest_length / total_length * 100:.2f}%"
            )

        print("  Five longest components:")

        for component in components[:5]:
            print(f"    {component.length / 1000:,.2f} km")

    print("\nGenerating visualization maps...")

    distribution_path = save_distribution_map(
        boundaries,
        boundary,
        zone_segments,
    )

    principal_path = save_principal_roads_map(
        boundaries,
        boundary,
        principal_roads,
    )

    elapsed = time.perf_counter() - start_time

    print("\nOUTPUT")
    print("=" * 70)

    print(distribution_path.relative_to(ROOT))
    print(principal_path.relative_to(ROOT))

    print(f"\nElapsed time: {elapsed:,.2f} seconds")


if __name__ == "__main__":
    main()