"""
Vectorize the selected Iceland road numbering zone candidate.

Selected parameters:
    Gaussian sigma: 5 km
    Maximum road distance: 10 km
    Grid resolution: 500 m

Inputs:
    data/intermediate/countries/iceland/road-numbering/
        road-zone-candidates.npz
        filtered-numbered-roads.geojson

    data/raw/countries/iceland/humdata/
        isl_admin0.geojson

Outputs:
    data/intermediate/countries/iceland/road-numbering/
        initial-road-numbering-zones.geojson
        initial-road-numbering-zones.png
        component-inspection.txt

Dependencies:
    numpy
    rasterio
    scipy
    shapely
    pyproj
    matplotlib
    inspect/road-distribution.py

Usage:
    python scripts/countries/europe/iceland/process/vectorize-road-numbering-zones.py
"""

import importlib.util
import json
import time
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from matplotlib.collections import LineCollection
from matplotlib.patches import Patch, PathPatch
from matplotlib.path import Path as MatplotlibPath

from pyproj import CRS, Transformer

from rasterio.features import shapes
from rasterio.transform import Affine

from shapely import (
    coverage_is_valid,
    intersects,
    points,
)
from shapely.geometry import (
    mapping,
    shape,
)
from shapely.geometry.polygon import orient
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = (
    ROOT
    / "data/intermediate/countries/iceland/road-numbering"
)

CANDIDATE_PATH = DATA_DIR / "road-zone-candidates.npz"

ROADS_PATH = DATA_DIR / "filtered-numbered-roads.geojson"

OUTPUT_PATH = (
    DATA_DIR / "initial-road-numbering-zones.geojson"
)

PLOT_PATH = (
    DATA_DIR / "initial-road-numbering-zones.png"
)

REPORT_PATH = (
    DATA_DIR / "component-inspection.txt"
)

DISTRIBUTION_PATH = (
    Path(__file__).resolve().parent.parent
    / "inspect/road-distribution.py"
)

SPEC = importlib.util.spec_from_file_location(
    "road_distribution",
    DISTRIBUTION_PATH,
)

distribution = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(distribution)

inspection = distribution.inspection


SIGMA_KM = 5
MAXIMUM_DISTANCE_KM = 10

PREFIXES = list(range(2, 10))

PREFIX_COLORS = distribution.PREFIX_COLORS

AREA_EPSILON = 1e-6
LENGTH_EPSILON = 1e-6


def print_heading(title):
    inspection.print_heading(title)


def polygonal_geometry(geometry):
    polygons = list(
        inspection.iter_polygons(geometry)
    )

    if not polygons:
        raise ValueError(
            "Geometry contains no polygonal components"
        )

    result = unary_union(polygons)

    if result.is_empty:
        raise ValueError("Empty polygonal geometry")

    if not result.is_valid:
        raise ValueError("Invalid polygonal geometry")

    return result


def count_coordinates(geometry):
    return sum(
        len(polygon.exterior.coords)
        + sum(
            len(ring.coords)
            for ring in polygon.interiors
        )
        for polygon in inspection.iter_polygons(
            geometry
        )
    )


def load_candidate():
    print_heading("LOADING SELECTED CANDIDATE")

    with np.load(
        CANDIDATE_PATH,
        allow_pickle=False,
    ) as data:
        sigma_indices = np.flatnonzero(
            np.isclose(
                data["sigmas_km"],
                SIGMA_KM,
            )
        )

        distance_indices = np.flatnonzero(
            np.isclose(
                data["maximum_distances_km"],
                MAXIMUM_DISTANCE_KM,
            )
        )

        if len(sigma_indices) != 1:
            raise ValueError(
                "Selected sigma was not found"
            )

        if len(distance_indices) != 1:
            raise ValueError(
                "Selected distance was not found"
            )

        sigma_index = int(sigma_indices[0])
        distance_index = int(distance_indices[0])

        original_candidate = data["candidates"][
            sigma_index,
            distance_index,
        ]

        classification = data["classifications"][
            sigma_index
        ]

        distances = data["nearest_road_distances"]

        # Do not apply the national raster mask.
        # Clip to the actual vector coastline later.
        labels = np.where(
            distances <= MAXIMUM_DISTANCE_KM * 1000,
            classification,
            0,
        ).astype(np.uint8)

        candidate = {
            "labels": labels,

            "original_candidate":
                original_candidate,

            "grid_size":
                float(data["grid_size"].item()),

            "x_min":
                float(data["x_min"].item()),

            "y_min":
                float(data["y_min"].item()),

            "sample_coordinates":
                data["sample_coordinates"],

            "sample_prefixes":
                data["sample_prefixes"],

            "sample_lengths":
                data["sample_lengths"],

            "sample_categories":
                data["sample_categories"],

            "category_names":
                data["category_names"],

            "projected_crs":
                CRS.from_user_input(
                    data["projected_crs"].item()
                ),
        }

    if not candidate["projected_crs"].equals(
        inspection.EQUAL_AREA_CRS
    ):
        raise ValueError(
            "Candidate CRS does not match national CRS"
        )

    assigned_cells = np.count_nonzero(
        original_candidate >= 2
    )

    cell_area = candidate["grid_size"] ** 2

    print(f"Sigma: {SIGMA_KM} km")

    print(
        f"Maximum road distance: "
        f"{MAXIMUM_DISTANCE_KM} km"
    )

    print(
        f"Grid resolution: "
        f"{candidate['grid_size']:g} m"
    )

    print(f"Grid shape: {labels.shape}")

    print(
        f"Original assigned raster area: "
        f"{assigned_cells * cell_area / 1e6:,.3f} km²"
    )

    return candidate


def vectorize_candidate(candidate, national):
    print_heading("VECTORIZING ROAD NUMBERING ZONES")

    labels = candidate["labels"]
    grid_size = candidate["grid_size"]

    # The saved NumPy grid is south-to-north.
    # A positive Y scale preserves that orientation.
    affine = Affine(
        grid_size,
        0,
        candidate["x_min"],
        0,
        grid_size,
        candidate["y_min"],
    )

    polygons_by_prefix = defaultdict(list)

    for geometry_data, value in shapes(
        labels,
        mask=labels >= 2,
        connectivity=4,
        transform=affine,
    ):
        prefix = int(value)

        if prefix not in PREFIXES:
            raise ValueError(
                f"Unexpected prefix: {prefix}"
            )

        geometry = shape(geometry_data)

        if geometry.is_empty:
            continue

        polygons_by_prefix[prefix].append(
            geometry
        )

    records = []

    for prefix in PREFIXES:
        polygons = polygons_by_prefix[prefix]

        if not polygons:
            raise ValueError(
                f"No raster polygons for prefix {prefix}"
            )

        dissolved = unary_union(polygons)

        clipped = dissolved.intersection(
            national
        )

        geometry = polygonal_geometry(clipped)

        records.append({
            "prefix": prefix,
            "geometry": geometry,
        })

        print(
            f"Prefix {prefix}: "
            f"{len(polygons):>5,} raster components | "
            f"{len(list(inspection.iter_polygons(geometry))):>5,} "
            "clipped components | "
            f"{geometry.area / 1e6:>12,.3f} km²"
        )

    return records


def validate_geometries(records, national):
    print_heading("GEOMETRY AND COVERAGE VALIDATION")

    geometries = [
        record["geometry"]
        for record in records
    ]

    prefixes = [
        record["prefix"]
        for record in records
    ]

    if sorted(prefixes) != PREFIXES:
        raise ValueError(
            "Unexpected or duplicate prefixes"
        )

    invalid = sum(
        not geometry.is_valid
        for geometry in geometries
    )

    empty = sum(
        geometry.is_empty
        for geometry in geometries
    )

    if invalid or empty:
        raise ValueError(
            "Invalid or empty zone geometries"
        )

    valid_coverage = bool(
        coverage_is_valid(
            np.asarray(
                geometries,
                dtype=object,
            )
        )
    )

    union = unary_union(geometries)

    summed_area = sum(
        geometry.area
        for geometry in geometries
    )

    overlap = max(
        0.0,
        summed_area - union.area,
    )

    outside = union.difference(
        national
    ).area

    unassigned = national.difference(
        union
    )

    coverage = (
        union.area / national.area * 100
    )

    component_count = sum(
        len(
            list(
                inspection.iter_polygons(
                    geometry
                )
            )
        )
        for geometry in geometries
    )

    coordinate_count = sum(
        count_coordinates(geometry)
        for geometry in geometries
    )

    print(f"Features: {len(records)}")
    print(f"Polygon components: {component_count:,}")
    print(f"Coordinates: {coordinate_count:,}")
    print(f"Invalid geometries: {invalid}")
    print(f"Empty geometries: {empty}")
    print(f"Valid coverage: {valid_coverage}")

    print(
        f"\nNational area: "
        f"{national.area / 1e6:,.6f} km²"
    )

    print(
        f"Assigned area: "
        f"{union.area / 1e6:,.6f} km²"
    )

    print(
        f"Unassigned area: "
        f"{unassigned.area / 1e6:,.6f} km²"
    )

    print(f"National coverage: {coverage:.6f}%")

    print(
        f"Internal overlap: "
        f"{overlap / 1e6:.9f} km²"
    )

    print(
        f"Outside national boundary: "
        f"{outside / 1e6:.9f} km²"
    )

    if overlap > 1:
        raise ValueError(
            "Road zones contain overlapping territory"
        )

    if outside > 1:
        raise ValueError(
            "Road zones extend outside Iceland"
        )

    if not valid_coverage:
        print(
            "WARNING: Coverage has non-matching "
            "shared edges. Inspect before final export."
        )

    return union, unassigned


def load_roads(projected_crs):
    print_heading("LOADING FILTERED ROAD GEOMETRIES")

    transformer = Transformer.from_crs(
        "EPSG:4326",
        projected_crs,
        always_xy=True,
    )

    with ROADS_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        data = json.load(file)

    records = []

    for feature in data["features"]:
        properties = feature["properties"]

        geometry = transform(
            transformer.transform,
            shape(feature["geometry"]),
        )

        for line in distribution.iter_lines(
            geometry
        ):
            if line.length <= 0:
                continue

            records.append({
                "geometry": line,

                "prefix":
                    int(properties["prefix"]),

                "category":
                    properties["category"],

                "ref":
                    properties["ref"],
            })

    print(f"Line features: {len(records):,}")

    print(
        f"Road length: "
        f"{sum(r['geometry'].length for r in records) / 1000:,.3f} km"
    )

    return records


def evaluate_road_agreement(records, candidate):
    print_heading("VECTOR ROAD SAMPLE AGREEMENT")

    sample_points = points(
        candidate["sample_coordinates"]
    )

    sample_prefixes = candidate["sample_prefixes"]
    sample_lengths = candidate["sample_lengths"]

    geometries = [
        record["geometry"]
        for record in records
    ]

    tree = STRtree(geometries)

    matches = tree.query(
        sample_points,
        predicate="intersects",
    )

    covered = np.zeros(
        len(sample_points),
        dtype=bool,
    )

    correct = np.zeros(
        len(sample_points),
        dtype=bool,
    )

    match_counts = np.zeros(
        len(sample_points),
        dtype=np.int32,
    )

    zone_prefixes = np.asarray([
        record["prefix"]
        for record in records
    ])

    sample_indices = matches[0]
    zone_indices = matches[1]

    covered[sample_indices] = True

    np.add.at(
        match_counts,
        sample_indices,
        1,
    )

    correct_indices = sample_indices[
        zone_prefixes[zone_indices]
        == sample_prefixes[sample_indices]
    ]

    correct[correct_indices] = True

    total_length = sample_lengths.sum()

    covered_length = sample_lengths[
        covered
    ].sum()

    correct_length = sample_lengths[
        correct
    ].sum()

    incorrect_length = sample_lengths[
        covered & ~correct
    ].sum()

    unassigned_length = sample_lengths[
        ~covered
    ].sum()

    print(f"Samples: {len(sample_points):,}")

    print(
        f"Represented road length: "
        f"{total_length / 1000:,.3f} km"
    )

    print(
        f"Covered road length: "
        f"{covered_length / 1000:,.3f} km"
    )

    print(
        f"Correct road length: "
        f"{correct_length / 1000:,.3f} km"
    )

    print(
        f"Incorrect road length: "
        f"{incorrect_length / 1000:,.3f} km"
    )

    print(
        f"Unassigned road length: "
        f"{unassigned_length / 1000:,.3f} km"
    )

    print(
        f"Road coverage: "
        f"{covered_length / total_length * 100:.6f}%"
    )

    print(
        f"Overall agreement: "
        f"{correct_length / total_length * 100:.6f}%"
    )

    print(
        f"Samples intersecting multiple zones: "
        f"{np.count_nonzero(match_counts > 1):,}"
    )

    print("\nAgreement by prefix:")

    for prefix in PREFIXES:
        mask = sample_prefixes == prefix

        length = sample_lengths[mask].sum()

        matching = sample_lengths[
            mask & correct
        ].sum()

        assigned = sample_lengths[
            mask & covered
        ].sum()

        print(
            f"  {prefix}: "
            f"{matching / 1000:>10,.3f} / "
            f"{length / 1000:>10,.3f} km | "
            f"Agreement: {matching / length * 100:>9.4f}% | "
            f"Coverage: {assigned / length * 100:>9.4f}%"
        )

    print("\nAgreement by category:")

    for index, category in enumerate(
        candidate["category_names"]
    ):
        mask = (
            candidate["sample_categories"]
            == index
        )

        length = sample_lengths[mask].sum()

        matching = sample_lengths[
            mask & correct
        ].sum()

        print(
            f"  {category:<12} "
            f"{matching / length * 100:.6f}%"
        )


def inspect_components(
    records,
    national,
    unassigned,
    roads,
):
    print_heading("INSPECTING POLYGON COMPONENTS")

    road_geometries = [
        record["geometry"]
        for record in roads
    ]

    road_tree = STRtree(road_geometries)

    zone_geometries = {
        record["prefix"]: record["geometry"]
        for record in records
    }

    national_boundary = national.boundary
    unassigned_boundary = unassigned.boundary

    components = []

    for record in records:
        prefix = record["prefix"]

        polygons = sorted(
            inspection.iter_polygons(
                record["geometry"]
            ),
            key=lambda polygon: polygon.area,
            reverse=True,
        )

        for index, polygon in enumerate(
            polygons,
            start=1,
        ):
            components.append({
                "prefix": prefix,
                "component": index,
                "geometry": polygon,
                "area": polygon.area,
                "primary": index == 1,
            })

    print(
        f"Total components: {len(components):,}"
    )

    print(
        "Calculating component road support "
        "and shared boundaries..."
    )

    for component in components:
        prefix = component["prefix"]
        geometry = component["geometry"]

        road_lengths = defaultdict(float)
        road_refs = defaultdict(set)

        indices = road_tree.query(
            geometry,
            predicate="intersects",
        )

        for road_index in indices:
            road = roads[int(road_index)]

            length = geometry.intersection(
                road["geometry"]
            ).length

            if length <= LENGTH_EPSILON:
                continue

            road_prefix = road["prefix"]

            road_lengths[road_prefix] += length

            road_refs[road_prefix].add(
                road["ref"]
            )

        matching_length = road_lengths.get(prefix, 0.0)

        total_length = sum(
            road_lengths.values()
        )

        competing_length = (
            total_length - matching_length
        )

        shared_boundaries = {}

        for other_prefix, other_geometry in (
            zone_geometries.items()
        ):
            if other_prefix == prefix:
                continue

            if not intersects(
                geometry,
                other_geometry,
            ):
                continue

            length = geometry.boundary.intersection(
                other_geometry.boundary
            ).length

            if length > LENGTH_EPSILON:
                shared_boundaries[
                    other_prefix
                ] = length

        national_edge = (
            geometry.boundary.intersection(
                national_boundary
            ).length
        )

        unassigned_edge = (
            geometry.boundary.intersection(
                unassigned_boundary
            ).length
        )

        if component["primary"]:
            category = "primary"

        elif matching_length > LENGTH_EPSILON:
            category = "supported_secondary"

        elif shared_boundaries:
            category = "unsupported_shared_edge"

        elif national_edge > LENGTH_EPSILON:
            category = "unsupported_coastal"

        else:
            category = "unsupported_inland"

        component.update({
            "category": category,

            "matching_length": matching_length,

            "competing_length": competing_length,

            "total_length": total_length,

            "road_lengths": dict(road_lengths),

            "road_refs": dict(road_refs),

            "shared_boundaries": shared_boundaries,

            "national_edge": national_edge,

            "unassigned_edge": unassigned_edge,
        })

    return components


def write_component_report(components):
    print_heading("COMPONENT SUMMARY")

    categories = [
        "primary",
        "supported_secondary",
        "unsupported_shared_edge",
        "unsupported_coastal",
        "unsupported_inland",
    ]

    lines = []

    def report(text=""):
        lines.append(text)

    report("=" * 100)
    report("ICELAND ROAD NUMBERING COMPONENT INSPECTION")
    report("=" * 100)

    report(
        f"Sigma: {SIGMA_KM} km"
    )

    report(
        f"Maximum distance: "
        f"{MAXIMUM_DISTANCE_KM} km"
    )

    report()

    header = (
        f"{'Category':<30}"
        f"{'Components':>12}"
        f"{'Area km²':>18}"
        f"{'Matching km':>18}"
        f"{'Competing km':>18}"
    )

    print(header)
    print("-" * 96)

    report(header)
    report("-" * 96)

    for category in categories:
        group = [
            component
            for component in components
            if component["category"] == category
        ]

        line = (
            f"{category:<30}"
            f"{len(group):>12,}"
            f"{sum(c['area'] for c in group) / 1e6:>18,.6f}"
            f"{sum(c['matching_length'] for c in group) / 1000:>18,.3f}"
            f"{sum(c['competing_length'] for c in group) / 1000:>18,.3f}"
        )

        print(line)
        report(line)

    print("\nComponents by prefix:")

    report()
    report("COMPONENTS BY PREFIX")

    for prefix in PREFIXES:
        group = [
            component
            for component in components
            if component["prefix"] == prefix
        ]

        supported = sum(
            component["category"]
            == "supported_secondary"
            for component in group
        )

        unsupported = sum(
            component["category"].startswith(
                "unsupported"
            )
            for component in group
        )

        line = (
            f"  {prefix}: "
            f"{len(group):>5,} components | "
            f"{supported:>4,} supported secondary | "
            f"{unsupported:>5,} unsupported"
        )

        print(line)
        report(line)

    report()
    report("=" * 100)
    report("DETAILED COMPONENT INSPECTION")
    report("=" * 100)

    for component in components:
        prefix = component["prefix"]
        index = component["component"]

        report()
        report(
            f"Prefix {prefix} | Component {index}"
        )

        report(
            f"  Category: {component['category']}"
        )

        report(
            f"  Area: "
            f"{component['area'] / 1e6:,.9f} km²"
        )

        report(
            f"  Matching road length: "
            f"{component['matching_length'] / 1000:,.6f} km"
        )

        report(
            f"  Competing road length: "
            f"{component['competing_length'] / 1000:,.6f} km"
        )

        report(
            f"  National boundary: "
            f"{component['national_edge'] / 1000:,.6f} km"
        )

        report(
            f"  Unassigned boundary: "
            f"{component['unassigned_edge'] / 1000:,.6f} km"
        )

        if component["shared_boundaries"]:
            report("  Neighboring zones:")

            for neighbor, length in sorted(
                component["shared_boundaries"].items(),
                key=lambda item: item[1],
                reverse=True,
            ):
                report(
                    f"    {neighbor}: "
                    f"{length / 1000:,.6f} km"
                )

        else:
            report("  Neighboring zones: None")

        if component["road_lengths"]:
            report("  Roads by prefix:")

            for road_prefix, length in sorted(
                component["road_lengths"].items()
            ):
                refs = sorted(
                    component["road_refs"].get(
                        road_prefix,
                        set(),
                    )
                )

                report(
                    f"    {road_prefix}: "
                    f"{length / 1000:,.6f} km | "
                    f"{len(refs)} references"
                )

                # Full reference lists are useful for
                # secondary components, but unnecessary
                # for the eight primary components.
                if not component["primary"]:
                    report(
                        f"      {', '.join(refs)}"
                    )

        else:
            report("  Roads: None")

    REPORT_PATH.write_text(
        "\n".join(lines) + "\n",
        encoding="utf-8",
    )

    print(
        f"\nReport: {REPORT_PATH.relative_to(ROOT)}"
    )


def create_polygon_patch(
    polygon,
    facecolor,
    edgecolor="none",
    linewidth=0,
):
    polygon = orient(
        polygon,
        sign=1.0,
    )

    vertices = []
    codes = []

    for ring in [
        polygon.exterior,
        *polygon.interiors,
    ]:
        coordinates = (
            np.asarray(ring.coords) / 1000
        )

        ring_codes = np.full(
            len(coordinates),
            MatplotlibPath.LINETO,
            dtype=np.uint8,
        )

        ring_codes[0] = MatplotlibPath.MOVETO
        ring_codes[-1] = MatplotlibPath.CLOSEPOLY

        vertices.extend(coordinates)
        codes.extend(ring_codes)

    path = MatplotlibPath(
        vertices,
        codes,
    )

    return PathPatch(
        path,
        facecolor=facecolor,
        edgecolor=edgecolor,
        linewidth=linewidth,
    )


def create_plot(
    records,
    national,
    roads,
    assigned,
):
    print_heading("CREATING VECTOR ZONE PLOT")

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(22, 10),
    )

    national_polygons = list(
        inspection.iter_polygons(national)
    )

    for ax in axes:
        for polygon in national_polygons:
            ax.add_patch(
                create_polygon_patch(
                    polygon,
                    facecolor="#D5D5D5",
                )
            )

        for record in records:
            color = PREFIX_COLORS[
                str(record["prefix"])
            ]

            for polygon in (
                inspection.iter_polygons(
                    record["geometry"]
                )
            ):
                ax.add_patch(
                    create_polygon_patch(
                        polygon,
                        facecolor=color,
                    )
                )

        coastline = [
            np.asarray(polygon.exterior.coords)
            / 1000
            for polygon in national_polygons
        ]

        ax.add_collection(
            LineCollection(
                coastline,
                colors="#777777",
                linewidths=0.25,
                alpha=0.7,
            )
        )

        min_x, min_y, max_x, max_y = (
            value / 1000
            for value in national.bounds
        )

        ax.set_xlim(
            min_x - 8,
            max_x + 8,
        )

        ax.set_ylim(
            min_y - 8,
            max_y + 8,
        )

        ax.set_aspect("equal")
        ax.set_axis_off()

    axes[0].set_title(
        "Initial vector regions",
        fontsize=15,
    )

    axes[1].set_title(
        "Regions with numbered roads",
        fontsize=15,
    )

    for prefix in PREFIXES:
        lines = [
            np.asarray(road["geometry"].coords)
            / 1000
            for road in roads
            if road["prefix"] == prefix
        ]

        # Dark outlines make roads visible against
        # their matching polygon colors.
        axes[1].add_collection(
            LineCollection(
                lines,
                colors="#222222",
                linewidths=1.2,
                alpha=0.65,
            )
        )

        axes[1].add_collection(
            LineCollection(
                lines,
                colors=PREFIX_COLORS[str(prefix)],
                linewidths=0.65,
                alpha=1.0,
            )
        )

    handles = [
        Patch(
            facecolor=PREFIX_COLORS[str(prefix)],
            label=str(prefix),
        )
        for prefix in PREFIXES
    ]

    handles.append(
        Patch(
            facecolor="#D5D5D5",
            label="Unassigned",
        )
    )

    fig.legend(
        handles=handles,
        loc="lower center",
        ncol=9,
        frameon=False,
        fontsize=13,
    )

    coverage = (
        assigned.area / national.area * 100
    )

    fig.suptitle(
        "Iceland — Initial Road Numbering Zones\n"
        f"Sigma {SIGMA_KM} km | "
        f"Maximum distance {MAXIMUM_DISTANCE_KM} km | "
        f"Coverage {coverage:.2f}%",
        fontsize=20,
    )

    fig.tight_layout(
        rect=[0, 0.05, 1, 0.91]
    )

    fig.savefig(
        PLOT_PATH,
        dpi=180,
        bbox_inches="tight",
        facecolor="white",
    )

    plt.close(fig)

    print(
        f"Plot: {PLOT_PATH.relative_to(ROOT)}"
    )


def export_geojson(records, projected_crs):
    print_heading("EXPORTING INITIAL GEOJSON")

    transformer = Transformer.from_crs(
        projected_crs,
        "EPSG:4326",
        always_xy=True,
    )

    features = []
    exported_geometries = []

    for record in records:
        prefix = str(record["prefix"])

        geometry = transform(
            transformer.transform,
            record["geometry"],
        )

        if geometry.is_empty:
            raise ValueError(
                f"Empty exported zone {prefix}"
            )

        if not geometry.is_valid:
            raise ValueError(
                f"Invalid exported zone {prefix}"
            )

        exported_geometries.append(
            geometry
        )

        features.append({
            "type": "Feature",

            "id": prefix,

            "properties": {
                "zone": prefix,
            },

            "geometry": mapping(geometry),
        })

    valid_coverage = bool(
        coverage_is_valid(
            np.asarray(
                exported_geometries,
                dtype=object,
            )
        )
    )

    collection = {
        "type": "FeatureCollection",
        "features": features,
    }

    with OUTPUT_PATH.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            collection,
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    print(
        f"Output: {OUTPUT_PATH.relative_to(ROOT)}"
    )

    print(f"Features: {len(features)}")

    print(
        f"File size: "
        f"{OUTPUT_PATH.stat().st_size / 1e6:.4f} MB"
    )

    print(
        f"Valid WGS84 coverage: {valid_coverage}"
    )


def main():
    start_time = time.perf_counter()

    print_heading(
        "ICELAND ROAD NUMBERING ZONE VECTORIZATION"
    )

    national = distribution.load_national_boundary()

    candidate = load_candidate()

    records = vectorize_candidate(
        candidate,
        national,
    )

    assigned, unassigned = validate_geometries(
        records,
        national,
    )

    evaluate_road_agreement(
        records,
        candidate,
    )

    roads = load_roads(
        candidate["projected_crs"]
    )

    components = inspect_components(
        records,
        national,
        unassigned,
        roads,
    )

    write_component_report(components)

    create_plot(
        records,
        national,
        roads,
        assigned,
    )

    export_geojson(
        records,
        candidate["projected_crs"],
    )

    print_heading("VECTORIZATION COMPLETE")

    print("Road numbering zones: 8")

    print(
        f"Polygon components: {len(components):,}"
    )

    print(
        f"National coverage: "
        f"{assigned.area / national.area * 100:.6f}%"
    )

    print("No components were reassigned.")
    print("No holes were filled.")
    print("No simplification was applied.")
    print("No raw source files were modified.")
    print("No public GeoJSON files were written.")

    print(
        f"Elapsed: "
        f"{time.perf_counter() - start_time:.2f}s"
    )


if __name__ == "__main__":
    main()