"""
Generate Portugal's phone code and phone code prefix geometries.

Matches original municipality geometries to reference phone code
regions using maximum intersection area.

Handles missing island assignments, Montijo's disconnected
territories, and Braga's multi-answer region.

Inputs:
    data/raw/countries/portugal/municipalities-portugal.geojson
    data/raw/countries/portugal/helloquiz-3-digit-phone-codes.geojson

Outputs:
    public/data/countries/portugal/geojson/area-codes.geojson
    public/data/countries/portugal/geojson/area-code-prefixes.geojson

Usage:
    python scripts/countries/europe/portugal/process/area-codes.py
"""

from collections import defaultdict
from itertools import combinations
from pathlib import Path
import json
import re

import ijson
from pyproj import Transformer
from shapely import make_valid
from shapely.geometry import shape, mapping
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/portugal"
OUTPUT_DIR = ROOT / "public/data/countries/portugal/geojson"

MUNICIPALITIES_PATH = RAW_DIR / "municipalities-portugal.geojson"
REFERENCE_PATH = RAW_DIR / "helloquiz-3-digit-phone-codes.geojson"

AREA_CODES_PATH = OUTPUT_DIR / "area-codes.geojson"
PREFIXES_PATH = OUTPUT_DIR / "area-code-prefixes.geojson"

SIMPLIFY_TOLERANCE = 0.005
OVERLAP_TOLERANCE = 1e-8

EXPECTED_MUNICIPALITY_COUNT = 308
EXPECTED_REGION_COUNT = 52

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

EXPECTED_PREFIXES = {
    "21", "22", "23", "24", "25",
    "26", "27", "28", "29",
}

EXPECTED_MULTI_ANSWER_SETS = {
    ("253", "257"),
}

# Municipalities absent from the reference dataset.
MANUAL_ASSIGNMENTS = {
    "3201": ("291",),  # Porto Santo

    "4101": ("296",),  # Vila do Porto (Santa Maria)

    "4401": ("295",),  # Santa Cruz da Graciosa
    "4501": ("295",),  # Calheta de São Jorge
    "4502": ("295",),  # Velas

    "4601": ("292",),  # Lajes do Pico
    "4602": ("292",),  # Madalena
    "4603": ("292",),  # São Roque do Pico
    "4701": ("292",),  # Horta (Faial)
    "4901": ("292",),  # Corvo
}

MONTIJO_ID = "1507"
BRAGA_ID = "0303"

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
    """Extract all polygonal components."""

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


def prepare_geometry(geometry):
    """Repair geometry and retain polygonal components."""

    if not geometry.is_valid:
        geometry = make_valid(geometry)

    parts = polygon_parts(geometry)

    if not parts:
        raise ValueError("Geometry contains no polygons.")

    geometry = unary_union(parts)

    if geometry.is_empty or geometry.area <= 0:
        raise ValueError("Geometry contains no positive area.")

    if not geometry.is_valid:
        raise ValueError("Geometry remains invalid after repair.")

    return geometry


def project_geometry(geometry):
    """Project geometry for equal-area spatial matching."""

    return prepare_geometry(
        transform(PROJECT, geometry)
    )


def parse_area_codes(value):
    """Parse a reference phone code answer set."""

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


def load_reference_regions():
    """Load reference geometries grouped by exact answer set."""

    grouped = defaultdict(list)

    for feature in read_features(REFERENCE_PATH):
        codes = parse_area_codes(
            feature["properties"]["CC_2"]
        )

        geometry = prepare_geometry(
            shape(feature["geometry"])
        )

        grouped[codes].append(
            project_geometry(geometry)
        )

    regions = []

    for codes, geometries in sorted(grouped.items()):
        regions.append({
            "codes": codes,
            "geometry": prepare_geometry(
                unary_union(geometries)
            ),
        })

    available_codes = {
        code
        for region in regions
        for code in region["codes"]
    }

    if available_codes != EXPECTED_CODES:
        raise ValueError(
            "Unexpected reference phone codes.\n"
            f"Missing: {sorted(EXPECTED_CODES - available_codes)}\n"
            f"Unexpected: {sorted(available_codes - EXPECTED_CODES)}"
        )

    if len(regions) != EXPECTED_REGION_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_REGION_COUNT} reference regions, "
            f"found {len(regions)}."
        )

    return regions


def find_best_match(geometry, regions, tree):
    """Find the reference region with maximum intersection area."""

    projected = project_geometry(geometry)

    best_codes = None
    best_area = 0.0

    for index in tree.query(
        projected,
        predicate="intersects",
    ):
        region = regions[int(index)]

        intersection_area = projected.intersection(
            region["geometry"]
        ).area

        if intersection_area > best_area:
            best_area = intersection_area
            best_codes = region["codes"]

    if best_codes is None:
        return None, 0.0

    overlap = best_area / projected.area * 100

    return best_codes, overlap


def assign_montijo(geometry, regions, tree):
    """Assign Montijo's disconnected territories independently."""

    parts = polygon_parts(geometry)

    if len(parts) < 2:
        raise ValueError(
            "Expected Montijo to contain disconnected polygons."
        )

    assignments = []
    unmatched_parts = []

    print("\nMontijo component assignments:")

    for index, polygon in enumerate(parts, start=1):
        codes, overlap = find_best_match(
            polygon,
            regions,
            tree,
        )

        if codes is None:
            unmatched_parts.append(polygon)
            continue

        if codes not in {("21",), ("265",)}:
            raise ValueError(
                f"Unexpected Montijo component assignment: {codes}"
            )

        assignments.append((codes, polygon))

        print(
            f"  Component {index}: "
            f"{', '.join(codes)} "
            f"({overlap:.2f}% overlap)"
        )

    matched_codes = {
        codes
        for codes, _ in assignments
    }

    if matched_codes != {("21",), ("265",)}:
        raise ValueError(
            "Montijo must contain both 21 and 265 territories."
        )

    # Small offshore components may not intersect the simplified
    # reference geometries. Assign them to the nearest matched
    # Montijo component.
    matched_parts = [
        (codes, project_geometry(polygon))
        for codes, polygon in assignments
    ]

    for polygon in unmatched_parts:
        projected = project_geometry(polygon)

        codes, _ = min(
            matched_parts,
            key=lambda item: projected.distance(item[1]),
        )

        assignments.append((codes, polygon))

        print(
            f"  Unmatched component assigned to nearest "
            f"Montijo territory: {', '.join(codes)}"
        )

    reconstructed = unary_union([
        polygon
        for _, polygon in assignments
    ])

    difference = geometry.symmetric_difference(
        reconstructed
    ).area

    if difference > OVERLAP_TOLERANCE:
        raise ValueError(
            "Montijo component assignments do not preserve "
            "the original geometry."
        )

    return assignments


def load_assignments(regions):
    """Assign all original municipality geometries."""

    tree = STRtree([
        region["geometry"]
        for region in regions
    ])

    grouped = defaultdict(list)

    original_geometries = []
    seen_ids = set()
    used_manual_assignments = set()

    low_overlap = []
    multi_answer_municipalities = {}

    municipality_count = 0
    assignment_count = 0

    for feature in read_features(MUNICIPALITIES_PATH):
        properties = feature["properties"]

        municipality_id = properties["con_code"]
        name = properties["con_name"]

        if not re.fullmatch(r"\d{4}", municipality_id):
            raise ValueError(
                f"Invalid municipality ID: {municipality_id}"
            )

        if municipality_id in seen_ids:
            raise ValueError(
                f"Duplicate municipality ID: {municipality_id}"
            )

        seen_ids.add(municipality_id)

        geometry = prepare_geometry(
            shape(feature["geometry"])
        )

        original_geometries.append(geometry)

        municipality_count += 1

        if municipality_id in MANUAL_ASSIGNMENTS:
            codes = MANUAL_ASSIGNMENTS[municipality_id]

            assignments = [(codes, geometry)]

            used_manual_assignments.add(municipality_id)

            print(
                f"  Manual assignment: {name} "
                f"({municipality_id}) -> {', '.join(codes)}"
            )

        elif municipality_id == MONTIJO_ID:
            assignments = assign_montijo(
                geometry,
                regions,
                tree,
            )

        else:
            codes, overlap = find_best_match(
                geometry,
                regions,
                tree,
            )

            if codes is None:
                raise ValueError(
                    f"No phone code assignment for "
                    f"{name} ({municipality_id})."
                )

            assignments = [(codes, geometry)]

            if overlap < 90:
                low_overlap.append(
                    (municipality_id, name, codes, overlap)
                )

        for codes, assigned_geometry in assignments:
            if not set(codes).issubset(EXPECTED_CODES):
                raise ValueError(
                    f"Unexpected assignment for {name}: {codes}"
                )

            if len(codes) > 1:
                multi_answer_municipalities[
                    municipality_id
                ] = codes

            grouped[codes].append({
                "municipality_id": municipality_id,
                "municipality_name": name,
                "geometry": assigned_geometry,
            })

            assignment_count += 1

        if municipality_count % 25 == 0:
            print(
                f"  Processed {municipality_count}/"
                f"{EXPECTED_MUNICIPALITY_COUNT} municipalities"
            )

    if municipality_count != EXPECTED_MUNICIPALITY_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_MUNICIPALITY_COUNT} municipalities, "
            f"found {municipality_count}."
        )

    if used_manual_assignments != set(MANUAL_ASSIGNMENTS):
        raise ValueError(
            "Not all manual assignments were used."
        )

    if MONTIJO_ID not in seen_ids:
        raise ValueError("Montijo was not found.")

    if multi_answer_municipalities != {
        BRAGA_ID: ("253", "257"),
    }:
        raise ValueError(
            "Unexpected multi-answer municipalities: "
            f"{multi_answer_municipalities}"
        )

    print("\nMunicipality assignment summary")
    print("-" * 60)
    print(f"Municipalities: {municipality_count}")
    print(f"Manual assignments: {len(used_manual_assignments)}")
    print(f"Geometry assignments: {assignment_count}")
    print(f"Phone code answer sets: {len(grouped)}")
    print(f"Multi-answer municipalities: {len(multi_answer_municipalities)}")

    print("\nLow-overlap municipality assignments:")

    for municipality_id, name, codes, overlap in sorted(
        low_overlap,
        key=lambda item: item[3],
    ):
        print(
            f"  {municipality_id} | {name} | "
            f"{', '.join(codes)} | {overlap:.2f}%"
        )

    return grouped, original_geometries


def group_by_prefix(grouped):
    """Regroup original assigned geometries by two-digit prefix."""

    prefix_groups = defaultdict(list)

    for codes, assignments in grouped.items():
        prefixes = tuple(sorted({
            code[:2]
            for code in codes
        }))

        if len(prefixes) != 1:
            raise ValueError(
                f"Unexpected cross-prefix answer set: {codes}"
            )

        prefix_groups[prefixes[0]].extend(assignments)

    return prefix_groups


def dissolve_groups(grouped):
    """Dissolve original geometries before simplification."""

    dissolved = {}

    for key, assignments in sorted(grouped.items()):
        geometry = prepare_geometry(
            unary_union([
                assignment["geometry"]
                for assignment in assignments
            ])
        )

        dissolved[key] = geometry

    return dissolved


def validate_dissolved_regions(
    dissolved,
    original_union,
    label,
):
    """Validate raw geographic coverage and regional overlaps."""

    reconstructed = unary_union(
        list(dissolved.values())
    )

    difference = original_union.symmetric_difference(
        reconstructed
    ).area

    if difference > OVERLAP_TOLERANCE:
        raise ValueError(
            f"{label} coverage mismatch: "
            f"{difference:.12f} square degrees."
        )

    for (key_a, geometry_a), (key_b, geometry_b) in combinations(
        dissolved.items(),
        2,
    ):
        overlap = geometry_a.intersection(
            geometry_b
        ).area

        if overlap > OVERLAP_TOLERANCE:
            raise ValueError(
                f"{label} regions overlap: "
                f"{key_a} and {key_b} "
                f"({overlap:.12f} square degrees)."
            )

    print(f"  {label}: geographic coverage validated")
    print(f"  {label}: no significant raw overlaps")


def simplify_geometry(geometry):
    """Simplify dissolved geometry for map rendering."""

    simplified = geometry.simplify(
        SIMPLIFY_TOLERANCE,
        preserve_topology=True,
    )

    return prepare_geometry(simplified)


def build_area_code_features(dissolved):
    """Build detailed phone code GeoJSON features."""

    features = []

    for codes, geometry in sorted(dissolved.items()):
        feature_id = "-".join(codes)
        name = ", ".join(codes)

        prefixes = {
            code[:2]
            for code in codes
        }

        if len(prefixes) != 1:
            raise ValueError(
                f"Unexpected cross-prefix region: {codes}"
            )

        prefix = next(iter(prefixes))

        features.append({
            "type": "Feature",
            "id": feature_id,
            "properties": {
                "id": feature_id,
                "area_codes": list(codes),
                "prefix": prefix,
                "name": name,
            },
            "geometry": mapping(
                simplify_geometry(geometry)
            ),
        })

    return features


def build_prefix_features(dissolved):
    """Build two-digit phone code prefix GeoJSON features."""

    features = []

    for prefix, geometry in sorted(dissolved.items()):
        features.append({
            "type": "Feature",
            "id": prefix,
            "properties": {
                "area_code": prefix,
            },
            "geometry": mapping(
                simplify_geometry(geometry)
            ),
        })

    return features


def validate_features(
    features,
    expected_count,
    answer_property,
    expected_answers,
):
    """Validate final feature IDs, geometries, and answers."""

    if len(features) != expected_count:
        raise ValueError(
            f"Expected {expected_count} features, "
            f"found {len(features)}."
        )

    seen_ids = set()
    answers = set()

    for feature in features:
        feature_id = feature["id"]

        if feature_id in seen_ids:
            raise ValueError(
                f"Duplicate feature ID: {feature_id}"
            )

        seen_ids.add(feature_id)

        geometry = shape(feature["geometry"])

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(
                f"Invalid output geometry: {feature_id}"
            )

        if geometry.geom_type not in {
            "Polygon",
            "MultiPolygon",
        }:
            raise ValueError(
                f"Unexpected geometry type: "
                f"{geometry.geom_type}"
            )

        value = feature["properties"][answer_property]

        if isinstance(value, list):
            answers.update(value)
        else:
            answers.add(value)

    if answers != expected_answers:
        raise ValueError(
            "Unexpected output answers.\n"
            f"Missing: {sorted(expected_answers - answers)}\n"
            f"Unexpected: {sorted(answers - expected_answers)}"
        )


def report_simplification_overlaps(features, label):
    """Report overlaps introduced by independent simplification."""

    geometries = [
        shape(feature["geometry"])
        for feature in features
    ]

    overlap_count = 0
    total_overlap = 0.0

    for geometry_a, geometry_b in combinations(geometries, 2):
        overlap = geometry_a.intersection(
            geometry_b
        ).area

        if overlap > OVERLAP_TOLERANCE:
            overlap_count += 1
            total_overlap += overlap

    print(
        f"  {label}: {overlap_count} overlapping pairs "
        f"after simplification "
        f"({total_overlap:.8f} square degrees)"
    )


def write_geojson(path, features):
    """Write a compact GeoJSON FeatureCollection."""

    collection = {
        "type": "FeatureCollection",
        "features": features,
    }

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            collection,
            file,
            ensure_ascii=False,
            separators=(",", ":"),
        )

    size_mb = path.stat().st_size / 1_000_000

    print(
        f"  {path.name}: "
        f"{len(features)} features, "
        f"{size_mb:.2f} MB"
    )


def main():
    print("Loading reference phone code regions...")

    regions = load_reference_regions()

    print(f"  Reference regions: {len(regions)}")

    print("\nAssigning municipalities...")

    grouped, original_geometries = load_assignments(
        regions
    )

    actual_multi_answer_sets = {
        codes
        for codes in grouped
        if len(codes) > 1
    }

    if actual_multi_answer_sets != EXPECTED_MULTI_ANSWER_SETS:
        raise ValueError(
            f"Unexpected multi-answer sets: "
            f"{actual_multi_answer_sets}"
        )

    prefix_groups = group_by_prefix(grouped)

    print("\nDissolving original municipality geometries...")

    dissolved_area_codes = dissolve_groups(grouped)
    dissolved_prefixes = dissolve_groups(prefix_groups)

    print(f"  Detailed regions: {len(dissolved_area_codes)}")
    print(f"  Prefix regions: {len(dissolved_prefixes)}")

    print("\nValidating geographic coverage...")

    original_union = prepare_geometry(
        unary_union(original_geometries)
    )

    validate_dissolved_regions(
        dissolved_area_codes,
        original_union,
        "Phone codes",
    )

    validate_dissolved_regions(
        dissolved_prefixes,
        original_union,
        "Prefixes",
    )

    print("\nSimplifying and building output features...")

    area_code_features = build_area_code_features(
        dissolved_area_codes
    )

    prefix_features = build_prefix_features(
        dissolved_prefixes
    )

    validate_features(
        area_code_features,
        EXPECTED_REGION_COUNT,
        "area_codes",
        EXPECTED_CODES,
    )

    validate_features(
        prefix_features,
        len(EXPECTED_PREFIXES),
        "area_code",
        EXPECTED_PREFIXES,
    )

    print("\nSimplification diagnostics:")

    report_simplification_overlaps(
        area_code_features,
        "Phone codes",
    )

    report_simplification_overlaps(
        prefix_features,
        "Prefixes",
    )

    print("\nDetailed phone code regions:")

    for codes, assignments in sorted(grouped.items()):
        municipality_ids = {
            assignment["municipality_id"]
            for assignment in assignments
        }

        print(
            f"  {', '.join(codes):12s} | "
            f"{len(municipality_ids):3d} municipalities"
        )

    print("\nPhone code prefix regions:")

    for prefix, assignments in sorted(prefix_groups.items()):
        municipality_ids = {
            assignment["municipality_id"]
            for assignment in assignments
        }

        print(
            f"  {prefix} | "
            f"{len(municipality_ids):3d} municipalities"
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("\nWriting GeoJSON files...")

    write_geojson(
        AREA_CODES_PATH,
        area_code_features,
    )

    write_geojson(
        PREFIXES_PATH,
        prefix_features,
    )

    print("\nProcessing complete.")
    print(f"  Municipalities covered: {len(original_geometries)}")
    print(f"  Detailed phone code questions: {len(EXPECTED_CODES)}")
    print(f"  Phone code prefix questions: {len(EXPECTED_PREFIXES)}")
    print(
        f"  Total questions: "
        f"{len(EXPECTED_CODES) + len(EXPECTED_PREFIXES)}"
    )


if __name__ == "__main__":
    main()