
"""
Generate Germany's full postal code and postal code prefix
GeoJSON datasets, including geographic validation and PNG previews.

Input:
    data/intermediate/countries/germany/postal-codes/
        repaired-postal-codes.geojson

Output:
    public/data/countries/germany/geojson/
        postal-codes.geojson
        postal-codes-4-digit.geojson
        postal-codes-3-digit.geojson
        postal-codes-2-digit.geojson
        postal-codes-1-digit.geojson
"""

import json
import re
import sys

from collections import Counter, defaultdict
from pathlib import Path
from time import perf_counter

import ijson
import numpy as np
import shapely

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt

from matplotlib.collections import PatchCollection
from matplotlib.path import Path as MplPath
from matplotlib.patches import PathPatch

from pyproj import Transformer

from shapely.geometry import shape, mapping
from shapely.geometry.polygon import orient
from shapely.ops import transform
from shapely.strtree import STRtree


# ============================================================
# PATHS
# ============================================================

ROOT = Path(__file__).resolve().parents[5]

RAW_PATH = (
    ROOT
    / "data/raw/countries/germany/postleitzahlen.geojson"
)

INPUT_PATH = (
    ROOT
    / "data/intermediate/countries/germany/postal-codes"
    / "repaired-postal-codes.geojson"
)

STATES_PATH = (
    ROOT
    / "public/data/countries/germany/geojson/states.geojson"
)

OUTPUT_DIR = (
    ROOT
    / "public/data/countries/germany/geojson"
)

PREVIEW_DIR = (
    ROOT
    / "data/intermediate/countries/germany/postal-codes"
    / "previews"
)


# ============================================================
# CONFIGURATION
# ============================================================

EXPECTED_COUNTS = {
    5: 8175,
    4: 3120,
    3: 672,
    2: 95,
    1: 10,
}

BASELINE_TOLERANCE = 15

FULL_SIMPLIFICATION_TOLERANCE = 60

MAX_PROTECTION_ITERATIONS = 20

PREFIX_TOLERANCES = {
    4: (0, 15, 25, 40, 50, 60, 75, 100, 150),
    3: (0, 25, 50, 75, 100, 150, 200, 300),
    2: (0, 50, 100, 150, 200, 300, 500, 750),
    1: (0, 100, 200, 300, 500, 750, 1000, 1500),
}

MAX_WEIGHTED_CHANGE = 0.5
MAX_PERCENTILE_CHANGE = 1.0
MAX_INDIVIDUAL_CHANGE = 5.0

COORDINATE_PRECISION = 7

PREVIEW_SIZE = 2400
PREVIEW_DPI = 200

TO_METRES = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
)

TO_WGS84 = Transformer.from_crs(
    "EPSG:3035",
    "EPSG:4326",
    always_xy=True,
)


# ============================================================
# UTILITIES
# ============================================================

def print_section(title):
    print()
    print("=" * 70)
    print(title)
    print("=" * 70)


def coordinate_count(geometries):
    return int(
        shapely.get_num_coordinates(
            geometries
        ).sum()
    )


def get_filename(length):
    if length == 5:
        return "postal-codes"

    return f"postal-codes-{length}-digit"


def get_title(length):
    if length == 5:
        return "Germany — Full Postal Codes"

    return (
        f"Germany — {length}-Digit "
        "Postal Code Prefixes"
    )


def get_display_code(code):
    return code.ljust(5, "-")


def get_file_size(path):
    return path.stat().st_size / 1_000_000


def round_coordinates(value):
    if isinstance(value, (tuple, list)):
        return [
            round_coordinates(item)
            for item in value
        ]

    if isinstance(value, float):
        rounded = round(
            value,
            COORDINATE_PRECISION,
        )

        return 0.0 if rounded == 0 else rounded

    return value


# ============================================================
# SOURCE METADATA
# ============================================================

def inspect_source_metadata():
    print_section("SOURCE METADATA")

    if not RAW_PATH.exists():
        print(
            "Original source file unavailable. "
            "Verify licensing separately."
        )

        return {}

    metadata = {}

    for key in (
        "copyright",
        "license",
        "timestamp",
    ):
        with RAW_PATH.open("rb") as file:
            value = next(
                ijson.items(file, key),
                None,
            )

        if value is not None:
            metadata[key] = value

    for key, value in metadata.items():
        print(f"{key}: {value}")

    if not metadata.get("license"):
        print(
            "WARNING: No source license was found."
        )

    return metadata


# ============================================================
# COVERAGE VALIDATION
# ============================================================

def validate_coverage(
    codes,
    geometries,
    expected_count,
    verbose=True,
):
    invalid_count = int(
        np.count_nonzero(
            ~shapely.is_valid(geometries)
        )
    )

    empty_count = int(
        np.count_nonzero(
            shapely.is_empty(geometries)
        )
    )

    unsupported_count = sum(
        geometry.geom_type
        not in ("Polygon", "MultiPolygon")
        for geometry in geometries
    )

    nonpositive_count = int(
        np.count_nonzero(
            shapely.area(geometries) <= 0
        )
    )

    valid_coverage = bool(
        shapely.coverage_is_valid(
            geometries
        )
    )

    valid = (
        len(codes) == expected_count
        and len(geometries) == expected_count
        and len(set(codes)) == expected_count
        and invalid_count == 0
        and empty_count == 0
        and unsupported_count == 0
        and nonpositive_count == 0
        and valid_coverage
    )

    if verbose or not valid:
        print(f"Features: {len(geometries):,}")
        print(f"Unique codes: {len(set(codes)):,}")
        print(f"Invalid geometries: {invalid_count:,}")
        print(f"Empty geometries: {empty_count:,}")

        print(
            f"Unsupported geometries: "
            f"{unsupported_count:,}"
        )

        print(
            f"Nonpositive areas: "
            f"{nonpositive_count:,}"
        )

        print(
            f"Valid coverage: "
            f"{valid_coverage}"
        )

    if not valid_coverage:
        invalid_edges = (
            shapely.coverage_invalid_edges(
                geometries
            )
        )

        invalid_indices = np.flatnonzero(
            ~shapely.is_empty(invalid_edges)
        )

        print(
            f"\nFeatures with invalid coverage edges: "
            f"{len(invalid_indices):,}"
        )

        print("\nAffected features:")

        for index in invalid_indices[:30]:
            edge = invalid_edges[index]

            print(
                f"  {codes[index]}: "
                f"{edge.wkt[:300]}"
            )

        if len(invalid_indices) > 30:
            print(
                f"  ... and "
                f"{len(invalid_indices) - 30:,} more"
            )
            
    if not valid:
        raise RuntimeError(
            "Coverage validation failed."
        )


# ============================================================
# LOAD REPAIRED POSTAL CODES
# ============================================================

def load_postal_codes():
    print_section(
        "LOAD REPAIRED POSTAL CODE COVERAGE"
    )

    records = []

    with INPUT_PATH.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            code = feature["properties"]["code"]

            if (
                not isinstance(code, str)
                or re.fullmatch(
                    r"[0-9]{5}",
                    code,
                ) is None
            ):
                raise RuntimeError(
                    f"Invalid postal code: {code}"
                )

            if feature.get("id") != code:
                raise RuntimeError(
                    f"Feature ID mismatch: {code}"
                )

            records.append(
                (
                    code,
                    shape(feature["geometry"]),
                )
            )

    records.sort(
        key=lambda record: record[0]
    )

    codes = [
        record[0]
        for record in records
    ]

    geometries = np.array(
        [
            record[1]
            for record in records
        ],
        dtype=object,
    )

    print(f"Input: {INPUT_PATH}")
    print("Coordinate system: EPSG:3035")
    print(f"File size: {get_file_size(INPUT_PATH):.4f} MB")

    validate_coverage(
        codes,
        geometries,
        EXPECTED_COUNTS[5],
    )

    print(
        f"Coordinates: "
        f"{coordinate_count(geometries):,}"
    )

    return codes, geometries


# ============================================================
# LOAD FEDERAL STATES
# ============================================================

def load_states():
    print_section("LOAD FEDERAL STATES")

    with STATES_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        data = json.load(file)

    names = []
    geometries = []

    for feature in data["features"]:
        name = feature["properties"]["name"]

        geometry = transform(
            TO_METRES.transform,
            shape(feature["geometry"]),
        )

        if not geometry.is_valid:
            geometry = shapely.make_valid(
                geometry
            )

        if (
            geometry.is_empty
            or not geometry.is_valid
            or geometry.geom_type
            not in ("Polygon", "MultiPolygon")
        ):
            raise RuntimeError(
                f"Invalid state geometry: {name}"
            )

        names.append(name)
        geometries.append(geometry)

    if (
        len(names) != 16
        or len(set(names)) != 16
    ):
        raise RuntimeError(
            "Expected 16 unique federal states."
        )

    print(f"States: {len(names)}")

    return names, np.array(
        geometries,
        dtype=object,
    )


# ============================================================
# STATE ASSIGNMENT
# ============================================================

def assign_states(
    codes,
    geometries,
    state_names,
    state_geometries,
):
    print_section(
        "ASSIGN POSTAL CODES TO FEDERAL STATES"
    )

    tree = STRtree(state_geometries)

    assignments = {}
    alignments = []
    low_alignment = []

    for code, geometry in zip(
        codes,
        geometries,
    ):
        candidates = tree.query(
            geometry,
            predicate="intersects",
        )

        best_state = None
        best_area = 0.0

        for index in candidates:
            state_geometry = state_geometries[index]
            state_name = state_names[index]

            intersection_area = (
                geometry.intersection(
                    state_geometry
                ).area
            )

            if (
                intersection_area > best_area
                or (
                    intersection_area == best_area
                    and intersection_area > 0
                    and best_state is not None
                    and state_name < best_state
                )
            ):
                best_state = state_name
                best_area = intersection_area

        if best_state is None:
            raise RuntimeError(
                f"No state assignment for {code}"
            )

        alignment = (
            best_area / geometry.area * 100
        )

        assignments[code] = best_state
        alignments.append(alignment)

        if alignment < 50:
            low_alignment.append(
                (
                    code,
                    best_state,
                    alignment,
                )
            )

    print(
        f"Assigned postal codes: "
        f"{len(assignments):,}"
    )

    print(
        f"Mean alignment: "
        f"{np.mean(alignments):.8f}%"
    )

    print(
        f"Minimum alignment: "
        f"{min(alignments):.8f}%"
    )

    print("\nPostal codes per state:")

    counts = Counter(
        assignments.values()
    )

    for state, count in sorted(
        counts.items()
    ):
        print(f"  {state}: {count:,}")

    print(
        "\nAssignments below 50% alignment:"
    )

    for code, state, alignment in sorted(
        low_alignment,
        key=lambda item: item[2],
    ):
        print(
            f"  {code}: {state} "
            f"({alignment:.8f}%)"
        )

    return assignments


# ============================================================
# GEOGRAPHIC CHANGE
# ============================================================

def calculate_geographic_change(
    original,
    simplified,
):
    original_comparison = (
        shapely.set_precision(
            original,
            grid_size=0,
        )
    )

    simplified_comparison = (
        shapely.set_precision(
            simplified,
            grid_size=0,
        )
    )

    original_areas = shapely.area(
        original_comparison
    )

    if np.any(original_areas <= 0):
        raise RuntimeError(
            "Original coverage contains "
            "nonpositive areas."
        )

    changed_areas = shapely.area(
        shapely.symmetric_difference(
            original_comparison,
            simplified_comparison,
        )
    )

    relative_changes = (
        changed_areas
        / original_areas
        * 100
    )

    return {
        "relative_changes": relative_changes,

        "weighted": float(
            changed_areas.sum()
            / original_areas.sum()
            * 100
        ),

        "mean": float(
            relative_changes.mean()
        ),

        "percentile": float(
            np.percentile(
                relative_changes,
                95,
            )
        ),

        "maximum": float(
            relative_changes.max()
        ),
    }


def meets_accuracy_requirements(metrics):
    return (
        metrics["weighted"]
        <= MAX_WEIGHTED_CHANGE

        and metrics["percentile"]
        <= MAX_PERCENTILE_CHANGE

        and metrics["maximum"]
        <= MAX_INDIVIDUAL_CHANGE
    )


def print_geographic_change(
    codes,
    metrics,
):
    changes = metrics["relative_changes"]

    worst_index = int(
        np.argmax(changes)
    )

    print(
        f"Area-weighted geographic change: "
        f"{metrics['weighted']:.8f}%"
    )

    print(
        f"Mean geographic change: "
        f"{metrics['mean']:.8f}%"
    )

    print(
        f"95th percentile geographic change: "
        f"{metrics['percentile']:.8f}%"
    )

    print(
        f"Maximum geographic change: "
        f"{metrics['maximum']:.8f}% "
        f"({codes[worst_index]})"
    )

    print(
        f"Accuracy requirements satisfied: "
        f"{meets_accuracy_requirements(metrics)}"
    )


# ============================================================
# FULL POSTAL CODE SIMPLIFICATION
# ============================================================

def simplify_full_coverage(
    codes,
    original,
):
    print_section(
        "SIMPLIFY FULL POSTAL CODE COVERAGE"
    )

    original_coordinates = (
        coordinate_count(original)
    )

    baseline = shapely.coverage_simplify(
        original,
        tolerance=BASELINE_TOLERANCE,
        simplify_boundary=True,
    )

    validate_coverage(
        codes,
        baseline,
        EXPECTED_COUNTS[5],
        verbose=False,
    )

    baseline_metrics = (
        calculate_geographic_change(
            original,
            baseline,
        )
    )

    if not meets_accuracy_requirements(
        baseline_metrics
    ):
        raise RuntimeError(
            "Baseline simplification failed "
            "accuracy requirements."
        )

    print(
        f"Baseline tolerance: "
        f"{BASELINE_TOLERANCE} m"
    )

    print(
        f"Baseline coordinates: "
        f"{coordinate_count(baseline):,}"
    )

    print(
        f"Final tolerance: "
        f"{FULL_SIMPLIFICATION_TOLERANCE} m"
    )

    protected = np.zeros(
        len(original),
        dtype=bool,
    )

    for iteration in range(
        MAX_PROTECTION_ITERATIONS
    ):
        simplified = baseline.copy()

        active_indices = np.flatnonzero(
            ~protected
        )

        protected_count = int(
            np.count_nonzero(protected)
        )

        if len(active_indices):
            simplified[active_indices] = (
                shapely.coverage_simplify(
                    baseline[active_indices],
                    tolerance=(
                        FULL_SIMPLIFICATION_TOLERANCE
                    ),
                    simplify_boundary=(
                        protected_count == 0
                    ),
                )
            )

        validate_coverage(
            codes,
            simplified,
            EXPECTED_COUNTS[5],
            verbose=False,
        )

        metrics = calculate_geographic_change(
            original,
            simplified,
        )

        relative_changes = (
            metrics["relative_changes"]
        )

        failing = (
            relative_changes
            > MAX_INDIVIDUAL_CHANGE
        )

        if (
            metrics["percentile"]
            > MAX_PERCENTILE_CHANGE
        ):
            candidates = np.flatnonzero(
                (
                    relative_changes
                    > MAX_PERCENTILE_CHANGE
                )
                & ~protected
                & ~failing
            )

            excess_count = max(
                0,
                int(
                    np.count_nonzero(
                        relative_changes
                        > MAX_PERCENTILE_CHANGE
                    )
                )
                - int(len(original) * 0.05)
                - int(
                    np.count_nonzero(
                        failing & ~protected
                    )
                ),
            )

            ranked = candidates[
                np.argsort(
                    relative_changes[candidates]
                )[::-1]
            ]

            failing[
                ranked[:excess_count]
            ] = True

        new_protected = (
            failing & ~protected
        )

        new_protected_count = int(
            np.count_nonzero(new_protected)
        )

        print(f"\nIteration {iteration + 1}:")

        print(
            f"  Protected features: "
            f"{protected_count:,}"
        )

        print(
            f"  Newly failing features: "
            f"{new_protected_count:,}"
        )

        print(
            f"  Coordinates: "
            f"{coordinate_count(simplified):,}"
        )

        print(
            f"  Weighted change: "
            f"{metrics['weighted']:.8f}%"
        )

        print(
            f"  95th percentile change: "
            f"{metrics['percentile']:.8f}%"
        )

        print(
            f"  Maximum change: "
            f"{metrics['maximum']:.8f}%"
        )

        if (
            metrics["maximum"]
            <= MAX_INDIVIDUAL_CHANGE

            and metrics["percentile"]
            <= MAX_PERCENTILE_CHANGE
        ):
            if not meets_accuracy_requirements(
                metrics
            ):
                raise RuntimeError(
                    "Full simplification failed "
                    "weighted accuracy requirements."
                )

            final_coordinates = (
                coordinate_count(simplified)
            )

            reduction = (
                1
                - final_coordinates
                / original_coordinates
            ) * 100

            print(
                f"\nTotal protected features: "
                f"{protected_count:,}"
            )

            print(
                f"Coordinate reduction: "
                f"{reduction:.4f}%"
            )

            print_geographic_change(
                codes,
                metrics,
            )

            return simplified

        if not new_protected_count:
            raise RuntimeError(
                "Protection iterations stopped "
                "making progress."
            )

        protected |= new_protected

    raise RuntimeError(
        "Maximum protection iterations exceeded."
    )


# ============================================================
# PREFIX DATASETS
# ============================================================

def build_prefix_dataset(
    full_codes,
    original_geometries,
    length,
):
    print_section(
        f"BUILD {length}-DIGIT PREFIX COVERAGE"
    )

    groups = defaultdict(list)

    for code, geometry in zip(
        full_codes,
        original_geometries,
    ):
        groups[code[:length]].append(
            geometry
        )

    codes = sorted(groups)

    geometries = np.array(
        [
            shapely.coverage_union_all(
                groups[code]
            )
            for code in codes
        ],
        dtype=object,
    )

    # --------------------------------------------------------
    # Repair invalid dissolved geometries
    # --------------------------------------------------------

    invalid_indices = np.flatnonzero(
        ~shapely.is_valid(geometries)
    )

    print(
        f"Invalid geometries after dissolution: "
        f"{len(invalid_indices):,}"
    )

    repaired_count = 0

    for index in invalid_indices:
        code = codes[index]
        geometry = geometries[index]

        original_area = geometry.area

        print(f"\nRepairing prefix {code}:")

        print(
            f"  Original geometry type: "
            f"{geometry.geom_type}"
        )

        print(
            f"  Invalidity reason: "
            f"{shapely.is_valid_reason(geometry)}"
        )

        # Try a standard union of the original
        # valid postal code geometries.
        repaired = shapely.union_all(
            groups[code]
        )

        method = "union_all"

        # Fall back to make_valid if necessary.
        if not repaired.is_valid:
            repaired = shapely.make_valid(
                repaired
            )

            method = "union_all + make_valid"

        # Retain only polygonal components.
        if repaired.geom_type == "GeometryCollection":
            polygonal_parts = []

            pending = list(repaired.geoms)

            while pending:
                part = pending.pop()

                if part.is_empty:
                    continue

                if part.geom_type == "Polygon":
                    polygonal_parts.append(part)

                elif part.geom_type in (
                    "MultiPolygon",
                    "GeometryCollection",
                ):
                    pending.extend(part.geoms)

            if not polygonal_parts:
                raise RuntimeError(
                    f"No polygonal components "
                    f"remain for prefix {code}."
                )

            repaired = shapely.union_all(
                polygonal_parts
            )

            method += " + polygon extraction"

        if (
            repaired.is_empty
            or not repaired.is_valid
            or repaired.geom_type
            not in ("Polygon", "MultiPolygon")
            or repaired.area <= 0
        ):
            raise RuntimeError(
                f"Failed to repair prefix {code}."
            )

        expected_area = sum(
            part.area
            for part in groups[code]
        )

        area_change = (
            abs(repaired.area - expected_area)
            / expected_area
            * 100
        )

        print(f"  Repair method: {method}")

        print(
            f"  Repaired geometry type: "
            f"{repaired.geom_type}"
        )

        print(
            f"  Original dissolved area: "
            f"{original_area:.6f} m2"
        )

        print(
            f"  Expected area: "
            f"{expected_area:.6f} m2"
        )

        print(
            f"  Repaired area: "
            f"{repaired.area:.6f} m2"
        )

        print(
            f"  Relative area difference: "
            f"{area_change:.10f}%"
        )

        if area_change > 0.0001:
            raise RuntimeError(
                f"Repair introduced excessive "
                f"area change for prefix {code}."
            )

        geometries[index] = repaired

        repaired_count += 1

    print(
        f"\nRepaired dissolved geometries: "
        f"{repaired_count:,}"
    )

    # --------------------------------------------------------
    # Validate repaired prefix coverage
    # --------------------------------------------------------

    validate_coverage(
        codes,
        geometries,
        EXPECTED_COUNTS[length],
    )

    print(
        f"Original coordinates: "
        f"{coordinate_count(geometries):,}"
    )

    return codes, geometries


# ============================================================
# WGS84 CONVERSION
# ============================================================

def convert_to_wgs84(geometries):
    geographic = np.array(
        [
            transform(
                TO_WGS84.transform,
                geometry,
            )
            for geometry in geometries
        ],
        dtype=object,
    )

    return shapely.set_precision(
        geographic,
        grid_size=(
            10 ** -COORDINATE_PRECISION
        ),
        mode="valid_output",
    )


def convert_to_metres(geometries):
    return np.array(
        [
            transform(
                TO_METRES.transform,
                geometry,
            )
            for geometry in geometries
        ],
        dtype=object,
    )


# ============================================================
# AUTOMATIC PREFIX SIMPLIFICATION
# ============================================================

def simplify_prefix_coverage(
    codes,
    original,
    length,
):
    print_section(
        f"OPTIMIZE {length}-DIGIT PREFIX COVERAGE"
    )

    original_coordinates = (
        coordinate_count(original)
    )

    results = []

    for tolerance in PREFIX_TOLERANCES[length]:
        start = perf_counter()

        try:
            if tolerance == 0:
                simplified = original.copy()

            else:
                simplified = (
                    shapely.coverage_simplify(
                        original,
                        tolerance=tolerance,
                        simplify_boundary=True,
                    )
                )

            validate_coverage(
                codes,
                simplified,
                EXPECTED_COUNTS[length],
                verbose=False,
            )

            geographic = convert_to_wgs84(
                simplified
            )

            validate_coverage(
                codes,
                geographic,
                EXPECTED_COUNTS[length],
                verbose=False,
            )

            projected = convert_to_metres(
                geographic
            )

            metrics = (
                calculate_geographic_change(
                    original,
                    projected,
                )
            )

            coordinates = coordinate_count(
                geographic
            )

            reduction = (
                1
                - coordinates
                / original_coordinates
            ) * 100

            accepted = (
                meets_accuracy_requirements(
                    metrics
                )
            )

            print(
                f"{tolerance:>5} m | "
                f"{coordinates:>10,} coords | "
                f"{reduction:>6.2f}% reduction | "
                f"Weighted: "
                f"{metrics['weighted']:.4f}% | "
                f"95th: "
                f"{metrics['percentile']:.4f}% | "
                f"Max: "
                f"{metrics['maximum']:.4f}% | "
                f"Accepted: {accepted} | "
                f"{perf_counter() - start:.2f}s"
            )

            if accepted:
                results.append(
                    {
                        "tolerance": tolerance,
                        "coordinates": coordinates,
                        "geometries": geographic,
                        "metrics": metrics,
                    }
                )

        except (
            RuntimeError,
            shapely.errors.GEOSException,
        ) as error:
            print(
                f"{tolerance:>5} m | "
                f"Rejected: {error}"
            )

    if not results:
        raise RuntimeError(
            f"No valid simplification found "
            f"for {length}-digit prefixes."
        )

    best = min(
        results,
        key=lambda result: (
            result["coordinates"],
            result["tolerance"],
        ),
    )

    print("\nSelected simplification:")

    print(
        f"Tolerance: "
        f"{best['tolerance']} m"
    )

    print(
        f"Coordinates: "
        f"{best['coordinates']:,}"
    )

    print_geographic_change(
        codes,
        best["metrics"],
    )

    return (
        best["geometries"],
        best["tolerance"],
    )


# ============================================================
# GEOJSON GENERATION
# ============================================================

def build_properties(
    code,
    length,
    state_assignments,
):
    properties = {
        "code": code,
    }

    if length == 5:
        properties["state"] = (
            state_assignments[code]
        )

    for prefix_length in range(
        1,
        length,
    ):
        properties[
            f"prefix{prefix_length}"
        ] = code[:prefix_length]

    return properties


def build_geojson(
    codes,
    geometries,
    length,
    state_assignments,
    source_metadata,
):
    features = []

    for code, geometry in zip(
        codes,
        geometries,
    ):
        geometry_data = mapping(
            geometry
        )

        features.append(
            {
                "type": "Feature",
                "id": code,

                "properties": build_properties(
                    code,
                    length,
                    state_assignments,
                ),

                "geometry": {
                    "type": geometry_data["type"],

                    "coordinates": round_coordinates(
                        geometry_data["coordinates"]
                    ),
                },
            }
        )

    return {
        "type": "FeatureCollection",
        **source_metadata,
        "features": features,
    }


def validate_export(
    data,
    original,
    length,
):
    print_section(
        f"VALIDATE {length}-DIGIT EXPORT"
    )

    codes = []
    geometries = []

    for feature in data["features"]:
        properties = feature["properties"]

        code = properties["code"]

        if (
            not isinstance(code, str)
            or re.fullmatch(
                rf"[0-9]{{{length}}}",
                code,
            ) is None
        ):
            raise RuntimeError(
                f"Invalid exported code: {code}"
            )

        if feature["id"] != code:
            raise RuntimeError(
                f"Exported ID mismatch: {code}"
            )

        if (
            length == 5
            and not properties.get("state")
        ):
            raise RuntimeError(
                f"Missing state for {code}"
            )

        for prefix_length in range(
            1,
            length,
        ):
            key = f"prefix{prefix_length}"

            if (
                properties.get(key)
                != code[:prefix_length]
            ):
                raise RuntimeError(
                    f"Invalid {key} for {code}"
                )

        codes.append(code)

        geometries.append(
            shape(feature["geometry"])
        )

    geometries = np.array(
        geometries,
        dtype=object,
    )

    validate_coverage(
        codes,
        geometries,
        EXPECTED_COUNTS[length],
    )

    print(
        f"Exported coordinates: "
        f"{coordinate_count(geometries):,}"
    )

    projected = convert_to_metres(
        geometries
    )

    metrics = calculate_geographic_change(
        original,
        projected,
    )

    print_geographic_change(
        codes,
        metrics,
    )

    if not meets_accuracy_requirements(
        metrics
    ):
        raise RuntimeError(
            "Exported geometries failed "
            "geographic accuracy requirements."
        )

    return codes, geometries, metrics


def write_geojson(
    data,
    length,
):
    path = (
        OUTPUT_DIR
        / f"{get_filename(length)}.geojson"
    )

    with path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    size = get_file_size(path)

    print(f"GeoJSON: {path}")
    print(f"Size: {size:.4f} MB")

    return size


# ============================================================
# PREVIEW MAPS
# ============================================================

def polygon_to_patch(polygon):
    polygon = orient(
        polygon,
        sign=1.0,
    )

    vertices = []
    path_codes = []

    rings = [
        polygon.exterior,
        *polygon.interiors,
    ]

    for ring in rings:
        coordinates = list(
            ring.coords
        )

        if len(coordinates) < 4:
            continue

        vertices.extend(
            [
                (coordinate[0], coordinate[1])
                for coordinate in coordinates
            ]
        )

        path_codes.extend(
            [
                MplPath.MOVETO,
                *(
                    [MplPath.LINETO]
                    * (len(coordinates) - 2)
                ),
                MplPath.CLOSEPOLY,
            ]
        )

    return PathPatch(
        MplPath(
            vertices,
            path_codes,
        )
    )


def geometry_to_patches(geometry):
    if geometry.geom_type == "Polygon":
        return [
            polygon_to_patch(geometry)
        ]

    if geometry.geom_type == "MultiPolygon":
        return [
            polygon_to_patch(polygon)
            for polygon in geometry.geoms
        ]

    raise RuntimeError(
        f"Unsupported preview geometry: "
        f"{geometry.geom_type}"
    )


def render_preview(
    codes,
    geometries,
    length,
    tolerance,
):
    print(
        f"Rendering {length}-digit preview..."
    )

    projected = convert_to_metres(
        geometries
    )

    figure_size = (
        PREVIEW_SIZE / PREVIEW_DPI
    )

    fig, ax = plt.subplots(
        figsize=(
            figure_size,
            figure_size,
        ),
        dpi=PREVIEW_DPI,
        facecolor="white",
    )

    ax.set_facecolor("white")

    rng = np.random.default_rng(42)

    if length == 1:
        cmap = plt.get_cmap("tab10")

        feature_colors = [
            cmap(int(code))
            for code in codes
        ]

    else:
        cmap = plt.get_cmap("turbo")

        feature_colors = [
            cmap(value)
            for value in rng.uniform(
                0.08,
                0.92,
                len(codes),
            )
        ]

    patches = []
    colors = []

    for geometry, color in zip(
        projected,
        feature_colors,
    ):
        geometry_patches = (
            geometry_to_patches(
                geometry
            )
        )

        patches.extend(
            geometry_patches
        )

        colors.extend(
            [color] * len(geometry_patches)
        )

    linewidths = {
        5: 0.08,
        4: 0.12,
        3: 0.25,
        2: 0.50,
        1: 0.85,
    }

    collection = PatchCollection(
        patches,
        facecolor=colors,
        edgecolor="#303030",
        linewidth=linewidths[length],
        antialiased=True,
    )

    ax.add_collection(collection)

    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.margins(0.025)
    ax.axis("off")

    if length <= 2:
        font_size = (
            13 if length == 1 else 5.5
        )

        for code, geometry in zip(
            codes,
            projected,
        ):
            point = (
                geometry.representative_point()
            )

            ax.text(
                point.x,
                point.y,
                get_display_code(code),
                fontsize=font_size,
                ha="center",
                va="center",
                color="#202020",

                bbox={
                    "facecolor": "white",
                    "edgecolor": "none",
                    "alpha": 0.78,
                    "pad": 1.5,
                },
            )

    fig.suptitle(
        get_title(length),
        fontsize=22,
        fontweight="bold",
        y=0.965,
    )

    if length == 5:
        method = (
            f"{BASELINE_TOLERANCE} m baseline + "
            f"{tolerance} m protected simplification"
        )

    else:
        method = (
            f"{tolerance} m simplification"
        )

    ax.set_title(
        f"{len(codes):,} features | {method}",
        fontsize=11,
        color="#555555",
        pad=12,
    )

    fig.subplots_adjust(
        left=0.025,
        right=0.975,
        bottom=0.025,
        top=0.91,
    )

    path = (
        PREVIEW_DIR
        / f"{get_filename(length)}.png"
    )

    fig.savefig(
        path,
        dpi=PREVIEW_DPI,
        facecolor="white",
    )

    plt.close(fig)

    print(f"Preview: {path}")

    print(
        f"Preview size: "
        f"{get_file_size(path):.4f} MB"
    )


# ============================================================
# SUMMARY
# ============================================================

def print_summary(results):
    print_section("PROCESSING SUMMARY")

    print(
        f"{'Dataset':<28}"
        f"{'Features':>10}"
        f"{'Coordinates':>15}"
        f"{'Tolerance':>12}"
        f"{'Size (MB)':>12}"
    )

    print("-" * 77)

    for result in results:
        print(
            f"{result['filename']:<28}"
            f"{result['features']:>10,}"
            f"{result['coordinates']:>15,}"
            f"{result['method']:>12}"
            f"{result['size']:>12.4f}"
        )

    total_size = sum(
        result["size"]
        for result in results
    )

    total_features = sum(
        result["features"]
        for result in results
    )

    print(
        f"\nTotal quiz questions: "
        f"{total_features:,}"
    )

    print(
        f"Total production GeoJSON size: "
        f"{total_size:.4f} MB"
    )

    print(
        f"GeoJSON files generated: "
        f"{len(results)}"
    )

    print(
        f"PNG previews generated: "
        f"{len(results)}"
    )


# ============================================================
# MAIN
# ============================================================

def main():
    sys.stdout.reconfigure(
        encoding="utf-8"
    )

    start = perf_counter()

    print(
        "Processing Germany postal codes..."
    )

    print(
        f"Shapely version: "
        f"{shapely.__version__}"
    )

    print(
        f"GEOS version: "
        f"{shapely.geos_version_string}"
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    PREVIEW_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    source_metadata = (
        inspect_source_metadata()
    )

    full_codes, original = (
        load_postal_codes()
    )

    state_names, state_geometries = (
        load_states()
    )

    state_assignments = assign_states(
        full_codes,
        original,
        state_names,
        state_geometries,
    )

    datasets = {}

    # --------------------------------------------------------
    # Full postal code dataset
    # --------------------------------------------------------

    simplified = simplify_full_coverage(
        full_codes,
        original,
    )

    geographic = convert_to_wgs84(
        simplified
    )

    del simplified

    full_data = build_geojson(
        full_codes,
        geographic,
        5,
        state_assignments,
        source_metadata,
    )

    codes, exported, metrics = (
        validate_export(
            full_data,
            original,
            5,
        )
    )

    datasets[5] = {
        "codes": codes,
        "geometries": exported,
        "data": full_data,
        "tolerance": (
            FULL_SIMPLIFICATION_TOLERANCE
        ),
        "metrics": metrics,
    }

    del geographic

    # --------------------------------------------------------
    # Postal code prefix datasets
    # --------------------------------------------------------

    for length in (4, 3, 2, 1):
        prefix_codes, prefix_original = (
            build_prefix_dataset(
                full_codes,
                original,
                length,
            )
        )

        geographic, tolerance = (
            simplify_prefix_coverage(
                prefix_codes,
                prefix_original,
                length,
            )
        )

        data = build_geojson(
            prefix_codes,
            geographic,
            length,
            state_assignments,
            source_metadata,
        )

        codes, exported, metrics = (
            validate_export(
                data,
                prefix_original,
                length,
            )
        )

        datasets[length] = {
            "codes": codes,
            "geometries": exported,
            "data": data,
            "tolerance": tolerance,
            "metrics": metrics,
        }

        del prefix_original
        del geographic

    # All five datasets must pass validation before
    # any production GeoJSON files are written.

    del original

    # --------------------------------------------------------
    # Write production files and previews
    # --------------------------------------------------------

    results = []

    for length in (5, 4, 3, 2, 1):
        print_section(
            f"EXPORT {length}-DIGIT DATASET"
        )

        dataset = datasets[length]

        size = write_geojson(
            dataset["data"],
            length,
        )

        render_preview(
            dataset["codes"],
            dataset["geometries"],
            length,
            dataset["tolerance"],
        )

        method = (
            f"{BASELINE_TOLERANCE}+"
            f"{dataset['tolerance']}m"
            if length == 5
            else f"{dataset['tolerance']}m"
        )

        results.append(
            {
                "filename": get_filename(length),

                "features": len(
                    dataset["codes"]
                ),

                "coordinates": coordinate_count(
                    dataset["geometries"]
                ),

                "method": method,
                "size": size,
            }
        )

        del datasets[length]

    print_summary(results)

    print_section("PROCESSING COMPLETE")

    print(
        f"Total time: "
        f"{perf_counter() - start:.2f} seconds"
    )


if __name__ == "__main__":
    main()
