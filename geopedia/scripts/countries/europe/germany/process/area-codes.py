"""
Generate Germany's production telephone area code datasets.

Produces:
    - Full area codes
    - 4-digit prefixes
    - 3-digit prefixes
    - 2-digit prefixes
    - 1-digit prefixes

All prefix datasets are derived from the same simplified
full area code coverage.

PNG previews are generated from the final exported geometries.
"""

import json
from collections import defaultdict, Counter
from pathlib import Path
from time import perf_counter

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


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/intermediate/countries/germany/area-codes"
    / "repaired-area-codes.geojson"
)

STATES_PATH = (
    ROOT
    / "public/data/countries/germany/geojson"
    / "states.geojson"
)

OUTPUT_DIR = (
    ROOT
    / "public/data/countries/germany/geojson"
)

PREVIEW_DIR = (
    ROOT
    / "data/intermediate/countries/germany/area-codes"
    / "previews"
)

SIMPLIFICATION_TOLERANCE = 100
COORDINATE_PRECISION = 6

EXPECTED_COUNTS = {
    5: 5200,
    4: 4145,
    3: 660,
    2: 78,
    1: 8,
}

MAX_WEIGHTED_CHANGE = 0.5
MAX_PERCENTILE_CHANGE = 1.0
MAX_INDIVIDUAL_CHANGE = 5.0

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


def print_section(title):
    print(f"\n{'=' * 70}")
    print(title)
    print("=" * 70)


def load_area_codes():
    with INPUT_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        data = json.load(file)

    records = sorted(
        data["features"],
        key=lambda feature: feature["properties"]["code"],
    )

    codes = [
        feature["properties"]["code"]
        for feature in records
    ]

    geometries = np.asarray([
        shape(feature["geometry"])
        for feature in records
    ], dtype=object)

    if len(set(codes)) != len(codes):
        raise RuntimeError(
            "Duplicate area codes detected."
        )

    validate_coverage(
        codes,
        geometries,
        EXPECTED_COUNTS[5],
    )

    return codes, geometries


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

        geometries.append(
            transform(
                TO_METRES.transform,
                shape(feature["geometry"]),
            )
        )

    return names, np.asarray(
        geometries,
        dtype=object,
    )


def validate_coverage(
    codes,
    geometries,
    expected_count,
):
    if len(codes) != expected_count:
        raise RuntimeError(
            f"Expected {expected_count:,} features, "
            f"found {len(codes):,}."
        )

    if len(geometries) != expected_count:
        raise RuntimeError(
            "Geometry count does not match code count."
        )

    if len(set(codes)) != expected_count:
        raise RuntimeError(
            "Duplicate feature identifiers."
        )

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
        geometry.geom_type not in (
            "Polygon",
            "MultiPolygon",
        )
        for geometry in geometries
    )

    coverage_valid = bool(
        shapely.coverage_is_valid(geometries)
    )

    print(f"Features: {len(codes):,}")
    print(f"Invalid geometries: {invalid_count:,}")
    print(f"Empty geometries: {empty_count:,}")
    print(f"Unsupported geometries: {unsupported_count:,}")
    print(f"Valid coverage: {coverage_valid}")

    if (
        invalid_count
        or empty_count
        or unsupported_count
        or not coverage_valid
    ):
        raise RuntimeError(
            "Coverage validation failed."
        )


def assign_states(
    codes,
    geometries,
    state_names,
    state_geometries,
):
    tree = STRtree(state_geometries)

    assignments = {}
    alignments = []

    for code, geometry in zip(
        codes,
        geometries,
    ):
        candidates = tree.query(
            geometry,
            predicate="intersects",
        )

        best_index = None
        best_area = 0.0

        for candidate in candidates:
            candidate = int(candidate)

            overlap = geometry.intersection(
                state_geometries[candidate]
            ).area

            if overlap > best_area:
                best_area = overlap
                best_index = candidate

        if best_index is None:
            raise RuntimeError(
                f"No federal state found for {code}."
            )

        assignments[code] = (
            state_names[best_index]
        )

        alignments.append(
            best_area / geometry.area * 100
        )

    print(
        f"Assigned area codes: "
        f"{len(assignments):,}"
    )

    print(
        f"Mean state alignment: "
        f"{np.mean(alignments):.6f}%"
    )

    print(
        f"Minimum state alignment: "
        f"{np.min(alignments):.6f}%"
    )

    print("\nArea codes per federal state:")

    for state, count in sorted(
        Counter(assignments.values()).items()
    ):
        print(f"  {state}: {count:,}")

    return assignments


def simplify_coverage(codes, geometries):
    simplified = shapely.coverage_simplify(
        geometries,
        tolerance=SIMPLIFICATION_TOLERANCE,
        simplify_boundary=True,
    )

    validate_coverage(
        codes,
        simplified,
        EXPECTED_COUNTS[5],
    )

    original_areas = shapely.area(geometries)

    changed_areas = shapely.area(
        shapely.symmetric_difference(
            geometries,
            simplified,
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

    percentile_change = float(
        np.percentile(relative_changes, 95)
    )

    worst_index = int(
        np.argmax(relative_changes)
    )

    maximum_change = float(
        relative_changes[worst_index]
    )

    original_coordinates = int(
        shapely.get_num_coordinates(
            geometries
        ).sum()
    )

    simplified_coordinates = int(
        shapely.get_num_coordinates(
            simplified
        ).sum()
    )

    print(
        f"Simplification tolerance: "
        f"{SIMPLIFICATION_TOLERANCE} m"
    )

    print(
        f"Original coordinates: "
        f"{original_coordinates:,}"
    )

    print(
        f"Simplified coordinates: "
        f"{simplified_coordinates:,}"
    )

    print(
        f"Coordinate reduction: "
        f"{1 - simplified_coordinates / original_coordinates:.4%}"
    )

    print(
        f"Area-weighted geographic change: "
        f"{weighted_change:.6f}%"
    )

    print(
        f"95th percentile geographic change: "
        f"{percentile_change:.6f}%"
    )

    print(
        f"Maximum geographic change: "
        f"{maximum_change:.6f}% "
        f"({codes[worst_index]})"
    )

    if (
        weighted_change > MAX_WEIGHTED_CHANGE
        or percentile_change > MAX_PERCENTILE_CHANGE
        or maximum_change > MAX_INDIVIDUAL_CHANGE
    ):
        raise RuntimeError(
            "Simplification exceeded accuracy thresholds."
        )

    return simplified


def convert_to_wgs84(geometries):
    geographic = np.asarray([
        transform(
            TO_WGS84.transform,
            geometry,
        )
        for geometry in geometries
    ], dtype=object)

    # Round every shared coordinate consistently.
    rounded = shapely.set_precision(
        geographic,
        grid_size=10 ** -COORDINATE_PRECISION,
        mode="valid_output",
    )

    return rounded


def build_prefix_dataset(
    codes,
    geometries,
    length,
):
    groups = defaultdict(list)

    for code, geometry in zip(
        codes,
        geometries,
    ):
        prefix = code[:length]

        groups[prefix].append(geometry)

    prefix_codes = sorted(groups)

    prefix_geometries = np.asarray([
        shapely.coverage_union_all(
            groups[prefix]
        )
        for prefix in prefix_codes
    ], dtype=object)

    validate_coverage(
        prefix_codes,
        prefix_geometries,
        EXPECTED_COUNTS[length],
    )

    return prefix_codes, prefix_geometries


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

    for prefix_length in range(1, length):
        properties[f"prefix{prefix_length}"] = (
            code[:prefix_length]
        )

    return properties


def round_coordinates(value):
    if isinstance(value, (tuple, list)):
        return [
            round_coordinates(item)
            for item in value
        ]

    if isinstance(value, float):
        return round(
            value,
            COORDINATE_PRECISION,
        )

    return value


def build_geojson(
    codes,
    geometries,
    length,
    state_assignments,
):
    features = []

    for code, geometry in zip(
        codes,
        geometries,
    ):
        geometry_data = mapping(geometry)

        geometry_data["coordinates"] = (
            round_coordinates(
                geometry_data["coordinates"]
            )
        )

        features.append({
            "type": "Feature",
            "id": code,
            "properties": build_properties(
                code,
                length,
                state_assignments,
            ),
            "geometry": geometry_data,
        })

    return {
        "type": "FeatureCollection",
        "features": features,
    }


def validate_export(
    data,
    length,
):
    codes = [
        feature["properties"]["code"]
        for feature in data["features"]
    ]

    geometries = np.asarray([
        shape(feature["geometry"])
        for feature in data["features"]
    ], dtype=object)

    validate_coverage(
        codes,
        geometries,
        EXPECTED_COUNTS[length],
    )

    print(
        f"Coordinates: "
        f"{shapely.get_num_coordinates(geometries).sum():,}"
    )

    return geometries


def get_filename(length):
    if length == 5:
        return "area-codes"

    return f"area-codes-{length}-digit"


def get_title(length):
    if length == 5:
        return "Germany — Full Area Codes"

    return (
        f"Germany — {length}-Digit "
        f"Area Code Prefixes"
    )


def get_display_code(
    code,
    length,
    complete_codes,
    longer_prefixes,
):
    if length == 5:
        return code

    if (
        code in complete_codes
        and code not in longer_prefixes
    ):
        return code

    return code.ljust(5, "-")


def write_geojson(data, length):
    output_path = (
        OUTPUT_DIR
        / f"{get_filename(length)}.geojson"
    )

    with output_path.open(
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

    print(f"GeoJSON: {output_path}")

    print(
        f"GeoJSON size: "
        f"{output_path.stat().st_size / 1_000_000:.4f} MB"
    )

    return output_path


def polygon_to_patch(polygon):
    # Opposite ring orientations ensure that holes
    # are rendered correctly by Matplotlib.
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
        coordinates = np.asarray(
            ring.coords
        )

        vertices.extend(coordinates)

        path_codes.extend([
            MplPath.MOVETO,
            *(
                [MplPath.LINETO]
                * (len(coordinates) - 2)
            ),
            MplPath.CLOSEPOLY,
        ])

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

    return [
        polygon_to_patch(polygon)
        for polygon in geometry.geoms
    ]


def render_preview(
    codes,
    geometries,
    length,
    complete_codes,
    longer_prefixes,
):
    projected = [
        transform(
            TO_METRES.transform,
            geometry,
        )
        for geometry in geometries
    ]

    figure_size = (
        PREVIEW_SIZE / PREVIEW_DPI
    )

    fig, ax = plt.subplots(
        figsize=(
            figure_size,
            figure_size,
        ),
        dpi=PREVIEW_DPI,
    )

    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    rng = np.random.default_rng(42)

    patches = []
    colors = []

    for index, geometry in enumerate(
        projected
    ):
        if length == 1:
            color = plt.get_cmap("Set2")(
                index % 8
            )
        else:
            color = plt.get_cmap("turbo")(
                rng.uniform(0.08, 0.92)
            )

        geometry_patches = (
            geometry_to_patches(geometry)
        )

        patches.extend(
            geometry_patches
        )

        colors.extend([
            color
        ] * len(geometry_patches))

    line_widths = {
        5: 0.10,
        4: 0.12,
        3: 0.25,
        2: 0.50,
        1: 0.85,
    }

    collection = PatchCollection(
        patches,
        facecolors=colors,
        edgecolors="#303030",
        linewidths=line_widths[length],
        antialiased=True,
    )

    ax.add_collection(collection)

    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.margins(0.025)
    ax.axis("off")

    if length <= 2:
        for code, geometry in zip(
            codes,
            projected,
        ):
            point = geometry.representative_point()

            label = get_display_code(
                code,
                length,
                complete_codes,
                longer_prefixes,
            )

            ax.text(
                point.x,
                point.y,
                label,
                fontsize=(
                    13 if length == 1 else 5.5
                ),
                ha="center",
                va="center",
                color="#111111",
                fontweight="bold",
                bbox={
                    "facecolor": "white",
                    "edgecolor": "none",
                    "alpha": 0.7,
                    "pad": 0.8,
                },
            )

    fig.suptitle(
        get_title(length),
        fontsize=20,
        fontweight="bold",
        y=0.965,
    )

    fig.text(
        0.5,
        0.925,
        (
            f"{len(codes):,} features"
            f" | {SIMPLIFICATION_TOLERANCE} m simplification"
        ),
        fontsize=11,
        ha="center",
        color="#555555",
    )

    fig.subplots_adjust(
        left=0.025,
        right=0.975,
        bottom=0.025,
        top=0.90,
    )

    output_path = (
        PREVIEW_DIR
        / f"{get_filename(length)}.png"
    )

    fig.savefig(
        output_path,
        dpi=PREVIEW_DPI,
        facecolor="white",
    )

    plt.close(fig)

    print(f"PNG: {output_path}")

    print(
        f"PNG size: "
        f"{output_path.stat().st_size / 1_000_000:.4f} MB"
    )


def main():
    start = perf_counter()

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    PREVIEW_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print_section("LOAD REPAIRED COVERAGE")

    codes, original = load_area_codes()

    complete_codes = set(codes)

    longer_prefixes = {
        code[:length]
        for code in codes
        for length in range(1, len(code))
    }

    print_section("ASSIGN FEDERAL STATES")

    state_names, state_geometries = (
        load_states()
    )

    state_assignments = assign_states(
        codes,
        original,
        state_names,
        state_geometries,
    )

    print_section("SIMPLIFY FULL COVERAGE")

    simplified = simplify_coverage(
        codes,
        original,
    )

    print_section("CONVERT TO WGS84")

    geographic = convert_to_wgs84(
        simplified
    )

    validate_coverage(
        codes,
        geographic,
        EXPECTED_COUNTS[5],
    )

    # Validate every dataset before writing any
    # production GeoJSON files.
    datasets = {}

    for length in (5, 4, 3, 2, 1):
        print_section(
            f"BUILD {length}-DIGIT DATASET"
        )

        if length == 5:
            dataset_codes = codes
            dataset_geometries = geographic
        else:
            (
                dataset_codes,
                dataset_geometries,
            ) = build_prefix_dataset(
                codes,
                geographic,
                length,
            )

        data = build_geojson(
            dataset_codes,
            dataset_geometries,
            length,
            state_assignments,
        )

        print("\nFinal export validation:")

        exported_geometries = validate_export(
            data,
            length,
        )

        datasets[length] = (
            dataset_codes,
            exported_geometries,
            data,
        )

    output_paths = []

    for length in (5, 4, 3, 2, 1):
        print_section(
            f"WRITE {length}-DIGIT DATASET"
        )

        (
            dataset_codes,
            dataset_geometries,
            data,
        ) = datasets[length]

        output_path = write_geojson(
            data,
            length,
        )

        output_paths.append(output_path)

        render_preview(
            dataset_codes,
            dataset_geometries,
            length,
            complete_codes,
            longer_prefixes,
        )

    print_section("FINAL SUMMARY")

    total_size = 0

    for length, output_path in zip(
        (5, 4, 3, 2, 1),
        output_paths,
    ):
        size = output_path.stat().st_size

        total_size += size

        print(
            f"{output_path.name}: "
            f"{EXPECTED_COUNTS[length]:,} features, "
            f"{size / 1_000_000:.4f} MB"
        )

    print(
        f"\nTotal GeoJSON size: "
        f"{total_size / 1_000_000:.4f} MB"
    )

    print("PNG previews generated: 5")

    print(
        f"Total processing time: "
        f"{perf_counter() - start:.2f} seconds"
    )

    print_section("PROCESSING COMPLETE")


if __name__ == "__main__":
    main()