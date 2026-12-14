"""
Clean Norway's road numbering zones and write the production GeoJSON.

Rebuilds the smoothed, clipped zones from the vectorize step, then
reassigns components that are not the largest part of their zone and
share a border with another zone when either:

    - they are smaller than MAX_FRAGMENT_KM2 (fringe bits where a smoothed
      border crosses a fjord or island edge), or
    - they contain one of the REASSIGNED_LOCATIONS (larger artefacts).

Each reassigned component goes to the neighbouring zone it shares the
longest border with. Islands that only touch the sea, and the larger
fjord-separated parts of a zone, are kept.

Inputs:
    process/vectorize-road-numbering-zones.py (and its inputs)

Outputs:
    data/intermediate/countries/norway/road-numbering/
        cleaned-road-numbering-zones.png

    public/data/countries/norway/geojson/
        road-numbering-zones.geojson

Usage:
    python scripts/countries/europe/norway/process/clean-road-numbering-zones.py
"""

import importlib.util
import sys
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import Point
from shapely.ops import unary_union


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/norway/road-numbering"

PLOT_PATH = DATA_DIR / "cleaned-road-numbering-zones.png"
OUTPUT_PATH = ROOT / "public/data/countries/norway/geojson/road-numbering-zones.geojson"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


vectorization = load_module(
    "vectorize_road_numbering_zones",
    Path(__file__).parent / "vectorize-road-numbering-zones.py",
)

ZONES = vectorization.ZONES

MAX_FRAGMENT_KM2 = 25

# (zone, latitude, longitude, description)
REASSIGNED_LOCATIONS = [
    ("3", 62.4119, 9.2308, "3- pocket around Oppdal, far from the 3- region"),
    ("2", 58.9435, 11.6006, "2- piece at the southern tip of Østfold"),
]

EXPECTED_REASSIGNMENTS = 45

TO_METRIC = Transformer.from_crs("EPSG:4326", "EPSG:3035", always_xy=True)


def print_heading(title):
    vectorization.print_heading(title)


def locate_reassigned(components):
    """Find the component containing each REASSIGNED_LOCATIONS point."""
    selected = set()

    for zone, lat, lon, description in REASSIGNED_LOCATIONS:
        point = Point(*TO_METRIC.transform(lon, lat))

        matches = [
            index
            for index, component in enumerate(components)
            if component["zone"] == zone and component["geometry"].contains(point)
        ]

        if len(matches) != 1:
            raise ValueError(f"Expected one zone {zone} component at ({lat}, {lon}), found {len(matches)}")

        component = components[matches[0]]

        if component["largest"] or not component["borders_km"]:
            raise ValueError(f"Located component is not a bordering fragment: {description}")

        print(f"Zone {zone}: {component['area_km2']:,.1f} km² | {description}")
        selected.add(matches[0])

    return selected


def choose_reassignments(components):
    print_heading("CHOOSING REASSIGNMENTS")

    located = locate_reassigned(components)
    reassignments = []

    for index, component in enumerate(components):
        if component["largest"] or not component["borders_km"]:
            continue

        if index not in located and component["area_km2"] >= MAX_FRAGMENT_KM2:
            continue

        target = max(component["borders_km"].items(), key=lambda item: item[1])[0]
        reassignments.append((component, target))

    moved_km2 = sum(component["area_km2"] for component, _ in reassignments)

    print()
    print(f"Reassignments: {len(reassignments)} ({moved_km2:,.1f} km²)")

    if len(reassignments) != EXPECTED_REASSIGNMENTS:
        raise ValueError(
            f"Expected {EXPECTED_REASSIGNMENTS} reassignments, found {len(reassignments)}"
        )

    return reassignments


def apply_reassignments(records, components, reassignments):
    print_heading("APPLYING REASSIGNMENTS")

    moved = {id(component) for component, _ in reassignments}
    additions = {zone: [] for zone in ZONES}

    for component, target in reassignments:
        additions[target].append(component["geometry"])

    cleaned = []

    for record in records:
        zone = record["zone"]
        kept = [
            component["geometry"]
            for component in components
            if component["zone"] == zone and id(component) not in moved
        ]

        geometry = vectorization.polygonal(unary_union(kept + additions[zone]))
        cleaned.append({"zone": zone, "geometry": geometry})

        change = (geometry.area - record["geometry"].area) / 1e6
        print(f"Zone {zone}: {change:+,.1f} km²")

    return cleaned


def validate(records, national):
    print_heading("VALIDATION")

    if [record["zone"] for record in records] != ZONES:
        raise ValueError("Unexpected zones")

    for record in records:
        geometry = record["geometry"]

        if geometry.is_empty or not geometry.is_valid or geometry.area <= 0:
            raise ValueError(f"Invalid geometry for zone {record['zone']}")

    covered = unary_union([record["geometry"] for record in records])
    total = sum(record["geometry"].area for record in records)

    uncovered_km2 = national.difference(covered).area / 1e6
    overlap_km2 = (total - covered.area) / 1e6

    print(f"Uncovered area: {uncovered_km2:.6f} km²")
    print(f"Overlap area:   {overlap_km2:.6f} km²")

    if uncovered_km2 > 0.01 or overlap_km2 > 0.01:
        raise ValueError("Cleaned zones do not cover Norway exactly")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("LOADING COUNTIES")
    records, national = vectorization.build_zones()

    components = vectorization.inspect_components(records)
    reassignments = choose_reassignments(components)
    cleaned = apply_reassignments(records, components, reassignments)

    validate(cleaned, national)
    remaining = vectorization.inspect_components(cleaned)

    print_heading("OUTPUT")
    vectorization.export_geojson(cleaned, OUTPUT_PATH)
    vectorization.create_plot(cleaned, PLOT_PATH, "Cleaned road numbering zones")

    print_heading("PROCESSING SUMMARY")
    print(f"Zones: {len(cleaned)}")
    print(f"Reassigned components: {len(reassignments)}")
    print(f"Remaining components: {len(remaining):,}")
    print("Geometry: raster zones smoothed with "
          f"{vectorization.BORDER_SIMPLIFICATION_M} m coverage simplification, "
          "clipped to the post-reform coastline, rounded to 6 decimals")


if __name__ == "__main__":
    main()
