"""
Generate TypeScript quiz questions for UK geographic area codes.

Includes all recovered geographic area codes. City filtering
is handled through the GeoJSON's boolean city property.

Input:
    public/data/countries/united-kingdom/geojson/area-codes.geojson

Output:
    src/quiz/quizzes/countries/europe/united-kingdom/data/areaCodes.ts

Usage:
    python scripts/countries/europe/united-kingdom/generate/area-code-quiz-data.py
"""

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "public/data/countries/united-kingdom/geojson"
    / "area-codes.geojson"
)

OUTPUT_PATH = (
    ROOT
    / "src/quiz/quizzes/countries/europe/united-kingdom/data"
    / "areaCodes.ts"
)

EXPECTED_AREA_CODES = 607
EXPECTED_CITY_AREA_CODES = 66


def load_area_codes():
    """Load and validate geographic area code features."""

    with INPUT_PATH.open(encoding="utf-8") as file:
        collection = json.load(file)

    if collection["type"] != "FeatureCollection":
        raise ValueError("Expected a GeoJSON FeatureCollection")

    codes = set()
    city_codes = set()

    for feature in collection["features"]:
        properties = feature["properties"]

        code = properties["area_code"]
        city = properties["city"]

        if not isinstance(code, str):
            raise ValueError(f"Invalid area code: {code}")

        if not re.fullmatch(r"0[12]\d{1,4}", code):
            raise ValueError(f"Invalid area code format: {code}")

        if feature["id"] != code:
            raise ValueError(f"Feature ID mismatch: {code}")

        if code in codes:
            raise ValueError(f"Duplicate area code: {code}")

        if not isinstance(city, bool):
            raise ValueError(f"Invalid city property: {code}")

        codes.add(code)

        if city:
            city_codes.add(code)

    if len(codes) != EXPECTED_AREA_CODES:
        raise ValueError(
            f"Expected {EXPECTED_AREA_CODES} area codes, "
            f"found {len(codes)}"
        )

    if len(city_codes) != EXPECTED_CITY_AREA_CODES:
        raise ValueError(
            f"Expected {EXPECTED_CITY_AREA_CODES} city area codes, "
            f"found {len(city_codes)}"
        )

    return sorted(codes), sorted(city_codes)


def write_quiz_data(codes):
    """Write the TypeScript question array."""

    lines = [
        "/**",
        " * Geographic area code questions for the United Kingdom.",
        " *",
        " * Includes geographic landline area codes reconstructed",
        " * from OpenStreetMap telephone observations.",
        " */",
        "",
        'import type { FeatureQuizQuestion } from "@/types/quiz";',
        "",
        "export const UNITED_KINGDOM_AREA_CODE_QUESTIONS: FeatureQuizQuestion[] = [",
    ]

    for code in codes:
        lines.append(f'  {{ answer: "{code}" }},')

    lines.extend([
        "];",
        "",
    ])

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.write_text(
        "\n".join(lines),
        encoding="utf-8",
    )


def main():
    print("UNITED KINGDOM AREA CODE QUIZ DATA")
    print("=" * 65)

    codes, city_codes = load_area_codes()

    write_quiz_data(codes)

    print(f"Area code questions: {len(codes):,}")
    print(f"City area codes: {len(city_codes):,}")
    print(f"Non-city area codes: {len(codes) - len(city_codes):,}")

    print(
        f"Output size: "
        f"{OUTPUT_PATH.stat().st_size / 1000:.2f} KB"
    )

    print("\nOutput:")
    print(f"  {OUTPUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()