"""
Evaluate coverage-preserving simplification of Norway's
pre-reform (2020-2023) municipality boundaries.

Duplicate-name municipality fragments are merged first, giving
the 356 municipalities of 2020-2023. Borders whose neighbouring
municipalities use slightly different vertices are then rebuilt
from shared noded linework, producing a valid polygon coverage. Counties are dissolved from
the simplified municipalities, so county and municipality borders
remain identical.

Inputs:
    data/raw/countries/norway/geoboundaries/geoBoundaries-NOR-ADM2.geojson

Outputs:
    Console simplification comparison report.

    data/intermediate/countries/norway/admin/previews/
        pre-reform-simplification-<area>.png

Usage:
    python scripts/countries/europe/norway/inspect/pre-reform-admin-simplification.py
"""

import json
import sys

from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from matplotlib.collections import PatchCollection
from matplotlib.path import Path as MplPath
from matplotlib.patches import PathPatch

from pyproj import Transformer
from shapely import (
    coverage_invalid_edges,
    coverage_is_valid,
    coverage_simplify,
    get_num_coordinates,
    get_parts,
    polygonize,
)
from shapely.geometry import box, mapping, shape
from shapely.geometry.polygon import orient
from shapely.ops import transform, unary_union


ROOT = Path(__file__).resolve().parents[5]

ADM2_PATH = (
    ROOT
    / "data/raw/countries/norway/geoboundaries"
    / "geoBoundaries-NOR-ADM2.geojson"
)

PREVIEW_DIR = (
    ROOT / "data/intermediate/countries/norway/admin/previews"
)

TOLERANCES = [0, 10, 25, 50, 100]

EXPECTED_MUNICIPALITY_COUNT = 356
EXPECTED_COUNTY_COUNT = 11

EXPECTED_REPAIRED_MUNICIPALITIES = {
    "Aremark",
    "Halden",
    "Haugesund",
    "Inderøy",
    "Klepp",
    "Rakkestad",
    "Sarpsborg",
    "Steinkjer",
    "Sveio",
    "Time",
}

MAX_REPAIR_AREA_CHANGE_M2 = 1.0

PREVIEW_DECIMALS = 6

TO_METRIC = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
)

TO_WGS84 = Transformer.from_crs(
    "EPSG:3035",
    "EPSG:4326",
    always_xy=True,
)

# Detail areas (WGS84 west, south, east, north) used for previews.
PREVIEW_AREAS = {
    "bergen-coast": (4.6, 60.1, 5.9, 60.85),
    "oslo": (10.3, 59.6, 11.2, 60.05),
}


def print_heading(title):
    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)


def load_municipalities():
    data = json.loads(
        ADM2_PATH.read_text(encoding="utf-8")
    )

    parts = defaultdict(list)
    counties = {}

    for feature in data["features"]:
        properties = feature["properties"]

        name = properties["shapeName"]
        county = properties["ADM1_NAME"]

        if counties.setdefault(name, county) != county:
            raise ValueError(
                f"{name}: Fragments belong to different counties."
            )

        parts[name].append(
            transform(
                TO_METRIC.transform,
                shape(feature["geometry"]),
            )
        )

    municipalities = [
        {
            "name": name,
            "county": counties[name],
            "geometry": unary_union(geometries),
        }
        for name, geometries in sorted(
            parts.items(),
            key=lambda item: item[0].casefold(),
        )
    ]

    if len(municipalities) != EXPECTED_MUNICIPALITY_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_MUNICIPALITY_COUNT} municipalities, "
            f"found {len(municipalities)}."
        )

    return municipalities


def repair_coverage(municipalities):
    """
    Rebuild municipalities with mismatched shared edges.

    Boundaries of the affected municipalities are noded together and
    polygonized. Each resulting face is assigned to the municipality
    containing its representative point (the larger municipality when
    two overlap). Faces belonging to no municipality are tiny gaps
    and are dropped.
    """

    geometries = np.array(
        [item["geometry"] for item in municipalities],
        dtype=object,
    )

    invalid_edges = coverage_invalid_edges(geometries)

    affected = [
        index
        for index, edges in enumerate(invalid_edges)
        if edges is not None and not edges.is_empty
    ]

    affected_names = {
        municipalities[index]["name"]
        for index in affected
    }

    if affected_names != EXPECTED_REPAIRED_MUNICIPALITIES:
        raise ValueError(
            f"Unexpected municipalities with invalid edges: "
            f"{sorted(affected_names)}"
        )

    linework = unary_union([
        geometries[index].boundary
        for index in affected
    ])

    faces = get_parts(
        polygonize(get_parts(linework))
    )

    assigned = defaultdict(list)

    for face in faces:
        point = face.representative_point()

        owners = [
            index
            for index in affected
            if geometries[index].contains(point)
        ]

        if owners:
            owner = max(
                owners,
                key=lambda index: geometries[index].area,
            )

            assigned[owner].append(face)

    repaired = list(municipalities)

    print("Repaired municipalities:")

    for index in affected:
        geometry = unary_union(assigned[index])

        change = geometry.area - geometries[index].area

        if abs(change) > MAX_REPAIR_AREA_CHANGE_M2:
            raise ValueError(
                f"{municipalities[index]['name']}: Repair changed "
                f"area by {change:.2f} m²."
            )

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(
                f"{municipalities[index]['name']}: Invalid repair."
            )

        repaired[index] = {
            **municipalities[index],
            "geometry": geometry,
        }

        print(
            f"  {municipalities[index]['name']}: "
            f"{change:+.2f} m²"
        )

    if not coverage_is_valid(
        np.array(
            [item["geometry"] for item in repaired],
            dtype=object,
        )
    ):
        raise ValueError("Coverage still invalid after repair.")

    return repaired


def simplify(municipalities, tolerance):
    if tolerance == 0:
        return municipalities

    geometries = coverage_simplify(
        np.array(
            [item["geometry"] for item in municipalities],
            dtype=object,
        ),
        tolerance=tolerance,
        simplify_boundary=True,
    )

    return [
        {**item, "geometry": geometry}
        for item, geometry in zip(municipalities, geometries)
    ]


def dissolve_counties(municipalities):
    groups = defaultdict(list)

    for item in municipalities:
        groups[item["county"]].append(item["geometry"])

    return [
        {
            "name": county,
            "geometry": unary_union(geometries),
        }
        for county, geometries in sorted(groups.items())
    ]


def round_coordinates(coordinates, decimals):
    if isinstance(coordinates[0], (int, float)):
        return [round(value, decimals) for value in coordinates]

    return [
        round_coordinates(item, decimals)
        for item in coordinates
    ]


def to_wgs84(geometry):
    return transform(
        TO_WGS84.transform,
        geometry,
    )


def geojson_size(records, decimals=None):
    features = []

    for item in records:
        geometry = mapping(to_wgs84(item["geometry"]))

        if decimals is not None:
            geometry = {
                "type": geometry["type"],
                "coordinates": round_coordinates(
                    json.loads(json.dumps(geometry["coordinates"])),
                    decimals,
                ),
            }

        features.append({
            "type": "Feature",
            "id": item["name"],
            "properties": {"name": item["name"]},
            "geometry": geometry,
        })

    return len(
        json.dumps(
            {"type": "FeatureCollection", "features": features},
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    )


def coordinate_count(records):
    return sum(
        int(get_num_coordinates(item["geometry"]))
        for item in records
    )


def area_changes(original, simplified):
    changes = []

    for before, after in zip(original, simplified):
        area = before["geometry"].area

        changes.append(
            (
                abs(after["geometry"].area - area) / area * 100,
                before["name"],
            )
        )

    return sorted(changes, reverse=True)


def polygon_patches(geometry):
    polygons = (
        [geometry]
        if geometry.geom_type == "Polygon"
        else list(geometry.geoms)
    )

    for polygon in polygons:
        polygon = orient(polygon, sign=1.0)

        vertices = []
        codes = []

        for ring in [polygon.exterior, *polygon.interiors]:
            coordinates = list(ring.coords)

            vertices.extend(coordinates)

            codes.extend(
                [MplPath.MOVETO]
                + [MplPath.LINETO] * (len(coordinates) - 2)
                + [MplPath.CLOSEPOLY]
            )

        yield PathPatch(MplPath(vertices, codes))


def save_preview(area_name, bounds, candidates):
    west, south, east, north = bounds

    frame = transform(
        TO_METRIC.transform,
        box(west, south, east, north),
    )

    fig, axes = plt.subplots(
        1,
        len(candidates),
        figsize=(5 * len(candidates), 6),
        dpi=200,
    )

    rng = np.random.default_rng(42)

    # One shared palette so each municipality keeps its color
    # across every tolerance panel.
    palette = plt.get_cmap("turbo")(
        np.linspace(
            0.05,
            0.95,
            EXPECTED_MUNICIPALITY_COUNT,
        )
    )

    rng.shuffle(palette)

    for ax, (tolerance, records) in zip(axes, candidates.items()):
        patches = []
        colors = []

        for index, item in enumerate(records):
            geometry = item["geometry"]

            if not geometry.intersects(frame):
                continue

            for patch in polygon_patches(
                geometry.intersection(frame)
                if not frame.contains(geometry)
                else geometry
            ):
                patches.append(patch)
                colors.append(palette[index])

        ax.add_collection(
            PatchCollection(
                patches,
                facecolors=colors,
                edgecolors="#222222",
                linewidths=0.3,
            )
        )

        minx, miny, maxx, maxy = frame.bounds

        ax.set_xlim(minx, maxx)
        ax.set_ylim(miny, maxy)
        ax.set_aspect("equal")
        ax.axis("off")

        ax.set_title(
            "Original" if tolerance == 0 else f"{tolerance} m",
            fontsize=14,
        )

    fig.suptitle(
        f"Norway - Pre-reform municipality simplification ({area_name})",
        fontsize=16,
        fontweight="bold",
    )

    fig.tight_layout(rect=(0, 0, 1, 0.93))

    path = PREVIEW_DIR / f"pre-reform-simplification-{area_name}.png"

    fig.savefig(path, facecolor="white")

    plt.close(fig)

    print(f"Generated preview: {path.name}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("NORWAY ADMINISTRATIVE SIMPLIFICATION")

    municipalities = load_municipalities()

    print(f"Municipalities after merging fragments: {len(municipalities)}")

    valid_coverage = bool(
        coverage_is_valid(
            np.array(
                [item["geometry"] for item in municipalities],
                dtype=object,
            )
        )
    )

    print(f"Raw coverage valid: {valid_coverage}")

    municipalities = repair_coverage(municipalities)

    print("Repaired coverage valid: True")

    candidates = {}

    for tolerance in TOLERANCES:
        print_heading(
            "ORIGINAL"
            if tolerance == 0
            else f"TOLERANCE {tolerance} m"
        )

        simplified = simplify(municipalities, tolerance)
        counties = dissolve_counties(simplified)

        if len(counties) != EXPECTED_COUNTY_COUNT:
            raise ValueError(
                f"Expected {EXPECTED_COUNTY_COUNT} counties, "
                f"found {len(counties)}."
            )

        invalid = [
            item["name"]
            for item in simplified + counties
            if item["geometry"].is_empty
            or not item["geometry"].is_valid
        ]

        changes = area_changes(municipalities, simplified)

        print(
            f"Municipality coordinates: "
            f"{coordinate_count(simplified):,}"
        )
        print(
            f"County coordinates: "
            f"{coordinate_count(counties):,}"
        )
        print(f"Invalid or empty geometries: {len(invalid)}")

        for name in invalid:
            print(f"  {name}")

        print(
            f"Municipalities size: "
            f"{geojson_size(simplified) / 1_000_000:.2f} MB full precision, "
            f"{geojson_size(simplified, PREVIEW_DECIMALS) / 1_000_000:.2f} MB "
            f"at {PREVIEW_DECIMALS} decimals"
        )
        print(
            f"Counties size: "
            f"{geojson_size(counties) / 1_000_000:.2f} MB full precision, "
            f"{geojson_size(counties, PREVIEW_DECIMALS) / 1_000_000:.2f} MB "
            f"at {PREVIEW_DECIMALS} decimals"
        )

        if tolerance:
            print("Largest municipality area changes:")

            for change, name in changes[:5]:
                print(f"  {name}: {change:.4f}%")

        candidates[tolerance] = simplified

    print_heading("PREVIEWS")

    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    for area_name, bounds in PREVIEW_AREAS.items():
        save_preview(area_name, bounds, candidates)

    print("\nInspection complete.")


if __name__ == "__main__":
    main()
