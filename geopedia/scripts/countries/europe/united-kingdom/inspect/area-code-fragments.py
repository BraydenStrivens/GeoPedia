"""
Inspect disconnected components of preliminary UK area code
polygons and identify potential fragment cleanup candidates.

Examines:
    - Component area and relative size
    - Distance from the largest same-code component
    - Shared boundaries with competing area codes
    - Contact with the national boundary
    - Supporting telephone observations and seed locations
    - OSM city containment

Inputs:
    data/intermediate/countries/united-kingdom/area-codes/
        preliminary-area-codes.geojson
        filtered-phone-points.geojson
        osm-settlements.geojson

Outputs:
    data/intermediate/countries/united-kingdom/area-codes/
        area-code-fragment-report.txt

Does not modify any input geometries.

Usage:
    python scripts/countries/europe/united-kingdom/inspect/area-code-fragments.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import importlib.util
import time

import numpy as np
import shapely

from shapely.geometry import shape
from shapely.ops import transform
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = (
    ROOT
    / "data/intermediate/countries/united-kingdom"
    / "area-codes"
)

INSPECTION_PATH = (
    Path(__file__).resolve().parent
    / "area-code-boundaries.py"
)

AREA_CODE_PATH = DATA_DIR / "preliminary-area-codes.geojson"

PHONE_PATH = DATA_DIR / "filtered-phone-points.geojson"

SETTLEMENT_PATH = DATA_DIR / "osm-settlements.geojson"

REPORT_PATH = DATA_DIR / "area-code-fragment-report.txt"

AREA_THRESHOLDS_KM2 = (
    0.01,
    0.05,
    0.1,
    0.5,
    1,
    5,
    10,
)

# Used only for diagnostic boundary matching.
# Does not modify the source geometries.
BOUNDARY_TOLERANCE_METRES = 0.1

MIN_ENCLOSURE_RATIO = 0.99

MAX_CANDIDATE_AREA_KM2 = 5


def load_inspection_module():
    """Load reusable projection and boundary functions."""

    spec = importlib.util.spec_from_file_location(
        "area_code_boundaries",
        INSPECTION_PATH,
    )

    if spec is None or spec.loader is None:
        raise RuntimeError(
            "Could not load boundary inspection module"
        )

    module = importlib.util.module_from_spec(spec)

    spec.loader.exec_module(module)

    return module


def polygon_parts(geometry):
    """Recursively extract polygon components."""

    if geometry.is_empty:
        return []

    if geometry.geom_type == "Polygon":
        return [geometry]

    if geometry.geom_type in (
        "MultiPolygon",
        "GeometryCollection",
    ):
        polygons = []

        for part in geometry.geoms:
            polygons.extend(polygon_parts(part))

        return polygons

    return []


def load_components(inspection):
    """Load projected area code polygon components."""

    features = inspection.read_features(
        AREA_CODE_PATH
    )

    components = []

    polygons_by_code = {}

    for feature in features:
        code = feature["properties"]["area_code"]

        geometry = shape(feature["geometry"])

        geometry = transform(
            inspection.TRANSFORMER.transform,
            geometry,
        )

        if not geometry.is_valid:
            geometry = shapely.make_valid(geometry)

        parts = polygon_parts(geometry)

        if not parts:
            raise ValueError(
                f"No polygon components for {code}"
            )

        parts.sort(
            key=lambda part: part.area,
            reverse=True,
        )

        total_area = sum(
            part.area
            for part in parts
        )

        polygons_by_code[code] = (
            shapely.union_all(parts)
        )

        largest = parts[0]

        for index, part in enumerate(parts):
            components.append({
                "id": f"{code}/{index + 1}",
                "code": code,
                "geometry": part,
                "is_largest": index == 0,
                "area_km2": part.area / 1_000_000,
                "relative_area": part.area / total_area,
                "distance_from_main_km": (
                    part.distance(largest) / 1000
                ),
            })

    return components, polygons_by_code


def load_phone_points(inspection, boundary):
    """Load retained telephone observations inside the UK."""

    features = inspection.read_features(
        PHONE_PATH
    )

    coordinates = inspection.project_points(
        features
    )

    points = shapely.points(coordinates)

    shapely.prepare(boundary)

    inside = shapely.covers(
        boundary,
        points,
    )

    indices = np.flatnonzero(inside)

    valid_features = [
        features[index]
        for index in indices
    ]

    valid_coordinates = coordinates[indices]

    valid_points = points[indices]

    codes = np.asarray([
        feature["properties"]["area_code"]
        for feature in valid_features
    ])

    return (
        valid_features,
        valid_coordinates,
        valid_points,
        codes,
        STRtree(valid_points),
    )


def load_city_points(inspection):
    """Load all OSM city observations."""

    features = [
        feature
        for feature in inspection.read_features(
            SETTLEMENT_PATH
        )
        if feature["properties"]["place"] == "city"
    ]

    coordinates = inspection.project_points(
        features
    )

    points = shapely.points(coordinates)

    return features, STRtree(points)


def inspect_phone_support(
    component,
    phone_coordinates,
    phone_codes,
    phone_tree,
):
    """Count telephone observations and unique seed locations."""

    geometry = component["geometry"]

    indices = phone_tree.query(
        geometry,
        predicate="covers",
    )

    # Allow a small diagnostic tolerance for differences
    # introduced by projection round trips.
    if len(indices) == 0:
        indices = phone_tree.query(
            geometry,
            predicate="dwithin",
            distance=BOUNDARY_TOLERANCE_METRES,
        )

    own_indices = indices[
        phone_codes[indices] == component["code"]
    ]

    other_indices = indices[
        phone_codes[indices] != component["code"]
    ]

    unique_seeds = np.unique(
        phone_coordinates[own_indices],
        axis=0,
    )

    component["phone_indices"] = own_indices

    component["phone_observations"] = len(
        own_indices
    )

    component["unique_seeds"] = len(
        unique_seeds
    )

    component["competing_observations"] = len(
        other_indices
    )


def inspect_city_support(
    component,
    cities,
    city_tree,
):
    """Identify OSM cities contained in a component."""

    indices = city_tree.query(
        component["geometry"],
        predicate="covers",
    )

    names = set()

    for index in indices:
        properties = cities[index]["properties"]

        names.add(
            properties.get("name:en")
            or properties["name"]
        )

    component["cities"] = sorted(names)


def inspect_boundary_contact(
    component,
    national_boundary_buffer,
    polygon_codes,
    polygon_geometries,
    polygon_tree,
):
    """Measure contact with national and competing boundaries."""

    geometry = component["geometry"]

    edge = geometry.boundary

    perimeter = edge.length

    if perimeter <= 0:
        raise ValueError(
            f"Invalid perimeter: {component['id']}"
        )

    tolerance = BOUNDARY_TOLERANCE_METRES

    coastal_contact = shapely.intersection(
        edge,
        national_boundary_buffer,
    ).length

    component["perimeter_metres"] = perimeter

    component["coastal_contact_metres"] = (
        coastal_contact
    )

    component["coastal_ratio"] = min(
        coastal_contact / perimeter,
        1.0,
    )

    neighbors = {}

    indices = polygon_tree.query(
        geometry,
        predicate="dwithin",
        distance=tolerance,
    )

    for index in indices:
        code = polygon_codes[index]

        if code == component["code"]:
            continue

        neighbor = polygon_geometries[index]

        shared_length = shapely.intersection(
            edge,
            neighbor.boundary.buffer(tolerance),
        ).length

        if shared_length > 0:
            neighbors[code] = shared_length

    neighbors = dict(
        sorted(
            neighbors.items(),
            key=lambda item: item[1],
            reverse=True,
        )
    )

    component["neighbors"] = neighbors

    if neighbors:
        dominant_code = next(iter(neighbors))

        dominant_length = neighbors[
            dominant_code
        ]

        component["dominant_neighbor"] = (
            dominant_code
        )

        component["enclosure_ratio"] = min(
            dominant_length / perimeter,
            1.0,
        )

    else:
        component["dominant_neighbor"] = None

        component["enclosure_ratio"] = 0.0


def is_enclosed(component):
    """Identify almost completely enclosed inland fragments."""

    return (
        not component["is_largest"]
        and component["dominant_neighbor"] is not None
        and component["enclosure_ratio"]
        >= MIN_ENCLOSURE_RATIO
        and component["coastal_contact_metres"]
        <= BOUNDARY_TOLERANCE_METRES
    )


def is_candidate(component):
    """Identify conservative cleanup candidates."""

    return (
        is_enclosed(component)
        and component["area_km2"]
        <= MAX_CANDIDATE_AREA_KM2
        and not component["cities"]
        and component["competing_observations"] == 0
    )


def write_component(
    file,
    component,
    phone_features,
    include_observations=False,
):
    """Write detailed component diagnostics."""

    print(
        f"  {component['id']} | "
        f"Area: {component['area_km2']:.6f} km2 | "
        f"Relative area: "
        f"{component['relative_area']:.4%}",
        file=file,
    )

    print(
        f"    Largest component: "
        f"{component['is_largest']} | "
        f"Distance from main: "
        f"{component['distance_from_main_km']:.3f} km",
        file=file,
    )

    print(
        f"    Observations: "
        f"{component['phone_observations']} | "
        f"Unique seeds: "
        f"{component['unique_seeds']} | "
        f"Competing observations: "
        f"{component['competing_observations']}",
        file=file,
    )

    print(
        f"    Dominant neighbor: "
        f"{component['dominant_neighbor']} | "
        f"Enclosure: "
        f"{component['enclosure_ratio']:.2%} | "
        f"Coastal contact: "
        f"{component['coastal_contact_metres']:.3f} m",
        file=file,
    )

    print(
        f"    Cities: "
        f"{component['cities'] or 'None'}",
        file=file,
    )

    if component["neighbors"]:
        summary = ", ".join(
            f"{code}: {length:.1f} m"
            for code, length
            in component["neighbors"].items()
        )

        print(
            f"    Neighbor boundaries: {summary}",
            file=file,
        )

    if include_observations:
        for index in component["phone_indices"][:10]:
            feature = phone_features[index]

            props = feature["properties"]

            lon, lat = feature["geometry"][
                "coordinates"
            ]

            print(
                f"      "
                f"{props.get('name', '(unnamed)')} | "
                f"{lon:.7f}, {lat:.7f} | "
                f"Agreement: "
                f"{props.get('agreement_10')} | "
                f"Distance ratio: "
                f"{props.get('distance_ratio')} | "
                f"Reason: "
                f"{props.get('filter_reason')}",
                file=file,
            )

    print(file=file)


def write_report(
    components,
    polygons_by_code,
    phone_features,
    elapsed,
):
    """Write fragment statistics and candidate details."""

    secondary = [
        component
        for component in components
        if not component["is_largest"]
    ]

    enclosed = [
        component
        for component in secondary
        if is_enclosed(component)
    ]

    candidates = [
        component
        for component in enclosed
        if is_candidate(component)
    ]

    with REPORT_PATH.open(
        "w",
        encoding="utf-8",
    ) as file:

        print(
            "UNITED KINGDOM AREA CODE FRAGMENT INSPECTION",
            file=file,
        )

        print("\nCOMPONENT SUMMARY", file=file)
        print("=" * 80, file=file)

        print(
            f"Area codes: {len(polygons_by_code):,}",
            file=file,
        )

        print(
            f"Total components: {len(components):,}",
            file=file,
        )

        print(
            f"Largest components: "
            f"{len(components) - len(secondary):,}",
            file=file,
        )

        print(
            f"Secondary components: {len(secondary):,}",
            file=file,
        )

        print(
            f"Secondary components touching national boundary: "
            f"{sum(c['coastal_contact_metres'] > BOUNDARY_TOLERANCE_METRES for c in secondary):,}",
            file=file,
        )

        print(
            f"Enclosed secondary components: "
            f"{len(enclosed):,}",
            file=file,
        )

        print(
            f"Potential cleanup candidates: "
            f"{len(candidates):,}",
            file=file,
        )

        print(
            f"Total candidate area: "
            f"{sum(c['area_km2'] for c in candidates):.6f} km2",
            file=file,
        )

        print("\nCOMPONENT AREA DISTRIBUTION", file=file)
        print("=" * 80, file=file)

        print(
            "Threshold\tAll\tSecondary\tEnclosed\t"
            "Candidates",
            file=file,
        )

        for threshold in AREA_THRESHOLDS_KM2:
            counts = [
                sum(
                    c["area_km2"] <= threshold
                    for c in group
                )
                for group in (
                    components,
                    secondary,
                    enclosed,
                    candidates,
                )
            ]

            print(
                f"{threshold:g} km2\t"
                + "\t".join(map(str, counts)),
                file=file,
            )

        print(
            "\nCANDIDATE SEED SUPPORT",
            file=file,
        )

        print("=" * 80, file=file)

        seed_counts = Counter(
            component["unique_seeds"]
            for component in candidates
        )

        for count, frequency in sorted(
            seed_counts.items()
        ):
            print(
                f"  {count} unique seeds: "
                f"{frequency:,} components",
                file=file,
            )

        print(
            "\nEXPERIMENTAL CLEANUP CONFIGURATIONS",
            file=file,
        )

        print("=" * 80, file=file)

        print(
            "Maximum area\tMaximum seeds\t"
            "Components\tAffected codes\t"
            "Transferred area (km2)",
            file=file,
        )

        for area_limit in AREA_THRESHOLDS_KM2:
            for seed_limit in (0, 1, 2, 3, 5):
                selected = [
                    component
                    for component in candidates
                    if (
                        component["area_km2"]
                        <= area_limit
                        and component["unique_seeds"]
                        <= seed_limit
                    )
                ]

                affected_codes = {
                    component["code"]
                    for component in selected
                }

                total_area = sum(
                    component["area_km2"]
                    for component in selected
                )

                print(
                    f"{area_limit:g}\t"
                    f"{seed_limit}\t"
                    f"{len(selected)}\t"
                    f"{len(affected_codes)}\t"
                    f"{total_area:.6f}",
                    file=file,
                )

        print(
            "\nMOST FRAGMENTED AREA CODES",
            file=file,
        )

        print("=" * 80, file=file)

        component_counts = Counter(
            component["code"]
            for component in components
        )

        candidate_counts = Counter(
            component["code"]
            for component in candidates
        )

        enclosed_counts = Counter(
            component["code"]
            for component in enclosed
        )

        for code, count in (
            component_counts.most_common(30)
        ):
            print(
                f"  {code}: "
                f"{count} components | "
                f"{enclosed_counts[code]} enclosed | "
                f"{candidate_counts[code]} candidates",
                file=file,
            )

        print(
            "\nSECONDARY COMPONENTS CONTAINING CITIES",
            file=file,
        )

        print("=" * 80, file=file)

        city_components = [
            component
            for component in secondary
            if component["cities"]
        ]

        if not city_components:
            print("  None", file=file)

        for component in city_components:
            write_component(
                file,
                component,
                phone_features,
            )

        print(
            "\nENCLOSED COMPONENTS EXCEEDING 5 KM2",
            file=file,
        )

        print("=" * 80, file=file)

        for component in sorted(
            enclosed,
            key=lambda c: c["area_km2"],
            reverse=True,
        ):
            if component["area_km2"] <= 5:
                continue

            write_component(
                file,
                component,
                phone_features,
                include_observations=True,
            )

        print(
            "\nDETAILED CLEANUP CANDIDATES",
            file=file,
        )

        print("=" * 80, file=file)

        for component in sorted(
            candidates,
            key=lambda c: (
                c["unique_seeds"],
                c["area_km2"],
                c["code"],
            ),
        ):
            write_component(
                file,
                component,
                phone_features,
                include_observations=True,
            )

        print(
            f"\nProcessing time: {elapsed:.2f} seconds",
            file=file,
        )

    return secondary, enclosed, candidates


def main():
    start_time = time.perf_counter()

    print(
        "UNITED KINGDOM AREA CODE FRAGMENT INSPECTION"
    )

    inspection = load_inspection_module()

    print("\nLoading national boundaries...")

    countries = inspection.load_boundaries()

    boundary = shapely.union_all(
        list(countries.values())
    )

    national_boundary = boundary.boundary

    print("\nLoading area code components...")

    (
        components,
        polygons_by_code,
    ) = load_components(inspection)

    print(
        f"  Area codes: {len(polygons_by_code):,}"
    )

    print(
        f"  Polygon components: {len(components):,}"
    )

    polygon_codes = sorted(polygons_by_code)

    polygon_geometries = [
        polygons_by_code[code]
        for code in polygon_codes
    ]

    polygon_tree = STRtree(
        polygon_geometries
    )

    print("\nLoading telephone observations...")

    (
        phone_features,
        phone_coordinates,
        phone_points,
        phone_codes,
        phone_tree,
    ) = load_phone_points(
        inspection,
        boundary,
    )

    print(
        f"  Inside-boundary observations: "
        f"{len(phone_features):,}"
    )

    print("\nLoading OSM cities...")

    cities, city_tree = load_city_points(
        inspection
    )

    print(f"  City observations: {len(cities):,}")

    print("\nInspecting polygon components...")

    # Cache the buffered national boundary instead of
    # recalculating it for every polygon component.
    national_boundary_buffer = (
        national_boundary.buffer(
            BOUNDARY_TOLERANCE_METRES
        )
    )

    for position, component in enumerate(
        components,
        start=1,
    ):
        inspect_phone_support(
            component,
            phone_coordinates,
            phone_codes,
            phone_tree,
        )

        inspect_city_support(
            component,
            cities,
            city_tree,
        )

        inspect_boundary_contact(
            component,
            national_boundary_buffer,
            polygon_codes,
            polygon_geometries,
            polygon_tree,
        )

        if (
            position % 100 == 0
            or position == len(components)
        ):
            print(
                f"  Inspected: "
                f"{position:,} / {len(components):,}"
            )

    elapsed = time.perf_counter() - start_time

    print("\nWriting fragment inspection report...")

    (
        secondary,
        enclosed,
        candidates,
    ) = write_report(
        components,
        polygons_by_code,
        phone_features,
        elapsed,
    )

    print("\n" + "=" * 65)

    print("FRAGMENT INSPECTION COMPLETE")

    print("=" * 65)

    print(
        f"  Area codes: {len(polygons_by_code):,}"
    )

    print(
        f"  Total components: {len(components):,}"
    )

    print(
        f"  Secondary components: {len(secondary):,}"
    )

    print(
        f"  Enclosed components: {len(enclosed):,}"
    )

    print(
        f"  Cleanup candidates: {len(candidates):,}"
    )

    print(
        f"  Candidate area: "
        f"{sum(c['area_km2'] for c in candidates):.6f} km2"
    )

    print(
        f"  Processing time: {elapsed:.2f} seconds"
    )

    print("\nReport:")

    print(f"  {REPORT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()