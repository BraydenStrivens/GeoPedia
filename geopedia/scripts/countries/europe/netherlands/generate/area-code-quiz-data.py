"""
Generate telephone area code quiz questions for the Netherlands.

Generates three question arrays:
    - One-digit geographic area code prefixes.
    - Two-digit geographic area codes and prefixes.
    - Complete geographic area codes.

Incomplete prefixes are displayed with a trailing hyphen.
Complete area codes are displayed without a trailing hyphen.

Inputs:
    public/data/countries/netherlands/geojson/area-code-prefixes-1-digit.geojson
    public/data/countries/netherlands/geojson/area-code-prefixes-2-digit.geojson
    public/data/countries/netherlands/geojson/area-codes.geojson

Output:
    src/quiz/quizzes/countries/europe/netherlands/data/areaCodes.ts

Usage:
    python scripts/countries/europe/netherlands/generate/area-code-quiz-data.py
"""

from collections import Counter
from pathlib import Path
import json
import re

import ijson


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_DIR = (
    ROOT / "public/data/countries/netherlands/geojson"
)

OUTPUT_PATH = (
    ROOT
    / "src/quiz/quizzes/countries/europe/netherlands/data/areaCodes.ts"
)

EXPECTED_PREFIX_1_CODES = {
    "01",
    "02",
    "03",
    "04",
    "05",
    "07",
}

EXPECTED_PREFIX_2_COUNT = 50

EXPECTED_FULL_CODE_COUNT = 141

EXPECTED_FULL_CODE_LENGTH_COUNTS = {
    3: 30,
    4: 111,
}

EXPECTED_INCOMPLETE_PREFIX_2_COUNT = 20


# ---------------------------------------------------------------------
# Dataset loading
# ---------------------------------------------------------------------

def load_codes(filename, expected_count, pattern):
    """Load and validate area codes from a processed GeoJSON dataset."""

    path = GEOJSON_DIR / filename

    codes = []

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            properties = feature.get("properties") or {}

            code = properties.get("area_code")

            if (
                not isinstance(code, str)
                or not re.fullmatch(pattern, code)
            ):
                raise ValueError(
                    f"Invalid area code in {filename}: "
                    f"{code!r}"
                )

            if feature.get("id") != code:
                raise ValueError(
                    f"Feature ID mismatch in {filename}: "
                    f"{code}"
                )

            codes.append(code)

    if len(codes) != expected_count:
        raise ValueError(
            f"{filename}: expected {expected_count} codes, "
            f"got {len(codes)}"
        )

    duplicates = {
        code: count
        for code, count in Counter(codes).items()
        if count > 1
    }

    if duplicates:
        raise ValueError(
            f"Duplicate area codes in {filename}: "
            f"{duplicates}"
        )

    return sorted(codes)


# ---------------------------------------------------------------------
# Dataset validation
# ---------------------------------------------------------------------

def validate_code_relationships(
    prefixes_1,
    prefixes_2,
    full_codes,
):
    """Validate prefix relationships across all three datasets."""

    prefix_1_set = set(prefixes_1)

    prefix_2_set = set(prefixes_2)

    full_code_set = set(full_codes)

    if prefix_1_set != EXPECTED_PREFIX_1_CODES:
        raise ValueError(
            f"Unexpected one-digit prefix set: "
            f"{prefix_1_set}"
        )

    derived_prefixes_1 = {
        code[:2]
        for code in full_codes
    }

    derived_prefixes_2 = {
        code[:3]
        for code in full_codes
    }

    if prefix_1_set != derived_prefixes_1:
        raise ValueError(
            "One-digit prefixes do not match full area codes"
        )

    if prefix_2_set != derived_prefixes_2:
        raise ValueError(
            "Two-digit prefixes do not match full area codes"
        )

    length_counts = Counter(
        len(code)
        for code in full_codes
    )

    if dict(length_counts) != EXPECTED_FULL_CODE_LENGTH_COUNTS:
        raise ValueError(
            f"Unexpected full area code lengths: "
            f"{length_counts}"
        )

    complete_prefixes_2 = (
        prefix_2_set & full_code_set
    )

    incomplete_prefixes_2 = (
        prefix_2_set - full_code_set
    )

    if len(incomplete_prefixes_2) != EXPECTED_INCOMPLETE_PREFIX_2_COUNT:
        raise ValueError(
            "Unexpected incomplete two-digit prefix count: "
            f"{len(incomplete_prefixes_2)}"
        )

    for code in full_codes:
        if (
            len(code) == 4
            and code[:3] in complete_prefixes_2
        ):
            raise ValueError(
                f"Complete area code also used as prefix: "
                f"{code[:3]}"
            )

    print("\nPREFIX VALIDATION")
    print("-" * 65)

    print("  One-digit prefix relationships: passed")
    print("  Two-digit prefix relationships: passed")
    print("  Full area code lengths: passed")

    print(
        f"  Complete two-digit area codes: "
        f"{len(complete_prefixes_2)}"
    )

    print(
        f"  Incomplete two-digit prefixes: "
        f"{len(incomplete_prefixes_2)}"
    )

    return incomplete_prefixes_2


# ---------------------------------------------------------------------
# Question generation
# ---------------------------------------------------------------------

def generate_questions(codes, incomplete_codes=None):
    """Generate questions with trailing hyphens for incomplete codes."""

    if incomplete_codes is None:
        incomplete_codes = set()

    questions = []

    for code in sorted(codes):
        question = {
            "answer": code,
        }

        if code in incomplete_codes:
            question["display"] = f"{code}-"

        questions.append(question)

    return questions


def validate_questions(questions, expected_count, label):
    """Validate question counts, uniqueness, and display values."""

    if len(questions) != expected_count:
        raise ValueError(
            f"{label}: expected {expected_count} questions, "
            f"got {len(questions)}"
        )

    answers = [
        question["answer"]
        for question in questions
    ]

    if len(set(answers)) != len(answers):
        raise ValueError(
            f"Duplicate answers in {label}"
        )

    displays = [
        question.get(
            "display",
            question["answer"],
        )
        for question in questions
    ]

    if len(set(displays)) != len(displays):
        raise ValueError(
            f"Duplicate display values in {label}"
        )

    for question in questions:
        if "display" not in question:
            continue

        if question["display"] != f"{question['answer']}-":
            raise ValueError(
                f"Invalid display value in {label}: "
                f"{question}"
            )


# ---------------------------------------------------------------------
# TypeScript generation
# ---------------------------------------------------------------------

def format_question(question):
    """Format a question as a TypeScript object literal."""

    fields = [
        f"{key}: {json.dumps(value, ensure_ascii=False)}"
        for key, value in question.items()
    ]

    return "  { " + ", ".join(fields) + " },"


def write_typescript(datasets):
    """Write all area code question arrays to areaCodes.ts."""

    lines = [
        "/**",
        " * Geographic telephone area code quiz questions",
        " * for the Netherlands.",
        " *",
        " * Incomplete prefixes are displayed with a trailing hyphen.",
        " * Complete area codes are displayed without a trailing hyphen.",
        " * Generated by generate/area-code-quiz-data.py.",
        " */",
        "",
        'import type { FeatureQuizQuestion } from "@/types/quiz";',
        "",
    ]

    for export_name, questions in datasets:
        lines.append(
            f"export const {export_name}: "
            f"FeatureQuizQuestion[] = ["
        )

        for question in questions:
            lines.append(
                format_question(question)
            )

        lines.extend([
            "];",
            "",
        ])

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path = OUTPUT_PATH.with_suffix(
        ".ts.tmp"
    )

    temporary_path.write_text(
        "\n".join(lines),
        encoding="utf-8",
    )

    temporary_path.replace(OUTPUT_PATH)


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main():
    print("NETHERLANDS AREA CODE QUIZ DATA GENERATION")

    prefixes_1 = load_codes(
        "area-code-prefixes-1-digit.geojson",
        len(EXPECTED_PREFIX_1_CODES),
        r"0[1-57]",
    )

    prefixes_2 = load_codes(
        "area-code-prefixes-2-digit.geojson",
        EXPECTED_PREFIX_2_COUNT,
        r"0[1-57]\d",
    )

    full_codes = load_codes(
        "area-codes.geojson",
        EXPECTED_FULL_CODE_COUNT,
        r"0[1-57]\d{1,2}",
    )

    incomplete_prefixes_2 = validate_code_relationships(
        prefixes_1,
        prefixes_2,
        full_codes,
    )

    datasets = [
        (
            "NETHERLANDS_AREA_CODE_PREFIX_1_DIGIT_QUESTIONS",
            generate_questions(
                prefixes_1,
                set(prefixes_1),
            ),
            len(EXPECTED_PREFIX_1_CODES),
        ),
        (
            "NETHERLANDS_AREA_CODE_PREFIX_2_DIGIT_QUESTIONS",
            generate_questions(
                prefixes_2,
                incomplete_prefixes_2,
            ),
            EXPECTED_PREFIX_2_COUNT,
        ),
        (
            "NETHERLANDS_AREA_CODE_QUESTIONS",
            generate_questions(full_codes),
            EXPECTED_FULL_CODE_COUNT,
        ),
    ]

    output_datasets = []

    total_questions = 0

    print("\nQUESTION ARRAYS")
    print("-" * 65)

    for export_name, questions, expected_count in datasets:
        validate_questions(
            questions,
            expected_count,
            export_name,
        )

        output_datasets.append(
            (export_name, questions)
        )

        total_questions += len(questions)

        print(
            f"  {export_name}: "
            f"{len(questions)} questions"
        )

    write_typescript(output_datasets)

    print("\nFINAL SUMMARY")
    print("-" * 65)

    print(f"  Total arrays: {len(output_datasets)}")

    print(f"  Total questions: {total_questions:,}")

    print(
        f"  File size: "
        f"{OUTPUT_PATH.stat().st_size / 1_000:.2f} KB"
    )

    print(
        f"  Output: "
        f"{OUTPUT_PATH.relative_to(ROOT)}"
    )

    print("  All validations passed.")


if __name__ == "__main__":
    main()