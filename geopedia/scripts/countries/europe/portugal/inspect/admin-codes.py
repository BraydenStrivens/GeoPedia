"""
Inspect administrative codes in Portugal's civil parish dataset.

Determines whether municipality geometries can be reconstructed
by dissolving civil parishes according to their DICOFRE codes.

Examines:
    - Administrative code formats
    - District and island code prefixes
    - Unique municipality codes
    - Civil parish counts per municipality
    - Duplicate parish names within municipalities

Input:
    data/raw/countries/portugal/geoBoundaries-PRT-ADM3.geojson

Usage:
    python scripts/countries/europe/portugal/inspect/admin-codes.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import re

import ijson


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/raw/countries/portugal"
    / "geoBoundaries-PRT-ADM3.geojson"
)

EXPECTED_MUNICIPALITY_COUNT = 308


def main():
    district_counts = Counter()
    municipality_counts = Counter()
    parish_code_counts = Counter()

    municipalities_by_district = defaultdict(set)
    parishes_by_municipality = defaultdict(list)

    invalid_codes = []
    total_features = 0

    with INPUT_PATH.open("rb") as file:
        properties = ijson.items(
            file,
            "features.item.properties",
            use_float=True,
        )

        for props in properties:
            total_features += 1

            name = props["shapeName"]
            code = props.get("shapeISO")

            if (
                not isinstance(code, str)
                or not re.fullmatch(r"[0-9]{6}", code)
            ):
                invalid_codes.append((name, code))
                continue

            district_code = code[:2]
            municipality_code = code[:4]

            district_counts[district_code] += 1
            municipality_counts[municipality_code] += 1
            parish_code_counts[code] += 1

            municipalities_by_district[
                district_code
            ].add(municipality_code)

            parishes_by_municipality[
                municipality_code
            ].append({
                "name": name,
                "code": code,
            })

    print("\n========== CODE SUMMARY ==========")

    print(f"  Total features: {total_features}")
    print(f"  Invalid codes: {len(invalid_codes)}")
    print(f"  Unique parish codes: {len(parish_code_counts)}")
    print(f"  Unique district prefixes: {len(district_counts)}")
    print(f"  Unique municipality codes: {len(municipality_counts)}")

    print(
        f"  Expected municipality count: "
        f"{EXPECTED_MUNICIPALITY_COUNT}"
    )

    print(
        f"  Municipality count difference: "
        f"{len(municipality_counts) - EXPECTED_MUNICIPALITY_COUNT:+d}"
    )

    print("\n========== INVALID CODES ==========")

    if invalid_codes:
        for name, code in invalid_codes:
            print(f"  {name}: {code!r}")
    else:
        print("  None")

    print("\n========== DUPLICATE PARISH CODES ==========")

    duplicate_codes = {
        code: count
        for code, count in parish_code_counts.items()
        if count > 1
    }

    if duplicate_codes:
        for code, count in sorted(duplicate_codes.items()):
            print(f"  {code}: {count}")
    else:
        print("  None")

    print("\n========== DISTRICT PREFIX SUMMARY ==========")

    for code in sorted(district_counts):
        municipality_count = len(
            municipalities_by_district[code]
        )

        parish_count = district_counts[code]

        print(
            f"  {code}: "
            f"{municipality_count} municipalities, "
            f"{parish_count} parishes"
        )

    print("\n========== MUNICIPALITY DETAILS ==========")

    for code in sorted(municipality_counts):
        parishes = sorted(
            parishes_by_municipality[code],
            key=lambda parish: parish["name"].casefold(),
        )

        examples = ", ".join(
            parish["name"]
            for parish in parishes[:3]
        )

        print(
            f"  {code}: "
            f"{len(parishes)} parishes "
            f"({examples})"
        )

    print("\n========== DUPLICATE NAMES WITHIN MUNICIPALITIES ==========")

    duplicate_group_count = 0

    for code, parishes in sorted(
        parishes_by_municipality.items()
    ):
        name_counts = Counter(
            parish["name"]
            for parish in parishes
        )

        for name, count in sorted(name_counts.items()):
            if count <= 1:
                continue

            duplicate_group_count += 1

            matching_codes = [
                parish["code"]
                for parish in parishes
                if parish["name"] == name
            ]

            print(
                f"  {code}: {name} ({count}) "
                f"- {', '.join(matching_codes)}"
            )

    if duplicate_group_count == 0:
        print("  None")

    print(
        f"\n  Total duplicate groups within municipalities: "
        f"{duplicate_group_count}"
    )

    print("\n========== INSPECTION COMPLETE ==========")


if __name__ == "__main__":
    main()