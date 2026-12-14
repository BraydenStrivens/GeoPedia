"""
Validate Denmark's administrative hierarchy and geographic coverage.
"""

import json
import sys

from collections import Counter
from pathlib import Path

from pyproj import Transformer
from shapely import coverage_is_valid, union_all
from shapely.geometry import shape
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/denmark"

TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
)


def load_features(level):
    path = RAW_DIR / f"geoBoundaries-DNK-{level}.geojson"

    data = json.loads(
        path.read_text(encoding="utf-8")
    )

    return [
        {
            "name": feature["properties"]["shapeName"],
            "properties": feature["properties"],
            "geometry": transform(
                TRANSFORMER.transform,
                shape(feature["geometry"]),
            ),
        }
        for feature in data["features"]
    ]


def inspect_coverage(features, label):
    geometries = [
        feature["geometry"]
        for feature in features
    ]

    combined = union_all(geometries)

    total_area = sum(
        geometry.area
        for geometry in geometries
    )

    excess_area = max(
        0,
        total_area - combined.area,
    )

    print(f"\n{label}")

    print(f"  Features: {len(features)}")

    print(
        f"  Combined area: "
        f"{combined.area / 1_000_000:,.6f} km²"
    )

    print(
        f"  Excess overlapping area: "
        f"{excess_area / 1_000_000:,.6f} km²"
    )

    print(
        f"  Valid union: "
        f"{combined.is_valid}"
    )

    print(
        f"  Valid shared-edge coverage: "
        f"{coverage_is_valid(geometries)}"
    )

    return combined


def inspect_hierarchy(regions, municipalities):
    regions_by_id = {
        region["properties"]["shapeID"]: region
        for region in regions
    }

    regions_by_name = {
        region["name"]: region
        for region in regions
    }

    counts = Counter()
    alignments = []

    missing_parents = []
    inconsistent_parents = []
    spatial_mismatches = []
    low_alignments = []

    for municipality in municipalities:
        properties = municipality["properties"]

        name = municipality["name"]
        parent_id = properties["ADM1_ID"]
        parent_name = properties["ADM1_NAME"]

        region_by_id = regions_by_id.get(parent_id)
        region_by_name = regions_by_name.get(parent_name)

        if region_by_id is None or region_by_name is None:
            missing_parents.append(name)
            continue

        if region_by_id["name"] != region_by_name["name"]:
            inconsistent_parents.append(name)
            continue

        counts[parent_name] += 1

        geometry = municipality["geometry"]

        overlaps = [
            (
                region["name"],
                geometry.intersection(
                    region["geometry"]
                ).area,
            )
            for region in regions
        ]

        best_region, best_area = max(
            overlaps,
            key=lambda item: item[1],
        )

        parent_overlap = geometry.intersection(
            region_by_id["geometry"]
        ).area

        alignment = (
            parent_overlap / geometry.area * 100
        )

        alignments.append(alignment)

        if best_region != parent_name:
            spatial_mismatches.append(
                (name, parent_name, best_region)
            )

        if alignment < 99.99:
            low_alignments.append(
                (name, parent_name, alignment)
            )

    print("\nMUNICIPALITY PARENT ASSIGNMENTS")

    for name in sorted(regions_by_name, key=str.casefold):
        print(f"  {name}: {counts[name]}")

    print(f"\nTotal assigned: {sum(counts.values())}")

    print(f"Missing parents: {len(missing_parents)}")

    print(
        f"Inconsistent parent IDs and names: "
        f"{len(inconsistent_parents)}"
    )

    print(
        f"Spatial parent mismatches: "
        f"{len(spatial_mismatches)}"
    )

    if alignments:
        print(
            f"Mean alignment: "
            f"{sum(alignments) / len(alignments):.8f}%"
        )

        print(
            f"Minimum alignment: "
            f"{min(alignments):.8f}%"
        )

    print(
        f"Municipalities below 99.99% alignment: "
        f"{len(low_alignments)}"
    )

    for name in missing_parents:
        print(f"  Missing parent: {name}")

    for name in inconsistent_parents:
        print(f"  Inconsistent parent: {name}")

    for name, declared, spatial in spatial_mismatches:
        print(
            f"  {name}: "
            f"declared={declared}, spatial={spatial}"
        )

    for name, region, alignment in sorted(
        low_alignments,
        key=lambda item: item[2],
    ):
        print(
            f"  {name} ({region}): "
            f"{alignment:.8f}%"
        )


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    regions = load_features("ADM1")
    municipalities = load_features("ADM2")

    print("=" * 70)
    print("DENMARK ADMINISTRATIVE ALIGNMENT")
    print("=" * 70)

    print("\nCOVERAGE INSPECTION")

    region_union = inspect_coverage(
        regions,
        "Regions",
    )

    municipality_union = inspect_coverage(
        municipalities,
        "Municipalities",
    )

    print("\nNATIONAL COVERAGE COMPARISON")

    covered_area = region_union.intersection(
        municipality_union
    ).area

    uncovered_area = region_union.difference(
        municipality_union
    ).area

    outside_area = municipality_union.difference(
        region_union
    ).area

    print(
        f"  Shared area: "
        f"{covered_area / 1_000_000:,.6f} km²"
    )

    print(
        f"  Region area outside municipalities: "
        f"{uncovered_area / 1_000_000:,.6f} km²"
    )

    print(
        f"  Municipality area outside regions: "
        f"{outside_area / 1_000_000:,.6f} km²"
    )

    print(
        f"  Region coverage by municipalities: "
        f"{covered_area / region_union.area * 100:.8f}%"
    )

    inspect_hierarchy(
        regions,
        municipalities,
    )

    print("\nInspection complete.")


if __name__ == "__main__":
    main()