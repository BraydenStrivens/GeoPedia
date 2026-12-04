"""
Add postal code prefixes to France's department geometries.

Metropolitan French postal code prefixes correspond to department
numbers, except for Corse-du-Sud (2A) and Haute-Corse (2B),
which both use 20.

Input and output:
    public/data/countries/france/geojson/departments.geojson

Usage:
    python scripts/countries/europe/france/process/postal-codes.py
"""

from collections import defaultdict
from pathlib import Path
import json


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_PATH = (
    ROOT
    / "public/data/countries/france/geojson/departments.geojson"
)

EXPECTED_DEPARTMENT_IDS = (
    {f"{number:02d}" for number in range(1, 96)}
    - {"20"}
    | {"2A", "2B"}
)

EXPECTED_POSTAL_CODE_PREFIXES = {
    f"{number:02d}"
    for number in range(1, 96)
}

POSTAL_CODE_OVERRIDES = {
    "2A": "20",
    "2B": "20",
}


def main():
    print("FRANCE POSTAL CODE PREFIX PROCESSING")
    print("=" * 60)

    with GEOJSON_PATH.open("r", encoding="utf-8") as file:
        collection = json.load(file)

    features = collection["features"]

    department_ids = set()

    prefix_groups = defaultdict(list)

    for feature in features:
        properties = feature["properties"]

        department_id = properties["admin_id"]

        name = properties["name"]

        if department_id in department_ids:
            raise ValueError(
                f"Duplicate department ID: {department_id}"
            )

        if department_id not in EXPECTED_DEPARTMENT_IDS:
            raise ValueError(
                f"Unexpected department ID: {department_id}"
            )

        if feature["id"] != department_id:
            raise ValueError(
                f"Feature ID mismatch: {department_id}"
            )

        department_ids.add(department_id)

        prefix = POSTAL_CODE_OVERRIDES.get(
            department_id,
            department_id,
        )

        properties["postal_code_prefix"] = prefix

        prefix_groups[prefix].append(name)

    # Validate department coverage.

    if department_ids != EXPECTED_DEPARTMENT_IDS:
        raise ValueError(
            "Department coverage mismatch: "
            f"missing={EXPECTED_DEPARTMENT_IDS - department_ids}, "
            f"unexpected={department_ids - EXPECTED_DEPARTMENT_IDS}"
        )

    # Validate postal code coverage.

    actual_prefixes = set(prefix_groups)

    if actual_prefixes != EXPECTED_POSTAL_CODE_PREFIXES:
        raise ValueError(
            "Postal code prefix coverage mismatch: "
            f"missing={EXPECTED_POSTAL_CODE_PREFIXES - actual_prefixes}, "
            f"unexpected={actual_prefixes - EXPECTED_POSTAL_CODE_PREFIXES}"
        )

    shared_prefixes = {
        prefix: names
        for prefix, names in prefix_groups.items()
        if len(names) > 1
    }

    if set(shared_prefixes) != {"20"}:
        raise ValueError(
            f"Unexpected shared prefixes: {shared_prefixes}"
        )

    if set(shared_prefixes["20"]) != {
        "Corse-du-Sud",
        "Haute-Corse",
    }:
        raise ValueError(
            "Unexpected departments assigned to prefix 20"
        )

    print("\nPOSTAL CODE ASSIGNMENTS")
    print("-" * 60)

    for prefix, names in sorted(prefix_groups.items()):
        print(f"  {prefix}-: {' / '.join(sorted(names))}")

    # Update the existing GeoJSON only after validation.

    original_size = GEOJSON_PATH.stat().st_size

    temporary_path = GEOJSON_PATH.with_suffix(".geojson.tmp")

    try:
        with temporary_path.open(
            "w",
            encoding="utf-8",
            newline="\n",
        ) as file:
            json.dump(
                collection,
                file,
                ensure_ascii=False,
                separators=(",", ":"),
                allow_nan=False,
            )

        temporary_path.replace(GEOJSON_PATH)

    finally:
        temporary_path.unlink(missing_ok=True)

    updated_size = GEOJSON_PATH.stat().st_size

    print("\nFINAL OUTPUT SUMMARY")
    print("-" * 60)

    print(f"  Departments: {len(features)}")
    print(f"  Unique postal prefixes: {len(actual_prefixes)}")
    print(f"  Shared prefixes: {len(shared_prefixes)}")

    print(
        f"  Original file size: "
        f"{original_size / 1_000_000:.2f} MB"
    )

    print(
        f"  Updated file size: "
        f"{updated_size / 1_000_000:.2f} MB"
    )

    print(f"  Size increase: {updated_size - original_size:,} bytes")

    print(f"\nOutput: {GEOJSON_PATH.relative_to(ROOT)}")

    print("\nAll validation checks passed.")


if __name__ == "__main__":
    main()