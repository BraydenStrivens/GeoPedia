"""
Inspect how Sweden's administrative levels fit together.

ADM1: Counties (län), GISCO NUTS 2024 level 3
ADM2: Municipalities (kommuner), GISCO LAU 2024
ADM3: Districts (distrikt), Lantmäteriet

Counties and municipalities come from the same GISCO 1:1 million dataset.
Districts come from Lantmäteriet at full detail, so district alignment is
measured on each district's land part (its overlap with the municipalities),
and the share of each district outside the GISCO land area is reported
separately.

Also reports:
- the NUTS → official county code mapping implied by the municipality codes
- how closely districts dissolved by municipality match GISCO municipalities
- duplicate district names and whether a parent qualifier makes them unique

Does not modify or export any geometries.
"""

import json
import sqlite3
import sys
import time

from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import shapely

from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/sweden"

COUNTIES_PATH = (
    RAW_DIR
    / "gisco/ref-nuts-2024-01m.geojson/NUTS_RG_01M_2024_4326_LEVL_3.geojson"
)

MUNICIPALITIES_PATH = (
    RAW_DIR
    / "gisco/ref-lau-2024-01m.geojson/LAU_RG_01M_2024_4326.geojson"
)

DISTRICTS_PATH = RAW_DIR / "lantmateriet/distrikt.gpkg"

COUNTRY_CODE = "SE"

PROJECTED_CRS = "EPSG:3035"

GISCO_TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    PROJECTED_CRS,
    always_xy=True,
)

LANTMATERIET_TRANSFORMER = Transformer.from_crs(
    "EPSG:3006",
    PROJECTED_CRS,
    always_xy=True,
)

ALIGNMENT_THRESHOLDS = (
    99.99,
    99,
    95,
    90,
    75,
    50,
)

MAX_ALIGNMENT_SAMPLES = 30

GPKG_ENVELOPE_SIZES = {
    0: 0,
    1: 32,
    2: 48,
    3: 48,
    4: 64,
}


def parse_gpkg_geometry(blob):
    envelope = (blob[3] >> 1) & 0b111

    return shapely.from_wkb(
        blob[8 + GPKG_ENVELOPE_SIZES[envelope]:]
    )


def extract_polygons(geometry):
    if geometry.geom_type == "Polygon":
        return [geometry]

    if geometry.geom_type in ("MultiPolygon", "GeometryCollection"):
        return [
            polygon
            for part in geometry.geoms
            for polygon in extract_polygons(part)
        ]

    return []


def repair_projected_geometry(geometry, level, name):
    if geometry.is_empty or geometry.area <= 0:
        raise ValueError(
            f"{level}: Empty or non-positive geometry: {name}"
        )

    if geometry.is_valid:
        return geometry

    reason = shapely.is_valid_reason(geometry)

    original_area = geometry.area

    polygons = extract_polygons(
        shapely.make_valid(geometry)
    )

    if not polygons:
        raise ValueError(
            f"{level}: No polygonal geometry after repair: {name}"
        )

    repaired = shapely.union_all(polygons)

    if (
        repaired.is_empty
        or not repaired.is_valid
        or repaired.area <= 0
        or repaired.geom_type not in ("Polygon", "MultiPolygon")
    ):
        raise ValueError(f"{level}: Geometry repair failed: {name}")

    change = abs(repaired.area - original_area)

    print(f"\n  Projected geometry repaired: {level} - {name}")
    print(f"    Reason: {reason}")
    print(f"    Area change: {change:,.6f} m² ({change / original_area * 100:.10f}%)")

    return repaired


def load_gisco(path, level, name_property, code_property):
    data = json.loads(path.read_text(encoding="utf-8"))

    features = []

    for feature in data["features"]:
        properties = feature["properties"]

        if properties.get("CNTR_CODE") != COUNTRY_CODE:
            continue

        name = properties[name_property]

        geometry = transform(
            GISCO_TRANSFORMER.transform,
            shape(feature["geometry"]),
        )

        features.append({
            "id": properties[code_property],
            "name": name,
            "properties": properties,
            "geometry": repair_projected_geometry(geometry, level, name),
        })

    return features


def load_districts():
    connection = sqlite3.connect(
        f"file:{DISTRICTS_PATH.as_posix()}?mode=ro",
        uri=True,
    )

    try:
        rows = connection.execute(
            "SELECT distriktskod, distriktsnamn, SHAPE FROM distrikt"
        ).fetchall()

    finally:
        connection.close()

    features = []

    for code, name, blob in rows:
        geometry = transform(
            LANTMATERIET_TRANSFORMER.transform,
            parse_gpkg_geometry(blob),
        )

        features.append({
            "id": str(code),
            "name": name,
            "properties": {
                "distriktskod": code,
                "distriktsnamn": name,
            },
            "geometry": repair_projected_geometry(geometry, "ADM3", name),
        })

    return features


def municipality_code(municipality):
    return municipality["id"].removeprefix(f"{COUNTRY_CODE}_")


def inspect_coverage(features, label):
    print("\n" + "=" * 70)
    print(f"COVERAGE: {label}")
    print("=" * 70)

    geometries = np.array(
        [feature["geometry"] for feature in features],
        dtype=object,
    )

    combined = shapely.union_all(geometries)

    total_area = sum(geometry.area for geometry in geometries)

    excess_area = max(0, total_area - combined.area)

    valid_coverage = shapely.coverage_is_valid(geometries)

    print(f"Features: {len(features):,}")
    print(f"Combined area: {combined.area / 1_000_000:,.3f} km²")
    print(f"Excess overlapping area: {excess_area / 1_000_000:,.6f} km²")
    print(f"Valid union: {combined.is_valid}")
    print(f"Valid shared-edge coverage: {valid_coverage}")

    if not valid_coverage:
        invalid_edges = shapely.coverage_invalid_edges(geometries)

        invalid = [
            (feature["name"], edge.length)
            for feature, edge in zip(features, invalid_edges)
            if not edge.is_empty
        ]

        print(f"Features with invalid edges: {len(invalid):,}")

        print(
            f"Total invalid edge length: "
            f"{sum(length for _, length in invalid):,.3f} m"
        )

        print("\nLargest invalid edge lengths:")

        for name, length in sorted(
            invalid,
            key=lambda item: item[1],
            reverse=True,
        )[:20]:
            print(f"  {name}: {length:,.3f} m")

    return combined


def compare_coverage(reference, comparison, reference_label, comparison_label):
    print(f"\n{reference_label} vs. {comparison_label}")

    shared = reference.intersection(comparison).area
    missing = reference.difference(comparison).area
    outside = comparison.difference(reference).area

    print(f"  Shared area: {shared / 1_000_000:,.3f} km²")

    print(
        f"  {reference_label} area not covered: "
        f"{missing / 1_000_000:,.3f} km²"
    )

    print(
        f"  {comparison_label} area outside reference: "
        f"{outside / 1_000_000:,.3f} km²"
    )

    print(f"  Reference coverage: {shared / reference.area * 100:.6f}%")

    print(
        f"  Comparison area inside reference: "
        f"{shared / comparison.area * 100:.6f}%"
    )


def assign_parents(children, parents, label):
    """
    Assign each child to the parent it overlaps most.

    Alignment is the best overlap divided by the child's total overlap with
    all parents (its area inside the parent level). Parents never overlap,
    so this ignores any part of the child outside the parent level, such as
    sea areas or generalised coastlines.
    """

    print("\n" + "=" * 70)
    print(f"PARENT ALIGNMENT: {label}")
    print("=" * 70)

    tree = STRtree([parent["geometry"] for parent in parents])

    assignments = {}
    alignments = []
    inside_shares = []
    counts = Counter()
    unassigned = []

    weighted_overlap = 0
    weighted_inside = 0

    for child in children:
        geometry = child["geometry"]

        overlaps = []

        for index in tree.query(geometry, predicate="intersects"):
            parent = parents[int(index)]

            overlap = geometry.intersection(parent["geometry"]).area

            if overlap > 0:
                overlaps.append((parent, overlap))

        if not overlaps:
            unassigned.append(child["name"])
            continue

        overlaps.sort(key=lambda item: item[1], reverse=True)

        parent, overlap = overlaps[0]

        inside = sum(area for _, area in overlaps)

        alignment = overlap / inside * 100
        inside_share = inside / geometry.area * 100

        weighted_overlap += overlap
        weighted_inside += inside

        counts[parent["id"]] += 1

        assignments[child["id"]] = {
            "parent_id": parent["id"],
            "parent_name": parent["name"],
            "alignment": alignment,
            "inside_share": inside_share,
            "overlaps": [
                (candidate["name"], area / inside * 100)
                for candidate, area in overlaps
            ],
        }

        alignments.append((child["id"], child["name"], parent["name"], alignment))
        inside_shares.append((child["name"], inside_share))

    print(f"Children: {len(children):,}")
    print(f"Assigned: {len(assignments):,}")
    print(f"Unassigned: {len(unassigned):,}")

    if alignments:
        values = np.array([alignment for *_, alignment in alignments])

        print(f"\nMean alignment: {values.mean():.6f}%")
        print(f"Median alignment: {np.median(values):.6f}%")
        print(f"Minimum alignment: {values.min():.6f}%")

        print(
            f"Area-weighted alignment: "
            f"{weighted_overlap / weighted_inside * 100:.6f}%"
        )

        print("\nAlignment thresholds:")

        for threshold in ALIGNMENT_THRESHOLDS:
            print(
                f"  Below {threshold}%: "
                f"{int(np.sum(values < threshold)):,}"
            )

        print("\nLowest alignments:")

        for child_id, name, parent, alignment in sorted(
            alignments,
            key=lambda item: item[3],
        )[:MAX_ALIGNMENT_SAMPLES]:
            others = ", ".join(
                f"{other} {share:.2f}%"
                for other, share in assignments[child_id]["overlaps"][1:3]
            )

            print(f"  {name} -> {parent}: {alignment:.4f}% (next: {others})")

        shares = np.array([share for _, share in inside_shares])

        print("\nShare of child area inside the parent level:")
        print(f"  Mean: {shares.mean():.4f}%")
        print(f"  Median: {np.median(shares):.4f}%")
        print(f"  Minimum: {shares.min():.4f}%")

        for threshold in (99, 95, 90, 75, 50):
            print(
                f"  Below {threshold}%: "
                f"{int(np.sum(shares < threshold)):,}"
            )

        print("\nLowest inside shares:")

        for name, share in sorted(
            inside_shares,
            key=lambda item: item[1],
        )[:15]:
            print(f"  {name}: {share:.4f}%")

    for name in unassigned:
        print(f"  Unassigned: {name}")

    if len(parents) <= 30:
        print("\nChildren by parent:")

        for parent in sorted(
            parents,
            key=lambda feature: feature["name"].casefold(),
        ):
            print(f"  {parent['name']}: {counts[parent['id']]:,}")

    return assignments


def inspect_county_codes(municipalities, counties, assignments):
    print("\n" + "=" * 70)
    print("COUNTY CODES FROM MUNICIPALITY CODES")
    print("=" * 70)

    prefixes = defaultdict(Counter)

    for municipality in municipalities:
        assignment = assignments[municipality["id"]]

        prefixes[assignment["parent_id"]][
            municipality_code(municipality)[:2]
        ] += 1

    mapping = {}
    conflicts = []

    for county in sorted(counties, key=lambda feature: feature["id"]):
        counter = prefixes[county["id"]]

        print(
            f"  {county['id']} {county['name']}: "
            f"{dict(sorted(counter.items()))}"
        )

        if len(counter) != 1:
            conflicts.append(county["name"])
            continue

        mapping[county["id"]] = next(iter(counter))

    duplicated = [
        code
        for code, count in Counter(mapping.values()).items()
        if count > 1
    ]

    print(f"\nCounties with one code prefix: {len(mapping)}/{len(counties)}")
    print(f"Counties with mixed prefixes: {len(conflicts)}")
    print(f"County codes used more than once: {len(duplicated)}")

    print("\nNUTS_ID -> county code:")

    print(
        json.dumps(
            dict(sorted(mapping.items(), key=lambda item: item[1])),
            indent=2,
        )
    )

    return mapping


def inspect_hierarchy(
    districts,
    municipalities,
    district_counties,
    district_municipalities,
    county_codes,
):
    print("\n" + "=" * 70)
    print("DISTRICT HIERARCHY CONSISTENCY")
    print("=" * 70)

    municipalities_by_id = {
        feature["id"]: feature
        for feature in municipalities
    }

    code_to_nuts = {code: nuts for nuts, code in county_codes.items()}

    mismatches = []
    incomplete = []

    for district in districts:
        county = district_counties.get(district["id"])
        municipality = district_municipalities.get(district["id"])

        if county is None or municipality is None:
            incomplete.append(district["name"])
            continue

        indirect = code_to_nuts.get(
            municipality_code(
                municipalities_by_id[municipality["parent_id"]]
            )[:2]
        )

        if county["parent_id"] != indirect:
            mismatches.append((
                district["name"],
                municipality["parent_name"],
                county["parent_name"],
                indirect,
            ))

    print(f"Districts: {len(districts):,}")
    print(f"Incomplete assignments: {len(incomplete):,}")
    print(f"Direct/indirect county mismatches: {len(mismatches):,}")

    for name in incomplete:
        print(f"  Incomplete: {name}")

    for name, municipality, direct, indirect in mismatches:
        print(
            f"  {name}: municipality={municipality}, "
            f"direct county={direct}, via municipality code={indirect}"
        )


def inspect_dissolved_districts(districts, municipalities, assignments):
    print("\n" + "=" * 70)
    print("DISTRICTS DISSOLVED BY MUNICIPALITY")
    print("=" * 70)

    groups = defaultdict(list)

    for district in districts:
        assignment = assignments.get(district["id"])

        if assignment:
            groups[assignment["parent_id"]].append(district["geometry"])

    empty = [
        municipality["name"]
        for municipality in municipalities
        if municipality["id"] not in groups
    ]

    results = []

    for municipality in municipalities:
        geometries = groups.get(municipality["id"])

        if not geometries:
            continue

        dissolved = shapely.union_all(geometries)
        reference = municipality["geometry"]

        shared = dissolved.intersection(reference).area

        results.append((
            municipality["name"],
            len(geometries),
            shared / reference.area * 100,
            shared / dissolved.area * 100,
            dissolved.area / reference.area * 100,
        ))

    district_counts = [count for _, count, _, _, _ in results]

    print(f"Municipalities with districts: {len(results)}/{len(municipalities)}")
    print(f"Municipalities without districts: {len(empty)}")

    for name in empty:
        print(f"  No districts: {name}")

    print(
        f"\nDistricts per municipality: "
        f"min {min(district_counts)}, "
        f"median {int(np.median(district_counts))}, "
        f"max {max(district_counts)}"
    )

    coverage = np.array([item[2] for item in results])
    inside = np.array([item[3] for item in results])

    print("\nGISCO municipality area covered by its districts:")
    print(f"  Mean: {coverage.mean():.4f}%")
    print(f"  Minimum: {coverage.min():.4f}%")

    print("\nDissolved district area inside its GISCO municipality:")
    print(f"  Mean: {inside.mean():.4f}%")
    print(f"  Minimum: {inside.min():.4f}%")

    print("\nLowest coverage (name, districts, covered, inside, area ratio):")

    for name, count, covered, inside_share, ratio in sorted(
        results,
        key=lambda item: item[2],
    )[:15]:
        print(
            f"  {name}: {count} districts, covered {covered:.3f}%, "
            f"inside {inside_share:.3f}%, area ratio {ratio:.2f}%"
        )

    print("\nLargest area ratios (dissolved / GISCO):")

    for name, count, covered, inside_share, ratio in sorted(
        results,
        key=lambda item: item[4],
        reverse=True,
    )[:15]:
        print(
            f"  {name}: {count} districts, covered {covered:.3f}%, "
            f"inside {inside_share:.3f}%, area ratio {ratio:.2f}%"
        )


def inspect_duplicates(districts, district_counties, district_municipalities):
    print("\n" + "=" * 70)
    print("DISTRICT DUPLICATE NAME INSPECTION")
    print("=" * 70)

    groups = defaultdict(list)

    for district in districts:
        groups[district["name"]].append(district)

    duplicate_groups = {
        name: features
        for name, features in groups.items()
        if len(features) > 1
    }

    same_municipality = []
    same_county = []

    for name, features in sorted(
        duplicate_groups.items(),
        key=lambda item: item[0].casefold(),
    ):
        municipalities = [
            district_municipalities[feature["id"]]["parent_name"]
            for feature in features
        ]

        counties = [
            district_counties[feature["id"]]["parent_name"]
            for feature in features
        ]

        print(f"\n{name}: {len(features)} features")

        for feature, municipality, county in zip(
            features,
            municipalities,
            counties,
        ):
            print(
                f"  {feature['id']}: {municipality} kommun, {county}, "
                f"{feature['geometry'].area / 1_000_000:,.2f} km²"
            )

        if len(set(municipalities)) < len(features):
            same_municipality.append(name)

        if len(set(counties)) < len(features):
            same_county.append(name)

    print("\nDUPLICATE SUMMARY")

    print(f"Duplicate name groups: {len(duplicate_groups):,}")

    print(
        f"Features in duplicate groups: "
        f"{sum(len(features) for features in duplicate_groups.values()):,}"
    )

    print(
        f"Groups still duplicated with a municipality qualifier: "
        f"{len(same_municipality):,}"
    )

    for name in same_municipality:
        print(f"  {name}")

    print(
        f"Groups still duplicated with a county qualifier: "
        f"{len(same_county):,}"
    )

    for name in same_county:
        print(f"  {name}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    start = time.perf_counter()

    print("=" * 70)
    print("SWEDEN ADMINISTRATIVE ALIGNMENT")
    print("=" * 70)

    print(f"Shapely: {shapely.__version__}")
    print(f"GEOS: {shapely.geos_version_string}")
    print(f"Projected CRS: {PROJECTED_CRS}")

    print("\nLoading datasets...")

    counties = load_gisco(COUNTIES_PATH, "ADM1", "NUTS_NAME", "NUTS_ID")

    municipalities = load_gisco(
        MUNICIPALITIES_PATH,
        "ADM2",
        "LAU_NAME",
        "GISCO_ID",
    )

    districts = load_districts()

    print(f"Counties: {len(counties):,}")
    print(f"Municipalities: {len(municipalities):,}")
    print(f"Districts: {len(districts):,}")

    county_union = inspect_coverage(counties, "Counties")
    municipality_union = inspect_coverage(municipalities, "Municipalities")
    district_union = inspect_coverage(districts, "Districts")

    print("\n" + "=" * 70)
    print("NATIONAL COVERAGE COMPARISON")
    print("=" * 70)

    compare_coverage(county_union, municipality_union, "Counties", "Municipalities")
    compare_coverage(municipality_union, district_union, "Municipalities", "Districts")

    municipality_counties = assign_parents(
        municipalities,
        counties,
        "Municipalities -> Counties",
    )

    county_codes = inspect_county_codes(
        municipalities,
        counties,
        municipality_counties,
    )

    district_counties = assign_parents(
        districts,
        counties,
        "Districts -> Counties",
    )

    district_municipalities = assign_parents(
        districts,
        municipalities,
        "Districts -> Municipalities",
    )

    inspect_hierarchy(
        districts,
        municipalities,
        district_counties,
        district_municipalities,
        county_codes,
    )

    inspect_dissolved_districts(
        districts,
        municipalities,
        district_municipalities,
    )

    inspect_duplicates(
        districts,
        district_counties,
        district_municipalities,
    )

    print("\n" + "=" * 70)
    print(f"Total inspection time: {time.perf_counter() - start:.2f} seconds")
    print("Inspection complete.")


if __name__ == "__main__":
    main()
