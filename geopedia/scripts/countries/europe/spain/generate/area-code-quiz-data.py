"""
Generate geographic telephone area code quiz questions for Spain.

Reads the processed area code and area code prefix GeoJSONs
and generates TypeScript question arrays.

Two-digit prefix questions are displayed with a trailing hyphen.
Full area code questions preserve their original two-digit or
three-digit representation.

Inputs:
    public/data/countries/spain/geojson/area-code-prefixes.geojson
    public/data/countries/spain/geojson/area-codes.geojson

Output:
    src/quiz/quizzes/countries/europe/spain/data/areaCodes.ts

Usage:
    python scripts/countries/europe/spain/generate/area-code-quiz-data.py
"""

from pathlib import Path
import json
import re


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_DIR = (
    ROOT / "public/data/countries/spain/geojson"
)

OUTPUT_PATH = (
    ROOT
    / "src/quiz/quizzes/countries/europe/spain/data/areaCodes.ts"
)


def load_area_codes(path, is_prefix=False):
    """Load and validate unique area codes from a GeoJSON."""

    with path.open("r", encoding="utf-8") as file:
        collection = json.load(file)

    if collection.get("type") != "FeatureCollection":
        raise ValueError(f"Invalid FeatureCollection: {path}")

    codes = set()

    pattern = (
        r"9[0-9]"
        if is_prefix
        else r"9[0-9]{1,2}"
    )

    for feature in collection["features"]:
        area_code = feature["properties"].get("area_code")

        if (
            not isinstance(area_code, str)
            or not re.fullmatch(pattern, area_code)
        ):
            raise ValueError(f"Invalid area code: {area_code}")

        if area_code in codes:
            raise ValueError(f"Duplicate area code: {area_code}")

        codes.add(area_code)

    if not codes:
        raise ValueError(f"No area codes found: {path}")

    return sorted(codes)


def build_question_array(name, codes, displays=None):
    """Generate a TypeScript array of area code quiz questions."""

    displays = displays or {}

    lines = [
        f"export const {name}: FeatureQuizQuestion[] = [",
    ]

    for code in codes:
        answer = json.dumps(code, ensure_ascii=False)

        display = displays.get(code, code)

        if display != code:
            display_value = json.dumps(
                display,
                ensure_ascii=False,
            )

            lines.append(
                f"  {{ answer: {answer}, display: {display_value} }},"
            )
        else:
            lines.append(
                f"  {{ answer: {answer} }},"
            )

    lines.append("];")

    return "\n".join(lines)


def main():
    print("Generating Spain area code quiz data...")

    prefixes = load_area_codes(
        GEOJSON_DIR / "area-code-prefixes.geojson",
        is_prefix=True,
    )

    area_codes = load_area_codes(
        GEOJSON_DIR / "area-codes.geojson",
    )

    expected_prefixes = {
        code[:2]
        for code in area_codes
    }

    if set(prefixes) != expected_prefixes:
        raise ValueError(
            "Area code prefixes do not match full area codes"
        )

    sections = [
        (
            "/**\n"
            " * Geographic telephone area code quiz questions for Spain.\n"
            " *\n"
            " * Generated from the processed area code prefix and\n"
            " * full area code GeoJSONs.\n"
            " *\n"
            " * Do not edit manually.\n"
            " */"
        ),
        'import type { FeatureQuizQuestion } from "@/types/quiz";',
        build_question_array(
            "SPAIN_AREA_CODE_PREFIX_QUESTIONS",
            prefixes,
            displays={
                prefix: f"{prefix}-"
                for prefix in prefixes
            },
        ),
        build_question_array(
            "SPAIN_AREA_CODE_QUESTIONS",
            area_codes,
        ),
    ]

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.write_text(
        "\n\n".join(sections) + "\n",
        encoding="utf-8",
    )

    print(f"  Area code prefixes: {len(prefixes):,} questions")
    print(f"  Full area codes: {len(area_codes):,} questions")
    print(f"  Total questions: {len(prefixes) + len(area_codes):,}")

    print("\nGeneration complete.")
    print(f"  Output: {OUTPUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()