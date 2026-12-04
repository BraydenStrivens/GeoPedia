"""
Inspect administrative subdivisions required for France's
detailed telephone area code processing.

Inputs:
    public/data/countries/france/geojson/arrondissements.geojson
    public/data/countries/france/geojson/communes.geojson

Usage:
    python scripts/countries/europe/france/inspect/area-codes.py
"""

from collections import defaultdict
from pathlib import Path

import ijson


ROOT = Path(__file__).resolve().parents[5]

INPUT_DIR = ROOT / "public/data/countries/france/geojson"

TARGET_DEPARTMENTS = {
    "59": "Nord",
    "54": "Meurthe-et-Moselle",
    "69": "Rhône",
    "38": "Isère",
    "13": "Bouches-du-Rhône",
}


def inspect_arrondissements():
    """Print arrondissement names and IDs for target departments."""

    groups = defaultdict(list)

    path = INPUT_DIR / "arrondissements.geojson"

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item.properties",
            use_float=True,
        )

        for properties in features:
            department_id = properties["department_id"]

            if department_id in TARGET_DEPARTMENTS:
                groups[department_id].append(properties)

    print("TARGET ARRONDISSEMENTS")
    print("=" * 70)

    for department_id, department in TARGET_DEPARTMENTS.items():
        members = groups[department_id]

        print(
            f"\n{department} ({department_id}) "
            f"— {len(members)} arrondissements"
        )

        for properties in sorted(
            members,
            key=lambda item: item["name"].casefold(),
        ):
            print(
                f"  {properties['name']} | "
                f"{properties['admin_id']}"
            )


def inspect_marseille_communes():
    """Print communes assigned to the Marseille arrondissement."""

    path = INPUT_DIR / "communes.geojson"

    marseille_city = []

    remaining_communes = []

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item.properties",
            use_float=True,
        )

        for properties in features:
            if properties["department_id"] != "13":
                continue

            if properties["arrondissement"] != "Marseille":
                continue

            name = properties["name"]

            if name.casefold().startswith("marseille"):
                marseille_city.append(properties)

            else:
                remaining_communes.append(properties)

    print("\n\nMARSEILLE COMMUNES")
    print("=" * 70)

    print(
        f"\nMarseille city candidates: "
        f"{len(marseille_city)}"
    )

    for properties in sorted(
        marseille_city,
        key=lambda item: item["name"].casefold(),
    ):
        print(
            f"  {properties['name']} | "
            f"{properties['admin_id']}"
        )

    print(
        f"\nRemaining communes in Marseille arrondissement: "
        f"{len(remaining_communes)}"
    )

    for properties in sorted(
        remaining_communes,
        key=lambda item: item["name"].casefold(),
    ):
        print(
            f"  {properties['name']} | "
            f"{properties['admin_id']}"
        )

    print(
        f"\nTotal communes in Marseille arrondissement: "
        f"{len(marseille_city) + len(remaining_communes)}"
    )


def main():
    inspect_arrondissements()
    inspect_marseille_communes()


if __name__ == "__main__":
    main()