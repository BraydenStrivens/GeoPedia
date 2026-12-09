"""
Inspect disconnected components of the preliminary Great Britain
road numbering zones.

Identifies inland fragments, coastal fragments, and geographic
islands, and measures road support and neighboring zone boundaries.

Inputs:
    data/intermediate/countries/united-kingdom/roads/
        preliminary-road-numbering-zones-5000m.geojson
        osm-numbered-roads.geojson

    data/raw/countries/united-kingdom/geoportal/
        Countries_December_2025_Boundaries_UK_BUC_-918771479078180128.geojson

Output:
    data/intermediate/countries/united-kingdom/roads/
        road-numbering-fragment-report.txt

Usage:
    python scripts/countries/europe/united-kingdom/inspect/road-numbering-fragments.py
"""

import json
import time
from collections import Counter, defaultdict
from pathlib import Path

import ijson
import shapely
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

ROADS_DIR = (
    ROOT
    / "data/intermediate/countries/united-kingdom/roads"
)

ZONES_PATH = (
    ROADS_DIR
    / "preliminary-road-numbering-zones-5000m.geojson"
)

ROADS_PATH = (
    ROADS_DIR
    / "osm-numbered-roads.geojson"
)

BOUNDARIES_PATH = (
    ROOT
    / "data/raw/countries/united-kingdom/geoportal"
    / "Countries_December_2025_Boundaries_UK_BUC_-918771479078180128.geojson"
)

REPORT_PATH = (
    ROADS_DIR
    / "road-numbering-fragment-report.txt"
)

COUNTRY_IDS = {
    "E92000001",
    "S92000003",
    "W92000004",
}

ZONES = tuple("123456789")

PRINCIPAL_REFS = {
    f"A{zone}"
    for zone in ZONES
}

BOUNDARY_TOLERANCE = 0.1
MIN_SHARED_BOUNDARY = 1.0

FORWARD_TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
)

INVERSE_TRANSFORMER = Transformer.from_crs(
    "EPSG:3035",
    "EPSG:4326",
    always_xy=True,
)


def project_geometry(geometry):
    """Project WGS84 geometry into metric coordinates."""
    return transform(
        FORWARD_TRANSFORMER.transform,
        geometry,
    )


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


def load_boundary():
    """Load and dissolve the Great Britain boundary."""
    with BOUNDARIES_PATH.open("r", encoding="utf-8") as file:
        collection = json.load(file)

    geometries = []
    found_ids = set()

    for feature in collection["features"]:
        country_id = feature["properties"]["CTRY25CD"]

        if country_id not in COUNTRY_IDS:
            continue

        geometry = project_geometry(
            shape(feature["geometry"])
        )

        geometries.append(
            shapely.make_valid(geometry)
        )

        found_ids.add(country_id)

    if found_ids != COUNTRY_IDS:
        raise ValueError(
            "Missing constituent country boundaries"
        )

    boundary = shapely.union_all(geometries)

    if not boundary.is_valid:
        raise ValueError(
            "Invalid Great Britain boundary"
        )

    return boundary


def load_zones():
    """Load the preliminary road numbering zone geometries."""
    with ZONES_PATH.open("r", encoding="utf-8") as file:
        collection = json.load(file)

    geometries = {}

    for feature in collection["features"]:
        zone = feature["properties"]["zone"]

        if zone not in ZONES:
            raise ValueError(
                f"Unexpected zone: {zone}"
            )

        if zone in geometries:
            raise ValueError(
                f"Duplicate zone: {zone}"
            )

        geometry = project_geometry(
            shape(feature["geometry"])
        )

        if not geometry.is_valid:
            raise ValueError(
                f"Invalid geometry for zone {zone}"
            )

        geometries[zone] = geometry

    if set(geometries) != set(ZONES):
        raise ValueError(
            "Expected exactly nine numbering zones"
        )

    return geometries


def build_components(geometries, boundary):
    """
    Separate numbering zones into individual components and
    classify each component geographically.
    """
    landmasses = sorted(
        iter_polygons(boundary),
        key=lambda polygon: polygon.area,
        reverse=True,
    )

    mainland = landmasses[0]

    mainland_buffer = mainland.buffer(
        BOUNDARY_TOLERANCE
    )

    coastline_buffer = boundary.boundary.buffer(
        BOUNDARY_TOLERANCE
    )

    shapely.prepare(mainland_buffer)
    shapely.prepare(coastline_buffer)

    components = []

    for zone in ZONES:
        polygons = sorted(
            iter_polygons(geometries[zone]),
            key=lambda polygon: polygon.area,
            reverse=True,
        )

        for index, polygon in enumerate(polygons, start=1):
            area = polygon.area

            mainland_area = (
                polygon.intersection(mainland).area
                if mainland_buffer.intersects(polygon)
                else 0
            )

            mainland_fraction = (
                mainland_area / area
                if area > 0
                else 0
            )

            coastal_length = (
                polygon.boundary
                .intersection(coastline_buffer)
                .length
            )

            perimeter = polygon.length

            coastal_fraction = (
                coastal_length / perimeter
                if perimeter > 0
                else 0
            )

            if index == 1:
                category = "main"

            elif mainland_fraction < 0.5:
                category = "island"

            elif coastal_length >= MIN_SHARED_BOUNDARY:
                category = "coastal"

            else:
                category = "inland"

            point = polygon.representative_point()

            longitude, latitude = (
                INVERSE_TRANSFORMER.transform(
                    point.x,
                    point.y,
                )
            )

            components.append({
                "id": f"{zone}/{index}",
                "zone": zone,
                "index": index,
                "geometry": polygon,
                "category": category,
                "area_km2": area / 1_000_000,
                "longitude": longitude,
                "latitude": latitude,
                "coastal_length": coastal_length,
                "coastal_fraction": coastal_fraction,
                "mainland_fraction": mainland_fraction,
                "neighbors": {},
                "road_lengths": Counter(),
                "non_principal_lengths": Counter(),
                "a_road_lengths": Counter(),
                "b_road_lengths": Counter(),
                "road_refs": defaultdict(Counter),
            })

    return components


def inspect_neighbors(components, geometries):
    """Measure shared boundaries with other numbering zones."""
    zone_boundaries = {
        zone: geometry.boundary
        for zone, geometry in geometries.items()
    }

    buffered_boundaries = {
        zone: geometry.buffer(BOUNDARY_TOLERANCE)
        for zone, geometry in zone_boundaries.items()
    }

    for component in components:
        if component["category"] not in {
            "inland",
            "coastal",
        }:
            continue

        perimeter = component["geometry"].boundary

        for zone in ZONES:
            if zone == component["zone"]:
                continue

            shared_length = (
                perimeter
                .intersection(buffered_boundaries[zone])
                .length
            )

            if shared_length < MIN_SHARED_BOUNDARY:
                continue

            component["neighbors"][zone] = shared_length


def inspect_roads(components, boundary):
    """
    Measure numbered road lengths within each polygon component.

    Uses a spatial index to avoid intersecting every road with
    every component.
    """
    component_geometries = [
        component["geometry"]
        for component in components
    ]

    tree = STRtree(component_geometries)

    shapely.prepare(boundary)

    total_features = 0
    retained_features = 0

    total_road_lengths = Counter()
    total_non_principal_lengths = Counter()

    assigned_length = 0.0

    for geometry in component_geometries:
        shapely.prepare(geometry)

    print("Inspecting road support...")

    with ROADS_PATH.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            total_features += 1

            if total_features % 50_000 == 0:
                print(
                    f"Processed {total_features:,} features..."
                )

            properties = feature["properties"]

            zone = properties["zone"]
            ref = properties["ref"]
            road_class = properties["road_class"]

            is_principal = ref in PRINCIPAL_REFS

            geometry = project_geometry(
                shape(feature["geometry"])
            )

            if not boundary.intersects(geometry):
                continue

            if not boundary.covers(geometry):
                geometry = geometry.intersection(boundary)

            if geometry.is_empty or geometry.length <= 0:
                continue

            retained_features += 1

            total_road_lengths[zone] += geometry.length

            if not is_principal:
                total_non_principal_lengths[zone] += (
                    geometry.length
                )

            candidate_indices = tree.query(
                geometry,
                predicate="intersects",
            )

            for component_index in candidate_indices:
                component = components[component_index]

                polygon = component["geometry"]

                if polygon.covers(geometry):
                    length = geometry.length

                else:
                    length = (
                        geometry.intersection(polygon).length
                    )

                if length <= 0:
                    continue

                assigned_length += length

                component["road_lengths"][zone] += length

                component["road_refs"][zone][ref] += length

                if road_class == "A":
                    component["a_road_lengths"][zone] += (
                        length
                    )

                else:
                    component["b_road_lengths"][zone] += (
                        length
                    )

                if not is_principal:
                    component["non_principal_lengths"][zone] += (
                        length
                    )

    return {
        "total_features": total_features,
        "retained_features": retained_features,
        "total_road_lengths": total_road_lengths,
        "total_non_principal_lengths": (
            total_non_principal_lengths
        ),
        "assigned_length": assigned_length,
    }


def percentage(value, total):
    """Calculate a percentage safely."""
    if total <= 0:
        return 0.0

    return value / total * 100


def get_dominant_zone(lengths):
    """Return the zone with the greatest road support."""
    if not lengths:
        return None

    return max(
        lengths,
        key=lengths.get,
    )


def get_longest_boundary_neighbor(component):
    """Return the neighboring zone sharing the longest boundary."""
    neighbors = component["neighbors"]

    if not neighbors:
        return None

    return max(
        neighbors,
        key=neighbors.get,
    )


def write_agreement_report(
    write,
    components,
    road_statistics,
):
    """Report length-based road classification agreement."""
    matching_lengths = Counter()
    matching_non_principal = Counter()

    for component in components:
        zone = component["zone"]

        matching_lengths[zone] += (
            component["road_lengths"][zone]
        )

        matching_non_principal[zone] += (
            component["non_principal_lengths"][zone]
        )

    total_lengths = (
        road_statistics["total_road_lengths"]
    )

    total_non_principal = (
        road_statistics["total_non_principal_lengths"]
    )

    write("\nROAD CLASSIFICATION AGREEMENT")
    write("=" * 78)

    write(
        f"{'Zone':<8}"
        f"{'Total km':>15}"
        f"{'Matching km':>15}"
        f"{'All roads':>15}"
        f"{'Non-principal':>17}"
    )

    for zone in ZONES:
        total = total_lengths[zone]
        matching = matching_lengths[zone]

        agreement = percentage(
            matching,
            total,
        )

        non_principal_agreement = percentage(
            matching_non_principal[zone],
            total_non_principal[zone],
        )

        write(
            f"{zone:<8}"
            f"{total / 1000:>15,.2f}"
            f"{matching / 1000:>15,.2f}"
            f"{agreement:>14.2f}%"
            f"{non_principal_agreement:>16.2f}%"
        )

    overall_agreement = percentage(
        sum(matching_lengths.values()),
        sum(total_lengths.values()),
    )

    overall_non_principal = percentage(
        sum(matching_non_principal.values()),
        sum(total_non_principal.values()),
    )

    write()

    write(
        f"Overall agreement: "
        f"{overall_agreement:.4f}%"
    )

    write(
        f"Non-principal agreement: "
        f"{overall_non_principal:.4f}%"
    )

    total_length = sum(total_lengths.values())

    assigned_length = road_statistics["assigned_length"]

    write(
        f"Total clipped road length: "
        f"{total_length / 1000:,.6f} km"
    )

    write(
        f"Assigned road length:      "
        f"{assigned_length / 1000:,.6f} km"
    )

    write(
        f"Assignment difference:    "
        f"{(assigned_length - total_length) / 1000:,.6f} km"
    )


def write_component_report(write, component):
    """Report detailed geographic and road support statistics."""
    zone = component["zone"]

    road_lengths = component["road_lengths"]

    non_principal = component["non_principal_lengths"]

    total_length = sum(road_lengths.values())

    total_non_principal = sum(non_principal.values())

    own_length = road_lengths[zone]

    own_non_principal = non_principal[zone]

    dominant_zone = get_dominant_zone(
        non_principal
    )

    boundary_neighbor = get_longest_boundary_neighbor(
        component
    )

    write(
        f"\nComponent {component['id']}"
    )

    write("-" * 78)

    write(
        f"Category:                "
        f"{component['category']}"
    )

    write(
        f"Area:                    "
        f"{component['area_km2']:,.6f} km²"
    )

    write(
        f"Location:                "
        f"{component['latitude']:.6f}, "
        f"{component['longitude']:.6f}"
    )

    write(
        f"Mainland fraction:       "
        f"{component['mainland_fraction'] * 100:.4f}%"
    )

    write(
        f"Coastal contact:         "
        f"{component['coastal_length'] / 1000:,.4f} km"
    )

    write(
        f"Coastal perimeter:       "
        f"{component['coastal_fraction'] * 100:.4f}%"
    )

    write(
        f"Total road length:       "
        f"{total_length / 1000:,.4f} km"
    )

    write(
        f"Own-zone road support:   "
        f"{percentage(own_length, total_length):.2f}%"
    )

    write(
        f"Non-principal support:   "
        f"{percentage(own_non_principal, total_non_principal):.2f}%"
    )

    write(
        f"Dominant road zone:      "
        f"{dominant_zone or 'None'}"
    )

    write(
        f"Longest-boundary zone:   "
        f"{boundary_neighbor or 'None'}"
    )

    write("\nNeighboring zones:")

    neighbors = sorted(
        component["neighbors"].items(),
        key=lambda item: item[1],
        reverse=True,
    )

    if not neighbors:
        write("  None")

    for neighbor, length in neighbors:
        write(
            f"  Zone {neighbor}: "
            f"{length / 1000:,.4f} km"
        )

    write("\nRoad support by zone:")

    if not road_lengths:
        write("  No numbered roads")

    for road_zone, length in road_lengths.most_common():
        write(
            f"  Zone {road_zone}: "
            f"{length / 1000:,.4f} km "
            f"({percentage(length, total_length):.2f}%)"
        )

        write(
            f"    A roads: "
            f"{component['a_road_lengths'][road_zone] / 1000:,.4f} km"
        )

        write(
            f"    B roads: "
            f"{component['b_road_lengths'][road_zone] / 1000:,.4f} km"
        )

        write(
            f"    Non-principal: "
            f"{non_principal[road_zone] / 1000:,.4f} km"
        )

        refs = component["road_refs"][road_zone]

        for ref, ref_length in refs.most_common(5):
            write(
                f"      {ref}: "
                f"{ref_length / 1000:,.4f} km"
            )


def write_reassignment_preview(write, components):
    """
    Estimate the consequences of transferring inland fragments
    to their longest-boundary neighboring zones.

    No geometries are modified.
    """
    write("\nINLAND REASSIGNMENT PREVIEW")
    write("=" * 78)

    write(
        f"{'Component':<12}"
        f"{'Area km²':>12}"
        f"{'Target':>10}"
        f"{'Road change km':>18}"
        f"{'Non-principal':>18}"
    )

    candidates = sorted(
        (
            component
            for component in components
            if component["category"] == "inland"
        ),
        key=lambda component: component["area_km2"],
        reverse=True,
    )

    total_area = 0.0
    total_change = 0.0
    total_non_principal_change = 0.0

    for component in candidates:
        source = component["zone"]

        target = get_longest_boundary_neighbor(
            component
        )

        if target is None:
            continue

        road_lengths = component["road_lengths"]

        non_principal = component["non_principal_lengths"]

        change = (
            road_lengths[target]
            - road_lengths[source]
        ) / 1000

        non_principal_change = (
            non_principal[target]
            - non_principal[source]
        ) / 1000

        area = component["area_km2"]

        total_area += area
        total_change += change

        total_non_principal_change += (
            non_principal_change
        )

        write(
            f"{component['id']:<12}"
            f"{area:>12,.4f}"
            f"{target:>10}"
            f"{change:>+18,.4f}"
            f"{non_principal_change:>+18,.4f}"
        )

    write()

    write(
        f"Total candidate area: "
        f"{total_area:,.4f} km²"
    )

    write(
        f"Matching road length change: "
        f"{total_change:+,.4f} km"
    )

    write(
        f"Non-principal length change: "
        f"{total_non_principal_change:+,.4f} km"
    )

    write(
        "\nPreview assumes independent transfers. "
        "Receiving components may themselves be fragments."
    )

    write(
        "No transfers have been performed."
    )


def write_report(
    components,
    boundary,
    road_statistics,
    elapsed,
):
    """Write the complete fragment inspection report."""
    with REPORT_PATH.open("w", encoding="utf-8") as file:

        def write(line=""):
            file.write(line + "\n")

        write("GREAT BRITAIN ROAD NUMBERING FRAGMENT INSPECTION")
        write("=" * 78)

        write(
            f"Source: {ZONES_PATH.relative_to(ROOT)}"
        )

        write(
            f"Boundary area: "
            f"{boundary.area / 1_000_000:,.6f} km²"
        )

        write(
            f"Total road features: "
            f"{road_statistics['total_features']:,}"
        )

        write(
            f"Retained road features: "
            f"{road_statistics['retained_features']:,}"
        )

        write("\nCOMPONENT SUMMARY")
        write("=" * 78)

        write(
            f"{'Zone':<8}"
            f"{'Total':>10}"
            f"{'Main':>10}"
            f"{'Island':>10}"
            f"{'Coastal':>10}"
            f"{'Inland':>10}"
        )

        for zone in ZONES:
            zone_components = [
                component
                for component in components
                if component["zone"] == zone
            ]

            counts = Counter(
                component["category"]
                for component in zone_components
            )

            write(
                f"{zone:<8}"
                f"{len(zone_components):>10,}"
                f"{counts['main']:>10,}"
                f"{counts['island']:>10,}"
                f"{counts['coastal']:>10,}"
                f"{counts['inland']:>10,}"
            )

        write("\nCOMPONENT CATEGORY TOTALS")
        write("=" * 78)

        for category in (
            "main",
            "island",
            "coastal",
            "inland",
        ):
            matching = [
                component
                for component in components
                if component["category"] == category
            ]

            area = sum(
                component["area_km2"]
                for component in matching
            )

            write(
                f"{category:<12}"
                f"{len(matching):>8,} components"
                f"{area:>18,.6f} km²"
            )

        write_agreement_report(
            write,
            components,
            road_statistics,
        )

        write_reassignment_preview(
            write,
            components,
        )

        write("\nDETAILED INLAND FRAGMENTS")
        write("=" * 78)

        inland_components = sorted(
            (
                component
                for component in components
                if component["category"] == "inland"
            ),
            key=lambda component: component["area_km2"],
            reverse=True,
        )

        for component in inland_components:
            write_component_report(
                write,
                component,
            )

        write("\nDETAILED COASTAL FRAGMENTS")
        write("=" * 78)

        coastal_components = sorted(
            (
                component
                for component in components
                if component["category"] == "coastal"
            ),
            key=lambda component: component["area_km2"],
            reverse=True,
        )

        for component in coastal_components:
            write_component_report(
                write,
                component,
            )

        write("\nELAPSED TIME")
        write("=" * 78)

        write(f"{elapsed:,.2f} seconds")


def main():
    start_time = time.perf_counter()

    print("Inspecting Great Britain road numbering fragments")
    print(f"Input: {ZONES_PATH.relative_to(ROOT)}")
    print()

    boundary = load_boundary()
    geometries = load_zones()

    components = build_components(
        geometries,
        boundary,
    )

    category_counts = Counter(
        component["category"]
        for component in components
    )

    print("COMPONENT CLASSIFICATION")
    print("=" * 70)

    print(f"Total components: {len(components):,}")
    print(f"Main components:  {category_counts['main']:,}")
    print(f"Islands:          {category_counts['island']:,}")
    print(f"Coastal fragments:{category_counts['coastal']:>6,}")
    print(f"Inland fragments: {category_counts['inland']:,}")
    print()

    print("Inspecting neighboring zone boundaries...")

    inspect_neighbors(
        components,
        geometries,
    )

    road_statistics = inspect_roads(
        components,
        boundary,
    )

    elapsed = time.perf_counter() - start_time

    write_report(
        components,
        boundary,
        road_statistics,
        elapsed,
    )

    print("\nOUTPUT")
    print("=" * 70)

    print(REPORT_PATH.relative_to(ROOT))

    print(f"\nElapsed time: {elapsed:,.2f} seconds")


if __name__ == "__main__":
    main()