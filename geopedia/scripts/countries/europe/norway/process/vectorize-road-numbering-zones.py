"""
Vectorize the selected Norway road numbering zone candidate.

Selected candidate:
    S2: 3-digit roads, Gaussian sigma 20 km, 1 km grid

Steps:
    1. Fill the grid cells outside Norway from the nearest zone, so the zones
       tile the whole grid rectangle.
    2. Vectorize each zone and smooth the 1 km stair-step borders with a
       coverage-aware simplification (the grid rectangle edge is kept).
    3. Clip to the national boundary from the post-reform counties, so the
       coastline keeps the admin GeoJSON detail.
    4. Report every zone component for the cleaning step.

Inputs:
    data/intermediate/countries/norway/road-numbering/
        road-zone-candidates.npz

    public/data/countries/norway/geojson/
        post-reform-counties.geojson

Outputs:
    data/intermediate/countries/norway/road-numbering/
        initial-road-numbering-zones.geojson
        initial-road-numbering-zones.png
        component-inspection.txt

Usage:
    python scripts/countries/europe/norway/process/vectorize-road-numbering-zones.py
"""

import importlib.util
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from affine import Affine
from matplotlib.patches import Patch
from rasterio.features import shapes
from scipy.ndimage import distance_transform_edt
from shapely import coverage_is_valid, coverage_simplify, segmentize, set_precision
from shapely.geometry import MultiPolygon, Polygon, mapping, shape
from shapely.ops import transform, unary_union
from pyproj import Transformer


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/norway/road-numbering"

CANDIDATE_PATH = DATA_DIR / "road-zone-candidates.npz"
OUTPUT_PATH = DATA_DIR / "initial-road-numbering-zones.geojson"
PLOT_PATH = DATA_DIR / "initial-road-numbering-zones.png"
REPORT_PATH = DATA_DIR / "component-inspection.txt"

SCRIPTS_DIR = Path(__file__).resolve().parent.parent


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


distribution = load_module(
    "road_distribution",
    SCRIPTS_DIR / "inspect/road-distribution.py",
)

SELECTED_CANDIDATE = "S2"

ZONES = [str(zone) for zone in range(1, 10)]
PREFIX_COLORS = distribution.PREFIX_COLORS

# Smooths the 1 km raster stair steps into straight borders.
BORDER_SIMPLIFICATION_M = 1500

COORDINATE_PRECISION = 1e-6

TO_WGS84 = Transformer.from_crs("EPSG:3035", "EPSG:4326", always_xy=True)


def print_heading(title):
    distribution.print_heading(title)


def polygonal(geometry):
    """Keep only the polygonal parts of a geometry."""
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


def load_candidate():
    print_heading("LOADING CANDIDATE")

    data = np.load(CANDIDATE_PATH)
    zones = data[SELECTED_CANDIDATE].copy()
    national_mask = data["national_mask"]
    affine = Affine(*data["transform"])
    grid_size = float(data["grid_size"])

    print(f"Candidate: {SELECTED_CANDIDATE}")
    print(f"Grid: {zones.shape[1]:,} x {zones.shape[0]:,}")
    print(f"National cells: {national_mask.sum():,}")

    values = sorted(int(value) for value in np.unique(zones[national_mask]))

    if values != [int(zone) for zone in ZONES]:
        raise ValueError(f"Unexpected zone values inside Norway: {values}")

    return zones, national_mask, affine, grid_size


def fill_outside(zones, national_mask):
    """Give every cell outside Norway the zone of the nearest national cell."""
    _, (rows, columns) = distance_transform_edt(
        ~national_mask,
        return_indices=True,
    )

    filled = zones[rows, columns]

    if np.any(filled == 0):
        raise ValueError("Filled grid still has empty cells")

    return filled


def vectorize(filled, affine, grid_size):
    """Vectorize the filled grid into one geometry per zone.

    Neighbouring raster polygons share edges but not always vertices (a long
    straight edge on one side can meet several corners on the other), so every
    edge is split at each grid step before the coverage is checked.
    """
    print_heading("VECTORIZING")

    parts = {zone: [] for zone in ZONES}

    for geometry, value in shapes(filled.astype(np.uint8), transform=affine):
        parts[str(int(value))].append(shape(geometry))

    records = []

    for zone in ZONES:
        geometry = segmentize(unary_union(parts[zone]), grid_size)
        records.append({"zone": zone, "geometry": geometry})
        print(f"Zone {zone}: {len(parts[zone]):>4} raster polygons")

    geometries = np.array([record["geometry"] for record in records], dtype=object)

    if not coverage_is_valid(geometries):
        raise ValueError("Raster zones do not form a valid coverage")

    return records


def smooth_borders(records):
    print_heading(f"SMOOTHING BORDERS ({BORDER_SIMPLIFICATION_M} m)")

    geometries = np.array([record["geometry"] for record in records], dtype=object)

    simplified = coverage_simplify(
        geometries,
        BORDER_SIMPLIFICATION_M,
        simplify_boundary=False,
    )

    if not coverage_is_valid(simplified):
        raise ValueError("Smoothed zones do not form a valid coverage")

    for record, geometry in zip(records, simplified):
        before = record["geometry"].area
        record["geometry"] = geometry
        change = (geometry.area - before) / before * 100
        print(f"Zone {record['zone']}: area change {change:+.3f}%")

    return records


def clip_to_national(records, national):
    print_heading("CLIPPING TO NATIONAL BOUNDARY")

    for record in records:
        record["geometry"] = polygonal(record["geometry"].intersection(national))

        if record["geometry"].is_empty:
            raise ValueError(f"Zone {record['zone']} is empty after clipping")

    geometries = [record["geometry"] for record in records]
    covered = unary_union(geometries)

    uncovered_km2 = national.difference(covered).area / 1e6
    overlap_km2 = (sum(geometry.area for geometry in geometries) - covered.area) / 1e6

    print(f"National area:  {national.area / 1e6:,.1f} km²")
    print(f"Zone area:      {covered.area / 1e6:,.1f} km²")
    print(f"Uncovered area: {uncovered_km2:.6f} km²")
    print(f"Overlap area:   {overlap_km2:.6f} km²")

    if uncovered_km2 > 0.01 or overlap_km2 > 0.01:
        raise ValueError("Clipped zones do not cover Norway exactly")

    return records


def inspect_components(records):
    """List every polygon component with its area and shared borders."""
    print_heading("COMPONENTS")

    components = []

    for record in records:
        polygons = sorted(
            iter_polygons(record["geometry"]),
            key=lambda polygon: polygon.area,
            reverse=True,
        )

        for index, polygon in enumerate(polygons):
            components.append({
                "zone": record["zone"],
                "index": index,
                "geometry": polygon,
                "area_km2": polygon.area / 1e6,
                "largest": index == 0,
            })

    for component in components:
        borders = {}

        for record in records:
            if record["zone"] == component["zone"]:
                continue

            length = component["geometry"].boundary.intersection(
                record["geometry"].boundary
            ).length

            if length > 1:
                borders[record["zone"]] = length / 1000

        component["borders_km"] = borders

    for zone in ZONES:
        selected = [component for component in components if component["zone"] == zone]
        bordering = [component for component in selected if component["borders_km"] and not component["largest"]]

        print(
            f"Zone {zone}: {len(selected):>5} components, "
            f"{len(bordering):>4} non-largest touching another zone "
            f"({sum(component['area_km2'] for component in bordering):,.1f} km²)"
        )

    return components


def write_component_report(components):
    lines = [
        "Norway road numbering zone components",
        f"Candidate: {SELECTED_CANDIDATE}",
        "",
        "Non-largest components that share a border with another zone",
        "(zone, index, area km², borders km)",
        "",
    ]

    candidates = sorted(
        (
            component
            for component in components
            if component["borders_km"] and not component["largest"]
        ),
        key=lambda component: component["area_km2"],
        reverse=True,
    )

    for component in candidates:
        borders = ", ".join(
            f"{zone}: {km:.2f}"
            for zone, km in sorted(component["borders_km"].items(), key=lambda item: -item[1])
        )
        point = component["geometry"].representative_point()
        lon, lat = TO_WGS84.transform(point.x, point.y)

        lines.append(
            f"{component['zone']} #{component['index']:<4} "
            f"{component['area_km2']:>10.3f} km² | {borders} | ({lat:.4f}, {lon:.4f})"
        )

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_PATH.relative_to(ROOT)} ({len(candidates)} listed components)")


def to_output_geometry(geometry):
    return set_precision(transform(TO_WGS84.transform, geometry), COORDINATE_PRECISION)


def export_geojson(records, path):
    features = []

    for record in records:
        geometry = to_output_geometry(record["geometry"])
        features.append({
            "type": "Feature",
            "id": record["zone"],
            "properties": {"zone": record["zone"]},
            "geometry": mapping(geometry),
        })

    geometries = np.array([shape(feature["geometry"]) for feature in features], dtype=object)

    if not coverage_is_valid(geometries):
        raise ValueError("Exported zones do not form a valid coverage")

    path.write_text(
        json.dumps(
            {"type": "FeatureCollection", "features": features},
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    size_mb = path.stat().st_size / (1024 * 1024)
    print(f"Wrote {len(features)} zones to {path.relative_to(ROOT)} ({size_mb:,.2f} MB)")


def create_plot(records, path, title):
    fig, ax = plt.subplots(figsize=(10, 12))

    for record in records:
        for polygon in iter_polygons(record["geometry"]):
            x, y = polygon.exterior.xy
            ax.fill(x, y, color=PREFIX_COLORS[record["zone"]], linewidth=0)

            for interior in polygon.interiors:
                x, y = interior.xy
                ax.fill(x, y, color="white", linewidth=0)

    for record in records:
        for polygon in iter_polygons(record["geometry"]):
            x, y = polygon.exterior.xy
            ax.plot(x, y, color="#333333", linewidth=0.15)

    handles = [Patch(color=PREFIX_COLORS[zone], label=f"{zone}-") for zone in ZONES]

    ax.set_title(title, fontsize=12)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.legend(handles=handles, loc="lower center", ncol=len(ZONES), frameon=False)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(path, dpi=180)
    plt.close(fig)

    print(f"Wrote {path.relative_to(ROOT)}")


def build_zones():
    """Shared by the cleaning step: returns smoothed, clipped zone records."""
    _, national = distribution.load_counties()

    zones, national_mask, affine, grid_size = load_candidate()
    filled = fill_outside(zones, national_mask)
    records = vectorize(filled, affine, grid_size)
    records = smooth_borders(records)
    records = clip_to_national(records, national)

    return records, national


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("LOADING COUNTIES")
    records, _ = build_zones()

    components = inspect_components(records)

    print_heading("OUTPUT")
    write_component_report(components)
    export_geojson(records, OUTPUT_PATH)
    create_plot(records, PLOT_PATH, f"Initial road numbering zones ({SELECTED_CANDIDATE})")

    print_heading("PROCESSING SUMMARY")
    print(f"Zones: {len(records)}")
    print(f"Components: {len(components):,}")
    print(f"Borders smoothed with {BORDER_SIMPLIFICATION_M} m coverage simplification")
    print("Coastline from post-reform-counties.geojson; coordinates rounded to 6 decimals")


if __name__ == "__main__":
    main()
