"""
Generate Sweden's initial area code regions from filtered OSM observations.

Builds a Voronoi cell around every filtered location (OSM numbers and
town anchors), dissolves the cells by area code, and clips them to
Sweden's coastline (the processed counties). Every component is then
reported for the cleaning step.

The regions are compared with the Helloquiz area-code GeoJSON, which is
used only as a reference: its geometry is never copied.

Inputs:
    data/intermediate/countries/sweden/area-codes/
        spatial-filter-candidates.csv

    public/data/countries/sweden/geojson/
        counties.geojson

    data/raw/countries/sweden/helloquiz/
        se-phone.geojson (reference only)

Outputs:
    data/intermediate/countries/sweden/area-codes/
        initial-area-codes.geojson
        initial-area-code-components.csv
        initial-area-codes.png

Usage:
    python scripts/countries/europe/sweden/process/generate-area-code-regions.py
"""

import csv
import importlib.util
import json
import sys
import time

from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from pyproj import Transformer
from shapely import (
    STRtree,
    coverage_is_valid,
    coverage_union_all,
    intersects_xy,
    prepare,
    set_precision,
    voronoi_polygons,
)
from shapely.geometry import MultiPoint, MultiPolygon, mapping, shape
from shapely.ops import transform, unary_union


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/sweden/area-codes"

INPUT_PATH = DATA_DIR / "spatial-filter-candidates.csv"
OUTPUT_PATH = DATA_DIR / "initial-area-codes.geojson"
COMPONENT_REPORT_PATH = DATA_DIR / "initial-area-code-components.csv"
VISUALIZATION_PATH = DATA_DIR / "initial-area-codes.png"

REFERENCE_PATH = ROOT / "data/raw/countries/sweden/helloquiz/se-phone.geojson"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


inspection = load_module(
    "phone_observations",
    Path(__file__).resolve().parents[1] / "inspect/phone-observations.py",
)

SELECTED_FILTER = "F5"

EXPECTED_AREA_CODES = 264

COORDINATE_PRECISION = 1e-6

TO_WGS84 = Transformer.from_crs("EPSG:3035", "EPSG:4326", always_xy=True)

print_heading = inspection.print_heading


def polygonal(geometry):
    if geometry.is_empty:
        return MultiPolygon()

    if geometry.geom_type == "Polygon":
        return MultiPolygon([geometry])

    if geometry.geom_type == "MultiPolygon":
        return geometry

    parts = [
        part
        for part in getattr(geometry, "geoms", [])
        if part.geom_type in ("Polygon", "MultiPolygon")
    ]

    return polygonal(unary_union(parts)) if parts else MultiPolygon()


def iter_polygons(geometry):
    if geometry.geom_type == "Polygon":
        return [geometry]

    return list(geometry.geoms)


def prefixes(code):
    return {"prefix3": code[:3], "prefix2": code[:2]}


def load_observations():
    print_heading("LOADING FILTERED OBSERVATIONS")

    records = []
    seen = set()
    anchors = 0

    with INPUT_PATH.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            if row[SELECTED_FILTER] != "1":
                continue

            coordinates = (float(row["x"]), float(row["y"]))

            # An anchor can coincide with an OSM number at the same node.
            if coordinates in seen:
                if row["source"] == "anchor":
                    continue

                raise ValueError(f"Duplicate coordinates: {coordinates}")

            seen.add(coordinates)

            anchors += row["source"] == "anchor"

            records.append({
                "area_code": row["area_code"],
                "source": row["source"],
                "x": coordinates[0],
                "y": coordinates[1],
            })

    codes = {record["area_code"] for record in records}

    if len(codes) != EXPECTED_AREA_CODES:
        raise ValueError(f"Expected {EXPECTED_AREA_CODES} area codes, found {len(codes)}")

    print(f"Selected filter: {SELECTED_FILTER}")
    print(f"Locations: {len(records):,} ({anchors} anchors)")
    print(f"Area codes: {len(codes)}")

    return records


def generate_regions(records, boundary):
    print_heading("GENERATING VORONOI REGIONS")

    started = time.perf_counter()

    voronoi = voronoi_polygons(
        MultiPoint([(record["x"], record["y"]) for record in records]),
        extend_to=boundary.envelope,
        ordered=True,
    )

    cells = list(voronoi.geoms)

    if len(cells) != len(records):
        raise ValueError(f"Expected {len(records)} Voronoi cells, found {len(cells)}")

    grouped = defaultdict(list)

    for record, cell in zip(records, cells):
        grouped[record["area_code"]].append(cell)

    prepare(boundary)

    regions = {}

    # Dissolve first, so each code is clipped to the detailed coastline once.
    for code in sorted(grouped):
        clipped = polygonal(coverage_union_all(grouped[code]).intersection(boundary))

        if clipped.is_empty or not clipped.is_valid:
            raise ValueError(f"Invalid area code region: {code}")

        regions[code] = clipped

    covered = unary_union(list(regions.values()))
    uncovered_km2 = boundary.difference(covered).area / 1e6
    overlap_km2 = (sum(geometry.area for geometry in regions.values()) - covered.area) / 1e6

    print(f"Voronoi cells: {len(cells):,}")
    print(f"Regions: {len(regions)}")
    print(f"Uncovered area: {uncovered_km2:.6f} km²")
    print(f"Overlap area:   {overlap_km2:.6f} km²")
    print(f"Elapsed: {time.perf_counter() - started:.1f}s")

    if uncovered_km2 > 0.01 or overlap_km2 > 0.01:
        raise ValueError("Area code regions do not cover Sweden exactly")

    return regions


def inspect_components(records, regions):
    """Report every component with its observations and shared borders."""
    print_heading("AREA CODE COMPONENT INSPECTION")

    points = defaultdict(list)

    for record in records:
        points[record["area_code"]].append((record["x"], record["y"]))

    codes = sorted(regions)
    geometries = [regions[code] for code in codes]
    tree = STRtree(geometries)

    report = []

    for code in codes:
        geometry = regions[code]
        components = sorted(iter_polygons(geometry), key=lambda polygon: polygon.area, reverse=True)
        xy = np.array(points[code])

        for index, component in enumerate(components, start=1):
            prepare(component)
            observations = int(intersects_xy(component, xy[:, 0], xy[:, 1]).sum())

            neighbors = []

            for candidate in tree.query(component, predicate="intersects"):
                neighbor = codes[int(candidate)]

                if neighbor == code:
                    continue

                shared = component.boundary.intersection(geometries[int(candidate)].boundary).length

                if shared > 0:
                    neighbors.append((neighbor, shared))

            neighbors.sort(key=lambda item: item[1], reverse=True)
            point = component.representative_point()
            longitude, latitude = TO_WGS84.transform(point.x, point.y)

            report.append({
                "area_code": code,
                "component": index,
                "is_main": int(index == 1),
                "area_km2": round(component.area / 1e6, 6),
                "observations": observations,
                "neighbor_count": len(neighbors),
                "longest_boundary_neighbor": neighbors[0][0] if neighbors else "",
                "shared_boundary_km": round(neighbors[0][1] / 1000, 6) if neighbors else 0,
                "neighbors": ";".join(f"{neighbor}:{length / 1000:.3f}" for neighbor, length in neighbors),
                "longitude": round(longitude, 6),
                "latitude": round(latitude, 6),
            })

    secondary = [row for row in report if not row["is_main"]]
    bordering = [row for row in secondary if row["neighbor_count"]]

    print(f"Total components:                  {len(report):,}")
    print(f"Secondary components:              {len(secondary):,}")
    print(f"  without neighbours (islands):    {len(secondary) - len(bordering):,}")
    print(f"  bordering another code:          {len(bordering):,}")
    print(f"    with 0 observations:           {sum(row['observations'] == 0 for row in bordering):,}")
    print(f"    with 1 observation:            {sum(row['observations'] == 1 for row in bordering):,}")
    print(f"    with 2+ observations:          {sum(row['observations'] > 1 for row in bordering):,}")
    print(f"    total area:                    {sum(row['area_km2'] for row in bordering):,.1f} km²")

    print_heading("LARGEST BORDERING SECONDARY COMPONENTS")
    print(f"{'Code':<6}{'#':>6}{'Area km²':>12}{'Obs':>6}  {'Neighbour':<10}{'Lat':>9}{'Lon':>9}")

    for row in sorted(bordering, key=lambda item: item["area_km2"], reverse=True)[:30]:
        print(
            f"{row['area_code']:<6}{row['component']:>6}{row['area_km2']:>12,.2f}{row['observations']:>6}  "
            f"{row['longest_boundary_neighbor']:<10}{row['latitude']:>9.4f}{row['longitude']:>9.4f}"
        )

    with COMPONENT_REPORT_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(report[0]))
        writer.writeheader()
        writer.writerows(report)

    print(f"\nComponent report: {COMPONENT_REPORT_PATH.relative_to(ROOT)}")

    return report


def load_reference():
    data = json.loads(REFERENCE_PATH.read_text(encoding="utf-8"))

    return {
        feature["properties"]["AreaCode"]: transform(
            inspection.TO_METRIC.transform,
            shape(feature["geometry"]),
        ).buffer(0)
        for feature in data["features"]
    }


def compare_reference(regions, reference, level, key):
    """Share of land given the same code (at a prefix level) as the reference."""
    ours = defaultdict(list)
    theirs = defaultdict(list)

    for code, geometry in regions.items():
        ours[key(code)].append(geometry)

    for code, geometry in reference.items():
        theirs[key(code)].append(geometry)

    ours = {code: unary_union(parts) for code, parts in ours.items()}
    theirs = {code: unary_union(parts) for code, parts in theirs.items()}

    total = sum(geometry.area for geometry in ours.values())
    agreeing = 0
    scores = []

    for code, geometry in ours.items():
        shared = geometry.intersection(theirs[code]).area if code in theirs else 0

        agreeing += shared

        union = geometry.union(theirs[code]).area if code in theirs else geometry.area

        scores.append((shared / union * 100, code))

    print(f"\n{level}: {len(ours)} zones")
    print(f"  Land with the same code as the reference: {agreeing / total * 100:.2f}%")

    print("  Lowest overlap with the reference zone (IoU):")

    for score, code in sorted(scores)[:10]:
        print(f"    {code:<6} {score:6.2f}%")


def write_geojson(path, regions):
    features = []

    for code, geometry in sorted(regions.items()):
        geographic = set_precision(transform(TO_WGS84.transform, geometry), COORDINATE_PRECISION)

        features.append({
            "type": "Feature",
            "id": code,
            "properties": {"code": code, **prefixes(code)},
            "geometry": mapping(geographic),
        })

    geometries = np.array([shape(feature["geometry"]) for feature in features], dtype=object)

    if not coverage_is_valid(geometries):
        raise ValueError("Output area codes do not form a valid coverage")

    path.write_text(
        json.dumps(
            {"type": "FeatureCollection", "features": features},
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(f"Output: {path.relative_to(ROOT)} ({len(features)} features, {path.stat().st_size / 1e6:.2f} MB)")


def draw_regions(ax, regions, colors, linewidth=0.15):
    for code, geometry in regions.items():
        for polygon in iter_polygons(geometry):
            x, y = polygon.exterior.xy
            ax.fill(x, y, color=colors[code], linewidth=0)

            for interior in polygon.interiors:
                x, y = interior.xy
                ax.fill(x, y, color="white", linewidth=0)

            x, y = polygon.exterior.xy
            ax.plot(x, y, color="#333333", linewidth=linewidth)


def label_regions(ax, regions, fontsize):
    for code, geometry in regions.items():
        point = max(iter_polygons(geometry), key=lambda polygon: polygon.area).representative_point()
        ax.text(point.x, point.y, code, fontsize=fontsize, ha="center", va="center", weight="bold", clip_on=True)


def save_visualization(path, regions, reference, records, title):
    codes = sorted(regions)
    rng = np.random.default_rng(42)
    palette = plt.get_cmap("turbo")(np.linspace(0.03, 0.97, len(codes)))
    palette = palette[rng.permutation(len(palette))]
    colors = dict(zip(codes, palette))

    fig, axes = plt.subplots(1, 3, figsize=(30, 18), gridspec_kw={"width_ratios": [1, 1, 1.4]})

    draw_regions(axes[0], regions, colors)
    draw_regions(axes[1], reference, colors)
    draw_regions(axes[2], regions, colors, linewidth=0.3)

    label_regions(axes[0], regions, 4)
    label_regions(axes[1], reference, 4)
    label_regions(axes[2], regions, 8)

    xs = np.array([record["x"] for record in records])
    ys = np.array([record["y"] for record in records])
    anchor = np.array([record["source"] == "anchor" for record in records])

    axes[2].scatter(xs[~anchor], ys[~anchor], s=2, color="black", linewidths=0)
    axes[2].scatter(xs[anchor], ys[anchor], s=14, color="white", marker="^", edgecolors="black", linewidths=0.5)

    bounds = unary_union(list(regions.values())).bounds

    for ax in axes[:2]:
        ax.set_xlim(bounds[0], bounds[2])
        ax.set_ylim(bounds[1], bounds[3])

    # Southern Sweden, where the zones are densest.
    west, south = inspection.TO_METRIC.transform(11.5, 55.3)
    east, north = inspection.TO_METRIC.transform(17.5, 59.6)

    axes[2].set_xlim(west, east)
    axes[2].set_ylim(south, north)

    for ax in axes:
        ax.set_aspect("equal")
        ax.axis("off")

    axes[0].set_title(title, fontsize=16)
    axes[1].set_title("Helloquiz reference", fontsize=16)
    axes[2].set_title("Southern Sweden (dots: OSM numbers, triangles: town anchors)", fontsize=16)

    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)

    print(f"Output: {path.relative_to(ROOT)}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    _, boundary = inspection.load_counties()

    records = load_observations()
    regions = generate_regions(records, boundary)
    inspect_components(records, regions)

    print_heading("REFERENCE COMPARISON")

    reference = load_reference()

    compare_reference(regions, reference, "Full codes", lambda code: code)
    compare_reference(regions, reference, "3-digit prefixes", lambda code: code[:3])
    compare_reference(regions, reference, "2-digit prefixes", lambda code: code[:2])

    print_heading("OUTPUT")
    write_geojson(OUTPUT_PATH, regions)
    save_visualization(VISUALIZATION_PATH, regions, reference, records, f"Initial area codes ({SELECTED_FILTER})")

    print_heading("PROCESSING SUMMARY")
    print(f"Area codes: {len(regions)}")
    print("No files were written to the public directory.")


if __name__ == "__main__":
    main()
