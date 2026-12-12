"""
Inspect the geographic coverage, topology, prefix hierarchy,
and administrative alignment of Germany's telephone area codes.

This script does not modify any source data.
"""

import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

AREA_CODES_PATH = (
    ROOT / "data/raw/countries/germany/onb.geojson"
)

STATES_PATH = (
    ROOT / "public/data/countries/germany/geojson/states.geojson"
)

TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
)


def print_section(title):
    print(f"\n{'=' * 70}")
    print(title)
    print("=" * 70)


def load_features(path):
    with path.open("r", encoding="utf-8-sig") as file:
        return json.load(file)["features"]


def project(geometry):
    return transform(
        TRANSFORMER.transform,
        geometry,
    )


def km2(area):
    return area / 1_000_000


def load_area_codes():
    features = load_features(AREA_CODES_PATH)

    records = []

    for feature in features:
        code = feature["properties"]["ONB_NUMMER"]

        geometry = project(
            shape(feature["geometry"])
        )

        records.append({
            "code": code,
            "geometry": geometry,
        })

    return records


def load_states():
    features = load_features(STATES_PATH)

    return [
        {
            "name": feature["properties"]["name"],
            "geometry": project(
                shape(feature["geometry"])
            ),
        }
        for feature in features
    ]


def inspect_duplicate_codes(records):
    print_section("DUPLICATE AREA CODES")

    groups = defaultdict(list)

    for record in records:
        groups[record["code"]].append(
            record["geometry"]
        )

    for code, geometries in sorted(groups.items()):
        if len(geometries) == 1:
            continue

        print(f"\nArea code: {code}")
        print(f"  Features: {len(geometries)}")

        for index, geometry in enumerate(geometries):
            print(
                f"  Component {index + 1}: "
                f"{km2(geometry.area):,.6f} km²"
            )

        for first, second in combinations(
            range(len(geometries)), 2
        ):
            overlap = geometries[first].intersection(
                geometries[second]
            ).area

            distance = geometries[first].distance(
                geometries[second]
            )

            print(
                f"  Overlap {first + 1}/{second + 1}: "
                f"{km2(overlap):,.9f} km²"
            )

            print(
                f"  Distance {first + 1}/{second + 1}: "
                f"{distance:,.3f} m"
            )

        dissolved = unary_union(geometries)

        print(
            f"  Dissolved area: "
            f"{km2(dissolved.area):,.6f} km²"
        )

        print(
            f"  Dissolved geometry: "
            f"{dissolved.geom_type}"
        )

        print(
            f"  Dissolved geometry valid: "
            f"{dissolved.is_valid}"
        )

    return groups


def inspect_prefixes(groups):
    print_section("AREA CODE PREFIX HIERARCHY")

    codes = sorted(groups.keys())
    code_set = set(codes)

    print(f"Unique full area codes: {len(codes):,}")

    lengths = Counter(map(len, codes))

    print("\nUnique code lengths:")

    for length, count in sorted(lengths.items()):
        print(f"  {length} digits: {count:,}")

    for length in (1, 2, 3):
        prefixes = Counter(
            code[:length]
            for code in codes
        )

        print(f"\n{length}-digit quiz:")
        print(f"  Unique answers: {len(prefixes):,}")

        short_codes = [
            code
            for code in prefixes
            if len(code) < length
        ]

        print(
            f"  Retained shorter codes: "
            f"{len(short_codes)}"
        )

        if short_codes:
            print(
                f"  Shorter codes: "
                f"{', '.join(sorted(short_codes))}"
            )

        print("  Area codes per prefix:")

        for prefix, count in sorted(prefixes.items()):
            print(f"    {prefix}: {count:,}")

    print("\nComplete codes that are also prefixes:")

    conflicts = defaultdict(list)

    for code in codes:
        for length in range(1, len(code)):
            prefix = code[:length]

            if prefix in code_set:
                conflicts[prefix].append(code)

    if not conflicts:
        print("  None")
    else:
        for prefix, matches in sorted(
            conflicts.items()
        ):
            print(
                f"  {prefix}: "
                f"{', '.join(matches)}"
            )

    print(f"\nConflicting complete codes: {len(conflicts)}")


def dissolve_codes(groups):
    print_section("TEMPORARY AREA CODE DISSOLUTION")

    records = []

    for code, geometries in sorted(groups.items()):
        geometry = (
            geometries[0]
            if len(geometries) == 1
            else unary_union(geometries)
        )

        records.append({
            "code": code,
            "geometry": geometry,
        })

    invalid = [
        record["code"]
        for record in records
        if not record["geometry"].is_valid
    ]

    print(f"Dissolved features: {len(records):,}")
    print(f"Invalid features: {len(invalid)}")

    if invalid:
        print(f"Invalid codes: {invalid}")

    return records


def inspect_coverage(records, states):
    print_section("NATIONAL COVERAGE")

    print("Dissolving federal state boundaries...")

    germany = unary_union([
        state["geometry"]
        for state in states
    ])

    print("Dissolving telephone area boundaries...")

    coverage = unary_union([
        record["geometry"]
        for record in records
    ])

    summed_area = sum(
        record["geometry"].area
        for record in records
    )

    covered_area = coverage.intersection(
        germany
    ).area

    uncovered_area = germany.difference(
        coverage
    ).area

    outside_area = coverage.difference(
        germany
    ).area

    overlap_area = summed_area - coverage.area

    print(f"\nNational area: {km2(germany.area):,.6f} km²")

    print(
        f"Telephone coverage area: "
        f"{km2(coverage.area):,.6f} km²"
    )

    print(
        f"Covered national area: "
        f"{km2(covered_area):,.6f} km²"
    )

    print(
        f"Uncovered national area: "
        f"{km2(uncovered_area):,.6f} km²"
    )

    print(
        f"Area outside national boundaries: "
        f"{km2(outside_area):,.6f} km²"
    )

    print(
        f"Excess area from overlaps: "
        f"{km2(overlap_area):,.9f} km²"
    )

    print(
        f"\nNational coverage: "
        f"{covered_area / germany.area:.6%}"
    )

    print(
        f"Uncovered national territory: "
        f"{uncovered_area / germany.area:.6%}"
    )

    print(
        f"Telephone coverage outside Germany: "
        f"{outside_area / coverage.area:.6%}"
    )

    print(
        f"National union valid: {germany.is_valid}"
    )

    print(
        f"Telephone union valid: {coverage.is_valid}"
    )


def inspect_overlaps(records):
    print_section("INDIVIDUAL AREA CODE OVERLAPS")

    geometries = [
        record["geometry"]
        for record in records
    ]

    tree = STRtree(geometries)

    overlaps = []
    total_overlap = 0.0

    # Ignore negligible floating-point artifacts
    # smaller than one square metre.
    minimum_overlap = 1.0

    for index, geometry in enumerate(geometries):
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

            if overlap <= minimum_overlap:
                continue

            total_overlap += overlap

            overlaps.append((
                records[index]["code"],
                records[candidate]["code"],
                overlap,
            ))

    overlaps.sort(
        key=lambda item: item[2],
        reverse=True,
    )

    print(
        f"Overlapping pairs (> 1 m²): "
        f"{len(overlaps):,}"
    )

    print(
        f"Total pairwise overlap: "
        f"{km2(total_overlap):,.9f} km²"
    )

    if overlaps:
        print("\nLargest overlaps:")

        for first, second, area in overlaps[:30]:
            print(
                f"  {first} / {second}: "
                f"{km2(area):,.9f} km²"
            )


def inspect_state_alignment(records, states):
    print_section("FEDERAL STATE ALIGNMENT")

    state_geometries = [
        state["geometry"]
        for state in states
    ]

    tree = STRtree(state_geometries)

    assignments = []
    unmatched = []
    state_counts = Counter()

    for record in records:
        geometry = record["geometry"]
        area = geometry.area

        candidates = tree.query(
            geometry,
            predicate="intersects",
        )

        matches = []

        for candidate in candidates:
            candidate = int(candidate)

            intersection = geometry.intersection(
                state_geometries[candidate]
            ).area

            if intersection <= 0:
                continue

            matches.append((
                states[candidate]["name"],
                intersection / area * 100,
            ))

        matches.sort(
            key=lambda item: item[1],
            reverse=True,
        )

        if not matches:
            unmatched.append(record["code"])
            continue

        best_state, alignment = matches[0]

        state_counts[best_state] += 1

        assignments.append({
            "code": record["code"],
            "state": best_state,
            "alignment": alignment,
            "area": area,
            "matches": matches,
        })

    print(f"Assigned area codes: {len(assignments):,}")
    print(f"Unmatched area codes: {len(unmatched):,}")

    if unmatched:
        print(f"Unmatched codes: {unmatched}")

    if not assignments:
        return

    alignments = [
        assignment["alignment"]
        for assignment in assignments
    ]

    weighted_alignment = sum(
        assignment["alignment"] * assignment["area"]
        for assignment in assignments
    ) / sum(
        assignment["area"]
        for assignment in assignments
    )

    print(
        f"\nMean alignment: "
        f"{sum(alignments) / len(alignments):.6f}%"
    )

    print(
        f"Minimum alignment: "
        f"{min(alignments):.6f}%"
    )

    print(
        f"Area-weighted alignment: "
        f"{weighted_alignment:.6f}%"
    )

    print("\nAlignment thresholds:")

    for threshold in (
        99.99,
        99.9,
        99,
        95,
        90,
        75,
        50,
    ):
        count = sum(
            alignment >= threshold
            for alignment in alignments
        )

        print(
            f"  >= {threshold}%: "
            f"{count:,} / {len(assignments):,} "
            f"({count / len(assignments):.2%})"
        )

    print("\nArea codes per assigned state:")

    for state, count in sorted(state_counts.items()):
        print(f"  {state}: {count:,}")

    poor_matches = sorted(
        [
            assignment
            for assignment in assignments
            if assignment["alignment"] < 90
        ],
        key=lambda item: item["alignment"],
    )

    print(
        f"\nArea codes below 90% alignment: "
        f"{len(poor_matches):,}"
    )

    for assignment in poor_matches[:50]:
        print(
            f"\n  {assignment['code']}: "
            f"{assignment['state']} "
            f"({assignment['alignment']:.4f}%)"
        )

        for state, alignment in assignment["matches"]:
            print(f"    {state}: {alignment:.4f}%")


def main():
    print("Inspecting Germany's telephone area codes...")

    records = load_area_codes()
    states = load_states()

    print(f"Loaded area code features: {len(records):,}")
    print(f"Loaded federal states: {len(states):,}")

    groups = inspect_duplicate_codes(records)

    inspect_prefixes(groups)

    dissolved_records = dissolve_codes(groups)

    inspect_coverage(dissolved_records, states)
    inspect_overlaps(dissolved_records)
    inspect_state_alignment(dissolved_records, states)

    print_section("INSPECTION COMPLETE")


if __name__ == "__main__":
    main()