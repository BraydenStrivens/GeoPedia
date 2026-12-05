"""
Inspect geographic coverage and topology of Dutch area code boundaries.

Reports:
    - Geometry repair statistics
    - Duplicate area code geometry relationships
    - Overlaps between different area codes
    - Coverage relative to raw administrative boundaries
    - Geographic area outside administrative boundaries

Inputs:
    data/raw/countries/netherlands/netnummers.kml
    data/raw/countries/netherlands/geoBoundaries-NLD-ADM1.geojson

Usage:
    python scripts/countries/europe/netherlands/inspect/area-code-coverage.py
"""

from collections import defaultdict
from pathlib import Path
import importlib.util
import xml.etree.ElementTree as ET

import ijson

from pyproj import Transformer

from shapely import make_valid
from shapely.geometry import shape
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

INPUT_DIR = ROOT / "data/raw/countries/netherlands"

KML_PATH = INPUT_DIR / "netnummers.kml"

ADMIN_PATH = (
    INPUT_DIR / "geoBoundaries-NLD-ADM1.geojson"
)

PARSER_PATH = (
    Path(__file__).resolve().parent / "area-codes.py"
)

spec = importlib.util.spec_from_file_location(
    "area_code_inspection",
    PARSER_PATH,
)

parser = importlib.util.module_from_spec(spec)

spec.loader.exec_module(parser)


TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    (
        "+proj=laea "
        "+lat_0=52 "
        "+lon_0=5.5 "
        "+datum=WGS84 "
        "+units=m "
        "+no_defs"
    ),
    always_xy=True,
)

MIN_REPORTED_OVERLAP_M2 = 1.0

MAX_REPORTED_OVERLAPS = 30


def polygon_parts(geometry):
    """Recursively extract polygonal components."""

    if geometry.is_empty:
        return []

    if geometry.geom_type == "Polygon":
        return [geometry]

    if hasattr(geometry, "geoms"):
        parts = []

        for component in geometry.geoms:
            parts.extend(polygon_parts(component))

        return parts

    return []


def repair_geometry(geometry):
    """Repair a geometry and retain polygonal components."""

    if (
        geometry.is_valid
        and geometry.geom_type in {
            "Polygon",
            "MultiPolygon",
        }
        and not geometry.is_empty
        and geometry.area > 0
    ):
        return geometry

    repaired = make_valid(geometry)

    parts = polygon_parts(repaired)

    if not parts:
        raise ValueError(
            "No polygonal components after repair"
        )

    repaired = unary_union(parts)

    if (
        repaired.is_empty
        or not repaired.is_valid
        or repaired.area <= 0
    ):
        raise ValueError(
            "Geometry repair failed"
        )

    return repaired


def project(geometry):
    """Project geometry into an equal-area coordinate system."""

    projected = transform(
        TRANSFORMER.transform,
        geometry,
    )

    return repair_geometry(projected)


def km2(area):
    """Convert square meters to square kilometers."""

    return area / 1_000_000


def load_area_codes():
    """Load, repair, project, and dissolve area code polygons."""

    root = ET.parse(KML_PATH).getroot()

    grouped = defaultdict(list)

    print("\nGEOMETRY REPAIRS")
    print("-" * 65)

    repair_count = 0

    for placemark in parser.descendants(
        root,
        "Placemark",
    ):
        code = parser.child_text(
            placemark,
            "name",
        )

        for element in parser.descendants(
            placemark,
            "Polygon",
        ):
            geometry = parser.parse_polygon(element)

            if not geometry.is_valid:
                repair_count += 1

                original_area = geometry.area

                repaired = repair_geometry(geometry)

                repaired_area = repaired.area

                difference = (
                    repaired_area - original_area
                )

                percentage = (
                    100 * difference / original_area
                    if original_area > 0
                    else float("nan")
                )

                print(f"  Area code: {code}")

                print(
                    f"    Original area: "
                    f"{original_area:.12f} deg²"
                )

                print(
                    f"    Repaired area: "
                    f"{repaired_area:.12f} deg²"
                )

                print(
                    f"    Area change: "
                    f"{percentage:+.8f}%"
                )

                print(
                    f"    Result type: "
                    f"{repaired.geom_type}"
                )

                geometry = repaired

            grouped[code].append(
                project(geometry)
            )

    print(f"  Repaired polygons: {repair_count}")

    print("\nDUPLICATE AREA CODE GEOMETRIES")
    print("-" * 65)

    dissolved = {}

    for code, geometries in sorted(
        grouped.items()
    ):
        if len(geometries) > 1:
            combined = unary_union(geometries)

            summed_area = sum(
                geometry.area
                for geometry in geometries
            )

            overlap_area = max(
                0,
                summed_area - combined.area,
            )

            print(f"  {code}")

            print(
                f"    Source polygons: "
                f"{len(geometries)}"
            )

            print(
                f"    Overlapping area: "
                f"{km2(overlap_area):.8f} km²"
            )

            print(
                f"    Result type: "
                f"{combined.geom_type}"
            )

            print(
                f"    Polygon components: "
                f"{len(polygon_parts(combined))}"
            )

        dissolved[code] = repair_geometry(
            unary_union(geometries)
        )

    return dissolved


def load_national_geometry():
    """Dissolve the original province geometries."""

    geometries = []

    with ADMIN_PATH.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            geometry = repair_geometry(
                shape(feature["geometry"])
            )

            geometries.append(
                project(geometry)
            )

    return repair_geometry(
        unary_union(geometries)
    )


def inspect_overlaps(area_codes):
    """Measure overlaps between different area codes."""

    codes = sorted(area_codes)

    geometries = [
        area_codes[code]
        for code in codes
    ]

    tree = STRtree(geometries)

    overlaps = []

    for index, geometry in enumerate(
        geometries
    ):
        candidates = tree.query(
            geometry,
            predicate="intersects",
        )

        for candidate in candidates:
            candidate = int(candidate)

            if candidate <= index:
                continue

            overlap = geometry.intersection(
                geometries[candidate]
            ).area

            if overlap <= 0:
                continue

            overlaps.append({
                "first": codes[index],
                "second": codes[candidate],
                "area": overlap,
            })

    overlaps.sort(
        key=lambda overlap: overlap["area"],
        reverse=True,
    )

    significant = [
        overlap
        for overlap in overlaps
        if overlap["area"] >= MIN_REPORTED_OVERLAP_M2
    ]

    total_overlap = sum(
        overlap["area"]
        for overlap in overlaps
    )

    print("\nAREA CODE OVERLAPS")
    print("-" * 65)

    print(
        f"  Positive-area overlap pairs: "
        f"{len(overlaps)}"
    )

    print(
        f"  Overlap pairs >= "
        f"{MIN_REPORTED_OVERLAP_M2:.0f} m²: "
        f"{len(significant)}"
    )

    print(
        f"  Total pairwise overlap area: "
        f"{km2(total_overlap):.8f} km²"
    )

    print("\n  Largest overlaps:")

    if not significant:
        print("    None above reporting threshold")

    for overlap in significant[
        :MAX_REPORTED_OVERLAPS
    ]:
        print(
            f"    {overlap['first']} / "
            f"{overlap['second']}: "
            f"{km2(overlap['area']):.8f} km²"
        )


def inspect_coverage(
    area_codes,
    national_geometry,
):
    """Compare area code coverage with administrative coverage."""

    combined = repair_geometry(
        unary_union(
            list(area_codes.values())
        )
    )

    national_area = national_geometry.area

    combined_area = combined.area

    covered = national_geometry.intersection(
        combined
    )

    missing = national_geometry.difference(
        combined
    )

    outside = combined.difference(
        national_geometry
    )

    coverage_percentage = (
        100 * covered.area / national_area
    )

    print("\nNATIONAL COVERAGE")
    print("-" * 65)

    print(
        f"  Administrative area: "
        f"{km2(national_area):,.4f} km²"
    )

    print(
        f"  Area code union area: "
        f"{km2(combined_area):,.4f} km²"
    )

    print(
        f"  Covered administrative area: "
        f"{km2(covered.area):,.4f} km²"
    )

    print(
        f"  Uncovered administrative area: "
        f"{km2(missing.area):,.4f} km²"
    )

    print(
        f"  Area outside administrative boundaries: "
        f"{km2(outside.area):,.4f} km²"
    )

    print(
        f"  Administrative coverage: "
        f"{coverage_percentage:.6f}%"
    )

    missing_parts = sorted(
        polygon_parts(missing),
        key=lambda geometry: geometry.area,
        reverse=True,
    )

    print("\n  Largest uncovered components:")

    inverse_transformer = Transformer.from_crs(
        TRANSFORMER.target_crs,
        "EPSG:4326",
        always_xy=True,
    )

    for geometry in missing_parts[:15]:
        if geometry.area < 10_000:
            break

        point = geometry.representative_point()

        longitude, latitude = (
            inverse_transformer.transform(
                point.x,
                point.y,
            )
        )

        print(
            f"    {km2(geometry.area):,.4f} km² | "
            f"location=({longitude:.5f}, "
            f"{latitude:.5f})"
        )

    outside_codes = []

    for code, geometry in area_codes.items():
        outside_area = geometry.difference(
            national_geometry
        ).area

        if outside_area < 10_000:
            continue

        outside_codes.append({
            "code": code,
            "area": outside_area,
            "percentage": (
                100 * outside_area / geometry.area
            ),
        })

    outside_codes.sort(
        key=lambda record: record["area"],
        reverse=True,
    )

    print("\n  Area codes with largest external areas:")

    for record in outside_codes[:15]:
        print(
            f"    {record['code']}: "
            f"{km2(record['area']):,.4f} km² "
            f"({record['percentage']:.4f}%)"
        )


def main():
    print(
        "NETHERLANDS AREA CODE COVERAGE INSPECTION"
    )

    area_codes = load_area_codes()

    print(
        f"\nUnique dissolved area codes: "
        f"{len(area_codes)}"
    )

    national_geometry = load_national_geometry()

    inspect_overlaps(area_codes)

    inspect_coverage(
        area_codes,
        national_geometry,
    )

    print("\nInspection complete.")


if __name__ == "__main__":
    main()