"""
Generate modern Great Britain road numbering zones from the
geographic distribution of numbered OpenStreetMap A and B roads.

Uses length-weighted road sampling and Gaussian-smoothed spatial
classification to identify the dominant numbering zone.

Inputs:
    data/intermediate/countries/united-kingdom/roads/
        osm-numbered-roads.geojson

    data/raw/countries/united-kingdom/geoportal/
        Countries_December_2025_Boundaries_UK_BUC_-918771479078180128.geojson

Outputs:
    data/intermediate/countries/united-kingdom/roads/
        preliminary-road-numbering-zones.geojson
        preliminary-road-numbering-zones.png

Usage:
    python scripts/countries/europe/united-kingdom/process/generate-road-numbering-zones.py
"""

import json
import math
import time
from pathlib import Path

import ijson
import matplotlib.pyplot as plt
import numpy as np
import shapely
from matplotlib.patches import Patch
from pyproj import Transformer
from scipy.ndimage import gaussian_filter, distance_transform_edt
from shapely.geometry import shape, mapping, box
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[5]

ROADS_PATH = (
    ROOT
    / "data/intermediate/countries/united-kingdom/roads"
    / "osm-numbered-roads.geojson"
)

BOUNDARIES_PATH = (
    ROOT
    / "data/raw/countries/united-kingdom/geoportal"
    / "Countries_December_2025_Boundaries_UK_BUC_-918771479078180128.geojson"
)

OUTPUT_DIR = ROADS_PATH.parent



COUNTRY_IDS = {
    "E92000001",
    "S92000003",
    "W92000004",
}

ZONES = tuple("123456789")

ZONE_COLORS = {
    "1": "#e41a1c",
    "2": "#377eb8",
    "3": "#4daf4a",
    "4": "#984ea3",
    "5": "#ff7f00",
    "6": "#a65628",
    "7": "#f781bf",
    "8": "#00bfc4",
    "9": "#808000",
}

PRINCIPAL_REFS = {
    f"A{zone}"
    for zone in ZONES
}

SAMPLE_INTERVAL = 250
GRID_RESOLUTION = 500
SMOOTHING_SIGMA = 10000

OUTPUT_PATH = (
    OUTPUT_DIR
    / f"preliminary-road-numbering-zones-{SMOOTHING_SIGMA}m.geojson"
)

MAP_PATH = (
    OUTPUT_DIR
    / f"preliminary-road-numbering-zones-{SMOOTHING_SIGMA}m.png"
)

A_ROAD_WEIGHT = 1.0
B_ROAD_WEIGHT = 1.0

EXCLUDE_PRINCIPAL_ROADS = True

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


def unproject_geometry(geometry):
    """Convert metric geometry back into WGS84."""
    return transform(
        INVERSE_TRANSFORMER.transform,
        geometry,
    )


def iter_lines(geometry):
    """Yield individual LineStrings."""
    if geometry.is_empty:
        return

    if geometry.geom_type == "LineString":
        yield geometry

    elif geometry.geom_type in {
        "MultiLineString",
        "GeometryCollection",
    }:
        for part in geometry.geoms:
            yield from iter_lines(part)


def iter_polygons(geometry):
    """Yield individual polygons."""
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
    """Load and dissolve the Great Britain land boundary."""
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
        raise ValueError("Missing constituent country boundaries")

    boundary = shapely.union_all(geometries)

    if not boundary.is_valid:
        raise ValueError("Invalid Great Britain boundary")

    return boundary


def create_grid(boundary):
    """Create a regular metric grid covering Great Britain."""
    min_x, min_y, max_x, max_y = boundary.bounds

    padding = SMOOTHING_SIGMA * 4

    min_x = math.floor(
        (min_x - padding) / GRID_RESOLUTION
    ) * GRID_RESOLUTION

    min_y = math.floor(
        (min_y - padding) / GRID_RESOLUTION
    ) * GRID_RESOLUTION

    width = math.ceil(
        (max_x + padding - min_x) / GRID_RESOLUTION
    )

    height = math.ceil(
        (max_y + padding - min_y) / GRID_RESOLUTION
    )

    return min_x, min_y, width, height


def sample_line(line):
    """
    Sample a road at approximately regular intervals.

    Each sample represents an equal portion of the line's length,
    preventing short OSM ways from receiving excessive weight.
    """
    length = line.length

    if length <= 0:
        return None, 0

    count = max(
        1,
        math.ceil(length / SAMPLE_INTERVAL),
    )

    represented_length = length / count

    distances = (
        np.arange(count, dtype=np.float64) + 0.5
    ) * represented_length

    points = shapely.line_interpolate_point(
        line,
        distances,
    )

    coordinates = shapely.get_coordinates(points)

    return coordinates, represented_length


def accumulate_samples(
    boundary,
    min_x,
    min_y,
    width,
    height,
):
    """Accumulate road length into zone-specific density grids."""
    density = np.zeros(
        (9, height, width),
        dtype=np.float64,
    )

    validation = np.zeros_like(density)

    principal_validation = np.zeros_like(density)

    total_features = 0
    retained_features = 0
    principal_features = 0
    total_samples = 0

    shapely.prepare(boundary)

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

            zone_index = int(properties["zone"]) - 1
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

            lines = list(iter_lines(geometry))

            if not lines:
                continue

            retained_features += 1

            if is_principal:
                principal_features += 1

            road_weight = (
                A_ROAD_WEIGHT
                if road_class == "A"
                else B_ROAD_WEIGHT
            )

            for line in lines:
                coordinates, represented_length = sample_line(line)

                if coordinates is None:
                    continue

                columns = np.floor(
                    (coordinates[:, 0] - min_x)
                    / GRID_RESOLUTION
                ).astype(np.int32)

                rows = np.floor(
                    (coordinates[:, 1] - min_y)
                    / GRID_RESOLUTION
                ).astype(np.int32)

                valid = (
                    (columns >= 0)
                    & (columns < width)
                    & (rows >= 0)
                    & (rows < height)
                )

                rows = rows[valid]
                columns = columns[valid]

                total_samples += len(rows)

                np.add.at(
                    validation[zone_index],
                    (rows, columns),
                    represented_length,
                )

                if is_principal:
                    np.add.at(
                        principal_validation[zone_index],
                        (rows, columns),
                        represented_length,
                    )

                if (
                    EXCLUDE_PRINCIPAL_ROADS
                    and is_principal
                ):
                    continue

                np.add.at(
                    density[zone_index],
                    (rows, columns),
                    represented_length * road_weight,
                )

    print("\nROAD SAMPLING")
    print("=" * 70)

    print(f"Total features:          {total_features:,}")
    print(f"Retained features:       {retained_features:,}")
    print(f"Principal road features: {principal_features:,}")
    print(f"Total samples:           {total_samples:,}")

    return density, validation, principal_validation


def classify_grid(density):
    """Classify cells using Gaussian-smoothed road density."""
    sigma_cells = SMOOTHING_SIGMA / GRID_RESOLUTION

    smoothed = np.empty_like(density)

    for zone_index in range(9):
        print(f"Smoothing zone {zone_index + 1}...")

        smoothed[zone_index] = gaussian_filter(
            density[zone_index],
            sigma=sigma_cells,
            mode="constant",
            cval=0,
            truncate=4.0,
        )

    labels = np.argmax(
        smoothed,
        axis=0,
    ).astype(np.uint8) + 1

    total_density = smoothed.sum(axis=0)

    unsupported = total_density <= 0

    if np.all(unsupported):
        raise ValueError("No road density available")

    unsupported_count = int(
        np.count_nonzero(unsupported)
    )

    # Remote areas outside the smoothing radius inherit the
    # classification of the nearest supported grid cell.
    if unsupported_count:
        nearest = distance_transform_edt(
            unsupported,
            return_distances=False,
            return_indices=True,
        )

        labels[unsupported] = labels[
            nearest[0][unsupported],
            nearest[1][unsupported],
        ]

    print(
        f"Unsupported grid cells filled: "
        f"{unsupported_count:,}"
    )

    return labels


def polygonize_grid(
    labels,
    boundary,
    min_x,
    min_y,
):
    """
    Convert classified grid cells into polygons.

    Consecutive cells belonging to the same zone are combined
    into horizontal rectangles before dissolving.
    """
    height, width = labels.shape

    rectangles = {
        zone: []
        for zone in ZONES
    }

    for row_index in range(height):
        row = labels[row_index]

        transitions = np.flatnonzero(
            row[1:] != row[:-1]
        ) + 1

        starts = np.concatenate(
            ([0], transitions)
        )

        ends = np.concatenate(
            (transitions, [width])
        )

        bottom = (
            min_y + row_index * GRID_RESOLUTION
        )

        top = bottom + GRID_RESOLUTION

        for start, end in zip(starts, ends):
            zone = str(row[start])

            left = min_x + start * GRID_RESOLUTION
            right = min_x + end * GRID_RESOLUTION

            rectangles[zone].append(
                box(left, bottom, right, top)
            )

    geometries = {}

    for zone in ZONES:
        print(
            f"Polygonizing zone {zone}: "
            f"{len(rectangles[zone]):,} rectangles"
        )

        dissolved = shapely.union_all(
            rectangles[zone]
        )

        clipped = dissolved.intersection(boundary)

        polygons = list(iter_polygons(clipped))

        if not polygons:
            raise ValueError(
                f"Zone {zone} has no polygon geometry"
            )

        geometry = shapely.union_all(polygons)

        if not geometry.is_valid:
            raise ValueError(
                f"Zone {zone} has invalid geometry"
            )

        geometries[zone] = geometry

    return geometries


def report_agreement(
    labels,
    validation,
    principal_validation,
):
    """Report approximate length-weighted classification agreement."""
    print("\nROAD CLASSIFICATION AGREEMENT")
    print("=" * 70)

    print(
        f"{'Zone':<8}"
        f"{'Total km':>15}"
        f"{'Matching km':>15}"
        f"{'All roads':>15}"
        f"{'Non-principal':>17}"
    )

    total_length = 0
    matching_length = 0

    total_non_principal = 0
    matching_non_principal = 0

    for zone_index in range(9):
        mask = labels == zone_index + 1

        road_grid = validation[zone_index]

        non_principal_grid = (
            road_grid - principal_validation[zone_index]
        )

        length = road_grid.sum()
        matching = road_grid[mask].sum()

        non_principal_length = non_principal_grid.sum()

        non_principal_matching = (
            non_principal_grid[mask].sum()
        )

        agreement = (
            matching / length * 100
            if length > 0
            else 0
        )

        non_principal_agreement = (
            non_principal_matching
            / non_principal_length
            * 100
            if non_principal_length > 0
            else 0
        )

        total_length += length
        matching_length += matching

        total_non_principal += non_principal_length

        matching_non_principal += (
            non_principal_matching
        )

        print(
            f"{zone_index + 1:<8}"
            f"{length / 1000:>15,.2f}"
            f"{matching / 1000:>15,.2f}"
            f"{agreement:>14.2f}%"
            f"{non_principal_agreement:>16.2f}%"
        )

    print()

    print(
        f"Overall agreement: "
        f"{matching_length / total_length * 100:.2f}%"
    )

    print(
        f"Non-principal agreement: "
        f"{matching_non_principal / total_non_principal * 100:.2f}%"
    )


def validate_geometries(geometries, boundary):
    """Validate polygon coverage and report zone statistics."""
    print("\nPOLYGON STATISTICS")
    print("=" * 70)

    print(
        f"{'Zone':<8}"
        f"{'Area (km²)':>18}"
        f"{'Components':>15}"
        f"{'Coordinates':>15}"
    )

    total_area = 0
    total_coordinates = 0

    for zone in ZONES:
        geometry = geometries[zone]

        area = geometry.area
        coordinates = shapely.get_num_coordinates(geometry)

        components = len(
            list(iter_polygons(geometry))
        )

        total_area += area
        total_coordinates += coordinates

        print(
            f"{zone:<8}"
            f"{area / 1_000_000:>18,.2f}"
            f"{components:>15,}"
            f"{coordinates:>15,}"
        )

    combined = shapely.union_all(
        list(geometries.values())
    )

    missing_area = boundary.difference(combined).area
    outside_area = combined.difference(boundary).area

    overlap_area = max(
        0,
        total_area - combined.area,
    )

    print("\nGEOMETRY VALIDATION")
    print("=" * 70)

    print(f"Features:          {len(geometries)}")
    print(f"Total coordinates: {total_coordinates:,}")

    print(
        f"Boundary area:     "
        f"{boundary.area / 1_000_000:,.8f} km²"
    )

    print(
        f"Combined area:     "
        f"{combined.area / 1_000_000:,.8f} km²"
    )

    print(
        f"Missing area:      "
        f"{missing_area / 1_000_000:,.8f} km²"
    )

    print(
        f"Outside area:      "
        f"{outside_area / 1_000_000:,.8f} km²"
    )

    print(
        f"Overlapping area:  "
        f"{overlap_area / 1_000_000:,.8f} km²"
    )

    tolerance = 1.0  # Square meters

    if max(
        missing_area,
        outside_area,
        overlap_area,
    ) > tolerance:
        raise ValueError(
            "Polygon coverage validation failed"
        )


def save_geojson(geometries):
    """Save the nine numbering zones as WGS84 GeoJSON."""
    features = []

    for zone in ZONES:
        geometry = unproject_geometry(
            geometries[zone]
        )

        if not geometry.is_valid:
            raise ValueError(
                f"Invalid WGS84 geometry for zone {zone}"
            )

        features.append({
            "type": "Feature",
            "id": zone,
            "properties": {
                "zone": zone,
            },
            "geometry": mapping(geometry),
        })

    collection = {
        "type": "FeatureCollection",
        "features": features,
    }

    with OUTPUT_PATH.open("w", encoding="utf-8") as file:
        json.dump(
            collection,
            file,
            ensure_ascii=False,
            separators=(",", ":"),
        )


def save_map(geometries, boundary):
    """Generate a visualization of the numbering zone polygons."""
    from matplotlib.path import Path as MplPath
    from matplotlib.patches import PathPatch
    from shapely.geometry.polygon import orient

    fig, ax = plt.subplots(figsize=(12, 16))

    for zone in ZONES:
        geometry = geometries[zone]

        for polygon in iter_polygons(geometry):
            polygon = orient(polygon, sign=1.0)

            vertices = []
            codes = []

            rings = [
                polygon.exterior,
                *polygon.interiors,
            ]

            for ring in rings:
                coordinates = list(ring.coords)

                vertices.extend(coordinates)

                codes.extend([
                    MplPath.MOVETO,
                    *(
                        [MplPath.LINETO]
                        * (len(coordinates) - 2)
                    ),
                    MplPath.CLOSEPOLY,
                ])

            path = MplPath(vertices, codes)

            patch = PathPatch(
                path,
                facecolor=ZONE_COLORS[zone],
                edgecolor="#ffffff",
                linewidth=0.35,
            )

            ax.add_patch(patch)

        largest = max(
            iter_polygons(geometry),
            key=lambda polygon: polygon.area,
        )

        point = largest.representative_point()

        ax.text(
            point.x,
            point.y,
            zone,
            fontsize=15,
            fontweight="bold",
            ha="center",
            va="center",
            zorder=10,
        )

    legend = [
        Patch(
            facecolor=ZONE_COLORS[zone],
            label=f"Zone {zone}",
        )
        for zone in ZONES
    ]

    ax.legend(
        handles=legend,
        loc="upper left",
    )

    min_x, min_y, max_x, max_y = boundary.bounds

    padding = 30_000

    ax.set_xlim(
        min_x - padding,
        max_x + padding,
    )

    ax.set_ylim(
        min_y - padding,
        max_y + padding,
    )

    ax.set_aspect("equal")
    ax.set_axis_off()

    ax.set_title(
        "Great Britain - Modern Road Numbering Zones\n"
        f"Gaussian smoothing: {SMOOTHING_SIGMA / 1000:g} km"
    )

    fig.savefig(
        MAP_PATH,
        dpi=200,
        bbox_inches="tight",
    )

    plt.close(fig)


def main():
    start_time = time.perf_counter()

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("Generating Great Britain road numbering zones")
    print()

    boundary = load_boundary()

    min_x, min_y, width, height = create_grid(
        boundary
    )

    print("CLASSIFICATION PARAMETERS")
    print("=" * 70)

    print(f"Sampling interval:       {SAMPLE_INTERVAL} m")
    print(f"Grid resolution:         {GRID_RESOLUTION} m")
    print(f"Smoothing sigma:         {SMOOTHING_SIGMA} m")
    print(f"Grid dimensions:         {width:,} x {height:,}")
    print(f"Grid cells:              {width * height:,}")
    print(f"Exclude principal roads: {EXCLUDE_PRINCIPAL_ROADS}")
    print()

    density, validation, principal_validation = (
        accumulate_samples(
            boundary,
            min_x,
            min_y,
            width,
            height,
        )
    )

    print("\nCLASSIFYING GRID")
    print("=" * 70)

    labels = classify_grid(density)

    report_agreement(
        labels,
        validation,
        principal_validation,
    )

    # Release large density arrays before polygon generation.
    del density
    del validation
    del principal_validation

    print("\nGENERATING POLYGONS")
    print("=" * 70)

    geometries = polygonize_grid(
        labels,
        boundary,
        min_x,
        min_y,
    )

    validate_geometries(
        geometries,
        boundary,
    )

    save_geojson(geometries)
    save_map(geometries, boundary)

    elapsed = time.perf_counter() - start_time

    size_mb = (
        OUTPUT_PATH.stat().st_size
        / (1024 * 1024)
    )

    print("\nOUTPUT")
    print("=" * 70)

    print(OUTPUT_PATH.relative_to(ROOT))
    print(MAP_PATH.relative_to(ROOT))

    print(f"\nGeoJSON size: {size_mb:,.2f} MB")
    print(f"Elapsed time: {elapsed:,.2f} seconds")


if __name__ == "__main__":
    main()