"""
Extract and inspect Ireland's regional roads from OpenStreetMap.

Extracts all numeric R-road references, clips road geometries
to the Republic of Ireland, and reports their geographic
numbering distribution.

Road geometries are stored in EPSG:2157 for subsequent
length-weighted spatial density calculations.

Inputs:
    data/raw/countries/ireland/
        ireland-and-northern-ireland-261208.osm.pbf

    public/data/countries/ireland/geojson/
        counties.geojson

Outputs:
    data/intermediate/countries/ireland/road-numbering/
        regional-roads.csv
        regional-road-distribution.png

Usage:
    python scripts/countries/europe/ireland/inspect/regional-roads.py
"""

import csv
import json
import re
import time

from collections import Counter, defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import osmium

from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D
from pyproj import Transformer
from shapely import make_valid
from shapely.geometry import LineString, shape
from shapely.ops import transform, unary_union
from shapely.prepared import prep


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/raw/countries/ireland"
    / "ireland-and-northern-ireland-261208.osm.pbf"
)

BOUNDARY_PATH = (
    ROOT
    / "public/data/countries/ireland/geojson/counties.geojson"
)

OUTPUT_DIR = (
    ROOT
    / "data/intermediate/countries/ireland/road-numbering"
)

ROADS_PATH = OUTPUT_DIR / "regional-roads.csv"

VISUALIZATION_PATH = (
    OUTPUT_DIR / "regional-road-distribution.png"
)

TO_METRIC = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:2157",
    always_xy=True,
)

ROAD_REF_PATTERN = re.compile(
    r"^R\s*([0-9]+)$",
    re.IGNORECASE,
)

REF_SEPARATOR_PATTERN = re.compile(r"[;,/]")

PROGRESS_INTERVAL = 500_000

PREFIX_COLORS = {
    "0": "#808080",
    "1": "#d73027",
    "2": "#984ea3",
    "3": "#377eb8",
    "4": "#4daf4a",
    "5": "#e6ab02",
    "6": "#756bb1",
    "7": "#ff7f00",
    "8": "#a65628",
    "9": "#e7298a",
}

CSV_FIELDS = [
    "osm_way_id",
    "road_ref",
    "road_number",
    "digit_count",
    "prefix",
    "highway",
    "length_m",
    "geometry_wkb",
]


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def print_heading(title):
    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)


def iter_polygons(geometry):
    if geometry.is_empty:
        return

    if geometry.geom_type == "Polygon":
        yield geometry

    elif geometry.geom_type in (
        "MultiPolygon",
        "GeometryCollection",
    ):
        for part in geometry.geoms:
            yield from iter_polygons(part)


def iter_lines(geometry):
    if geometry.is_empty:
        return

    if geometry.geom_type == "LineString":
        yield geometry

    elif geometry.geom_type in (
        "MultiLineString",
        "GeometryCollection",
    ):
        for part in geometry.geoms:
            yield from iter_lines(part)


def parse_regional_refs(raw_ref):
    refs = set()

    for part in REF_SEPARATOR_PATTERN.split(raw_ref):
        match = ROAD_REF_PATTERN.fullmatch(
            part.strip()
        )

        if match is None:
            continue

        number = match.group(1)

        refs.add(f"R{number}")

    return sorted(refs)


# ---------------------------------------------------------------------------
# National boundary
# ---------------------------------------------------------------------------

def load_boundary():
    print_heading("LOADING NATIONAL BOUNDARY")

    with BOUNDARY_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        dataset = json.load(file)

    polygons = []

    for feature in dataset["features"]:
        geometry = shape(feature["geometry"])

        geometry = transform(
            TO_METRIC.transform,
            geometry,
        )

        if not geometry.is_valid:
            geometry = make_valid(geometry)

        polygons.extend(iter_polygons(geometry))

    boundary = unary_union(polygons)

    if boundary.is_empty or not boundary.is_valid:
        raise ValueError("Invalid national boundary")

    print(
        f"National area: "
        f"{boundary.area / 1e6:,.6f} km²"
    )

    print(
        f"Polygon components: "
        f"{sum(1 for _ in iter_polygons(boundary)):,}"
    )

    return boundary


# ---------------------------------------------------------------------------
# OSM extraction
# ---------------------------------------------------------------------------

class RegionalRoadHandler(osmium.SimpleHandler):

    def __init__(self, boundary, writer):
        super().__init__()

        self.boundary = boundary
        self.prepared_boundary = prep(boundary)
        self.writer = writer

        self.started = time.perf_counter()

        self.ways_scanned = 0
        self.regional_ways = 0
        self.retained_ways = 0

        self.skipped = Counter()
        self.unmatched_refs = Counter()

        self.highway_counts = Counter()
        self.highway_lengths = defaultdict(float)

        self.ref_counts = Counter()
        self.ref_lengths = defaultdict(float)

        self.prefix_counts = Counter()
        self.prefix_lengths = defaultdict(float)

        self.digit_counts = Counter()
        self.digit_lengths = defaultdict(float)

        self.prefix_digit_counts = Counter()
        self.prefix_digit_lengths = defaultdict(float)

        self.multiple_ref_ways = 0

        self.total_length_m = 0.0
        self.output_rows = 0

        self.lines_by_prefix = defaultdict(list)
        self.three_digit_lines = defaultdict(list)

    def way(self, way):
        self.ways_scanned += 1

        if self.ways_scanned % PROGRESS_INTERVAL == 0:
            self.print_progress()

        highway = way.tags.get("highway")
        raw_ref = way.tags.get("ref")

        if not highway or not raw_ref:
            return

        if highway in {
            "construction",
            "proposed",
            "abandoned",
            "razed",
        }:
            return

        refs = parse_regional_refs(raw_ref)

        if not refs:
            if re.search(r"\bR\s*\d", raw_ref, re.IGNORECASE):
                self.unmatched_refs[raw_ref] += 1

            return

        self.regional_ways += 1

        if len(way.nodes) < 2:
            self.skipped["insufficient_nodes"] += 1
            return

        coordinates = []

        for node in way.nodes:
            if not node.location.valid():
                self.skipped["invalid_node_location"] += 1
                return

            coordinates.append((
                node.location.lon,
                node.location.lat,
            ))

        geometry = LineString(coordinates)

        if geometry.is_empty or geometry.length == 0:
            self.skipped["empty_geometry"] += 1
            return

        geometry = transform(
            TO_METRIC.transform,
            geometry,
        )

        if not self.prepared_boundary.intersects(geometry):
            self.skipped["outside_republic"] += 1
            return

        if not self.prepared_boundary.covers(geometry):
            geometry = geometry.intersection(
                self.boundary
            )

        lines = [
            line
            for line in iter_lines(geometry)
            if line.length > 0
        ]

        if not lines:
            self.skipped["no_linear_intersection"] += 1
            return

        self.retained_ways += 1

        if len(refs) > 1:
            self.multiple_ref_ways += 1

        total_length = sum(
            line.length for line in lines
        )

        self.total_length_m += total_length

        self.highway_counts[highway] += 1
        self.highway_lengths[highway] += total_length

        for road_ref in refs:
            number = road_ref[1:]
            prefix = number[0]
            digit_count = len(number)

            self.ref_counts[road_ref] += 1
            self.ref_lengths[road_ref] += total_length

            self.prefix_counts[prefix] += 1
            self.prefix_lengths[prefix] += total_length

            self.digit_counts[digit_count] += 1
            self.digit_lengths[digit_count] += total_length

            key = (prefix, digit_count)

            self.prefix_digit_counts[key] += 1
            self.prefix_digit_lengths[key] += total_length

            for line in lines:
                self.writer.writerow({
                    "osm_way_id": way.id,
                    "road_ref": road_ref,
                    "road_number": number,
                    "digit_count": digit_count,
                    "prefix": prefix,
                    "highway": highway,
                    "length_m": round(line.length, 6),
                    "geometry_wkb": line.wkb_hex,
                })

                self.output_rows += 1

                coords = list(line.coords)

                self.lines_by_prefix[prefix].append(
                    coords
                )

                if digit_count == 3:
                    self.three_digit_lines[prefix].append(
                        coords
                    )

    def print_progress(self):
        elapsed = time.perf_counter() - self.started

        print(
            f"Ways: {self.ways_scanned:>11,} | "
            f"Regional: {self.regional_ways:>9,} | "
            f"Retained: {self.retained_ways:>9,} | "
            f"Elapsed: {elapsed:.1f}s",
            flush=True,
        )


# ---------------------------------------------------------------------------
# Inspection reports
# ---------------------------------------------------------------------------

def print_extraction_summary(handler):
    print_heading("EXTRACTION SUMMARY")

    print(
        f"OSM ways scanned: "
        f"{handler.ways_scanned:,}"
    )

    print(
        f"Ways with regional road references: "
        f"{handler.regional_ways:,}"
    )

    print(
        f"Retained regional road ways: "
        f"{handler.retained_ways:,}"
    )

    print(
        f"Ways with multiple regional references: "
        f"{handler.multiple_ref_ways:,}"
    )

    print(
        f"Unique regional road references: "
        f"{len(handler.ref_counts):,}"
    )

    print(
        f"Total physical road length: "
        f"{handler.total_length_m / 1000:,.3f} km"
    )

    print(
        f"Output geometry rows: "
        f"{handler.output_rows:,}"
    )

    print_heading("SKIPPED WAYS")

    if not handler.skipped:
        print("None")

    for reason, count in handler.skipped.most_common():
        print(f"  {reason:<32}{count:>12,}")


def print_highway_distribution(handler):
    print_heading("HIGHWAY CLASSIFICATION")

    print(
        f"{'Highway':<24}"
        f"{'Ways':>12}"
        f"{'Length km':>16}"
    )

    print("-" * 52)

    for highway, count in sorted(
        handler.highway_counts.items()
    ):
        length_km = (
            handler.highway_lengths[highway] / 1000
        )

        print(
            f"{highway:<24}"
            f"{count:>12,}"
            f"{length_km:>16,.3f}"
        )


def print_digit_distribution(handler):
    print_heading("ROAD NUMBER DIGIT DISTRIBUTION")

    print(
        f"{'Digits':<12}"
        f"{'References':>12}"
        f"{'Way refs':>14}"
        f"{'Length km':>16}"
    )

    print("-" * 54)

    for digit_count in sorted(handler.digit_counts):
        refs = [
            ref
            for ref in handler.ref_counts
            if len(ref[1:]) == digit_count
        ]

        print(
            f"{digit_count:<12}"
            f"{len(refs):>12,}"
            f"{handler.digit_counts[digit_count]:>14,}"
            f"{handler.digit_lengths[digit_count] / 1000:>16,.3f}"
        )


def print_prefix_distribution(handler):
    print_heading("ROAD NUMBER PREFIX DISTRIBUTION")

    print(
        f"{'Prefix':<12}"
        f"{'References':>12}"
        f"{'Way refs':>14}"
        f"{'Length km':>16}"
    )

    print("-" * 54)

    for prefix in sorted(handler.prefix_counts):
        refs = [
            ref
            for ref in handler.ref_counts
            if ref[1] == prefix
        ]

        print(
            f"{prefix:<12}"
            f"{len(refs):>12,}"
            f"{handler.prefix_counts[prefix]:>14,}"
            f"{handler.prefix_lengths[prefix] / 1000:>16,.3f}"
        )


def print_prefix_digit_distribution(handler):
    print_heading("PREFIX AND DIGIT COUNT DISTRIBUTION")

    print(
        f"{'Prefix':<10}"
        f"{'Digits':>8}"
        f"{'References':>14}"
        f"{'Way refs':>14}"
        f"{'Length km':>16}"
    )

    print("-" * 62)

    for key in sorted(handler.prefix_digit_counts):
        prefix, digit_count = key

        refs = [
            ref
            for ref in handler.ref_counts
            if ref[1] == prefix
            and len(ref[1:]) == digit_count
        ]

        print(
            f"{prefix:<10}"
            f"{digit_count:>8}"
            f"{len(refs):>14,}"
            f"{handler.prefix_digit_counts[key]:>14,}"
            f"{handler.prefix_digit_lengths[key] / 1000:>16,.3f}"
        )


def print_exceptional_refs(handler):
    print_heading("NON-THREE-DIGIT REGIONAL ROAD REFERENCES")

    refs = sorted(
        (
            ref
            for ref in handler.ref_counts
            if len(ref[1:]) != 3
        ),
        key=lambda ref: int(ref[1:]),
    )

    if not refs:
        print("None")

    for ref in refs:
        print(
            f"  {ref:<10}"
            f"{handler.ref_counts[ref]:>8,} way refs | "
            f"{handler.ref_lengths[ref] / 1000:>10,.3f} km"
        )

    print_heading("THREE-DIGIT REFERENCES OUTSIDE PREFIXES 1–7")

    refs = sorted(
        (
            ref
            for ref in handler.ref_counts
            if len(ref[1:]) == 3
            and ref[1] not in "1234567"
        ),
        key=lambda ref: int(ref[1:]),
    )

    if not refs:
        print("None")

    for ref in refs:
        print(
            f"  {ref:<10}"
            f"{handler.ref_counts[ref]:>8,} way refs | "
            f"{handler.ref_lengths[ref] / 1000:>10,.3f} km"
        )

    print_heading("UNRECOGNIZED REGIONAL REFERENCE FORMATS")

    if not handler.unmatched_refs:
        print("None")

    for ref, count in handler.unmatched_refs.most_common(30):
        print(f"  {ref:<32}{count:>8,}")


# ---------------------------------------------------------------------------
# Visualization
# ---------------------------------------------------------------------------

def draw_boundary(ax, boundary):
    outlines = []

    for polygon in iter_polygons(boundary):
        outlines.append(list(polygon.exterior.coords))

        for interior in polygon.interiors:
            outlines.append(list(interior.coords))

    collection = LineCollection(
        outlines,
        colors="#b8b8b8",
        linewidths=0.3,
        zorder=1,
    )

    ax.add_collection(collection)

    min_x, min_y, max_x, max_y = boundary.bounds

    padding = 10_000

    ax.set_xlim(min_x - padding, max_x + padding)
    ax.set_ylim(min_y - padding, max_y + padding)

    ax.set_aspect("equal")
    ax.axis("off")


def draw_roads(ax, lines_by_prefix, linewidth=0.6):
    for prefix, lines in sorted(lines_by_prefix.items()):
        if not lines:
            continue

        collection = LineCollection(
            lines,
            colors=PREFIX_COLORS.get(prefix, "#808080"),
            linewidths=linewidth,
            alpha=0.9,
            zorder=2,
        )

        ax.add_collection(collection)


def save_visualization(handler, boundary):
    print_heading("SAVING VISUALIZATION")

    figure, axes = plt.subplots(
        1,
        3,
        figsize=(21, 9),
    )

    figure.suptitle(
        "Ireland - Regional Road Number Distribution",
        fontsize=17,
    )

    primary_prefixes = {
        prefix: lines
        for prefix, lines in handler.three_digit_lines.items()
        if prefix in "1234567"
    }

    exceptional_prefixes = {
        prefix: lines
        for prefix, lines in handler.three_digit_lines.items()
        if prefix not in "1234567"
    }

    panels = [
        (
            "All regional road references",
            handler.lines_by_prefix,
        ),
        (
            "Three-digit roads: R1xx–R7xx",
            primary_prefixes,
        ),
        (
            "Other three-digit prefixes",
            exceptional_prefixes,
        ),
    ]

    for ax, (title, lines) in zip(axes, panels):
        draw_boundary(ax, boundary)
        draw_roads(ax, lines)

        ax.set_title(title, fontsize=13)

    legend = [
        Line2D(
            [0],
            [0],
            color=PREFIX_COLORS.get(prefix, "#808080"),
            linewidth=3,
            label=f"R{prefix}…",
        )
        for prefix in sorted(handler.prefix_counts)
    ]

    if legend:
        figure.legend(
            handles=legend,
            loc="lower center",
            ncol=len(legend),
            frameon=False,
            fontsize=12,
        )

    figure.tight_layout(
        rect=(0, 0.05, 1, 0.95)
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

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print_heading("INPUT DATASET")

    print(f"File: {INPUT_PATH.relative_to(ROOT)}")

    print(
        f"Size: "
        f"{INPUT_PATH.stat().st_size / 1e6:,.2f} MB"
    )

    boundary = load_boundary()

    print_heading("EXTRACTING REGIONAL ROADS")

    with ROADS_PATH.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=CSV_FIELDS,
        )

        writer.writeheader()

        handler = RegionalRoadHandler(
            boundary,
            writer,
        )

        # Use a relative path to avoid the Windows
        # Unicode path issue encountered previously.
        handler.apply_file(
            str(INPUT_PATH.relative_to(ROOT)),
            locations=True,
            idx="flex_mem",
        )

    if handler.output_rows == 0:
        raise ValueError("No regional roads extracted")

    print_extraction_summary(handler)
    print_highway_distribution(handler)
    print_digit_distribution(handler)
    print_prefix_distribution(handler)
    print_prefix_digit_distribution(handler)
    print_exceptional_refs(handler)

    print_heading("OUTPUT SUMMARY")

    print(f"Output: {ROADS_PATH.relative_to(ROOT)}")

    print(
        f"File size: "
        f"{ROADS_PATH.stat().st_size / 1e6:,.4f} MB"
    )

    save_visualization(handler, boundary)

    print_heading("INSPECTION COMPLETE")

    print("No numbering zones have been generated.")
    print("No numbering prefixes have been excluded.")
    print("No files were written to the public directory.")

    print(
        f"Elapsed: "
        f"{time.perf_counter() - started:.2f}s"
    )


if __name__ == "__main__":
    main()