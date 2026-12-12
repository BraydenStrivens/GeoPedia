"""
Inspect duplicate districts and administrative parent alignment
for Germany's geoBoundaries datasets.

This script does not modify any source files.
"""

import json
from collections import defaultdict, Counter
from pathlib import Path
from statistics import mean, median

from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/germany"

PROJECT = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
).transform

LOW_ALIGNMENT_THRESHOLD = 99.0


def load_level(level):
    path = RAW_DIR / f"geoBoundaries-DEU-ADM{level}.geojson"

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    return [
        {
            "name": feature["properties"]["shapeName"],
            "id": feature["properties"]["shapeID"],
            "properties": feature["properties"],
            "geometry": transform(
                PROJECT,
                shape(feature["geometry"]),
            ),
        }
        for feature in data["features"]
    ]


def build_index(features):
    return STRtree([
        feature["geometry"]
        for feature in features
    ])


def find_parent(geometry, parents, tree):
    area = geometry.area

    if area <= 0:
        raise ValueError("Feature has no measurable area.")

    matches = []

    for index in tree.query(geometry):
        parent = parents[int(index)]

        overlap = geometry.intersection(
            parent["geometry"]
        ).area

        if overlap > 0:
            matches.append({
                "name": parent["name"],
                "id": parent["id"],
                "percentage": overlap / area * 100,
            })

    matches.sort(
        key=lambda match: match["percentage"],
        reverse=True,
    )

    return matches


def inspect_duplicates(districts, states):
    print("\n" + "=" * 80)
    print("ADM3 DUPLICATE NAMES")
    print("=" * 80)

    grouped = defaultdict(list)

    for district in districts:
        grouped[district["name"]].append(district)

    state_tree = build_index(states)

    duplicate_count = 0
    conflicting_groups = []

    for name, features in sorted(
        grouped.items(),
        key=lambda item: item[0].casefold(),
    ):
        if len(features) == 1:
            continue

        duplicate_count += 1

        geometries = [
            feature["geometry"]
            for feature in features
        ]

        combined = unary_union(geometries)

        total_area = sum(
            geometry.area for geometry in geometries
        )

        overlap_area = total_area - combined.area

        overlap_percentage = (
            overlap_area / total_area * 100
        )

        print(f"\n{name}")
        print(f"  Features: {len(features)}")
        print(f"  Combined area: {combined.area / 1e6:.4f} km²")
        print(f"  Overlapping area: {overlap_area / 1e6:.6f} km²")
        print(f"  Overlap percentage: {overlap_percentage:.6f}%")

        assigned_states = set()

        for index, feature in enumerate(features, start=1):
            geometry = feature["geometry"]

            matches = find_parent(
                geometry,
                states,
                state_tree,
            )

            parent = matches[0] if matches else None

            print(f"  Component {index}:")
            print(f"    ID: {feature['id']}")
            print(f"    Area: {geometry.area / 1e6:.4f} km²")

            if parent:
                assigned_states.add(parent["name"])

                print(
                    f"    State: {parent['name']} "
                    f"({parent['percentage']:.6f}%)"
                )
            else:
                print("    State: UNASSIGNED")

        if len(assigned_states) > 1:
            conflicting_groups.append(name)
            print("  WARNING: Different parent states.")

    print("\nDuplicate summary:")
    print(f"  Duplicate name groups: {duplicate_count}")
    print(f"  Raw features: {len(districts)}")
    print(f"  Unique names: {len(grouped)}")
    print(f"  Conflicting state groups: {len(conflicting_groups)}")

    for name in conflicting_groups:
        print(f"    {name}")

    return [
        {
            "name": name,
            "id": features[0]["id"],
            "geometry": unary_union([
                feature["geometry"]
                for feature in features
            ]),
        }
        for name, features in grouped.items()
    ]


def inspect_alignment(children, parents, title):
    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)

    tree = build_index(parents)

    percentages = []
    assignments = {}
    parent_counts = Counter()
    low_alignment = []
    unmatched = []

    weighted_overlap = 0.0
    total_area = 0.0

    for child in children:
        geometry = child["geometry"]

        matches = find_parent(
            geometry,
            parents,
            tree,
        )

        total_area += geometry.area

        if not matches:
            unmatched.append(child["name"])
            percentages.append(0.0)
            continue

        best = matches[0]
        percentage = best["percentage"]

        assignments[child["name"]] = best["name"]

        percentages.append(percentage)
        parent_counts[best["name"]] += 1

        weighted_overlap += (
            geometry.area * percentage / 100
        )

        if percentage < LOW_ALIGNMENT_THRESHOLD:
            low_alignment.append({
                "name": child["name"],
                "percentage": percentage,
                "matches": matches,
            })

    print(f"\nChildren: {len(children)}")
    print(f"Parents: {len(parents)}")
    print(f"Assigned children: {len(assignments)}")
    print(f"Unmatched children: {len(unmatched)}")

    if percentages:
        print(f"\nMean alignment: {mean(percentages):.6f}%")
        print(f"Median alignment: {median(percentages):.6f}%")
        print(f"Minimum alignment: {min(percentages):.6f}%")

        print(
            f"Area-weighted alignment: "
            f"{weighted_overlap / total_area * 100:.6f}%"
        )

        print("\nAlignment distribution:")

        for threshold in (99.99, 99.9, 99, 95, 90, 75, 50):
            count = sum(
                percentage >= threshold
                for percentage in percentages
            )

            print(
                f"  >= {threshold:>5}%: "
                f"{count}/{len(children)}"
            )

    print("\nChildren per parent:")

    for parent in sorted(
        parents,
        key=lambda feature: feature["name"].casefold(),
    ):
        name = parent["name"]
        print(f"  {name}: {parent_counts[name]}")

    print(
        f"\nFeatures below "
        f"{LOW_ALIGNMENT_THRESHOLD}% alignment: "
        f"{len(low_alignment)}"
    )

    for child in sorted(
        low_alignment,
        key=lambda item: item["percentage"],
    ):
        print(f"\n  {child['name']}")

        for match in child["matches"]:
            print(
                f"    {match['name']}: "
                f"{match['percentage']:.6f}%"
            )

    if unmatched:
        print("\nUnmatched features:")

        for name in unmatched:
            print(f"  {name}")

    return assignments


def inspect_hierarchy(
    districts_to_states,
    districts_to_regions,
    regions_to_states,
):
    print("\n" + "=" * 80)
    print("HIERARCHY CONSISTENCY")
    print("=" * 80)

    conflicts = []

    for district, state in districts_to_states.items():
        region = districts_to_regions.get(district)

        if region is None:
            continue

        region_state = regions_to_states.get(region)

        if region_state is None:
            continue

        if state != region_state:
            conflicts.append({
                "district": district,
                "direct_state": state,
                "region": region,
                "region_state": region_state,
            })

    print(f"\nHierarchy conflicts: {len(conflicts)}")

    for conflict in conflicts:
        print(f"\n  {conflict['district']}")
        print(f"    Direct state: {conflict['direct_state']}")
        print(f"    Region: {conflict['region']}")
        print(f"    Region state: {conflict['region_state']}")


def main():
    print("Inspecting Germany's administrative alignment...")

    states = load_level(1)
    regions = load_level(2)
    districts = load_level(3)

    dissolved_districts = inspect_duplicates(
        districts,
        states,
    )

    regions_to_states = inspect_alignment(
        regions,
        states,
        "ADM2 -> ADM1 ALIGNMENT",
    )

    districts_to_states = inspect_alignment(
        dissolved_districts,
        states,
        "ADM3 -> ADM1 ALIGNMENT",
    )

    districts_to_regions = inspect_alignment(
        dissolved_districts,
        regions,
        "ADM3 -> ADM2 ALIGNMENT",
    )

    inspect_hierarchy(
        districts_to_states,
        districts_to_regions,
        regions_to_states,
    )

    print("\nInspection complete.")


if __name__ == "__main__":
    main()