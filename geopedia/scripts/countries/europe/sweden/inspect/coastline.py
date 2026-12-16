"""
Inspect the OpenStreetMap land polygons as a coastline for Sweden's districts.

ADM3: Districts (distrikt), Lantmäteriet

Lantmäteriet's districts extend into the sea up to the territorial border.
This script clips them to the OSM land polygons and reports:
- the land polygons read around Sweden
- how much of each district is land, and districts left with little or none
- island (polygon component) counts by area, to plan simplification

Does not modify or export any geometries.
"""

import sqlite3
import sys
import time

from collections import Counter
from pathlib import Path

import numpy as np
import shapefile
import shapely

from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/sweden"

DISTRICTS_PATH = RAW_DIR / "lantmateriet/distrikt.gpkg"

LAND_PATH = (
    RAW_DIR
    / "osm/land-polygons-split-4326/land_polygons.shp"
)

PROJECTED_CRS = "EPSG:3035"

LAND_TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    PROJECTED_CRS,
    always_xy=True,
)

DISTRICT_TRANSFORMER = Transformer.from_crs(
    "EPSG:3006",
    PROJECTED_CRS,
    always_xy=True,
)

DISTRICT_TO_WGS84 = Transformer.from_crs(
    "EPSG:3006",
    "EPSG:4326",
    always_xy=True,
)

# Margin around the district bounds when reading land polygons, in degrees.
BBOX_MARGIN = 0.1

LAND_SHARE_THRESHOLDS = (50, 25, 10, 5, 1)

# Component area bins in m², for planning which islands to keep.
COMPONENT_AREA_BINS = (
    100,
    1_000,
    10_000,
    100_000,
    1_000_000,
)

MAX_SAMPLES = 25

GPKG_ENVELOPE_SIZES = {
    0: 0,
    1: 32,
    2: 48,
    3: 48,
    4: 64,
}


def parse_gpkg_geometry(blob):
    envelope = (blob[3] >> 1) & 0b111

    return shapely.from_wkb(
        blob[8 + GPKG_ENVELOPE_SIZES[envelope]:]
    )


def polygon_parts(geometry):
    if geometry.is_empty:
        return []

    if geometry.geom_type == "Polygon":
        return [geometry]

    if geometry.geom_type in ("MultiPolygon", "GeometryCollection"):
        return [
            polygon
            for part in geometry.geoms
            for polygon in polygon_parts(part)
        ]

    return []


def load_districts():
    connection = sqlite3.connect(
        f"file:{DISTRICTS_PATH.as_posix()}?mode=ro",
        uri=True,
    )

    try:
        rows = connection.execute(
            "SELECT distriktskod, distriktsnamn, SHAPE FROM distrikt"
        ).fetchall()

    finally:
        connection.close()

    districts = []

    for code, name, blob in rows:
        geometry = parse_gpkg_geometry(blob)

        districts.append({
            "id": str(code),
            "name": name,
            "native_geometry": geometry,
            "geometry": transform(
                DISTRICT_TRANSFORMER.transform,
                geometry,
            ),
        })

    return districts


def district_bbox(districts):
    west, south, east, north = shapely.total_bounds([
        district["native_geometry"]
        for district in districts
    ])

    lon_west, lat_south = DISTRICT_TO_WGS84.transform(west, south)
    lon_east, lat_north = DISTRICT_TO_WGS84.transform(east, north)

    # SWEREF 99 TM is not aligned with longitude, so also project the
    # other two corners and take the outer bounds.
    lon_nw, lat_nw = DISTRICT_TO_WGS84.transform(west, north)
    lon_se, lat_se = DISTRICT_TO_WGS84.transform(east, south)

    return (
        min(lon_west, lon_nw) - BBOX_MARGIN,
        min(lat_south, lat_se) - BBOX_MARGIN,
        max(lon_east, lon_se) + BBOX_MARGIN,
        max(lat_north, lat_nw) + BBOX_MARGIN,
    )


def load_land(bbox):
    west, south, east, north = bbox

    reader = shapefile.Reader(str(LAND_PATH))

    try:
        total = len(reader)

        pieces = []

        for land_shape in reader.iterShapes(bbox=bbox):
            shape_west, shape_south, shape_east, shape_north = land_shape.bbox

            if (
                shape_east < west
                or shape_west > east
                or shape_north < south
                or shape_south > north
            ):
                continue

            pieces.append(
                transform(
                    LAND_TRANSFORMER.transform,
                    shape(land_shape.__geo_interface__),
                )
            )

    finally:
        reader.close()

    return total, pieces


def inspect_land(total, pieces, bbox):
    print("\n" + "=" * 70)
    print("OSM LAND POLYGONS")
    print("=" * 70)

    print(f"File: {LAND_PATH}")
    print(f"Total features: {total:,}")

    print(
        f"Read bbox: {bbox[0]:.3f}, {bbox[1]:.3f}, "
        f"{bbox[2]:.3f}, {bbox[3]:.3f}"
    )

    print(f"Pieces in bbox: {len(pieces):,}")

    types = Counter(piece.geom_type for piece in pieces)
    invalid = sum(not piece.is_valid for piece in pieces)

    print(f"Geometry types: {dict(types)}")
    print(f"Invalid pieces: {invalid:,}")

    print(
        f"Coordinates: "
        f"{int(shapely.get_num_coordinates(pieces).sum()):,}"
    )


def clip_districts(districts, pieces):
    tree = STRtree(pieces)

    for district in districts:
        geometry = district["geometry"]

        candidates = [
            pieces[int(index)]
            for index in tree.query(geometry, predicate="intersects")
        ]

        if not candidates:
            district["land"] = shapely.Polygon()
            continue

        # The split land polygons overlap slightly, so union the clipped
        # pieces rather than adding them up.
        district["land"] = shapely.union_all([
            shapely.intersection(geometry, candidate)
            for candidate in candidates
        ])


def inspect_land_shares(districts):
    print("\n" + "=" * 70)
    print("DISTRICT LAND SHARE")
    print("=" * 70)

    shares = []
    empty = []

    for district in districts:
        land = district["land"]

        share = land.area / district["geometry"].area * 100

        shares.append((district["name"], district["id"], share, land.area))

        if land.is_empty or land.area <= 0:
            empty.append(district["name"])

    values = np.array([share for _, _, share, _ in shares])

    total_area = sum(district["geometry"].area for district in districts)
    land_area = sum(district["land"].area for district in districts)

    print(f"Districts: {len(districts):,}")
    print(f"District area: {total_area / 1_000_000:,.3f} km²")
    print(f"Land area: {land_area / 1_000_000:,.3f} km²")

    print(
        f"Sea area removed: {(total_area - land_area) / 1_000_000:,.3f} km² "
        f"({(total_area - land_area) / total_area * 100:.3f}%)"
    )

    print(f"\nDistricts with no land: {len(empty):,}")

    for name in empty:
        print(f"  No land: {name}")

    print(f"Districts fully on land (≥ 99.99%): {int(np.sum(values >= 99.99)):,}")

    print("\nLand share thresholds:")

    for threshold in LAND_SHARE_THRESHOLDS:
        print(f"  Below {threshold}%: {int(np.sum(values < threshold)):,}")

    print("\nLowest land shares (name, code, share, land area):")

    for name, code, share, area in sorted(
        shares,
        key=lambda item: item[2],
    )[:MAX_SAMPLES]:
        print(f"  {name} ({code}): {share:.3f}%, {area / 1_000_000:,.3f} km²")

    print("\nSmallest land areas:")

    for name, code, share, area in sorted(
        shares,
        key=lambda item: item[3],
    )[:MAX_SAMPLES]:
        print(f"  {name} ({code}): {area / 1_000_000:,.4f} km² ({share:.3f}%)")

    return {
        "empty": len(empty),
        "land_area": land_area,
        "sea_area": total_area - land_area,
    }


def inspect_components(districts):
    print("\n" + "=" * 70)
    print("LAND COMPONENTS")
    print("=" * 70)

    components = []
    largest_parts = []

    for district in districts:
        parts = polygon_parts(district["land"])

        if not parts:
            continue

        areas = sorted((part.area for part in parts), reverse=True)

        components.extend(
            (area, int(shapely.get_num_coordinates(part)))
            for area, part in zip(
                (part.area for part in parts),
                parts,
            )
        )

        largest_parts.append((district["name"], district["id"], areas[0], len(parts)))

    areas = np.array([area for area, _ in components])
    coordinates = np.array([count for _, count in components])

    print(f"Components: {len(components):,}")
    print(f"Coordinates: {int(coordinates.sum()):,}")

    print("\nComponents by area (count, coordinates, share of land area):")

    lower = 0

    for upper in (*COMPONENT_AREA_BINS, float("inf")):
        mask = (areas >= lower) & (areas < upper)

        label = (
            f"≥ {lower:,} m²"
            if upper == float("inf")
            else f"{lower:,} – {upper:,} m²"
        )

        print(
            f"  {label}: {int(mask.sum()):,} components, "
            f"{int(coordinates[mask].sum()):,} coordinates, "
            f"{areas[mask].sum() / areas.sum() * 100:.5f}%"
        )

        lower = upper

    print("\nIf components below a threshold were dropped:")

    for threshold in COMPONENT_AREA_BINS:
        mask = areas < threshold

        print(
            f"  < {threshold:,} m²: drop {int(mask.sum()):,} components, "
            f"{int(coordinates[mask].sum()):,} coordinates, "
            f"{areas[mask].sum() / 1_000_000:,.3f} km²"
        )

    print("\nDistricts with the smallest largest part (name, code, area, parts):")

    for name, code, area, count in sorted(
        largest_parts,
        key=lambda item: item[2],
    )[:MAX_SAMPLES]:
        print(f"  {name} ({code}): {area / 1_000_000:,.4f} km², {count:,} parts")

    print("\nDistricts with the most parts:")

    for name, code, area, count in sorted(
        largest_parts,
        key=lambda item: item[3],
        reverse=True,
    )[:15]:
        print(f"  {name} ({code}): {count:,} parts")

    return {
        "components": len(components),
        "coordinates": int(coordinates.sum()),
    }


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    start = time.perf_counter()

    print("=" * 70)
    print("SWEDEN COASTLINE INSPECTION")
    print("=" * 70)

    print(f"Projected CRS: {PROJECTED_CRS}")

    print("\nLoading districts...")

    districts = load_districts()

    bbox = district_bbox(districts)

    print("Loading land polygons...")

    total, pieces = load_land(bbox)

    inspect_land(total, pieces, bbox)

    print("\nClipping districts to land...")

    clip_start = time.perf_counter()

    clip_districts(districts, pieces)

    print(f"Clipping time: {time.perf_counter() - clip_start:.2f} seconds")

    share_results = inspect_land_shares(districts)

    component_results = inspect_components(districts)

    print("\n" + "=" * 70)
    print("INSPECTION SUMMARY")
    print("=" * 70)

    print(f"Districts: {len(districts):,}")
    print(f"Districts with no land: {share_results['empty']:,}")
    print(f"Land area: {share_results['land_area'] / 1_000_000:,.3f} km²")
    print(f"Sea area removed: {share_results['sea_area'] / 1_000_000:,.3f} km²")
    print(f"Land components: {component_results['components']:,}")
    print(f"Land coordinates: {component_results['coordinates']:,}")

    print(f"\nTotal inspection time: {time.perf_counter() - start:.2f} seconds")
    print("Inspection complete.")


if __name__ == "__main__":
    main()
