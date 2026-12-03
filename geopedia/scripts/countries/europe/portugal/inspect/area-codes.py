"""
Inspect Portugal's municipality-to-phone-code spatial matches.

Compares the original municipality geometries against HelloQuiz's
phone code regions to identify reliable, ambiguous, and missing
phone code assignments.

Inputs:
    data/raw/countries/portugal/municipalities-portugal.geojson
    data/raw/countries/portugal/helloquiz-3-digit-phone-codes.geojson

Output:
    data/raw/countries/portugal/area-code-inspection.txt

Usage:
    python scripts/countries/europe/portugal/inspect/area-codes.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import re

import ijson
from pyproj import Transformer
from shapely import make_valid
from shapely.geometry import shape
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/portugal"

MUNICIPALITIES_PATH = RAW_DIR / "municipalities-portugal.geojson"
AREA_CODES_PATH = RAW_DIR / "helloquiz-3-digit-phone-codes.geojson"

REPORT_PATH = RAW_DIR / "area-code-inspection.txt"

# Diagnostic thresholds only. These do not determine assignments.
LOW_OVERLAP_THRESHOLD = 90.0
AMBIGUOUS_OVERLAP_THRESHOLD = 10.0

EXPECTED_CODES = {
    "21", "22",
    "231", "232", "233", "234", "235", "236", "238", "239",
    "241", "242", "243", "244", "245", "249",
    "251", "252", "253", "254", "255", "256", "257", "258", "259",
    "261", "262", "263", "265", "266", "268", "269",
    "271", "272", "273", "274", "275", "276", "277", "278", "279",
    "281", "282", "283", "284", "285", "286", "289",
    "291", "292", "295", "296",
}

# Equal-area projection covering mainland Portugal,
# Madeira, and the Azores.
PROJECT = Transformer.from_crs(
    "EPSG:4326",
    "+proj=laea +lat_0=38 +lon_0=-15 "
    "+datum=WGS84 +units=m +no_defs",
    always_xy=True,
).transform


def read_features(path):
    """Stream features from a GeoJSON FeatureCollection."""

    with path.open("rb") as file:
        yield from ijson.items(
            file,
            "features.item",
            use_float=True,
        )


def polygon_parts(geometry):
    """Extract polygonal components from a geometry."""

    if geometry.is_empty:
        return []

    if geometry.geom_type == "Polygon":
        return [geometry]

    if geometry.geom_type in {
        "MultiPolygon",
        "GeometryCollection",
    }:
        parts = []

        for part in geometry.geoms:
            parts.extend(polygon_parts(part))

        return parts

    return []


def prepare_geometry(raw_geometry):
    """Repair, extract, and project polygonal geometry."""

    geometry = shape(raw_geometry)

    if not geometry.is_valid:
        geometry = make_valid(geometry)

    parts = polygon_parts(geometry)

    if not parts:
        raise ValueError("Geometry has no polygonal components.")

    geometry = unary_union(parts)
    geometry = transform(PROJECT, geometry)

    if not geometry.is_valid:
        geometry = make_valid(geometry)

    parts = polygon_parts(geometry)

    if not parts:
        raise ValueError("Projected geometry has no polygons.")

    geometry = unary_union(parts)

    if geometry.is_empty or geometry.area <= 0:
        raise ValueError("Geometry has no positive area.")

    return geometry


def parse_area_codes(value):
    """Normalize a phone code or comma-separated answer set."""

    if not isinstance(value, str):
        raise ValueError(f"Invalid phone code value: {value!r}")

    codes = tuple(sorted({
        code.strip()
        for code in value.split(",")
        if code.strip()
    }))

    if not codes:
        raise ValueError("Empty phone code assignment.")

    for code in codes:
        if not re.fullmatch(r"2\d{1,2}", code):
            raise ValueError(f"Unexpected phone code: {code}")

    return codes


def load_area_codes():
    """Load and group reference geometries by exact answer set."""

    grouped_geometries = defaultdict(list)
    source_flags = defaultdict(set)
    feature_count = 0

    for feature in read_features(AREA_CODES_PATH):
        properties = feature["properties"]

        codes = parse_area_codes(properties.get("CC_2"))

        geometry = prepare_geometry(feature["geometry"])

        grouped_geometries[codes].append(geometry)

        flag = properties.get("COUNTRY")

        if flag:
            source_flags[codes].add(str(flag))

        feature_count += 1

    regions = []

    for codes, geometries in sorted(grouped_geometries.items()):
        geometry = unary_union(geometries)

        regions.append({
            "codes": codes,
            "geometry": geometry,
            "source_flags": sorted(source_flags[codes]),
        })

    return regions, feature_count


def load_municipalities():
    """Load original municipality geometries and metadata."""

    municipalities = []
    seen_ids = set()

    for feature in read_features(MUNICIPALITIES_PATH):
        properties = feature["properties"]

        municipality_id = properties["con_code"]

        if not re.fullmatch(r"\d{4}", municipality_id):
            raise ValueError(
                f"Invalid municipality ID: {municipality_id}"
            )

        if municipality_id in seen_ids:
            raise ValueError(
                f"Duplicate municipality ID: {municipality_id}"
            )

        seen_ids.add(municipality_id)

        municipalities.append({
            "id": municipality_id,
            "name": properties["con_name"],
            "district": properties["dis_name"],
            "geometry": prepare_geometry(feature["geometry"]),
        })

    return sorted(
        municipalities,
        key=lambda municipality: municipality["id"],
    )


def match_municipality(municipality, regions, tree):
    """Calculate and rank all positive-area reference intersections."""

    geometry = municipality["geometry"]
    municipality_area = geometry.area

    candidates = []
    intersections = []

    for index in tree.query(geometry, predicate="intersects"):
        region = regions[int(index)]

        intersection = geometry.intersection(region["geometry"])
        intersection_area = intersection.area

        if intersection_area <= 0:
            continue

        percentage = (
            intersection_area / municipality_area * 100
        )

        candidates.append({
            "codes": region["codes"],
            "area": intersection_area,
            "percentage": percentage,
        })

        intersections.append(intersection)

    candidates.sort(
        key=lambda candidate: (
            -candidate["area"],
            candidate["codes"],
        )
    )

    # Union the intersections so overlapping reference polygons
    # cannot cause coverage to exceed 100%.
    covered_area = (
        unary_union(intersections).area
        if intersections
        else 0.0
    )

    coverage = min(
        100.0,
        covered_area / municipality_area * 100,
    )

    best = candidates[0] if candidates else None

    second = (
        candidates[1]
        if len(candidates) > 1
        else None
    )

    return {
        "municipality": municipality,
        "candidates": candidates,
        "best": best,
        "second": second,
        "coverage": coverage,
    }


def format_codes(codes):
    """Format an answer set for the inspection report."""

    return ", ".join(codes)


def format_match(result):
    """Format a municipality and its ranked candidate regions."""

    municipality = result["municipality"]

    lines = [
        (
            f'{municipality["id"]} | '
            f'{municipality["name"]} | '
            f'{municipality["district"]}'
        ),
        f'  Reference coverage: {result["coverage"]:.2f}%',
    ]

    if result["best"] is None:
        lines.append("  Best match: NONE")
        return "\n".join(lines)

    best = result["best"]

    lines.append(
        f'  Best match: {format_codes(best["codes"])} '
        f'({best["percentage"]:.2f}%)'
    )

    lines.append("  Candidates:")

    for candidate in result["candidates"]:
        lines.append(
            f'    {format_codes(candidate["codes"]):12s} '
            f'{candidate["percentage"]:8.2f}%'
        )

    return "\n".join(lines)


def write_section(report, title):
    """Write a report section heading."""

    report.write("\n")
    report.write("=" * 80 + "\n")
    report.write(title + "\n")
    report.write("=" * 80 + "\n\n")


def write_matches(report, title, results):
    """Write a collection of municipality matching results."""

    write_section(report, f"{title} ({len(results)})")

    if not results:
        report.write("None\n")
        return

    for result in results:
        report.write(format_match(result))
        report.write("\n\n")


def main():
    print("Loading phone code reference regions...")

    regions, source_feature_count = load_area_codes()

    available_codes = {
        code
        for region in regions
        for code in region["codes"]
    }

    available_prefixes = {
        code[:2]
        for code in available_codes
    }

    missing_codes = EXPECTED_CODES - available_codes
    unexpected_codes = available_codes - EXPECTED_CODES

    print(f"  Source features: {source_feature_count}")
    print(f"  Unique answer sets: {len(regions)}")
    print(f"  Unique phone codes: {len(available_codes)}")
    print(f"  Unique prefixes: {len(available_prefixes)}")

    print("\nLoading municipalities...")

    municipalities = load_municipalities()

    print(f"  Municipalities: {len(municipalities)}")

    tree = STRtree([
        region["geometry"]
        for region in regions
    ])

    results = []

    print("\nMatching municipalities to phone code regions...")

    for index, municipality in enumerate(municipalities, start=1):
        result = match_municipality(
            municipality,
            regions,
            tree,
        )

        results.append(result)

        if index % 25 == 0 or index == len(municipalities):
            print(f"  Processed {index}/{len(municipalities)}")

    unmatched = [
        result
        for result in results
        if result["best"] is None
    ]

    low_overlap = [
        result
        for result in results
        if result["best"] is not None
        and result["best"]["percentage"] < LOW_OVERLAP_THRESHOLD
    ]

    ambiguous = [
        result
        for result in results
        if result["second"] is not None
        and result["second"]["percentage"]
        >= AMBIGUOUS_OVERLAP_THRESHOLD
    ]

    low_coverage = [
        result
        for result in results
        if result["coverage"] < LOW_OVERLAP_THRESHOLD
    ]

    multi_answer = [
        result
        for result in results
        if result["best"] is not None
        and len(result["best"]["codes"]) > 1
    ]

    cross_prefix = [
        result
        for result in multi_answer
        if len({
            code[:2]
            for code in result["best"]["codes"]
        }) > 1
    ]

    assignment_counts = Counter(
        result["best"]["codes"]
        for result in results
        if result["best"] is not None
    )

    prefix_counts = Counter(
        tuple(sorted({
            code[:2]
            for code in result["best"]["codes"]
        }))
        for result in results
        if result["best"] is not None
    )

    assigned_codes = {
        code
        for codes in assignment_counts
        for code in codes
    }

    assigned_prefixes = {
        prefix
        for prefixes in prefix_counts
        for prefix in prefixes
    }

    with REPORT_PATH.open("w", encoding="utf-8") as report:
        write_section(report, "PORTUGAL PHONE CODE INSPECTION")

        report.write(f"Municipalities: {len(municipalities)}\n")
        report.write(f"Source features: {source_feature_count}\n")
        report.write(f"Unique answer sets: {len(regions)}\n")
        report.write(f"Unique phone codes: {len(available_codes)}\n")
        report.write(f"Unique prefixes: {len(available_prefixes)}\n")

        report.write(
            f"Missing expected codes: "
            f"{sorted(missing_codes)}\n"
        )

        report.write(
            f"Unexpected codes: "
            f"{sorted(unexpected_codes)}\n"
        )

        write_section(report, "REFERENCE PHONE CODE REGIONS")

        for region in regions:
            codes = format_codes(region["codes"])

            area_km2 = region["geometry"].area / 1_000_000

            flags = ", ".join(region["source_flags"]) or "None"

            report.write(
                f"{codes:12s} | "
                f"{area_km2:12,.2f} km² | "
                f"Source flags: {flags}\n"
            )

        write_section(report, "MATCHING SUMMARY")

        report.write(
            f"Matched municipalities: "
            f"{len(results) - len(unmatched)}\n"
        )

        report.write(
            f"Unmatched municipalities: {len(unmatched)}\n"
        )

        report.write(
            f"Best overlap below {LOW_OVERLAP_THRESHOLD}%: "
            f"{len(low_overlap)}\n"
        )

        report.write(
            f"Second overlap at least "
            f"{AMBIGUOUS_OVERLAP_THRESHOLD}%: "
            f"{len(ambiguous)}\n"
        )

        report.write(
            f"Coverage below {LOW_OVERLAP_THRESHOLD}%: "
            f"{len(low_coverage)}\n"
        )

        report.write(
            f"Multi-answer municipalities: "
            f"{len(multi_answer)}\n"
        )

        report.write(
            f"Cross-prefix multi-answer municipalities: "
            f"{len(cross_prefix)}\n"
        )

        report.write(
            f"Assigned unique phone codes: "
            f"{len(assigned_codes)}\n"
        )

        report.write(
            f"Assigned unique prefixes: "
            f"{len(assigned_prefixes)}\n"
        )

        report.write(
            f"Reference codes without assignments: "
            f"{sorted(available_codes - assigned_codes)}\n"
        )

        write_section(report, "PHONE CODE ASSIGNMENT COUNTS")

        for region in regions:
            codes = region["codes"]
            count = assignment_counts[codes]

            report.write(
                f"{format_codes(codes):12s} | "
                f"{count:3d} municipalities\n"
            )

        write_section(report, "PREFIX ASSIGNMENT COUNTS")

        for prefixes, count in sorted(prefix_counts.items()):
            report.write(
                f"{format_codes(prefixes):12s} | "
                f"{count:3d} municipalities\n"
            )

        write_matches(
            report,
            "UNMATCHED MUNICIPALITIES",
            unmatched,
        )

        write_matches(
            report,
            "LOW BEST-MATCH OVERLAP",
            sorted(
                low_overlap,
                key=lambda result: result["best"]["percentage"],
            ),
        )

        write_matches(
            report,
            "AMBIGUOUS MUNICIPALITIES",
            sorted(
                ambiguous,
                key=lambda result: -result["second"]["percentage"],
            ),
        )

        write_matches(
            report,
            "LOW REFERENCE COVERAGE",
            sorted(
                low_coverage,
                key=lambda result: result["coverage"],
            ),
        )

        write_matches(
            report,
            "MULTI-ANSWER MUNICIPALITIES",
            multi_answer,
        )

        write_matches(
            report,
            "CROSS-PREFIX MUNICIPALITIES",
            cross_prefix,
        )

        write_matches(
            report,
            "ALL MUNICIPALITY MATCHES",
            results,
        )

    print("\nMatching summary")
    print("-" * 60)

    print(f"Municipalities:             {len(municipalities)}")
    print(f"Matched:                    {len(results) - len(unmatched)}")
    print(f"Unmatched:                  {len(unmatched)}")
    print(f"Low overlap:                {len(low_overlap)}")
    print(f"Ambiguous:                  {len(ambiguous)}")
    print(f"Low coverage:               {len(low_coverage)}")
    print(f"Multi-answer:               {len(multi_answer)}")
    print(f"Cross-prefix:               {len(cross_prefix)}")
    print(f"Assigned phone codes:       {len(assigned_codes)}")
    print(f"Assigned prefixes:          {len(assigned_prefixes)}")
    print(f"Missing code assignments:   {sorted(available_codes - assigned_codes)}")

    print(f"\nReport written to:\n{REPORT_PATH}")


if __name__ == "__main__":
    main()