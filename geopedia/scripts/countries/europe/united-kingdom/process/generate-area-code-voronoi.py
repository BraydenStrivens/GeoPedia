"""
Generate preliminary UK geographic telephone area code polygons
from spatially filtered OpenStreetMap telephone observations.

Northern Ireland is assigned directly to area code 028.
Great Britain is partitioned using Voronoi cells generated
from retained telephone observations.

Cells are dissolved by area code before clipping to the
original constituent country boundaries.

Area codes containing at least one OSM settlement tagged
place=city receive the property city=True.

Inputs:
    data/intermediate/countries/united-kingdom/area-codes/
        filtered-phone-points.geojson
        osm-settlements.geojson

    data/raw/countries/united-kingdom/geoportal/
        Countries_December_2025_Boundaries_UK_BUC_-918771479078180128.geojson

Outputs:
    data/intermediate/countries/united-kingdom/area-codes/
        preliminary-area-codes.geojson
        area-code-voronoi-report.txt

Usage:
    python scripts/countries/europe/united-kingdom/process/generate-area-code-voronoi.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import importlib.util
import json
import time

import numpy as np
import shapely

from pyproj import Transformer
from shapely.geometry import MultiPoint, MultiPolygon, mapping
from shapely.ops import transform
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = (
    ROOT
    / "data/intermediate/countries/united-kingdom"
    / "area-codes"
)

INSPECTION_PATH = (
    Path(__file__).resolve().parents[1]
    / "inspect"
    / "area-code-boundaries.py"
)

PHONE_PATH = DATA_DIR / "filtered-phone-points.geojson"

SETTLEMENT_PATH = DATA_DIR / "osm-settlements.geojson"

OUTPUT_PATH = DATA_DIR / "preliminary-area-codes.geojson"

REPORT_PATH = DATA_DIR / "area-code-voronoi-report.txt"

EXPECTED_CODES = 607

EXPECTED_CITY_OBSERVATIONS = 88

EXPECTED_CITY_CODES = 66

NORTHERN_IRELAND_CODE = "028"

INVERSE_TRANSFORMER = Transformer.from_crs(
    "EPSG:3035",
    "EPSG:4326",
    always_xy=True,
)


def load_inspection_module():
    """Load reusable boundary inspection functions."""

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


def polygonal_geometry(geometry):
    """Extract polygonal components from a geometry."""

    if geometry.is_empty:
        return MultiPolygon([])

    if geometry.geom_type == "Polygon":
        return MultiPolygon([geometry])

    if geometry.geom_type == "MultiPolygon":
        return geometry

    if geometry.geom_type == "GeometryCollection":
        polygons = []

        for part in geometry.geoms:
            polygonal = polygonal_geometry(part)

            polygons.extend(polygonal.geoms)

        if not polygons:
            return MultiPolygon([])

        return polygonal_geometry(
            shapely.union_all(polygons)
        )

    return MultiPolygon([])


def normalize_geometry(geometry):
    """Repair a geometry and retain polygonal components."""

    if not geometry.is_valid:
        geometry = shapely.make_valid(geometry)

    geometry = polygonal_geometry(geometry)

    if not geometry.is_valid:
        raise ValueError(
            "Invalid polygonal geometry after repair"
        )

    return geometry


def load_seeds(
    inspection,
    great_britain,
    northern_ireland,
):
    """Load, clip and deduplicate telephone seed locations."""

    features = inspection.read_features(PHONE_PATH)

    coordinates = inspection.project_points(features)

    codes = np.asarray([
        feature["properties"]["area_code"]
        for feature in features
    ])

    points = shapely.points(coordinates)

    shapely.prepare(great_britain)

    shapely.prepare(northern_ireland)

    gb_mask = shapely.covers(
        great_britain,
        points,
    )

    ni_mask = shapely.covers(
        northern_ireland,
        points,
    )

    outside_mask = ~(gb_mask | ni_mask)

    unexpected_gb = (
        gb_mask
        & (codes == NORTHERN_IRELAND_CODE)
    )

    unexpected_ni = (
        ni_mask
        & (codes != NORTHERN_IRELAND_CODE)
    )

    if np.any(unexpected_gb):
        raise ValueError(
            "Northern Ireland area code found "
            "inside Great Britain"
        )

    if np.any(unexpected_ni):
        raise ValueError(
            "Unexpected area code found "
            "inside Northern Ireland"
        )

    gb_coordinates = coordinates[gb_mask]

    gb_codes = codes[gb_mask]

    seed_lookup = {}

    for coordinate, code in zip(
        gb_coordinates,
        gb_codes,
    ):
        key = tuple(coordinate)

        previous = seed_lookup.get(key)

        if previous is not None and previous != code:
            raise ValueError(
                f"Conflicting seed codes at {key}: "
                f"{previous}, {code}"
            )

        seed_lookup[key] = str(code)

    seed_coordinates = np.asarray(
        list(seed_lookup.keys()),
        dtype=np.float64,
    )

    seed_codes = np.asarray(
        list(seed_lookup.values())
    )

    statistics = {
        "raw_observations": len(features),
        "outside_observations": int(
            np.count_nonzero(outside_mask)
        ),
        "gb_observations": int(
            np.count_nonzero(gb_mask)
        ),
        "ni_observations": int(
            np.count_nonzero(ni_mask)
        ),
        "gb_unique_seeds": len(seed_coordinates),
        "gb_duplicate_coordinates": (
            len(gb_coordinates)
            - len(seed_coordinates)
        ),
    }

    recovered_codes = set(seed_codes)

    recovered_codes.add(NORTHERN_IRELAND_CODE)

    if recovered_codes != set(codes):
        raise ValueError(
            "Area codes changed during seed preparation"
        )

    if len(recovered_codes) != EXPECTED_CODES:
        raise ValueError(
            f"Expected {EXPECTED_CODES} area codes, "
            f"found {len(recovered_codes)}"
        )

    return (
        seed_coordinates,
        seed_codes,
        statistics,
    )


def generate_voronoi_cells(
    coordinates,
    boundary,
):
    """Generate ordered Voronoi cells for unique seeds."""

    if shapely.geos_version < (3, 12, 0):
        raise RuntimeError(
            "Ordered Voronoi generation requires "
            "GEOS 3.12 or later"
        )

    multipoint = MultiPoint(coordinates)

    diagram = shapely.voronoi_polygons(
        multipoint,
        tolerance=0.0,
        extend_to=boundary.envelope,
        only_edges=False,
        ordered=True,
    )

    cells = shapely.get_parts(diagram)

    if len(cells) != len(coordinates):
        raise ValueError(
            f"Expected {len(coordinates):,} Voronoi cells, "
            f"received {len(cells):,}"
        )

    seed_points = shapely.points(coordinates)

    correct_order = shapely.covers(
        cells,
        seed_points,
    )

    if not np.all(correct_order):
        raise ValueError(
            "Voronoi cells do not match their seed order"
        )

    return cells


def dissolve_and_clip(
    cells,
    codes,
    boundary,
):
    """Dissolve same-code cells and clip to Great Britain."""

    indices_by_code = defaultdict(list)

    for index, code in enumerate(codes):
        indices_by_code[str(code)].append(index)

    polygons = {}

    total_codes = len(indices_by_code)

    for position, code in enumerate(
        sorted(indices_by_code),
        start=1,
    ):
        indices = indices_by_code[code]

        # Dissolve before clipping or simplifying.
        dissolved = shapely.union_all(
            cells[indices]
        )

        clipped = shapely.intersection(
            dissolved,
            boundary,
        )

        geometry = normalize_geometry(clipped)

        if geometry.is_empty or geometry.area <= 0:
            raise ValueError(
                f"Empty polygon for area code {code}"
            )

        polygons[code] = geometry

        if position % 50 == 0 or position == total_codes:
            print(
                f"  Dissolved and clipped: "
                f"{position:,} / {total_codes:,}"
            )

    return polygons


def classify_cities(
    inspection,
    polygons,
):
    """Associate OSM city points with area code polygons."""

    cities = [
        feature
        for feature in inspection.read_features(
            SETTLEMENT_PATH
        )
        if feature["properties"]["place"] == "city"
    ]

    if len(cities) != EXPECTED_CITY_OBSERVATIONS:
        raise ValueError(
            f"Expected {EXPECTED_CITY_OBSERVATIONS} "
            f"city observations, found {len(cities)}"
        )

    coordinates = inspection.project_points(cities)

    points = shapely.points(coordinates)

    codes = sorted(polygons)

    geometries = [
        polygons[code]
        for code in codes
    ]

    tree = STRtree(geometries)

    cities_by_code = defaultdict(set)

    unmatched = []

    ambiguous = []

    assignments = []

    for index, point in enumerate(points):
        properties = cities[index]["properties"]

        name = (
            properties.get("name:en")
            or properties["name"]
        )

        matches = tree.query(
            point,
            predicate="covered_by",
        )

        if len(matches) == 0:
            unmatched.append(name)

            continue

        if len(matches) > 1:
            ambiguous.append((
                name,
                [codes[i] for i in matches],
            ))

            continue

        code = codes[int(matches[0])]

        cities_by_code[code].add(name)

        assignments.append((name, code))

    return (
        cities_by_code,
        assignments,
        unmatched,
        ambiguous,
    )


def validate_polygons(
    polygons,
    boundary,
    seed_coordinates,
    seed_codes,
):
    """Validate coverage, overlaps and seed containment."""

    geometries = list(polygons.values())

    invalid_codes = [
        code
        for code, geometry in polygons.items()
        if not geometry.is_valid
    ]

    empty_codes = [
        code
        for code, geometry in polygons.items()
        if geometry.is_empty
    ]

    if invalid_codes or empty_codes:
        raise ValueError(
            f"Invalid codes: {invalid_codes}; "
            f"Empty codes: {empty_codes}"
        )

    if len(polygons) != EXPECTED_CODES:
        raise ValueError(
            f"Expected {EXPECTED_CODES} polygons, "
            f"found {len(polygons)}"
        )

    print("  Calculating total polygon coverage...")

    union = shapely.union_all(geometries)

    boundary_area = boundary.area

    union_area = union.area

    summed_area = sum(
        geometry.area
        for geometry in geometries
    )

    missing_area = shapely.difference(
        boundary,
        union,
    ).area

    outside_area = shapely.difference(
        union,
        boundary,
    ).area

    overlap_area = max(
        0.0,
        summed_area - union_area,
    )

    print("  Validating seed containment...")

    seed_indices = defaultdict(list)

    for index, code in enumerate(seed_codes):
        seed_indices[str(code)].append(index)

    uncovered_seeds = Counter()

    for code, indices in seed_indices.items():
        geometry = polygons[code]

        shapely.prepare(geometry)

        points = shapely.points(
            seed_coordinates[indices]
        )

        covered = shapely.covers(
            geometry,
            points,
        )

        uncovered_count = int(
            np.count_nonzero(~covered)
        )

        if uncovered_count:
            uncovered_seeds[code] = uncovered_count

    statistics = {
        "boundary_area_km2": boundary_area / 1_000_000,
        "union_area_km2": union_area / 1_000_000,
        "coverage_percentage": (
            (boundary_area - missing_area)
            / boundary_area
            * 100
        ),
        "missing_area_km2": missing_area / 1_000_000,
        "outside_area_km2": outside_area / 1_000_000,
        "overlap_area_km2": overlap_area / 1_000_000,
        "uncovered_seeds": sum(
            uncovered_seeds.values()
        ),
    }

    return statistics, uncovered_seeds


def count_coordinates(geometry):
    """Count all exterior and interior ring coordinates."""

    total = 0

    for polygon in geometry.geoms:
        total += len(polygon.exterior.coords)

        for ring in polygon.interiors:
            total += len(ring.coords)

    return total


def create_output_features(
    polygons,
    cities_by_code,
):
    """Convert projected polygons back to WGS84."""

    features = []

    for code in sorted(polygons):
        geometry = transform(
            INVERSE_TRANSFORMER.transform,
            polygons[code],
        )

        geometry = normalize_geometry(geometry)

        features.append({
            "type": "Feature",
            "id": code,
            "properties": {
                "area_code": code,
                "city": code in cities_by_code,
            },
            "geometry": mapping(geometry),
        })

    return features


def write_geojson(features):
    """Write the preliminary GeoJSON atomically."""

    temporary_path = OUTPUT_PATH.with_suffix(
        ".geojson.tmp"
    )

    with temporary_path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            {
                "type": "FeatureCollection",
                "features": features,
            },
            file,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )

    temporary_path.replace(OUTPUT_PATH)


def write_report(
    polygons,
    seed_codes,
    seed_statistics,
    validation_statistics,
    uncovered_seeds,
    cities_by_code,
    assignments,
    unmatched,
    ambiguous,
    elapsed,
):
    """Write detailed reconstruction statistics."""

    seed_counts = Counter(seed_codes)

    with REPORT_PATH.open(
        "w",
        encoding="utf-8",
    ) as file:

        print(
            "UNITED KINGDOM AREA CODE VORONOI GENERATION",
            file=file,
        )

        print("\nSEED PREPARATION", file=file)
        print("=" * 65, file=file)

        for key, value in seed_statistics.items():
            print(
                f"  {key}: {value:,}",
                file=file,
            )

        print("\nGEOMETRY VALIDATION", file=file)
        print("=" * 65, file=file)

        for key, value in validation_statistics.items():
            print(
                f"  {key}: {value:,.8f}",
                file=file,
            )

        if uncovered_seeds:
            print("\nUncovered seeds:", file=file)

            for code, count in sorted(
                uncovered_seeds.items()
            ):
                print(
                    f"  {code}: {count}",
                    file=file,
                )

        print("\nCITY CLASSIFICATION", file=file)
        print("=" * 65, file=file)

        print(
            f"Assigned city observations: "
            f"{len(assignments)}",
            file=file,
        )

        print(
            f"Unique city area codes: "
            f"{len(cities_by_code)}",
            file=file,
        )

        print(
            f"Unmatched cities: {unmatched or 'None'}",
            file=file,
        )

        print(
            f"Ambiguous cities: {ambiguous or 'None'}",
            file=file,
        )

        for code, names in sorted(
            cities_by_code.items()
        ):
            print(
                f"  {code}: "
                + ", ".join(sorted(names)),
                file=file,
            )

        print("\nPER-CODE GEOMETRY STATISTICS", file=file)
        print("=" * 65, file=file)

        print(
            "Code\tSeeds\tArea (km2)\tComponents\t"
            "Coordinates\tCity",
            file=file,
        )

        for code, geometry in sorted(
            polygons.items()
        ):
            seeds = (
                "Direct"
                if code == NORTHERN_IRELAND_CODE
                else str(seed_counts[code])
            )

            print(
                f"{code}\t"
                f"{seeds}\t"
                f"{geometry.area / 1_000_000:.6f}\t"
                f"{len(geometry.geoms)}\t"
                f"{count_coordinates(geometry)}\t"
                f"{code in cities_by_code}",
                file=file,
            )

        print("\nSMALLEST AREA CODE REGIONS", file=file)
        print("=" * 65, file=file)

        for code, geometry in sorted(
            polygons.items(),
            key=lambda item: item[1].area,
        )[:25]:
            print(
                f"  {code}: "
                f"{geometry.area / 1_000_000:.3f} km2",
                file=file,
            )

        print("\nLARGEST AREA CODE REGIONS", file=file)
        print("=" * 65, file=file)

        for code, geometry in sorted(
            polygons.items(),
            key=lambda item: item[1].area,
            reverse=True,
        )[:25]:
            print(
                f"  {code}: "
                f"{geometry.area / 1_000_000:.3f} km2",
                file=file,
            )

        print("\nMOST FRAGMENTED AREA CODE REGIONS", file=file)
        print("=" * 65, file=file)

        for code, geometry in sorted(
            polygons.items(),
            key=lambda item: len(item[1].geoms),
            reverse=True,
        )[:25]:
            print(
                f"  {code}: "
                f"{len(geometry.geoms):,} components",
                file=file,
            )

        print("\nOUTPUT SUMMARY", file=file)
        print("=" * 65, file=file)

        print(
            f"Area codes: {len(polygons)}",
            file=file,
        )

        print(
            f"City area codes: {len(cities_by_code)}",
            file=file,
        )

        print(
            f"Polygon components: "
            f"{sum(len(g.geoms) for g in polygons.values()):,}",
            file=file,
        )

        print(
            f"Coordinates: "
            f"{sum(count_coordinates(g) for g in polygons.values()):,}",
            file=file,
        )

        print(
            f"GeoJSON size: "
            f"{OUTPUT_PATH.stat().st_size / 1_000_000:.2f} MB",
            file=file,
        )

        print(
            f"Processing time: {elapsed:.2f} seconds",
            file=file,
        )


def main():
    start_time = time.perf_counter()

    print("UNITED KINGDOM AREA CODE VORONOI GENERATION")

    print(f"\nShapely version: {shapely.__version__}")

    print(f"GEOS version: {shapely.geos_version_string}")

    inspection = load_inspection_module()

    print("\nLoading constituent country boundaries...")

    countries = inspection.load_boundaries()

    northern_ireland = normalize_geometry(
        countries["Northern Ireland"]
    )

    great_britain = normalize_geometry(
        shapely.union_all([
            geometry
            for name, geometry in countries.items()
            if name != "Northern Ireland"
        ])
    )

    uk_boundary = normalize_geometry(
        shapely.union_all([
            great_britain,
            northern_ireland,
        ])
    )

    print("\nPreparing telephone seed locations...")

    (
        seed_coordinates,
        seed_codes,
        seed_statistics,
    ) = load_seeds(
        inspection,
        great_britain,
        northern_ireland,
    )

    for key, value in seed_statistics.items():
        print(f"  {key}: {value:,}")

    print(
        f"\nGenerating {len(seed_coordinates):,} "
        f"Voronoi cells..."
    )

    cells = generate_voronoi_cells(
        seed_coordinates,
        great_britain,
    )

    print(f"  Generated cells: {len(cells):,}")

    print("\nDissolving and clipping area code polygons...")

    polygons = dissolve_and_clip(
        cells,
        seed_codes,
        great_britain,
    )

    polygons[NORTHERN_IRELAND_CODE] = (
        northern_ireland
    )

    del cells

    print("\nValidating generated polygons...")

    (
        validation_statistics,
        uncovered_seeds,
    ) = validate_polygons(
        polygons,
        uk_boundary,
        seed_coordinates,
        seed_codes,
    )

    for key, value in validation_statistics.items():
        print(f"  {key}: {value:,.8f}")

    print("\nClassifying city area codes...")

    (
        cities_by_code,
        assignments,
        unmatched,
        ambiguous,
    ) = classify_cities(
        inspection,
        polygons,
    )

    print(
        f"  Assigned city observations: "
        f"{len(assignments)}"
    )

    print(
        f"  Unique city area codes: "
        f"{len(cities_by_code)}"
    )

    print(
        f"  Unmatched cities: {len(unmatched)}"
    )

    print(
        f"  Ambiguous cities: {len(ambiguous)}"
    )

    if len(cities_by_code) != EXPECTED_CITY_CODES:
        print(
            f"  WARNING: Expected {EXPECTED_CITY_CODES} "
            f"city area codes"
        )

    if unmatched or ambiguous:
        print(
            "  WARNING: Some city observations "
            "require manual review"
        )

    print("\nCreating preliminary GeoJSON...")

    features = create_output_features(
        polygons,
        cities_by_code,
    )

    write_geojson(features)

    elapsed = time.perf_counter() - start_time

    print("\nWriting generation report...")

    write_report(
        polygons,
        seed_codes,
        seed_statistics,
        validation_statistics,
        uncovered_seeds,
        cities_by_code,
        assignments,
        unmatched,
        ambiguous,
        elapsed,
    )

    print("\n" + "=" * 65)

    print("VORONOI GENERATION COMPLETE")

    print("=" * 65)

    print(
        f"  Area codes: {len(features)}"
    )

    print(
        f"  City area codes: {len(cities_by_code)}"
    )

    print(
        f"  Coverage: "
        f"{validation_statistics['coverage_percentage']:.8f}%"
    )

    print(
        f"  Missing area: "
        f"{validation_statistics['missing_area_km2']:.8f} km2"
    )

    print(
        f"  Overlapping area: "
        f"{validation_statistics['overlap_area_km2']:.8f} km2"
    )

    print(
        f"  Uncovered seeds: "
        f"{validation_statistics['uncovered_seeds']:,}"
    )

    print(
        f"  GeoJSON size: "
        f"{OUTPUT_PATH.stat().st_size / 1_000_000:.2f} MB"
    )

    print(
        f"  Processing time: {elapsed:.2f} seconds"
    )

    print("\nOutput files:")

    for path in (
        OUTPUT_PATH,
        REPORT_PATH,
    ):
        print(f"  {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()