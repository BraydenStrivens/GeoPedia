"""
Generate administrative quiz questions for Belgium.

Uses processed administrative identifiers as answers and
local-language administrative names as display values.

Inputs:
    public/data/countries/belgium/geojson/regions.geojson
    public/data/countries/belgium/geojson/provinces.geojson
    public/data/countries/belgium/geojson/arrondissements.geojson
    public/data/countries/belgium/geojson/municipalities.geojson

Output:
    src/quiz/quizzes/countries/europe/belgium/data/admin.ts

Usage:
    python scripts/countries/europe/belgium/generate/admin-quiz-data.py
"""

from collections import Counter
from pathlib import Path
import json

import ijson


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_DIR = ROOT / "public/data/countries/belgium/geojson"

OUTPUT_PATH = (
    ROOT
    / "src/quiz/quizzes/countries/europe/belgium/data/admin.ts"
)

DATASETS = [
    (
        "regions.geojson",
        "BELGIUM_REGION_QUESTIONS",
        3,
    ),
    (
        "provinces.geojson",
        "BELGIUM_PROVINCE_QUESTIONS",
        11,
    ),
    (
        "arrondissements.geojson",
        "BELGIUM_ARRONDISSEMENT_QUESTIONS",
        43,
    ),
    (
        "municipalities.geojson",
        "BELGIUM_MUNICIPALITY_QUESTIONS",
        565,
    ),
]


# ---------------------------------------------------------------------
# Question generation
# ---------------------------------------------------------------------

def generate_questions(filename, expected_count):
    """Generate questions from a processed administrative dataset."""

    path = GEOJSON_DIR / filename

    if not path.exists():
        raise FileNotFoundError(path)

    questions = []

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            properties = feature["properties"]

            admin_id = properties.get("admin_id")

            name = properties.get("name")

            if not isinstance(admin_id, str) or not admin_id.strip():
                raise ValueError(
                    f"Invalid administrative ID in {filename}: "
                    f"{admin_id!r}"
                )

            if not isinstance(name, str) or not name.strip():
                raise ValueError(
                    f"Invalid administrative name in {filename}: "
                    f"{name!r}"
                )

            if feature.get("id") != admin_id:
                raise ValueError(
                    f"Feature ID mismatch in {filename}: "
                    f"{admin_id}"
                )

            question = {
                "answer": admin_id,
            }

            if name != admin_id:
                question["display"] = name

            questions.append(question)

    validate_questions(
        questions,
        filename,
        expected_count,
    )

    questions.sort(
        key=lambda question: (
            question.get(
                "display",
                question["answer"],
            ).casefold(),
            question["answer"],
        )
    )

    return questions


# ---------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------

def validate_questions(
    questions,
    filename,
    expected_count,
):
    """Validate question counts and uniqueness."""

    if len(questions) != expected_count:
        raise ValueError(
            f"{filename}: expected {expected_count} questions, "
            f"got {len(questions)}"
        )

    answers = Counter(
        question["answer"]
        for question in questions
    )

    duplicate_answers = {
        answer: count
        for answer, count in answers.items()
        if count > 1
    }

    if duplicate_answers:
        raise ValueError(
            f"Duplicate answers in {filename}: "
            f"{duplicate_answers}"
        )

    displays = Counter(
        question.get(
            "display",
            question["answer"],
        ).casefold()
        for question in questions
    )

    duplicate_displays = {
        display: count
        for display, count in displays.items()
        if count > 1
    }

    if duplicate_displays:
        raise ValueError(
            f"Duplicate display names in {filename}: "
            f"{duplicate_displays}"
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
    """Write all administrative question arrays to admin.ts."""

    lines = [
        "/**",
        " * Administrative quiz questions for Belgium.",
        " *",
        " * Uses official administrative codes and local-language",
        " * names based on the 2025 administrative boundaries.",
        " * Generated by generate/admin-quiz-data.py.",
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


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main():
    print("BELGIUM ADMINISTRATIVE QUIZ DATA GENERATION")

    datasets = []

    total_questions = 0

    for filename, export_name, expected_count in DATASETS:
        questions = generate_questions(
            filename,
            expected_count,
        )

        datasets.append(
            (export_name, questions)
        )

        total_questions += len(questions)

        print(
            f"  {export_name}: "
            f"{len(questions):,} questions"
        )

    write_typescript(datasets)

    print("\nFINAL SUMMARY")
    print("-" * 65)

    print(f"  Total arrays: {len(datasets)}")
    print(f"  Total questions: {total_questions:,}")

    print(
        f"  File size: "
        f"{OUTPUT_PATH.stat().st_size / 1_000:.2f} KB"
    )

    print(f"  Output: {OUTPUT_PATH.relative_to(ROOT)}")

    print("  All validations passed.")


if __name__ == "__main__":
    main()