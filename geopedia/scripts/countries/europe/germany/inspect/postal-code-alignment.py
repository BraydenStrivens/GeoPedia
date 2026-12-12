"""
Inspect Germany's postal code alignment and topology.

Inspects:
    - Individual geometry repairs
    - Duplicate postal code geometries
    - National geographic coverage
    - Federal state alignment
    - Shared-edge topology
    - Precision grid experiments

All repairs are performed in memory.
No production or intermediate datasets are written.
"""

import json
import re

from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter

import ijson
import numpy as np
import shapely

from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform
from shapely.strtree import STRtree
from shapely.validation import explain_validity


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/raw/countries/germany"
    / "postleitzahlen.geojson"
)

STATES_PATH = (
    ROOT
    / "public/data/countries/germany/geojson"
    / "states.geojson"
)

EXPECTED_RAW_COUNT = 8176
EXPECTED_UNIQUE_COUNT = 8175

PRECISION_GRIDS = (
    0.01,
    0.1,
    0.5,
    1,
    5,
    10,
)

TO_METRES = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
)


def print_section(title):
    print(f"\n{'=' * 70}")
    print(title)
    print("=" * 70)


def polygonal_parts(geometry):
    if geometry.is_empty:
        return []

    if geometry.geom_type == "Polygon":
        return [geometry]

    if geometry.geom_type in (
        "MultiPolygon",
        "GeometryCollection",
    ):
        parts = []

        for component in geometry.geoms:
            parts.extend(
                polygonal_parts(component)
            )

        return parts

    return []


def repair_geometry(geometry):
    if geometry.is_valid:
        return geometry

    repaired = shapely.make_valid(geometry)

    parts = polygonal_parts(repaired)

    if not parts:
        raise RuntimeError(
            "Geometry repair produced no polygonal area."
        )

    repaired = shapely.union_all(parts)

    if (
        repaired.is_empty
        or not repaired.is_valid
        or repaired.geom_type not in (
            "Polygon",
            "MultiPolygon",
        )
    ):
        raise RuntimeError(
            "Individual geometry repair failed."
        )

    return repaired


def load_postal_codes():
    print_section("LOAD AND REPAIR INDIVIDUAL GEOMETRIES")

    groups = defaultdict(list)

    raw_count = 0
    repaired_count = 0
    projected_repair_count = 0

    with INPUT_PATH.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            raw_count += 1

            code = feature["properties"]["postcode"]

            if (
                not isinstance(code, str)
                or not re.fullmatch(r"[0-9]{5}", code)
            ):
                raise RuntimeError(
                    f"Invalid postal code: {code!r}"
                )

            geometry = shape(
                feature["geometry"]
            )

            if geometry.is_empty:
                raise RuntimeError(
                    f"Empty source geometry: {code}"
                )

            if not geometry.is_valid:
                repaired_count += 1

                reason = explain_validity(geometry)

                original_area = geometry.area

                original_coordinates = (
                    shapely.get_num_coordinates(geometry)
                )

                repaired = repair_geometry(geometry)

                repaired_coordinates = (
                    shapely.get_num_coordinates(repaired)
                )

                print(f"\nPostal code: {code}")
                print(f"  Reason: {reason}")

                print(
                    f"  Geometry type: "
                    f"{geometry.geom_type} -> "
                    f"{repaired.geom_type}"
                )

                print(
                    f"  Coordinates: "
                    f"{original_coordinates:,} -> "
                    f"{repaired_coordinates:,}"
                )

                if original_area > 0:
                    area_change = (
                        (repaired.area - original_area)
                        / original_area
                        * 100
                    )

                    print(
                        f"  Diagnostic planar area change: "
                        f"{area_change:+.8f}%"
                    )

                geometry = repaired

            projected = transform(
                TO_METRES.transform,
                geometry,
            )

            if not projected.is_valid:
                projected_repair_count += 1

                print(
                    f"Additional repair after projection: "
                    f"{code}"
                )

                projected = repair_geometry(projected)

            groups[code].append(projected)

    print(f"\nRaw features: {raw_count:,}")
    print(f"Unique postal codes: {len(groups):,}")

    print(
        f"Repaired source geometries: "
        f"{repaired_count:,}"
    )

    print(
        f"Additional projected repairs: "
        f"{projected_repair_count:,}"
    )

    if raw_count != EXPECTED_RAW_COUNT:
        raise RuntimeError(
            "Unexpected raw feature count."
        )

    if len(groups) != EXPECTED_UNIQUE_COUNT:
        raise RuntimeError(
            "Unexpected unique postal code count."
        )

    return groups


def dissolve_duplicates(groups):
    print_section("DUPLICATE POSTAL CODES")

    codes = []
    geometries = []

    duplicate_count = 0

    for code, parts in sorted(groups.items()):
        if len(parts) == 1:
            geometry = parts[0]

        else:
            duplicate_count += 1

            print(f"\nPostal code: {code}")
            print(f"  Features: {len(parts)}")

            for index, part in enumerate(
                parts,
                start=1,
            ):
                print(
                    f"  Component {index}: "
                    f"{part.area / 1_000_000:.8f} km2"
                )

            summed_area = sum(
                part.area for part in parts
            )

            geometry = shapely.union_all(parts)

            print(
                f"  Dissolved area: "
                f"{geometry.area / 1_000_000:.8f} km2"
            )

            print(
                f"  Excess area before dissolve: "
                f"{summed_area - geometry.area:,.6f} m2"
            )

            print(
                f"  Dissolved geometry type: "
                f"{geometry.geom_type}"
            )

            print(
                f"  Valid dissolved geometry: "
                f"{geometry.is_valid}"
            )

        if (
            geometry.is_empty
            or not geometry.is_valid
            or geometry.geom_type not in (
                "Polygon",
                "MultiPolygon",
            )
        ):
            raise RuntimeError(
                f"Invalid dissolved geometry: {code}"
            )

        codes.append(code)
        geometries.append(geometry)

    print(f"\nDuplicate postal codes: {duplicate_count}")
    print(f"Dissolved features: {len(codes):,}")

    return codes, np.asarray(
        geometries,
        dtype=object,
    )


def load_states():
    with STATES_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        data = json.load(file)

    names = []
    geometries = []

    for feature in data["features"]:
        names.append(
            feature["properties"]["name"]
        )

        geometry = transform(
            TO_METRES.transform,
            shape(feature["geometry"]),
        )

        geometries.append(
            repair_geometry(geometry)
        )

    return names, np.asarray(
        geometries,
        dtype=object,
    )


def inspect_topology(codes, geometries):
    print_section("SHARED-EDGE TOPOLOGY")

    valid = bool(
        shapely.coverage_is_valid(geometries)
    )

    invalid_edges = shapely.coverage_invalid_edges(
        geometries
    )

    invalid_indices = np.flatnonzero(
        ~shapely.is_empty(invalid_edges)
    )

    lengths = shapely.length(invalid_edges)

    print(f"Valid coverage: {valid}")

    print(
        f"Features with invalid edges: "
        f"{len(invalid_indices):,}"
    )

    print(
        f"Invalid edge length: "
        f"{lengths.sum():,.3f} m"
    )

    print(
        f"Coordinates: "
        f"{shapely.get_num_coordinates(geometries).sum():,}"
    )

    if len(invalid_indices):
        print("\nLargest invalid edge lengths:")

        ranked = sorted(
            invalid_indices,
            key=lambda index: lengths[index],
            reverse=True,
        )

        for index in ranked[:20]:
            print(
                f"  {codes[index]}: "
                f"{lengths[index]:,.3f} m"
            )


def inspect_national_coverage(
    geometries,
    state_geometries,
):
    print_section("NATIONAL GEOGRAPHIC COVERAGE")

    start = perf_counter()

    national_union = shapely.union_all(
        state_geometries
    )

    print("Building postal code union...")

    postal_union = shapely.union_all(
        geometries
    )

    national_area = national_union.area
    postal_area = postal_union.area

    covered_area = shapely.intersection(
        national_union,
        postal_union,
    ).area

    uncovered_area = shapely.difference(
        national_union,
        postal_union,
    ).area

    outside_area = shapely.difference(
        postal_union,
        national_union,
    ).area

    summed_area = shapely.area(
        geometries
    ).sum()

    overlap_excess = summed_area - postal_area

    print(
        f"National area: "
        f"{national_area / 1_000_000:,.6f} km2"
    )

    print(
        f"Postal code area: "
        f"{postal_area / 1_000_000:,.6f} km2"
    )

    print(
        f"Covered national area: "
        f"{covered_area / 1_000_000:,.6f} km2"
    )

    print(
        f"Uncovered national area: "
        f"{uncovered_area / 1_000_000:,.6f} km2"
    )

    print(
        f"Postal code area outside Germany: "
        f"{outside_area / 1_000_000:,.6f} km2"
    )

    print(
        f"Excess area from overlaps: "
        f"{overlap_excess / 1_000_000:,.9f} km2"
    )

    print(
        f"National coverage: "
        f"{covered_area / national_area:.8%}"
    )

    print(
        f"Uncovered national area: "
        f"{uncovered_area / national_area:.8%}"
    )

    print(
        f"Postal coverage outside Germany: "
        f"{outside_area / postal_area:.8%}"
    )

    print(
        f"Valid national union: "
        f"{national_union.is_valid}"
    )

    print(
        f"Valid postal union: "
        f"{postal_union.is_valid}"
    )

    print(
        f"Time: {perf_counter() - start:.2f} seconds"
    )


def inspect_state_alignment(
    codes,
    geometries,
    state_names,
    state_geometries,
):
    print_section("FEDERAL STATE ALIGNMENT")

    tree = STRtree(state_geometries)

    assignments = Counter()
    results = []

    unmatched = []

    total_area = 0.0
    total_best_overlap = 0.0

    for code, geometry in zip(
        codes,
        geometries,
    ):
        candidates = tree.query(
            geometry,
            predicate="intersects",
        )

        overlaps = []

        for candidate in candidates:
            candidate = int(candidate)

            overlap = shapely.intersection(
                geometry,
                state_geometries[candidate],
            ).area

            if overlap > 0:
                overlaps.append((
                    state_names[candidate],
                    overlap,
                ))

        if not overlaps:
            unmatched.append(code)
            continue

        overlaps.sort(
            key=lambda item: (-item[1], item[0])
        )

        best_state, best_area = overlaps[0]

        alignment = (
            best_area / geometry.area * 100
        )

        assignments[best_state] += 1

        results.append((
            code,
            best_state,
            alignment,
        ))

        total_area += geometry.area
        total_best_overlap += best_area

    alignments = np.asarray([
        result[2]
        for result in results
    ])

    print(f"Assigned postal codes: {len(results):,}")
    print(f"Unmatched postal codes: {len(unmatched):,}")

    if unmatched:
        print(f"Unmatched examples: {unmatched[:20]}")

    if not len(alignments):
        return

    print(
        f"Mean alignment: "
        f"{alignments.mean():.6f}%"
    )

    print(
        f"Median alignment: "
        f"{np.median(alignments):.6f}%"
    )

    print(
        f"Minimum alignment: "
        f"{alignments.min():.6f}%"
    )

    print(
        f"Area-weighted alignment: "
        f"{total_best_overlap / total_area * 100:.6f}%"
    )

    print("\nAlignment thresholds:")

    for threshold in (
        99.99,
        99.9,
        99,
        95,
        90,
        75,
        50,
    ):
        count = int(
            np.count_nonzero(
                alignments >= threshold
            )
        )

        print(
            f"  >= {threshold}%: "
            f"{count:,} "
            f"({count / len(alignments):.4%})"
        )

    print("\nPostal codes per federal state:")

    for state, count in sorted(
        assignments.items()
    ):
        print(f"  {state}: {count:,}")

    print("\nLowest alignment examples:")

    for code, state, alignment in sorted(
        results,
        key=lambda item: item[2],
    )[:20]:
        print(
            f"  {code}: "
            f"{state} ({alignment:.6f}%)"
        )


def inspect_precision(codes, geometries):
    print_section("PRECISION GRID EXPERIMENTS")

    original_areas = shapely.area(geometries)

    original_coordinates = (
        shapely.get_num_coordinates(
            geometries
        ).sum()
    )

    for grid_size in PRECISION_GRIDS:
        start = perf_counter()

        print(f"\nPrecision grid: {grid_size} m")

        try:
            adjusted = shapely.set_precision(
                geometries,
                grid_size=grid_size,
                mode="valid_output",
            )

            invalid_count = int(
                np.count_nonzero(
                    ~shapely.is_valid(adjusted)
                )
            )

            empty_count = int(
                np.count_nonzero(
                    shapely.is_empty(adjusted)
                )
            )

            invalid_edges = (
                shapely.coverage_invalid_edges(
                    adjusted
                )
            )

            invalid_edge_count = int(
                np.count_nonzero(
                    ~shapely.is_empty(invalid_edges)
                )
            )

            invalid_edge_length = shapely.length(
                invalid_edges
            ).sum()

            coverage_valid = bool(
                shapely.coverage_is_valid(adjusted)
            )

            coordinates = (
                shapely.get_num_coordinates(
                    adjusted
                ).sum()
            )

            adjusted_areas = shapely.area(
                adjusted
            )

            area_changes = (
                np.abs(
                    adjusted_areas - original_areas
                )
                / original_areas
                * 100
            )

            # Remove the precision model before
            # comparing against unsnapped geometries.
            comparison = shapely.set_precision(
                adjusted,
                grid_size=0,
            )

            changed_areas = shapely.area(
                shapely.symmetric_difference(
                    geometries,
                    comparison,
                )
            )

            relative_changes = (
                changed_areas / original_areas * 100
            )

            weighted_change = (
                changed_areas.sum()
                / original_areas.sum()
                * 100
            )

            worst_index = int(
                np.argmax(relative_changes)
            )

            print(
                f"  Valid coverage: "
                f"{coverage_valid}"
            )

            print(
                f"  Features with invalid edges: "
                f"{invalid_edge_count:,}"
            )

            print(
                f"  Invalid edge length: "
                f"{invalid_edge_length:,.3f} m"
            )

            print(
                f"  Invalid geometries: "
                f"{invalid_count:,}"
            )

            print(
                f"  Empty geometries: "
                f"{empty_count:,}"
            )

            print(
                f"  Coordinates: "
                f"{coordinates:,}"
            )

            print(
                f"  Coordinate reduction: "
                f"{1 - coordinates / original_coordinates:.4%}"
            )

            print(
                f"  Mean individual area change: "
                f"{area_changes.mean():.8f}%"
            )

            print(
                f"  Area-weighted geographic change: "
                f"{weighted_change:.8f}%"
            )

            print(
                f"  95th percentile geographic change: "
                f"{np.percentile(relative_changes, 95):.8f}%"
            )

            print(
                f"  Maximum geographic change: "
                f"{relative_changes[worst_index]:.8f}% "
                f"({codes[worst_index]})"
            )

        except shapely.errors.GEOSException as error:
            print(f"  Precision experiment failed: {error}")

        print(
            f"  Time: "
            f"{perf_counter() - start:.2f} seconds"
        )


def main():
    start = perf_counter()

    print("Inspecting Germany's postal code alignment...")
    print(f"Shapely version: {shapely.__version__}")
    print(f"GEOS version: {shapely.geos_version_string}")

    groups = load_postal_codes()

    codes, geometries = dissolve_duplicates(groups)

    del groups

    state_names, state_geometries = load_states()

    inspect_topology(
        codes,
        geometries,
    )

    inspect_national_coverage(
        geometries,
        state_geometries,
    )

    inspect_state_alignment(
        codes,
        geometries,
        state_names,
        state_geometries,
    )

    inspect_precision(
        codes,
        geometries,
    )

    print_section("INSPECTION COMPLETE")

    print(
        f"Total time: "
        f"{perf_counter() - start:.2f} seconds"
    )


if __name__ == "__main__":
    main()