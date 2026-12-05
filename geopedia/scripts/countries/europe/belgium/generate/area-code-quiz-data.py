"""
Generate telephone area code quiz questions for Belgium.

Generates questions for:
    - One-digit area code prefixes.
    - Full geographic area codes.

The national trunk prefix (0) is preserved in all answers.
Incomplete prefixes receive a trailing hyphen in their display
values, while standalone area codes remain unchanged.

Inputs:
    public/data/countries/belgium/geojson/area-code-prefixes.geojson
    public/data/countries/belgium/geojson/area-codes.geojson

Output:
    src/quiz/quizzes/countries/europe/belgium/data/areaCodes.ts

Usage:
    python scripts/countries/europe/belgium/generate/area-code-quiz-data.py
"""

from collections import Counter
from pathlib import Path
import json
import re


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_DIR = (
    ROOT / "public/data/countries/belgium/geojson"
)

OUTPUT_PATH = (
    ROOT
    / "src/quiz/quizzes/countries/europe/belgium/data/areaCodes.ts"
)

EXPECTED_AREA_CODE_COUNT = 40

EXPECTED_PREFIX_COUNT = 9

EXPECTED_STANDALONE_CODES = {
    "02",
    "03",
    "04",
    "09",
}

EXPECTED_PREFIX_COUNTS = {
    "01": 8,
    "02": 1,
    "03": 1,
    "04": 1,
    "05": 10,
    "06": 8,
    "07": 1,
    "08": 9,
    "09": 1,
}


def load_features(filename):
    """Load features from a processed GeoJSON dataset."""

    path = GEOJSON_DIR / filename

    with path.open("r", encoding="utf-8") as file:
        collection = json.load(file)

    if collection.get("type") != "FeatureCollection":
        raise ValueError(
            f"Invalid FeatureCollection: {filename}"
        )

    return collection["features"]


def extract_area_code(feature):
    """Extract and validate an area code identifier."""

    properties = feature["properties"]

    area_code = properties.get("area_code")

    if not isinstance(area_code, str):
        raise ValueError(
            f"Invalid area code: {area_code!r}"
        )

    if not re.fullmatch(r"0[1-9][0-9]?", area_code):
        raise ValueError(
            f"Invalid area code format: {area_code}"
        )

    if feature.get("id") != area_code:
        raise ValueError(
            f"Feature ID mismatch: {area_code}"
        )

    return area_code


def validate_unique_codes(codes, expected_count, label):
    """Validate code counts and uniqueness."""

    if len(codes) != expected_count:
        raise ValueError(
            f"{label}: expected {expected_count} codes, "
            f"got {len(codes)}"
        )

    duplicates = {
        code: count
        for code, count in Counter(codes).items()
        if count > 1
    }

    if duplicates:
        raise ValueError(
            f"Duplicate codes in {label}: {duplicates}"
        )


def load_area_codes():
    """Load and validate all full area codes."""

    features = load_features("area-codes.geojson")

    area_codes = []

    prefix_counts = Counter()

    for feature in features:
        area_code = extract_area_code(feature)

        prefix = feature["properties"].get("prefix")

        if prefix != area_code[:2]:
            raise ValueError(
                f"Invalid prefix for {area_code}: {prefix}"
            )

        area_codes.append(area_code)

        prefix_counts[prefix] += 1

    validate_unique_codes(
        area_codes,
        EXPECTED_AREA_CODE_COUNT,
        "Full area codes",
    )

    if dict(prefix_counts) != EXPECTED_PREFIX_COUNTS:
        raise ValueError(
            f"Unexpected prefix counts: {dict(prefix_counts)}"
        )

    standalone_codes = {
        code
        for code in area_codes
        if len(code) == 2
    }

    if standalone_codes != EXPECTED_STANDALONE_CODES:
        raise ValueError(
            f"Unexpected standalone codes: {standalone_codes}"
        )

    return sorted(area_codes)


def load_prefixes(area_codes):
    """Load prefixes and validate their correspondence to full codes."""

    features = load_features(
        "area-code-prefixes.geojson"
    )

    prefixes = [
        extract_area_code(feature)
        for feature in features
    ]

    validate_unique_codes(
        prefixes,
        EXPECTED_PREFIX_COUNT,
        "Area code prefixes",
    )

    expected_prefixes = {
        code[:2]
        for code in area_codes
    }

    if set(prefixes) != expected_prefixes:
        raise ValueError(
            "Prefix dataset does not match full area codes"
        )

    return sorted(prefixes)


def generate_prefix_questions(prefixes, area_codes):
    """Generate prefix questions with appropriate display values."""

    full_codes = set(area_codes)

    questions = []

    for prefix in prefixes:
        question = {
            "answer": prefix,
        }

        if prefix not in full_codes:
            question["display"] = f"{prefix}-"

        questions.append(question)

    return questions


def generate_area_code_questions(area_codes):
    """Generate full area code questions."""

    return [
        {"answer": area_code}
        for area_code in area_codes
    ]


def format_question(question):
    """Format a question as a TypeScript object literal."""

    fields = [
        f"{key}: {json.dumps(value, ensure_ascii=False)}"
        for key, value in question.items()
    ]

    return "  { " + ", ".join(fields) + " },"


def write_typescript(prefix_questions, area_code_questions):
    """Write both question arrays to areaCodes.ts."""

    lines = [
        "/**",
        " * Telephone area code quiz questions for Belgium.",
        " *",
        " * Includes one-digit prefixes and full geographic area codes.",
        " * The national trunk prefix (0) is preserved.",
        " * Generated by generate/area-code-quiz-data.py.",
        " */",
        "",
        'import type { FeatureQuizQuestion } from "@/types/quiz";',
        "",
    ]

    datasets = [
        (
            "BELGIUM_AREA_CODE_PREFIX_QUESTIONS",
            prefix_questions,
        ),
        (
            "BELGIUM_AREA_CODE_QUESTIONS",
            area_code_questions,
        ),
    ]

    for export_name, questions in datasets:
        lines.append(
            f"export const {export_name}: "
            f"FeatureQuizQuestion[] = ["
        )

        for question in questions:
            lines.append(format_question(question))

        lines.extend([
            "];",
            "",
        ])

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path = OUTPUT_PATH.with_suffix(".ts.tmp")

    temporary_path.write_text(
        "\n".join(lines),
        encoding="utf-8",
    )

    temporary_path.replace(OUTPUT_PATH)


def main():
    print("BELGIUM AREA CODE QUIZ DATA GENERATION")

    area_codes = load_area_codes()

    prefixes = load_prefixes(area_codes)

    prefix_questions = generate_prefix_questions(
        prefixes,
        area_codes,
    )

    area_code_questions = generate_area_code_questions(
        area_codes
    )

    write_typescript(
        prefix_questions,
        area_code_questions,
    )

    print("\nPREFIX QUESTIONS")
    print("-" * 65)

    for question in prefix_questions:
        print(
            f"  {question['answer']} -> "
            f"{question.get('display', question['answer'])}"
        )

    print("\nFINAL SUMMARY")
    print("-" * 65)

    print(
        f"  Prefix questions: "
        f"{len(prefix_questions)}"
    )

    print(
        f"  Full area code questions: "
        f"{len(area_code_questions)}"
    )

    print(
        f"  Total questions: "
        f"{len(prefix_questions) + len(area_code_questions)}"
    )

    print(
        f"  File size: "
        f"{OUTPUT_PATH.stat().st_size / 1_000:.2f} KB"
    )

    print(f"  Output: {OUTPUT_PATH.relative_to(ROOT)}")

    print("  All validations passed.")


if __name__ == "__main__":
    main()