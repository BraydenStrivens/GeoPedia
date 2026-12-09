"""
Inspect Irish administrative geometries and spatial relationships.

Compares CSO and geoBoundaries datasets, tests geometry simplification,
and evaluates potential administrative grouping relationships.

All spatial calculations are performed in EPSG:2157.

Inputs:
    data/raw/countries/ireland/cso/
    data/raw/countries/ireland/geoboundaries/

Outputs:
    Console inspection statistics.
    data/intermediate/countries/ireland/admin/county-comparison.png
    data/intermediate/countries/ireland/admin/county-simplification.png

Usage:
    python scripts/countries/europe/ireland/inspect/admin-geometries.py
"""

import json
import time
from collections import Counter, defaultdict
from pathlib import Path

import ijson
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from matplotlib.path import Path as MplPath
from matplotlib.patches import PathPatch
from pyproj import CRS, Transformer
from shapely import get_num_coordinates, make_valid
from shapely.geometry import shape
from shapely.geometry.polygon import orient
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/ireland"
CSO_DIR = RAW_DIR / "cso"
GEOBOUNDARIES_DIR = RAW_DIR / "geoboundaries"

OUTPUT_DIR = ROOT / "data/intermediate/countries/ireland/admin"

METRIC_CRS = CRS.from_epsg(2157)
GEOGRAPHIC_CRS = CRS.from_epsg(4326)

SIMPLIFICATION_TOLERANCES = (25, 50, 100)

DATASETS = {
    "cso_provinces": {
        "path": CSO_DIR / (
            "Dublin_Rest_of_Leinster,_Munster_"
            "Connacht_and_Ulster_(part_of).geojson"
        ),
        "fallback_crs": 2157,
        "expected_count": 4,
    },
    "cso_counties": {
        "path": CSO_DIR / "ie_county_26.geojson",
        "fallback_crs": 29903,
        "expected_count": 26,
    },
    "cso_local_authorities": {
        "path": CSO_DIR / "ie_county_31.geojson",
        "fallback_crs": 29903,
        "expected_count": 31,
    },
    "cso_leas": {
        "path": CSO_DIR / "ie_lea.geojson",
        "fallback_crs": 2157,
        "expected_count": 166,
    },
    "cso_electoral_divisions": {
        "path": CSO_DIR / "Electoral_Divisions_3409.geojson",
        "fallback_crs": 2157,
        "expected_count": 3409,
    },
    "gb_counties": {
        "path": GEOBOUNDARIES_DIR / "geoBoundaries-IRL-ADM1.geojson",
        "fallback_crs": 4326,
        "expected_count": 26,
    },
    "gb_municipal_districts": {
        "path": GEOBOUNDARIES_DIR / "geoBoundaries-IRL-ADM2.geojson",
        "fallback_crs": 4326,
        "expected_count": 106,
    },
    "gb_leas": {
        "path": GEOBOUNDARIES_DIR / "geoBoundaries-IRL-ADM3.geojson",
        "fallback_crs": 4326,
        "expected_count": 166,
    },
}


# ---------------------------------------------------------------------------
# General utilities
# ---------------------------------------------------------------------------

def print_heading(title):
    print()
    print("=" * 80)
    print(title)
    print("=" * 80)


def iter_polygons(geometry):
    if geometry.is_empty:
        return

    if geometry.geom_type == "Polygon":
        yield geometry

    elif geometry.geom_type in ("MultiPolygon", "GeometryCollection"):
        for part in geometry.geoms:
            yield from iter_polygons(part)


def polygonal_geometry(geometry):
    if not geometry.is_valid:
        geometry = make_valid(geometry)

    polygons = list(iter_polygons(geometry))

    if not polygons:
        raise ValueError("Geometry contains no polygonal components")

    result = unary_union(polygons)

    if result.is_empty or not result.is_valid:
        raise ValueError("Unable to produce valid polygonal geometry")

    return result


def geometry_statistics(records):
    geometries = [record["geometry"] for record in records]

    return {
        "features": len(records),
        "polygons": sum(
            sum(1 for _ in iter_polygons(geometry))
            for geometry in geometries
        ),
        "coordinates": sum(
            int(get_num_coordinates(geometry))
            for geometry in geometries
        ),
        "area": sum(geometry.area for geometry in geometries),
    }


def print_geometry_statistics(records):
    statistics = geometry_statistics(records)

    print(f"Features:    {statistics['features']:,}")
    print(f"Polygons:    {statistics['polygons']:,}")
    print(f"Coordinates: {statistics['coordinates']:,}")
    print(f"Total area:  {statistics['area'] / 1e6:,.4f} km²")


# ---------------------------------------------------------------------------
# CRS inspection
# ---------------------------------------------------------------------------

def read_declared_crs(path):
    """
    Read top-level CRS metadata without loading the feature collection.
    """

    with path.open("rb") as file:
        return next(
            ijson.items(file, "crs", use_float=True),
            None,
        )


def resolve_source_crs(path, fallback_epsg):
    metadata = read_declared_crs(path)

    print(f"Declared CRS: {json.dumps(metadata, ensure_ascii=False)}")

    if metadata:
        properties = metadata.get("properties", {})
        name = properties.get("name")

        if name:
            try:
                crs = CRS.from_user_input(name)
                print(f"Using declared CRS: {crs.to_string()}")
                return crs

            except Exception as error:
                print(f"Unable to parse declared CRS: {error}")

        code = properties.get("code")

        if code:
            try:
                crs = CRS.from_epsg(int(code))
                print(f"Using declared CRS: {crs.to_string()}")
                return crs

            except Exception as error:
                print(f"Unable to parse CRS code: {error}")

    crs = CRS.from_epsg(fallback_epsg)

    print(f"Using inferred CRS: {crs.to_string()}")

    return crs


def validate_geographic_bounds(geometry, source_crs):
    transformer = Transformer.from_crs(
        source_crs,
        GEOGRAPHIC_CRS,
        always_xy=True,
    )

    bounds = transformer.transform_bounds(
        *geometry.bounds,
        densify_pts=21,
    )

    min_lon, min_lat, max_lon, max_lat = bounds

    if not all(np.isfinite(bounds)):
        raise ValueError(f"Non-finite geographic bounds: {bounds}")

    if not (
        -12 <= min_lon <= max_lon <= -4
        and 50 <= min_lat <= max_lat <= 57
    ):
        raise ValueError(
            f"Unexpected geographic bounds for Ireland: {bounds}"
        )

    return bounds


# ---------------------------------------------------------------------------
# Dataset loading
# ---------------------------------------------------------------------------

def get_feature_name(properties):
    return (
        properties.get("AREA_NAME")
        or properties.get("shapeName")
        or properties.get("Name")
    )


def should_exclude_feature(dataset_name, properties):
    name = get_feature_name(properties)

    if name and name.strip().casefold() == "northern ireland":
        return True

    if properties.get("NUTS1") == "UKN":
        return True

    if dataset_name == "cso_leas":
        if str(properties.get("AREA_ID")) == "0" and not name:
            return True

    return False


def dissolve_provinces(records):
    groups = defaultdict(list)

    for record in records:
        name = record["name"]

        if name == "Dublin":
            name = "Leinster"

        elif name == "Ulster (part of)":
            name = "Ulster"

        groups[name].append(record["geometry"])

    return [
        {
            "id": name.casefold(),
            "name": name,
            "properties": {},
            "geometry": polygonal_geometry(
                unary_union(geometries)
            ),
        }
        for name, geometries in sorted(groups.items())
    ]


def load_dataset(dataset_name, config):
    print_heading(dataset_name)

    path = config["path"]

    print(f"File: {path.relative_to(ROOT)}")
    print(f"Size: {path.stat().st_size / 1e6:,.2f} MB")

    source_crs = resolve_source_crs(
        path,
        config["fallback_crs"],
    )

    transformer = Transformer.from_crs(
        source_crs,
        METRIC_CRS,
        always_xy=True,
    )

    records = []
    excluded_records = []
    raw_invalid = 0
    projected_invalid = 0
    geographic_bounds = []

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            properties = feature["properties"]

            if should_exclude_feature(dataset_name, properties):
                excluded_records.append(properties)
                continue

            name = get_feature_name(properties)

            if not name:
                raise ValueError(
                    f"Unexpected unnamed feature in {dataset_name}"
                )

            feature_id = str(
                properties.get("AREA_ID")
                or properties.get("shapeID")
                or name
            )

            geometry = shape(feature["geometry"])

            if geometry.is_empty:
                raise ValueError(f"Empty geometry: {name}")

            geographic_bounds.append(
                validate_geographic_bounds(geometry, source_crs)
            )

            if not geometry.is_valid:
                raw_invalid += 1

            geometry = polygonal_geometry(geometry)

            geometry = transform(
                transformer.transform,
                geometry,
            )

            if not geometry.is_valid:
                projected_invalid += 1

            geometry = polygonal_geometry(geometry)

            records.append({
                "id": feature_id,
                "name": name.strip(),
                "properties": properties,
                "geometry": geometry,
            })

    if dataset_name == "cso_provinces":
        records = dissolve_provinces(records)

    expected_count = config["expected_count"]

    if len(records) != expected_count:
        raise ValueError(
            f"{dataset_name}: expected {expected_count} features, "
            f"found {len(records)}"
        )

    ids = [record["id"] for record in records]

    if len(ids) != len(set(ids)):
        raise ValueError(f"Duplicate IDs in {dataset_name}")

    bounds = np.asarray(geographic_bounds)

    print(
        "Geographic bounds: "
        f"[{bounds[:, 0].min():.6f}, "
        f"{bounds[:, 1].min():.6f}, "
        f"{bounds[:, 2].max():.6f}, "
        f"{bounds[:, 3].max():.6f}]"
    )

    print(f"Excluded features: {len(excluded_records)}")

    for properties in excluded_records:
        print(f"  {properties}")

    print(f"Invalid source geometries repaired: {raw_invalid}")
    print(f"Invalid projected geometries repaired: {projected_invalid}")

    print_geometry_statistics(records)

    return records


# ---------------------------------------------------------------------------
# Coverage inspection
# ---------------------------------------------------------------------------

def build_coverage(records):
    return polygonal_geometry(
        unary_union([
            record["geometry"]
            for record in records
        ])
    )


def inspect_coverage(dataset_name, records, coverage):
    total_area = sum(
        record["geometry"].area
        for record in records
    )

    overlap_area = max(0, total_area - coverage.area)

    print(
        f"{dataset_name:<28} "
        f"coverage={coverage.area / 1e6:>12,.4f} km²  "
        f"overlap={overlap_area / 1e6:>10,.4f} km²"
    )


def compare_coverage(
    reference_name,
    reference,
    candidate_name,
    candidate,
):
    missing_area = reference.difference(candidate).area
    outside_area = candidate.difference(reference).area

    difference_area = missing_area + outside_area

    difference_percent = (
        difference_area / reference.area * 100
    )

    print(f"\n{candidate_name} compared with {reference_name}:")
    print(f"  Missing coverage: {missing_area / 1e6:,.4f} km²")
    print(f"  Outside coverage: {outside_area / 1e6:,.4f} km²")
    print(f"  Total difference: {difference_area / 1e6:,.4f} km²")
    print(f"  Difference percentage: {difference_percent:.6f}%")


def inspect_county_agreement(cso_records, gb_records):
    print_heading("COUNTY GEOMETRY AGREEMENT")

    cso_by_name = {
        record["name"].casefold(): record
        for record in cso_records
    }

    gb_by_name = {
        record["name"].casefold(): record
        for record in gb_records
    }

    print(
        "CSO-only names:",
        sorted(cso_by_name.keys() - gb_by_name.keys()),
    )

    print(
        "geoBoundaries-only names:",
        sorted(gb_by_name.keys() - cso_by_name.keys()),
    )

    print()
    print(
        f"{'County':<16}"
        f"{'CSO km²':>12}"
        f"{'GB km²':>12}"
        f"{'Agreement':>12}"
        f"{'Difference km²':>18}"
    )

    for name in sorted(cso_by_name.keys() & gb_by_name.keys()):
        cso = cso_by_name[name]["geometry"]
        gb = gb_by_name[name]["geometry"]

        intersection_area = cso.intersection(gb).area

        union_area = (
            cso.area + gb.area - intersection_area
        )

        agreement = intersection_area / union_area * 100

        difference_area = union_area - intersection_area

        print(
            f"{cso_by_name[name]['name']:<16}"
            f"{cso.area / 1e6:>12,.2f}"
            f"{gb.area / 1e6:>12,.2f}"
            f"{agreement:>11.3f}%"
            f"{difference_area / 1e6:>18,.2f}"
        )


# ---------------------------------------------------------------------------
# Simplification inspection
# ---------------------------------------------------------------------------

def simplify_records(records, tolerance):
    simplified = []

    for record in records:
        geometry = record["geometry"].simplify(
            tolerance,
            preserve_topology=True,
        )

        geometry = polygonal_geometry(geometry)

        simplified.append({
            **record,
            "geometry": geometry,
        })

    return simplified


def inspect_simplification(dataset_name, records, original_coverage):
    print_heading(f"SIMPLIFICATION: {dataset_name}")

    original_statistics = geometry_statistics(records)

    results = {}

    for tolerance in SIMPLIFICATION_TOLERANCES:
        started = time.perf_counter()

        simplified = simplify_records(records, tolerance)
        statistics = geometry_statistics(simplified)

        simplified_coverage = build_coverage(simplified)

        coordinate_reduction = (
            1
            - statistics["coordinates"]
            / original_statistics["coordinates"]
        ) * 100

        missing_area = original_coverage.difference(
            simplified_coverage
        ).area

        outside_area = simplified_coverage.difference(
            original_coverage
        ).area

        overlap_area = max(
            0,
            statistics["area"] - simplified_coverage.area,
        )

        area_changes = [
            abs(
                candidate["geometry"].area
                - original["geometry"].area
            ) / original["geometry"].area * 100
            for original, candidate in zip(records, simplified)
        ]

        component_changes = sum(
            sum(1 for _ in iter_polygons(original["geometry"]))
            != sum(1 for _ in iter_polygons(candidate["geometry"]))
            for original, candidate in zip(records, simplified)
        )

        print(f"\nTolerance: {tolerance} meters")
        print(f"  Coordinates: {statistics['coordinates']:,}")
        print(f"  Coordinate reduction: {coordinate_reduction:.4f}%")
        print(f"  Polygons: {statistics['polygons']:,}")
        print(f"  Features with component changes: {component_changes}")
        print(f"  Maximum feature area change: {max(area_changes):.6f}%")
        print(f"  Mean feature area change: {np.mean(area_changes):.6f}%")
        print(f"  Missing coverage: {missing_area / 1e6:,.6f} km²")
        print(f"  Outside coverage: {outside_area / 1e6:,.6f} km²")
        print(f"  Total overlap: {overlap_area / 1e6:,.6f} km²")
        print(f"  Elapsed: {time.perf_counter() - started:.2f}s")

        results[tolerance] = simplified

    return results


# ---------------------------------------------------------------------------
# Administrative relationships
# ---------------------------------------------------------------------------

def inspect_parent_relationship(
    child_name,
    children,
    parent_name,
    parents,
    explicit_parent_property=None,
):
    """
    Assign each child to the parent with the greatest intersection area.

    No minimum overlap threshold is applied. Low-overlap assignments
    are reported for inspection rather than discarded.
    """

    print_heading(f"PARENT MATCHING: {child_name} -> {parent_name}")

    parent_geometries = [
        record["geometry"]
        for record in parents
    ]

    tree = STRtree(parent_geometries)

    assignments = {}
    overlap_percentages = []
    unmatched = []
    mismatches = []
    low_overlap = []
    parent_counts = Counter()

    for child in children:
        geometry = child["geometry"]

        candidates = tree.query(
            geometry,
            predicate="intersects",
        )

        intersections = []

        for index in candidates:
            index = int(index)

            area = geometry.intersection(
                parent_geometries[index]
            ).area

            if area > 0:
                intersections.append((area, index))

        if not intersections:
            unmatched.append(child["name"])
            continue

        best_area, best_index = max(intersections)

        parent = parents[best_index]

        overlap = best_area / geometry.area * 100

        assignments[child["id"]] = parent["id"]
        overlap_percentages.append(overlap)
        parent_counts[parent["id"]] += 1

        if overlap < 95:
            low_overlap.append((
                overlap,
                child["name"],
                parent["name"],
            ))

        if explicit_parent_property:
            explicit_name = child["properties"].get(
                explicit_parent_property
            )

            if explicit_name and (
                explicit_name.strip().casefold()
                != parent["name"].strip().casefold()
            ):
                mismatches.append((
                    child["name"],
                    explicit_name,
                    parent["name"],
                    overlap,
                ))

    print(f"Children: {len(children):,}")
    print(f"Parents: {len(parents):,}")
    print(f"Matched: {len(assignments):,}")
    print(f"Unmatched: {len(unmatched):,}")
    print(f"Parents represented: {len(parent_counts):,}")

    if overlap_percentages:
        print(
            f"Mean overlap: "
            f"{np.mean(overlap_percentages):.6f}%"
        )

        print(
            f"Median overlap: "
            f"{np.median(overlap_percentages):.6f}%"
        )

        print(
            f"Minimum overlap: "
            f"{min(overlap_percentages):.6f}%"
        )

        for threshold in (99, 95, 90, 75, 50):
            count = sum(
                overlap < threshold
                for overlap in overlap_percentages
            )

            print(f"Below {threshold}% overlap: {count:,}")

    print(f"Explicit parent mismatches: {len(mismatches):,}")

    for name in unmatched[:15]:
        print(f"  Unmatched: {name}")

    for name, expected, actual, overlap in mismatches[:15]:
        print(
            f"  {name}: expected {expected}, "
            f"matched {actual} ({overlap:.3f}%)"
        )

    if low_overlap:
        print("\nLowest-overlap assignments:")

        for overlap, child, parent in sorted(low_overlap)[:15]:
            print(
                f"  {child} -> {parent}: {overlap:.3f}%"
            )

    empty_parents = [
        parent["name"]
        for parent in parents
        if parent["id"] not in parent_counts
    ]

    print(f"Parents without assigned children: {len(empty_parents)}")

    for name in empty_parents[:15]:
        print(f"  {name}")

    return assignments


def inspect_duplicate_names(records):
    print_heading("ELECTORAL DIVISION DUPLICATE NAMES")

    names = Counter(
        record["name"].casefold()
        for record in records
    )

    county_names = Counter(
        (
            record["name"].casefold(),
            record["properties"]["COUNTY"].casefold(),
        )
        for record in records
    )

    duplicate_groups = sum(
        count > 1
        for count in names.values()
    )

    remaining_duplicates = {
        key: count
        for key, count in county_names.items()
        if count > 1
    }

    print(f"Duplicate name groups: {duplicate_groups:,}")
    print(
        "Groups still duplicated after adding county: "
        f"{len(remaining_duplicates):,}"
    )

    for (name, county), count in sorted(
        remaining_duplicates.items()
    )[:30]:
        print(f"  {name} ({county}): {count}")


# ---------------------------------------------------------------------------
# Visualization
# ---------------------------------------------------------------------------

def polygon_path(polygon):
    polygon = orient(polygon, sign=1.0)

    vertices = []
    codes = []

    for ring in [polygon.exterior, *polygon.interiors]:
        coordinates = np.asarray(ring.coords)

        ring_codes = np.full(
            len(coordinates),
            MplPath.LINETO,
            dtype=np.uint8,
        )

        ring_codes[0] = MplPath.MOVETO
        ring_codes[-1] = MplPath.CLOSEPOLY

        vertices.extend(coordinates)
        codes.extend(ring_codes)

    return MplPath(
        np.asarray(vertices),
        np.asarray(codes),
    )


def draw_geometry(ax, geometry, color, linewidth=0.35):
    paths = [
        polygon_path(polygon)
        for polygon in iter_polygons(geometry)
    ]

    if not paths:
        return

    compound_path = MplPath.make_compound_path(*paths)

    patch = PathPatch(
        compound_path,
        facecolor=color,
        edgecolor="#333333",
        linewidth=linewidth,
    )

    ax.add_patch(patch)


def draw_counties(ax, records, colors, title, bounds):
    for record in records:
        color = colors[record["name"].casefold()]

        draw_geometry(
            ax,
            record["geometry"],
            color,
        )

    min_x, min_y, max_x, max_y = bounds

    padding = 8000

    ax.set_xlim(min_x - padding, max_x + padding)
    ax.set_ylim(min_y - padding, max_y + padding)

    ax.set_aspect("equal")
    ax.set_title(title, fontsize=12)
    ax.set_facecolor("#eaf3fa")

    ax.set_xticks([])
    ax.set_yticks([])


def save_county_visualizations(
    cso_records,
    gb_records,
    simplification_results,
    bounds,
):
    print_heading("COUNTY VISUALIZATIONS")

    county_names = sorted({
        record["name"].casefold()
        for record in cso_records + gb_records
    })

    palette = plt.get_cmap("tab20")

    colors = {
        name: palette(index % 20)
        for index, name in enumerate(county_names)
    }

    # Original source comparison.

    fig, axes = plt.subplots(
        1,
        2,
        figsize=(14, 10),
    )

    draw_counties(
        axes[0],
        cso_records,
        colors,
        "CSO counties",
        bounds,
    )

    draw_counties(
        axes[1],
        gb_records,
        colors,
        "geoBoundaries counties (original)",
        bounds,
    )

    fig.suptitle(
        "Ireland — County Boundary Comparison",
        fontsize=16,
    )

    fig.tight_layout()

    path = OUTPUT_DIR / "county-comparison.png"

    fig.savefig(
        path,
        dpi=180,
        bbox_inches="tight",
    )

    plt.close(fig)

    print(f"Saved: {path.relative_to(ROOT)}")

    # Simplification comparison.

    fig, axes = plt.subplots(
        2,
        2,
        figsize=(14, 18),
    )

    panels = [
        ("Original", gb_records),
        *[
            (
                f"{tolerance} m simplification",
                simplification_results[tolerance],
            )
            for tolerance in SIMPLIFICATION_TOLERANCES
        ],
    ]

    for ax, (title, records) in zip(axes.flat, panels):
        coordinates = sum(
            int(get_num_coordinates(record["geometry"]))
            for record in records
        )

        draw_counties(
            ax,
            records,
            colors,
            f"{title}\n{coordinates:,} coordinates",
            bounds,
        )

    fig.suptitle(
        "Ireland — County Simplification Comparison",
        fontsize=16,
    )

    fig.tight_layout()

    path = OUTPUT_DIR / "county-simplification.png"

    fig.savefig(
        path,
        dpi=180,
        bbox_inches="tight",
    )

    plt.close(fig)

    print(f"Saved: {path.relative_to(ROOT)}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    started = time.perf_counter()

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print_heading("IRELAND ADMINISTRATIVE GEOMETRY INSPECTION")

    datasets = {
        name: load_dataset(name, config)
        for name, config in DATASETS.items()
    }

    print_heading("NATIONAL COVERAGE")

    coverages = {}

    for name, records in datasets.items():
        print(f"Building coverage: {name}", flush=True)

        coverages[name] = build_coverage(records)

    print()

    for name, records in datasets.items():
        inspect_coverage(
            name,
            records,
            coverages[name],
        )

    # Use detailed traditional counties as the comparison reference.
    # This does not establish them as the final authoritative boundary.

    reference_name = "gb_counties"
    reference = coverages[reference_name]

    print_heading("NATIONAL COVERAGE COMPARISON")

    for name, coverage in coverages.items():
        if name == reference_name:
            continue

        compare_coverage(
            reference_name,
            reference,
            name,
            coverage,
        )

    inspect_county_agreement(
        datasets["cso_counties"],
        datasets["gb_counties"],
    )

    # Test simplification on all three detailed datasets.

    county_simplifications = inspect_simplification(
        "gb_counties",
        datasets["gb_counties"],
        coverages["gb_counties"],
    )

    inspect_simplification(
        "gb_municipal_districts",
        datasets["gb_municipal_districts"],
        coverages["gb_municipal_districts"],
    )

    inspect_simplification(
        "gb_leas",
        datasets["gb_leas"],
        coverages["gb_leas"],
    )

    # Parent matching uses original, unsimplified geometries.

    relationships = [
        (
            "cso_counties",
            "cso_provinces",
            None,
        ),
        (
            "cso_local_authorities",
            "cso_counties",
            None,
        ),
        (
            "gb_municipal_districts",
            "gb_counties",
            "ADM1_NAME",
        ),
        (
            "gb_municipal_districts",
            "cso_local_authorities",
            None,
        ),
        (
            "cso_leas",
            "cso_counties",
            "COUNTY",
        ),
        (
            "cso_leas",
            "cso_local_authorities",
            None,
        ),
        (
            "gb_leas",
            "gb_municipal_districts",
            None,
        ),
        (
            "cso_leas",
            "gb_municipal_districts",
            None,
        ),
        (
            "cso_electoral_divisions",
            "cso_counties",
            "COUNTY",
        ),
        (
            "cso_electoral_divisions",
            "cso_provinces",
            "PROVINCE",
        ),
        (
            "cso_electoral_divisions",
            "cso_local_authorities",
            None,
        ),
        (
            "cso_electoral_divisions",
            "gb_municipal_districts",
            None,
        ),
        (
            "cso_electoral_divisions",
            "cso_leas",
            None,
        ),
        (
            "cso_electoral_divisions",
            "gb_leas",
            None,
        ),
    ]

    for child_name, parent_name, property_name in relationships:
        inspect_parent_relationship(
            child_name,
            datasets[child_name],
            parent_name,
            datasets[parent_name],
            property_name,
        )

    inspect_duplicate_names(
        datasets["cso_electoral_divisions"]
    )

    save_county_visualizations(
        datasets["cso_counties"],
        datasets["gb_counties"],
        county_simplifications,
        reference.bounds,
    )

    print_heading("INSPECTION COMPLETE")

    print(f"Elapsed: {time.perf_counter() - started:.2f}s")


if __name__ == "__main__":
    main()