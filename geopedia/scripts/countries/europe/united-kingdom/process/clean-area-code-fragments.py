"""
Clean disconnected fragments from preliminary UK area code polygons.

General cleanup rules:
    - Small enclosed fragments:
        Area <= 1 km2 and <= 2 unique seeds.
    - Distant enclosed fragments:
        Area <= 5 km2, <= 2 unique seeds,
        and distance from main >= 10 km.
    - Extremely distant enclosed fragments:
        One unique seed and distance from main >= 30 km.

London exception:
    Reassign disconnected secondary components of 020
    to the neighboring area code with the longest
    shared boundary.

Protections:
    - Largest component of every area code.
    - Components containing OSM cities.
    - Coastal components, except for the London rule.
    - Components without a valid receiving neighbor.

Inputs:
    data/intermediate/countries/united-kingdom/area-codes/
        preliminary-area-codes.geojson
        filtered-phone-points.geojson
        osm-settlements.geojson

Outputs:
    data/intermediate/countries/united-kingdom/area-codes/
        cleaned-area-codes.geojson
        area-code-cleanup-report.txt

Usage:
    python scripts/countries/europe/united-kingdom/process/clean-area-code-fragments.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import importlib.util
import json
import time

import numpy as np
import shapely

from shapely.geometry import shape, mapping
from shapely.ops import transform
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = (
    ROOT
    / "data/intermediate/countries/united-kingdom"
    / "area-codes"
)

INSPECTION_PATH = (
    Path(__file__).resolve().parent.parent
    / "inspect"
    / "area-code-fragments.py"
)

INPUT_PATH = DATA_DIR / "preliminary-area-codes.geojson"

OUTPUT_PATH = DATA_DIR / "cleaned-area-codes.geojson"

REPORT_PATH = DATA_DIR / "area-code-cleanup-report.txt"

LONDON_CODE = "020"

EXPECTED_AREA_CODES = 607

EXPECTED_CITY_OBSERVATIONS = 88

EXPECTED_CITY_AREA_CODES = 66

AREA_TOLERANCE_KM2 = 0.000001

MIN_SHARED_BOUNDARY_METRES = 1.0


def load_fragment_module():
    """Load reusable fragment inspection functions."""

    spec = importlib.util.spec_from_file_location(
        "area_code_fragments",
        INSPECTION_PATH,
    )

    if spec is None or spec.loader is None:
        raise RuntimeError(
            "Could not load fragment inspection module"
        )

    module = importlib.util.module_from_spec(spec)

    spec.loader.exec_module(module)

    return module


def load_original_components(
    features,
    fragment_module,
    inspection,
):
    """
    Associate projected component IDs with original geometries.

    Geometry transfers are performed in the original coordinate
    system to avoid unnecessary projection round trips.
    """

    originals = {}

    for feature in features:
        code = feature["properties"]["area_code"]

        geometry = shape(feature["geometry"])

        parts = fragment_module.polygon_parts(
            geometry
        )

        projected_parts = [
            (
                part,
                transform(
                    inspection.TRANSFORMER.transform,
                    part,
                ),
            )
            for part in parts
        ]

        projected_parts.sort(
            key=lambda pair: pair[1].area,
            reverse=True,
        )

        for index, (original, projected) in enumerate(
            projected_parts,
            start=1,
        ):
            component_id = f"{code}/{index}"

            originals[component_id] = original

    return originals


def inspect_components(
    fragment_module,
    inspection,
    components,
    polygons_by_code,
    boundary,
):
    """Calculate all component cleanup diagnostics."""

    polygon_codes = sorted(polygons_by_code)

    polygon_geometries = [
        polygons_by_code[code]
        for code in polygon_codes
    ]

    polygon_tree = STRtree(
        polygon_geometries
    )

    (
        phone_features,
        phone_coordinates,
        phone_points,
        phone_codes,
        phone_tree,
    ) = fragment_module.load_phone_points(
        inspection,
        boundary,
    )

    cities, city_tree = (
        fragment_module.load_city_points(
            inspection
        )
    )

    tolerance = (
        fragment_module.BOUNDARY_TOLERANCE_METRES
    )

    national_boundary_buffer = (
        boundary.boundary.buffer(tolerance)
    )

    # Cache neighboring polygon boundaries.
    neighbor_boundary_buffers = [
        geometry.boundary.buffer(tolerance)
        for geometry in polygon_geometries
    ]

    for position, component in enumerate(
        components,
        start=1,
    ):
        fragment_module.inspect_phone_support(
            component,
            phone_coordinates,
            phone_codes,
            phone_tree,
        )

        fragment_module.inspect_city_support(
            component,
            cities,
            city_tree,
        )

        geometry = component["geometry"]

        edge = geometry.boundary

        perimeter = edge.length

        coastal_contact = shapely.intersection(
            edge,
            national_boundary_buffer,
        ).length

        component["perimeter_metres"] = perimeter

        component["coastal_contact_metres"] = (
            coastal_contact
        )

        component["coastal_ratio"] = (
            min(coastal_contact / perimeter, 1.0)
            if perimeter > 0
            else 0.0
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

            shared_length = shapely.intersection(
                edge,
                neighbor_boundary_buffers[index],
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

            component["dominant_neighbor"] = (
                dominant_code
            )

            component["enclosure_ratio"] = min(
                neighbors[dominant_code] / perimeter,
                1.0,
            )

        else:
            component["dominant_neighbor"] = None

            component["enclosure_ratio"] = 0.0

        if (
            position % 100 == 0
            or position == len(components)
        ):
            print(
                f"  Inspected: "
                f"{position:,} / {len(components):,}"
            )

    return (
        phone_features,
        phone_points,
        phone_codes,
        cities,
    )


def get_cleanup_reason(
    component,
    fragment_module,
):
    """Return the applicable cleanup rule, if any."""

    if component["is_largest"]:
        return None

    if component["cities"]:
        return None

    if component["competing_observations"] > 0:
        return None

    neighbor = component["dominant_neighbor"]

    if neighbor is None:
        return None

    shared_length = component["neighbors"][neighbor]

    if shared_length < MIN_SHARED_BOUNDARY_METRES:
        return None

    # London exception.
    if component["code"] == LONDON_CODE:
        return "london_secondary_component"

    # General rules require geographic enclosure
    # and no significant coastal contact.
    if not fragment_module.is_enclosed(component):
        return None

    area = component["area_km2"]

    seeds = component["unique_seeds"]

    distance = component["distance_from_main_km"]

    if area <= 1 and seeds <= 2:
        return "small_enclosed_fragment"

    if (
        area <= 5
        and seeds <= 2
        and distance >= 10
    ):
        return "distant_enclosed_fragment"

    if seeds == 1 and distance >= 30:
        return "extremely_distant_enclosed_fragment"

    return None


def select_transfers(
    components,
    fragment_module,
):
    """Select fragments for simultaneous reassignment."""

    transfers = {}

    for component in components:
        reason = get_cleanup_reason(
            component,
            fragment_module,
        )

        if reason is None:
            continue

        transfers[component["id"]] = {
            "component": component,
            "source_code": component["code"],
            "target_code": (
                component["dominant_neighbor"]
            ),
            "reason": reason,
        }

    return transfers


def resolve_transfer_targets(
    components,
    original_components,
    transfers,
):
    """
    Ensure transferred components attach to retained territory.

    Resolve receiving components rather than only receiving
    area codes. This prevents transfers into fragments that
    are themselves being reassigned.
    """

    geometries = [
        original_components[component["id"]]
        for component in components
    ]

    tree = STRtree(geometries)

    receiver_ids = {}

    skipped = {}

    for component_id, transfer in transfers.items():
        geometry = original_components[component_id]

        target_code = transfer["target_code"]

        best_id = None

        best_length = 0.0

        indices = tree.query(
            geometry,
            predicate="intersects",
        )

        for index in indices:
            neighbor = components[index]

            if neighbor["code"] != target_code:
                continue

            neighbor_id = neighbor["id"]

            shared_length = shapely.intersection(
                geometry.boundary,
                geometries[index].boundary,
            ).length

            if shared_length > best_length:
                best_length = shared_length

                best_id = neighbor_id

        if best_id is None:
            skipped[component_id] = (
                "no_exact_shared_boundary"
            )

            continue

        receiver_ids[component_id] = best_id

    resolved = {}

    for component_id, transfer in transfers.items():
        if component_id in skipped:
            continue

        visited = {component_id}

        current = receiver_ids[component_id]

        while current in transfers:
            if current in skipped:
                # This receiving component is retained.
                break

            if current in visited:
                skipped[component_id] = (
                    "circular_transfer"
                )

                break

            visited.add(current)

            current = receiver_ids[current]

        if component_id in skipped:
            continue

        final_code = current.split("/")[0]

        if final_code == transfer["source_code"]:
            skipped[component_id] = (
                "resolved_to_original_code"
            )

            continue

        if final_code == LONDON_CODE:
            skipped[component_id] = (
                "resolved_to_london"
            )

            continue

        resolved[component_id] = {
            **transfer,
            "target_code": final_code,
        }

    # Conservatively cancel transfers whose receiving
    # component will not ultimately remain with the
    # resolved target code.
    changed = True

    while changed:
        changed = False

        for component_id, transfer in list(
            resolved.items()
        ):
            receiver_id = receiver_ids[component_id]

            if receiver_id in resolved:
                receiver_code = resolved[
                    receiver_id
                ]["target_code"]

            else:
                receiver_code = receiver_id.split("/")[0]

            if receiver_code != transfer["target_code"]:
                skipped[component_id] = (
                    "receiving_component_changed"
                )

                del resolved[component_id]

                changed = True

    return resolved, skipped


def apply_transfers(
    features,
    components,
    original_components,
    transfers,
):
    """Dissolve original components by their final area code."""

    parts_by_code = defaultdict(list)

    for component in components:
        component_id = component["id"]

        if component_id in transfers:
            target_code = transfers[
                component_id
            ]["target_code"]

        else:
            target_code = component["code"]

        parts_by_code[target_code].append(
            original_components[component_id]
        )

    cleaned_features = []

    for feature in features:
        code = feature["properties"]["area_code"]

        parts = parts_by_code[code]

        if not parts:
            raise RuntimeError(
                f"Area code lost all geometry: {code}"
            )

        geometry = shapely.union_all(parts)

        if geometry.is_empty:
            raise RuntimeError(
                f"Empty cleaned geometry: {code}"
            )

        if not geometry.is_valid:
            raise RuntimeError(
                f"Invalid cleaned geometry: {code}"
            )

        if geometry.geom_type not in (
            "Polygon",
            "MultiPolygon",
        ):
            raise RuntimeError(
                f"Unexpected geometry for {code}: "
                f"{geometry.geom_type}"
            )

        cleaned_features.append({
            **feature,
            "geometry": mapping(geometry),
        })

    return cleaned_features


def project_geometries(
    features,
    inspection,
):
    """Project feature geometries for metric validation."""

    return [
        transform(
            inspection.TRANSFORMER.transform,
            shape(feature["geometry"]),
        )
        for feature in features
    ]


def validate_geometry(
    original_features,
    cleaned_features,
    inspection,
    fragment_module,
):
    """Validate coverage, overlaps and component counts."""

    original_codes = {
        feature["properties"]["area_code"]
        for feature in original_features
    }

    cleaned_codes = {
        feature["properties"]["area_code"]
        for feature in cleaned_features
    }

    if original_codes != cleaned_codes:
        raise RuntimeError(
            "Area code set changed during cleanup"
        )

    if len(cleaned_codes) != EXPECTED_AREA_CODES:
        raise RuntimeError(
            f"Expected {EXPECTED_AREA_CODES} area codes"
        )

    original_geometries = project_geometries(
        original_features,
        inspection,
    )

    cleaned_geometries = project_geometries(
        cleaned_features,
        inspection,
    )

    if not all(
        geometry.is_valid
        for geometry in cleaned_geometries
    ):
        raise RuntimeError(
            "Invalid projected cleaned geometry"
        )

    original_union = shapely.union_all(
        original_geometries
    )

    cleaned_union = shapely.union_all(
        cleaned_geometries
    )

    missing_area = shapely.difference(
        original_union,
        cleaned_union,
    ).area / 1_000_000

    outside_area = shapely.difference(
        cleaned_union,
        original_union,
    ).area / 1_000_000

    original_overlap = max(
        0.0,
        (
            sum(
                geometry.area
                for geometry in original_geometries
            )
            - original_union.area
        ) / 1_000_000,
    )

    cleaned_overlap = max(
        0.0,
        (
            sum(
                geometry.area
                for geometry in cleaned_geometries
            )
            - cleaned_union.area
        ) / 1_000_000,
    )

    if missing_area > AREA_TOLERANCE_KM2:
        raise RuntimeError(
            f"Cleanup introduced missing area: "
            f"{missing_area:.10f} km2"
        )

    if outside_area > AREA_TOLERANCE_KM2:
        raise RuntimeError(
            f"Cleanup introduced outside area: "
            f"{outside_area:.10f} km2"
        )

    if (
        cleaned_overlap
        > original_overlap + AREA_TOLERANCE_KM2
    ):
        raise RuntimeError(
            f"Cleanup introduced overlapping area: "
            f"{cleaned_overlap:.10f} km2"
        )

    original_count = sum(
        len(fragment_module.polygon_parts(geometry))
        for geometry in original_geometries
    )

    cleaned_count = sum(
        len(fragment_module.polygon_parts(geometry))
        for geometry in cleaned_geometries
    )

    statistics = {
        "area_codes": len(cleaned_codes),
        "original_components": original_count,
        "cleaned_components": cleaned_count,
        "removed_components": (
            original_count - cleaned_count
        ),
        "original_area_km2": (
            original_union.area / 1_000_000
        ),
        "cleaned_area_km2": (
            cleaned_union.area / 1_000_000
        ),
        "coverage_percentage": (
            cleaned_union.area
            / original_union.area
            * 100
        ),
        "missing_area_km2": missing_area,
        "outside_area_km2": outside_area,
        "original_overlap_km2": original_overlap,
        "cleaned_overlap_km2": cleaned_overlap,
    }

    return (
        statistics,
        original_geometries,
        cleaned_geometries,
    )


def get_point_assignments(
    points,
    geometries,
    codes,
):
    """Return the covering area code set for each point."""

    tree = STRtree(geometries)

    matches = tree.query(
        points,
        predicate="covered_by",
    )

    assignments = [
        set()
        for _ in range(len(points))
    ]

    for point_index, polygon_index in zip(
        matches[0],
        matches[1],
    ):
        assignments[point_index].add(
            codes[polygon_index]
        )

    return assignments


def validate_cities(
    cities,
    original_geometries,
    cleaned_geometries,
    codes,
    inspection,
):
    """Ensure every city retains its original assignment."""

    points = shapely.points(
        inspection.project_points(cities)
    )

    original_assignments = get_point_assignments(
        points,
        original_geometries,
        codes,
    )

    cleaned_assignments = get_point_assignments(
        points,
        cleaned_geometries,
        codes,
    )

    changes = []

    for index, (before, after) in enumerate(
        zip(
            original_assignments,
            cleaned_assignments,
        )
    ):
        if before != after:
            changes.append({
                "city": cities[index]["properties"]["name"],
                "before": sorted(before),
                "after": sorted(after),
            })

    if changes:
        raise RuntimeError(
            f"City assignments changed: {changes}"
        )

    if len(cities) != EXPECTED_CITY_OBSERVATIONS:
        raise RuntimeError(
            f"Unexpected city observation count: "
            f"{len(cities)}"
        )

    if any(
        len(assignment) != 1
        for assignment in cleaned_assignments
    ):
        raise RuntimeError(
            "Unmatched or ambiguous city assignments"
        )

    city_codes = set().union(
        *cleaned_assignments
    )

    if len(city_codes) != EXPECTED_CITY_AREA_CODES:
        raise RuntimeError(
            f"Unexpected city area code count: "
            f"{len(city_codes)}"
        )

    return {
        "city_observations": len(cities),
        "city_area_codes": len(city_codes),
        "changed_city_assignments": len(changes),
    }


def validate_phone_observations(
    phone_points,
    phone_codes,
    original_geometries,
    cleaned_geometries,
    codes,
    transfers,
):
    """Account for every intentionally reassigned observation."""

    original_assignments = get_point_assignments(
        phone_points,
        original_geometries,
        codes,
    )

    cleaned_assignments = get_point_assignments(
        phone_points,
        cleaned_geometries,
        codes,
    )

    expected_changes = {}

    for transfer in transfers.values():
        component = transfer["component"]

        target_code = transfer["target_code"]

        for index in component["phone_indices"]:
            expected_changes[int(index)] = target_code

    original_mismatches = 0

    cleaned_mismatches = 0

    intentional_changes = 0

    unexpected_changes = []

    for index, code in enumerate(phone_codes):
        before = original_assignments[index]

        after = cleaned_assignments[index]

        if code not in before:
            original_mismatches += 1

        if code not in after:
            cleaned_mismatches += 1

        if index in expected_changes:
            expected_code = expected_changes[index]

            if (
                code in before
                and code not in after
                and expected_code in after
            ):
                intentional_changes += 1

            else:
                unexpected_changes.append(index)

        elif before != after:
            unexpected_changes.append(index)

    if unexpected_changes:
        raise RuntimeError(
            f"Unexpected telephone assignment changes: "
            f"{len(unexpected_changes):,}. "
            f"First indices: {unexpected_changes[:20]}"
        )

    return {
        "telephone_observations": len(phone_points),
        "original_mismatches": original_mismatches,
        "cleaned_mismatches": cleaned_mismatches,
        "intentionally_reassigned_observations": (
            intentional_changes
        ),
        "unexpected_assignment_changes": (
            len(unexpected_changes)
        ),
    }


def write_report(
    components,
    transfers,
    skipped,
    cleaned_features,
    geometry_statistics,
    city_statistics,
    phone_statistics,
    fragment_module,
    elapsed,
):
    """Write a complete audit of the cleanup operation."""

    rule_counts = Counter(
        transfer["reason"]
        for transfer in transfers.values()
    )

    rule_areas = defaultdict(float)

    for transfer in transfers.values():
        rule_areas[transfer["reason"]] += (
            transfer["component"]["area_km2"]
        )

    london_before = sum(
        component["code"] == LONDON_CODE
        for component in components
    )

    london_feature = next(
        feature
        for feature in cleaned_features
        if feature["properties"]["area_code"]
        == LONDON_CODE
    )

    london_after = len(
        fragment_module.polygon_parts(
            shape(london_feature["geometry"])
        )
    )

    with REPORT_PATH.open(
        "w",
        encoding="utf-8",
    ) as file:
        print(
            "UNITED KINGDOM AREA CODE FRAGMENT CLEANUP",
            file=file,
        )

        print("\nCLEANUP SUMMARY", file=file)
        print("=" * 80, file=file)

        print(
            f"Transferred fragments: "
            f"{len(transfers):,}",
            file=file,
        )

        print(
            f"Skipped transfers: {len(skipped):,}",
            file=file,
        )

        print(
            f"Transferred area: "
            f"{sum(rule_areas.values()):.8f} km2",
            file=file,
        )

        print("\nCLEANUP RULES", file=file)
        print("=" * 80, file=file)

        for reason, count in rule_counts.items():
            print(
                f"  {reason}: {count:,} fragments | "
                f"{rule_areas[reason]:.8f} km2",
                file=file,
            )

        print("\nLONDON EXCEPTION", file=file)
        print("=" * 80, file=file)

        print(
            f"Original components: {london_before}",
            file=file,
        )

        print(
            f"Remaining components: {london_after}",
            file=file,
        )

        print(
            f"Reassigned components: "
            f"{rule_counts['london_secondary_component']}",
            file=file,
        )

        print(
            "\nREMAINING LONDON SECONDARY COMPONENTS",
            file=file,
        )

        remaining_london = [
            component
            for component in components
            if (
                component["code"] == LONDON_CODE
                and not component["is_largest"]
                and component["id"] not in transfers
            )
        ]

        if not remaining_london:
            print("  None", file=file)

        for component in remaining_london:
            print(
                f"  {component['id']} | "
                f"Area: {component['area_km2']:.8f} km2 | "
                f"Seeds: {component['unique_seeds']} | "
                f"Neighbor: {component['dominant_neighbor']} | "
                f"Cities: {component['cities']} | "
                f"Coastal contact: "
                f"{component['coastal_contact_metres']:.3f} m | "
                f"Skip reason: "
                f"{skipped.get(component['id'], 'protected')}",
                file=file,
            )

        for heading, statistics in (
            (
                "GEOMETRY VALIDATION",
                geometry_statistics,
            ),
            (
                "CITY VALIDATION",
                city_statistics,
            ),
            (
                "TELEPHONE OBSERVATION VALIDATION",
                phone_statistics,
            ),
        ):
            print(f"\n{heading}", file=file)

            print("=" * 80, file=file)

            for key, value in statistics.items():
                if isinstance(value, float):
                    formatted = f"{value:.10f}"

                else:
                    formatted = f"{value:,}"

                print(
                    f"  {key}: {formatted}",
                    file=file,
                )

        print("\nSKIPPED TRANSFERS", file=file)
        print("=" * 80, file=file)

        if not skipped:
            print("  None", file=file)

        for component_id, reason in sorted(
            skipped.items()
        ):
            print(
                f"  {component_id}: {reason}",
                file=file,
            )

        print("\nDETAILED TRANSFERS", file=file)
        print("=" * 80, file=file)

        for component_id, transfer in sorted(
            transfers.items(),
            key=lambda item: (
                item[1]["source_code"],
                -item[1]["component"]["area_km2"],
            ),
        ):
            component = transfer["component"]

            print(
                f"  {component_id} -> "
                f"{transfer['target_code']} | "
                f"Area: {component['area_km2']:.8f} km2 | "
                f"Seeds: {component['unique_seeds']} | "
                f"Observations: "
                f"{component['phone_observations']} | "
                f"Distance: "
                f"{component['distance_from_main_km']:.3f} km | "
                f"Enclosure: "
                f"{component['enclosure_ratio']:.2%} | "
                f"Rule: {transfer['reason']}",
                file=file,
            )

        print(
            f"\nProcessing time: {elapsed:.2f} seconds",
            file=file,
        )

    return london_before, london_after


def main():
    start_time = time.perf_counter()

    print(
        "UNITED KINGDOM AREA CODE FRAGMENT CLEANUP"
    )

    fragment_module = load_fragment_module()

    inspection = (
        fragment_module.load_inspection_module()
    )

    print("\nLoading national boundaries...")

    countries = inspection.load_boundaries()

    boundary = shapely.union_all(
        list(countries.values())
    )

    print("\nLoading preliminary area code polygons...")

    with INPUT_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        collection = json.load(file)

    features = collection["features"]

    (
        components,
        polygons_by_code,
    ) = fragment_module.load_components(
        inspection
    )

    original_components = load_original_components(
        features,
        fragment_module,
        inspection,
    )

    if set(original_components) != {
        component["id"]
        for component in components
    }:
        raise RuntimeError(
            "Original and projected component IDs differ"
        )

    # Verify that original component IDs correspond to
    # the exact projected components being inspected.
    for component in components:
        projected = transform(
            inspection.TRANSFORMER.transform,
            original_components[component["id"]],
        )

        if not projected.equals(component["geometry"]):
            raise RuntimeError(
                f"Component geometry mismatch: "
                f"{component['id']}"
            )

    print(f"  Area codes: {len(features):,}")

    print(
        f"  Polygon components: {len(components):,}"
    )

    print("\nInspecting polygon components...")

    (
        phone_features,
        phone_points,
        phone_codes,
        cities,
    ) = inspect_components(
        fragment_module,
        inspection,
        components,
        polygons_by_code,
        boundary,
    )

    print("\nSelecting cleanup candidates...")

    selected = select_transfers(
        components,
        fragment_module,
    )

    print(
        f"  Selected fragments: {len(selected):,}"
    )

    print("\nResolving receiving components...")

    transfers, skipped = resolve_transfer_targets(
        components,
        original_components,
        selected,
    )

    print(
        f"  Approved transfers: {len(transfers):,}"
    )

    print(
        f"  Skipped transfers: {len(skipped):,}"
    )

    rule_counts = Counter(
        transfer["reason"]
        for transfer in transfers.values()
    )

    for reason, count in rule_counts.items():
        print(f"  {reason}: {count:,}")

    print("\nReassigning and dissolving fragments...")

    cleaned_features = apply_transfers(
        features,
        components,
        original_components,
        transfers,
    )

    print("\nValidating cleaned geometry...")

    (
        geometry_statistics,
        original_geometries,
        cleaned_geometries,
    ) = validate_geometry(
        features,
        cleaned_features,
        inspection,
        fragment_module,
    )

    codes = [
        feature["properties"]["area_code"]
        for feature in features
    ]

    print("\nValidating city assignments...")

    city_statistics = validate_cities(
        cities,
        original_geometries,
        cleaned_geometries,
        codes,
        inspection,
    )

    print("\nValidating telephone observations...")

    phone_statistics = validate_phone_observations(
        phone_points,
        phone_codes,
        original_geometries,
        cleaned_geometries,
        codes,
        transfers,
    )

    print("\nWriting cleaned GeoJSON...")

    output_collection = {
        **collection,
        "features": cleaned_features,
    }

    temporary_path = OUTPUT_PATH.with_suffix(
        ".geojson.tmp"
    )

    with temporary_path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            output_collection,
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    temporary_path.replace(OUTPUT_PATH)

    elapsed = time.perf_counter() - start_time

    print("\nWriting cleanup report...")

    london_before, london_after = write_report(
        components,
        transfers,
        skipped,
        cleaned_features,
        geometry_statistics,
        city_statistics,
        phone_statistics,
        fragment_module,
        elapsed,
    )

    transferred_area = sum(
        transfer["component"]["area_km2"]
        for transfer in transfers.values()
    )

    print("\n" + "=" * 65)

    print("FRAGMENT CLEANUP COMPLETE")

    print("=" * 65)

    print(
        f"  Area codes: "
        f"{geometry_statistics['area_codes']:,}"
    )

    print(
        f"  Original components: "
        f"{geometry_statistics['original_components']:,}"
    )

    print(
        f"  Remaining components: "
        f"{geometry_statistics['cleaned_components']:,}"
    )

    print(
        f"  Removed components: "
        f"{geometry_statistics['removed_components']:,}"
    )

    print(
        f"  Transferred fragments: {len(transfers):,}"
    )

    print(
        f"  Transferred area: "
        f"{transferred_area:.8f} km2"
    )

    print(
        f"  London components: "
        f"{london_before} -> {london_after}"
    )

    print(
        f"  City area codes: "
        f"{city_statistics['city_area_codes']:,}"
    )

    print(
        f"  Changed city assignments: "
        f"{city_statistics['changed_city_assignments']:,}"
    )

    print(
        f"  Coverage: "
        f"{geometry_statistics['coverage_percentage']:.8f}%"
    )

    print(
        f"  Missing area: "
        f"{geometry_statistics['missing_area_km2']:.8f} km2"
    )

    print(
        f"  Outside area: "
        f"{geometry_statistics['outside_area_km2']:.8f} km2"
    )

    print(
        f"  Overlapping area: "
        f"{geometry_statistics['cleaned_overlap_km2']:.8f} km2"
    )

    print(
        f"  Intentionally reassigned observations: "
        f"{phone_statistics['intentionally_reassigned_observations']:,}"
    )

    print(
        f"  Unexpected assignment changes: "
        f"{phone_statistics['unexpected_assignment_changes']:,}"
    )

    print(
        f"  GeoJSON size: "
        f"{OUTPUT_PATH.stat().st_size / 1_000_000:.2f} MB"
    )

    print(
        f"  Processing time: {elapsed:.2f} seconds"
    )

    print("\nOutput files:")

    print(f"  {OUTPUT_PATH.relative_to(ROOT)}")

    print(f"  {REPORT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()