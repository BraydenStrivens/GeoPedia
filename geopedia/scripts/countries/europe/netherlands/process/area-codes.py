"""
Process geographic telephone area code boundaries for the Netherlands.

Processing:
    - Parses geographic area code polygons from KML.
    - Repairs the invalid 015 polygon.
    - Dissolves the two disconnected 0346 polygons.
    - Preserves original geographic resolution.
    - Derives one-digit and two-digit prefix boundaries.
    - Validates identifiers, counts, geometries, overlaps,
      and geographic coverage across all three datasets.

Input:
    data/raw/countries/netherlands/netnummers.kml

Outputs:
    public/data/countries/netherlands/geojson/area-code-prefixes-1-digit.geojson
    public/data/countries/netherlands/geojson/area-code-prefixes-2-digit.geojson
    public/data/countries/netherlands/geojson/area-codes.geojson

Usage:
    python scripts/countries/europe/netherlands/process/area-codes.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import json
import re
import xml.etree.ElementTree as ET

from shapely import get_num_coordinates, make_valid
from shapely.geometry import Polygon, mapping
from shapely.ops import unary_union
from shapely.strtree import STRtree
from shapely.validation import explain_validity


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT / "data/raw/countries/netherlands/netnummers.kml"
)

OUTPUT_DIR = (
    ROOT / "public/data/countries/netherlands/geojson"
)

EXPECTED_PLACEMARK_COUNT = 142

EXPECTED_FULL_CODE_COUNT = 141

EXPECTED_PREFIX_1_COUNT = 6

EXPECTED_PREFIX_2_COUNT = 50

EXPECTED_CODE_LENGTH_COUNTS = {
    3: 30,
    4: 111,
}

EXPECTED_DUPLICATES = {
    "0346": 2,
}

EXPECTED_INVALID_CODES = {
    "015",
}

EXPECTED_PREFIX_1_COUNTS = {
    "01": 25,
    "02": 17,
    "03": 21,
    "04": 21,
    "05": 47,
    "07": 10,
}

EXPECTED_PREFIX_2_CODES = set("""
010 011 013 015 016 017 018
020 022 023 024 025 026 029
030 031 032 033 034 035 036 038
040 041 043 045 046 047 048 049
050 051 052 053 054 055 056 057 058 059
070 071 072 073 074 075 076 077 078 079
""".split())

EXPECTED_FULL_CODES = set("""
010 0111 0113 0114 0115 0117 0118 013 015
0161 0162 0164 0165 0166 0167 0168
0172 0174 0180 0181 0182 0183 0184 0186 0187

020 0222 0223 0224 0226 0227 0228 0229
023 024 0251 0252 0255 026 0294 0297 0299

030 0313 0314 0315 0316 0317 0318
0320 0321 033 0341 0342 0343 0344
0345 0346 0347 0348 035 036 038

040 0411 0412 0413 0416 0418
043 045 046 0475 0478
0481 0485 0486 0487 0488
0492 0493 0495 0497 0499

050 0511 0512 0513 0514 0515 0516 0517 0518 0519
0521 0522 0523 0524 0525 0527 0528 0529
053 0541 0543 0544 0545 0546 0547 0548
055 0561 0562 0566
0570 0571 0572 0573 0575 0577 0578
058 0591 0592 0593 0594 0595 0596 0597 0598 0599

070 071 072 073 074 075 076 077 078 079
""".split())

AREA_TOLERANCE = 1e-10

MAX_REPAIR_AREA_CHANGE_PERCENT = 0.01


# ---------------------------------------------------------------------
# KML utilities
# ---------------------------------------------------------------------

def local_name(tag):
    """Remove the XML namespace from a tag."""

    return tag.rsplit("}", 1)[-1]


def children(element, name):
    """Find direct children by local tag name."""

    return [
        child
        for child in element
        if local_name(child.tag) == name
    ]


def descendants(element, name):
    """Find descendants by local tag name."""

    return [
        child
        for child in element.iter()
        if local_name(child.tag) == name
    ]


def child_text(element, name):
    """Extract the text of a direct child."""

    matches = children(element, name)

    if not matches:
        return ""

    return (matches[0].text or "").strip()


def parse_coordinates(text):
    """Parse KML coordinates into longitude/latitude pairs."""

    coordinates = []

    for token in (text or "").split():
        values = token.split(",")

        if len(values) < 2:
            raise ValueError(
                f"Invalid coordinate: {token}"
            )

        longitude = float(values[0])
        latitude = float(values[1])

        if not (
            -180 <= longitude <= 180
            and -90 <= latitude <= 90
        ):
            raise ValueError(
                f"Invalid geographic coordinate: {token}"
            )

        coordinates.append((
            longitude,
            latitude,
        ))

    if len(coordinates) < 4:
        raise ValueError(
            "Polygon ring contains fewer than four coordinates"
        )

    return coordinates


def parse_ring(boundary):
    """Extract coordinates from a polygon boundary."""

    elements = descendants(
        boundary,
        "coordinates",
    )

    if len(elements) != 1:
        raise ValueError(
            "Expected exactly one coordinates element"
        )

    return parse_coordinates(
        elements[0].text
    )


def parse_polygon(element):
    """Convert a KML polygon into a Shapely polygon."""

    outer_boundaries = children(
        element,
        "outerBoundaryIs",
    )

    if len(outer_boundaries) != 1:
        raise ValueError(
            "Expected exactly one outer boundary"
        )

    exterior = parse_ring(
        outer_boundaries[0]
    )

    interiors = [
        parse_ring(boundary)
        for boundary in children(
            element,
            "innerBoundaryIs",
        )
    ]

    return Polygon(
        exterior,
        interiors,
    )


# ---------------------------------------------------------------------
# Geometry utilities
# ---------------------------------------------------------------------

def polygon_parts(geometry):
    """Recursively extract polygonal components."""

    if geometry.is_empty:
        return []

    if geometry.geom_type == "Polygon":
        return [geometry]

    if hasattr(geometry, "geoms"):
        parts = []

        for component in geometry.geoms:
            parts.extend(
                polygon_parts(component)
            )

        return parts

    return []


def validate_geometry(geometry, label):
    """Validate a nonempty polygonal geometry."""

    if geometry.is_empty:
        raise ValueError(
            f"Empty geometry: {label}"
        )

    if geometry.geom_type not in {
        "Polygon",
        "MultiPolygon",
    }:
        raise ValueError(
            f"Unexpected geometry type for {label}: "
            f"{geometry.geom_type}"
        )

    if not geometry.is_valid:
        raise ValueError(
            f"Invalid geometry for {label}: "
            f"{explain_validity(geometry)}"
        )

    if geometry.area <= 0:
        raise ValueError(
            f"Nonpositive geometry area: {label}"
        )


def repair_geometry(geometry, label):
    """Repair invalid geometry while preserving polygonal components."""

    original_area = geometry.area

    repaired = make_valid(geometry)

    parts = polygon_parts(repaired)

    if not parts:
        raise ValueError(
            f"No polygonal components after repair: {label}"
        )

    repaired = unary_union(parts)

    validate_geometry(
        repaired,
        label,
    )

    if original_area <= 0:
        raise ValueError(
            f"Nonpositive original area: {label}"
        )

    area_change = (
        100
        * (repaired.area - original_area)
        / original_area
    )

    if abs(area_change) > MAX_REPAIR_AREA_CHANGE_PERCENT:
        raise ValueError(
            f"Excessive repair area change for {label}: "
            f"{area_change:+.8f}%"
        )

    print(
        f"  Repaired {label}: "
        f"{area_change:+.8f}% area change"
    )

    return repaired


# ---------------------------------------------------------------------
# Source loading
# ---------------------------------------------------------------------

def load_area_codes():
    """Load and validate all source area code polygons."""

    root = ET.parse(INPUT_PATH).getroot()

    placemarks = descendants(
        root,
        "Placemark",
    )

    if len(placemarks) != EXPECTED_PLACEMARK_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_PLACEMARK_COUNT} placemarks, "
            f"got {len(placemarks)}"
        )

    grouped = defaultdict(list)

    placemark_counts = Counter()

    invalid_codes = set()

    coordinate_count = 0

    print("\nSOURCE GEOMETRIES")
    print("-" * 65)

    for placemark in placemarks:
        code = child_text(
            placemark,
            "name",
        )

        if not re.fullmatch(
            r"0[1-57]\d{1,2}",
            code,
        ):
            raise ValueError(
                f"Invalid geographic area code: {code!r}"
            )

        placemark_counts[code] += 1

        polygons = descendants(
            placemark,
            "Polygon",
        )

        if len(polygons) != 1:
            raise ValueError(
                f"Expected one polygon for {code}, "
                f"got {len(polygons)}"
            )

        geometry = parse_polygon(
            polygons[0]
        )

        coordinate_count += get_num_coordinates(
            geometry
        )

        if not geometry.is_valid:
            invalid_codes.add(code)

            geometry = repair_geometry(
                geometry,
                code,
            )

        validate_geometry(
            geometry,
            code,
        )

        grouped[code].append(
            geometry
        )

    if invalid_codes != EXPECTED_INVALID_CODES:
        raise ValueError(
            f"Unexpected invalid area codes: "
            f"{invalid_codes}"
        )

    duplicates = {
        code: count
        for code, count in placemark_counts.items()
        if count > 1
    }

    if duplicates != EXPECTED_DUPLICATES:
        raise ValueError(
            f"Unexpected duplicate area codes: "
            f"{duplicates}"
        )

    actual_codes = set(grouped)

    if actual_codes != EXPECTED_FULL_CODES:
        raise ValueError(
            "Unexpected full area code set: "
            f"missing={EXPECTED_FULL_CODES - actual_codes}, "
            f"unexpected={actual_codes - EXPECTED_FULL_CODES}"
        )

    print(f"  Placemarks: {len(placemarks):,}")

    print(f"  Coordinates: {coordinate_count:,}")

    print(f"  Unique area codes: {len(grouped):,}")

    return grouped


# ---------------------------------------------------------------------
# Geometry dissolving
# ---------------------------------------------------------------------

def dissolve_full_codes(grouped):
    """Dissolve polygons belonging to the same full area code."""

    dissolved = {}

    print("\nFULL AREA CODE DISSOLVE")
    print("-" * 65)

    for code, geometries in sorted(
        grouped.items()
    ):
        if len(geometries) == 1:
            geometry = geometries[0]
        else:
            geometry = unary_union(
                geometries
            )

            summed_area = sum(
                part.area
                for part in geometries
            )

            overlap_area = max(
                0,
                summed_area - geometry.area,
            )

            if overlap_area > AREA_TOLERANCE:
                raise ValueError(
                    f"Unexpected duplicate overlap for {code}: "
                    f"{overlap_area:.12f} deg²"
                )

            print(
                f"  {code}: "
                f"{len(geometries)} polygons -> "
                f"{geometry.geom_type}"
            )

        validate_geometry(
            geometry,
            code,
        )

        dissolved[code] = geometry

    return dissolved


def dissolve_prefixes(area_codes, prefix_length):
    """Dissolve full area codes into broader prefix regions."""

    grouped = defaultdict(list)

    for code, geometry in area_codes.items():
        prefix = code[:prefix_length]

        grouped[prefix].append(
            geometry
        )

    dissolved = {}

    for prefix, geometries in sorted(
        grouped.items()
    ):
        geometry = unary_union(
            geometries
        )

        validate_geometry(
            geometry,
            prefix,
        )

        dissolved[prefix] = geometry

    return dissolved


# ---------------------------------------------------------------------
# Dataset validation
# ---------------------------------------------------------------------

def validate_code_sets(
    full_codes,
    prefixes_1,
    prefixes_2,
):
    """Validate all expected code counts and prefix relationships."""

    if len(full_codes) != EXPECTED_FULL_CODE_COUNT:
        raise ValueError(
            f"Unexpected full code count: {len(full_codes)}"
        )

    if len(prefixes_1) != EXPECTED_PREFIX_1_COUNT:
        raise ValueError(
            f"Unexpected one-digit prefix count: {len(prefixes_1)}"
        )

    if len(prefixes_2) != EXPECTED_PREFIX_2_COUNT:
        raise ValueError(
            f"Unexpected two-digit prefix count: {len(prefixes_2)}"
        )

    if set(prefixes_1) != set(EXPECTED_PREFIX_1_COUNTS):
        raise ValueError(
            "Unexpected one-digit prefix set"
        )

    if set(prefixes_2) != EXPECTED_PREFIX_2_CODES:
        raise ValueError(
            "Unexpected two-digit prefix set"
        )

    length_counts = Counter(
        len(code)
        for code in full_codes
    )

    if dict(length_counts) != EXPECTED_CODE_LENGTH_COUNTS:
        raise ValueError(
            f"Unexpected full code lengths: {length_counts}"
        )

    prefix_counts = Counter(
        code[:2]
        for code in full_codes
    )

    if dict(prefix_counts) != EXPECTED_PREFIX_1_COUNTS:
        raise ValueError(
            f"Unexpected prefix distribution: {prefix_counts}"
        )

    complete_short_codes = {
        code
        for code in full_codes
        if len(code) == 3
    }

    for code in full_codes:
        if (
            len(code) == 4
            and code[:3] in complete_short_codes
        ):
            raise ValueError(
                f"Complete short code also used as prefix: {code}"
            )

    print("  Code sets and counts: passed")
    print("  Prefix relationships: passed")


def validate_overlaps(dataset, label):
    """Ensure different regions do not overlap significantly."""

    codes = sorted(dataset)

    geometries = [
        dataset[code]
        for code in codes
    ]

    tree = STRtree(geometries)

    overlap_count = 0

    total_overlap = 0.0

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

            overlap_count += 1

            total_overlap += overlap

            if overlap > AREA_TOLERANCE:
                raise ValueError(
                    f"{label}: overlapping regions "
                    f"{codes[index]} and {codes[candidate]} "
                    f"({overlap:.12f} deg²)"
                )

    if total_overlap > AREA_TOLERANCE:
        raise ValueError(
            f"{label}: excessive total overlap "
            f"({total_overlap:.12f} deg²)"
        )

    print(
        f"  {label}: "
        f"{overlap_count} positive-area overlap pairs, "
        f"{total_overlap:.12f} deg²"
    )


def validate_coverage(
    source_geometry,
    dataset,
    label,
):
    """Ensure a dataset preserves the repaired source coverage."""

    combined = unary_union(
        list(dataset.values())
    )

    validate_geometry(
        combined,
        f"{label} union",
    )

    difference = source_geometry.symmetric_difference(
        combined
    ).area

    print(
        f"  {label}: "
        f"union={combined.area:.12f} deg², "
        f"difference={difference:.12f} deg²"
    )

    if difference > AREA_TOLERANCE:
        raise ValueError(
            f"{label}: geographic coverage changed"
        )


# ---------------------------------------------------------------------
# GeoJSON generation
# ---------------------------------------------------------------------

def create_features(dataset, level):
    """Create GeoJSON features with consistent area code properties."""

    features = []

    for code, geometry in sorted(
        dataset.items()
    ):
        properties = {
            "area_code": code,
        }

        if level >= 2:
            properties["prefix"] = code[:2]

        if level == 3:
            properties["prefix_2_digit"] = code[:3]

        features.append({
            "type": "Feature",
            "id": code,
            "properties": properties,
            "geometry": mapping(geometry),
        })

    return features


def write_geojson(filename, features):
    """Write a compact GeoJSON FeatureCollection."""

    path = OUTPUT_DIR / filename

    temporary_path = path.with_suffix(
        ".geojson.tmp"
    )

    collection = {
        "type": "FeatureCollection",
        "features": features,
    }

    with temporary_path.open(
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

    temporary_path.replace(path)

    return path.stat().st_size


# ---------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------

def print_prefix_distribution(
    full_codes,
    prefixes_2,
):
    """Report full and intermediate code counts by prefix."""

    full_counts = Counter(
        code[:2]
        for code in full_codes
    )

    intermediate_counts = Counter(
        code[:2]
        for code in prefixes_2
    )

    print("\nPREFIX DISTRIBUTION")
    print("-" * 65)

    for prefix in sorted(full_counts):
        print(
            f"  {prefix}: "
            f"{intermediate_counts[prefix]} intermediate codes, "
            f"{full_counts[prefix]} full codes"
        )


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main():
    print("NETHERLANDS AREA CODE PROCESSING")

    grouped = load_area_codes()

    source_geometry = unary_union([
        geometry
        for geometries in grouped.values()
        for geometry in geometries
    ])

    validate_geometry(
        source_geometry,
        "Repaired source union",
    )

    full_codes = dissolve_full_codes(
        grouped
    )

    print("\nDissolving prefix geometries...")

    prefixes_1 = dissolve_prefixes(
        full_codes,
        2,
    )

    prefixes_2 = dissolve_prefixes(
        full_codes,
        3,
    )

    print("\nVALIDATION")
    print("-" * 65)

    validate_code_sets(
        full_codes,
        prefixes_1,
        prefixes_2,
    )

    datasets = [
        (
            "area-code-prefixes-1-digit.geojson",
            prefixes_1,
            1,
        ),
        (
            "area-code-prefixes-2-digit.geojson",
            prefixes_2,
            2,
        ),
        (
            "area-codes.geojson",
            full_codes,
            3,
        ),
    ]

    print("\nOVERLAP VALIDATION")
    print("-" * 65)

    for filename, dataset, _ in datasets:
        validate_overlaps(
            dataset,
            filename,
        )

    print("\nCOVERAGE VALIDATION")
    print("-" * 65)

    print(
        f"  Repaired source union: "
        f"{source_geometry.area:.12f} deg²"
    )

    for filename, dataset, _ in datasets:
        validate_coverage(
            source_geometry,
            dataset,
            filename,
        )

    print_prefix_distribution(
        full_codes,
        prefixes_2,
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("\nOUTPUT DATASETS")
    print("-" * 65)

    total_features = 0

    total_coordinates = 0

    total_size = 0

    for filename, dataset, level in datasets:
        features = create_features(
            dataset,
            level,
        )

        coordinate_count = sum(
            get_num_coordinates(geometry)
            for geometry in dataset.values()
        )

        geometry_types = Counter(
            geometry.geom_type
            for geometry in dataset.values()
        )

        size = write_geojson(
            filename,
            features,
        )

        total_features += len(features)

        total_coordinates += coordinate_count

        total_size += size

        print(f"\n{filename}")

        print(
            f"  Features: {len(features):,}"
        )

        print(
            f"  Geometry types: {dict(geometry_types)}"
        )

        print(
            f"  Coordinates: {coordinate_count:,}"
        )

        print(
            f"  Size: {size / 1_000_000:.2f} MB"
        )

    print("\n" + "=" * 65)
    print("FINAL SUMMARY")
    print("=" * 65)

    print(f"  Total features: {total_features:,}")

    print(f"  Total coordinates: {total_coordinates:,}")

    print(
        f"  Total size: "
        f"{total_size / 1_000_000:.2f} MB"
    )

    print("  Geometry simplification: none")
    print("  Administrative clipping: none")
    print("  All validations passed.")


if __name__ == "__main__":
    main()