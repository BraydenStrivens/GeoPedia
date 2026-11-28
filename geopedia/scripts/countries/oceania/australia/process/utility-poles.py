"""
Generate Australia's utility pole quiz boundaries.

Retains the six states and territories represented by utility
pole images and assigns two unique answer IDs to each feature.

New South Wales and the Australian Capital Territory are excluded.

Inputs:
    public/data/countries/australia/geojson/states.geojson
    public/data/countries/australia/utility-poles/*.png

Output:
    public/data/countries/australia/geojson/utility-poles.geojson

Usage:
    python scripts/countries/oceania/australia/process/utility-poles.py
"""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]

COUNTRY_DIR = ROOT / "public/data/countries/australia"
GEOJSON_DIR = COUNTRY_DIR / "geojson"
IMAGE_DIR = COUNTRY_DIR / "utility-poles"

INPUT_PATH = GEOJSON_DIR / "states.geojson"
OUTPUT_PATH = GEOJSON_DIR / "utility-poles.geojson"

INCLUDED_ABBREVIATIONS = {
    "NT",
    "QLD",
    "SA",
    "TAS",
    "VIC",
    "WA",
}

IMAGES_PER_REGION = 2


def main():
    with INPUT_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    features = []
    answer_ids = set()

    print("\n========== PROCESSING UTILITY POLE REGIONS ==========")

    for feature in data["features"]:
        props = feature["properties"]

        name = props["name"]
        abbreviation = props["abbreviation"]

        if abbreviation not in INCLUDED_ABBREVIATIONS:
            print(f"  Excluded: {name}")
            continue

        prefix = abbreviation.lower()

        utility_pole_ids = [
            f"{prefix}_{index}"
            for index in range(1, IMAGES_PER_REGION + 1)
        ]

        for answer_id in utility_pole_ids:
            image_path = IMAGE_DIR / f"{answer_id}.png"

            if not image_path.is_file():
                raise FileNotFoundError(
                    f"Missing utility pole image: {image_path}"
                )

            if answer_id in answer_ids:
                raise ValueError(
                    f"Duplicate answer ID: {answer_id}"
                )

            answer_ids.add(answer_id)

        props["utility_pole_ids"] = utility_pole_ids

        features.append(feature)

        print(f"  {name}: {utility_pole_ids}")

    actual_abbreviations = {
        feature["properties"]["abbreviation"]
        for feature in features
    }

    if actual_abbreviations != INCLUDED_ABBREVIATIONS:
        raise ValueError(
            "Unexpected set of utility pole quiz regions."
        )

    if len(features) != len(INCLUDED_ABBREVIATIONS):
        raise ValueError(
            f"Expected {len(INCLUDED_ABBREVIATIONS)} features, "
            f"found {len(features)}"
        )

    expected_answer_count = (
        len(INCLUDED_ABBREVIATIONS) * IMAGES_PER_REGION
    )

    if len(answer_ids) != expected_answer_count:
        raise ValueError(
            f"Expected {expected_answer_count} answer IDs, "
            f"found {len(answer_ids)}"
        )

    with OUTPUT_PATH.open("w", encoding="utf-8") as file:
        json.dump(
            {
                "type": "FeatureCollection",
                "features": features,
            },
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    size_mb = OUTPUT_PATH.stat().st_size / 1_000_000

    print("\n========== OUTPUT ==========")
    print(f"  Features: {len(features)}")
    print(f"  Answer IDs: {len(answer_ids)}")
    print(f"  File: {OUTPUT_PATH.name}")
    print(f"  Size: {size_mb:.2f} MB")

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()