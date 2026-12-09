"""
Generate administrative quiz question data for the United Kingdom.

Uses processed administrative GeoJSON datasets to generate four
TypeScript question arrays containing official ONS identifiers
and administrative display names.

Preserves bilingual Welsh names and disambiguated ward names.

Questions are sorted alphabetically by display name.

Inputs:
    public/data/countries/united-kingdom/geojson/
        constituent-countries.geojson
        counties-unitary-authorities.geojson
        local-authority-districts.geojson
        wards.geojson

Output:
    src/quiz/quizzes/countries/europe/united-kingdom/data/admin.ts

Usage:
    python scripts/countries/europe/united-kingdom/generate/admin-quiz-data.py
"""

from collections import Counter
from pathlib import Path
import json

import ijson


ROOT = Path(__file__).resolve().parents[5]

INPUT_DIR = (
    ROOT / "public/data/countries/united-kingdom/geojson"
)

OUTPUT_PATH = (
    ROOT
    / "src/quiz/quizzes/countries/europe/united-kingdom/data/admin.ts"
)

DATASETS = [
    {
        "filename": "constituent-countries.geojson",
        "export_name": "UNITED_KINGDOM_COUNTRY_QUESTIONS",
        "expected_count": 4,
        "expected_distribution": {
            "E": 1,
            "N": 1,
            "S": 1,
            "W": 1,
        },
    },
    {
        "filename": "counties-unitary-authorities.geojson",
        "export_name": (
            "UNITED_KINGDOM_COUNTY_UNITARY_AUTHORITY_QUESTIONS"
        ),
        "expected_count": 218,
        "expected_distribution": {
            "E": 153,
            "N": 11,
            "S": 32,
            "W": 22,
        },
    },
    {
        "filename": "local-authority-districts.geojson",
        "export_name": "UNITED_KINGDOM_DISTRICT_QUESTIONS",
        "expected_count": 361,
        "expected_distribution": {
            "E": 296,
            "N": 11,
            "S": 32,
            "W": 22,
        },
    },
    {
        "filename": "wards.geojson",
        "export_name": "UNITED_KINGDOM_WARD_QUESTIONS",
        "expected_count": 8413,
        "expected_distribution": {
            "E": 6834,
            "N": 462,
            "S": 355,
            "W": 762,
        },
    },
]


# ---------------------------------------------------------------------
# Question generation
# ---------------------------------------------------------------------

def generate_questions(dataset):
    """Generate and validate questions from a processed dataset."""

    path = INPUT_DIR / dataset["filename"]

    questions = []

    answers = set()

    display_names = set()

    distribution = Counter()

    bilingual_count = 0

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            properties = feature.get("properties") or {}

            admin_id = properties.get("admin_id")

            name = properties.get("name")

            if (
                not isinstance(admin_id, str)
                or len(admin_id) != 9
                or admin_id[0] not in {"E", "N", "S", "W"}
                or not admin_id[1:].isdigit()
            ):
                raise ValueError(
                    f"{path.name}: invalid administrative ID "
                    f"{admin_id!r}"
                )

            if (
                not isinstance(name, str)
                or not name.strip()
                or name != name.strip()
            ):
                raise ValueError(
                    f"{path.name}: invalid display name "
                    f"for {admin_id}: {name!r}"
                )

            if feature.get("id") != admin_id:
                raise ValueError(
                    f"{path.name}: top-level ID mismatch "
                    f"for {admin_id}"
                )

            if admin_id in answers:
                raise ValueError(
                    f"{path.name}: duplicate answer "
                    f"{admin_id}"
                )

            if name.casefold() in display_names:
                raise ValueError(
                    f"{path.name}: duplicate display name "
                    f"{name!r}"
                )

            answers.add(admin_id)

            display_names.add(name.casefold())

            distribution[admin_id[0]] += 1

            if admin_id.startswith("W") and " / " in name:
                bilingual_count += 1

            question = {
                "answer": admin_id,
            }

            if name != admin_id:
                question["display"] = name

            questions.append(question)

    expected_count = dataset["expected_count"]

    if len(questions) != expected_count:
        raise ValueError(
            f"{path.name}: expected {expected_count:,} questions, "
            f"found {len(questions):,}"
        )

    if distribution != dataset["expected_distribution"]:
        raise ValueError(
            f"{path.name}: unexpected country distribution "
            f"{dict(distribution)}"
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

    print(f"\n{dataset['filename']}")

    print(f"  Questions: {len(questions):,}")

    print(f"  Unique answers: {len(answers):,}")

    print(f"  Unique display names: {len(display_names):,}")

    print(f"  Welsh divisions: {distribution['W']:,}")

    print(
        f"  Welsh display names containing bilingual text: "
        f"{bilingual_count:,}"
    )

    print("  Country distribution: passed")

    print("  Identifier validation: passed")

    return questions


# ---------------------------------------------------------------------
# TypeScript serialization
# ---------------------------------------------------------------------

def ts_string(value):
    """Serialize a string safely for TypeScript."""

    return json.dumps(
        value,
        ensure_ascii=False,
    )


def serialize_question(question):
    """Serialize a question as a TypeScript object."""

    properties = [
        f"answer: {ts_string(question['answer'])}"
    ]

    if "display" in question:
        properties.append(
            f"display: {ts_string(question['display'])}"
        )

    return "  { " + ", ".join(properties) + " },"


def serialize_array(export_name, questions):
    """Serialize an exported TypeScript question array."""

    lines = [
        f"export const {export_name}: FeatureQuizQuestion[] = ["
    ]

    lines.extend(
        serialize_question(question)
        for question in questions
    )

    lines.append("];")

    return "\n".join(lines)


# ---------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------

def write_output(arrays):
    """Write all generated question arrays to admin.ts."""

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    sections = [
        (
            "/**\n"
            " * Administrative quiz question data for the United Kingdom.\n"
            " *\n"
            " * Generated from processed ONS administrative boundaries.\n"
            " * Countries, counties and unitary authorities, and local\n"
            " * authority districts use December 2025 boundaries.\n"
            " * Wards use December 2026 boundaries.\n"
            " *\n"
            " * Welsh names are displayed bilingually when they differ\n"
            " * from their English equivalents.\n"
            " *\n"
            " * This file is generated automatically. Do not edit manually.\n"
            " */"
        ),
        'import type { FeatureQuizQuestion } from "@/types/quiz";',
    ]

    for export_name, questions in arrays:
        sections.append(
            serialize_array(
                export_name,
                questions,
            )
        )

    content = "\n\n".join(sections) + "\n"

    temporary_path = OUTPUT_PATH.with_suffix(
        ".ts.tmp"
    )

    try:
        temporary_path.write_text(
            content,
            encoding="utf-8",
        )

        temporary_path.replace(
            OUTPUT_PATH
        )

    finally:
        if temporary_path.exists():
            temporary_path.unlink()


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main():
    print("UNITED KINGDOM ADMINISTRATIVE QUIZ DATA GENERATION")

    print("\nDATASET VALIDATION")
    print("-" * 65)

    arrays = []

    for dataset in DATASETS:
        questions = generate_questions(
            dataset
        )

        arrays.append((
            dataset["export_name"],
            questions,
        ))

    total_questions = sum(
        len(questions)
        for _, questions in arrays
    )

    if total_questions != 8996:
        raise ValueError(
            f"Expected 8,996 total questions, "
            f"found {total_questions:,}"
        )

    write_output(arrays)

    print("\nQUESTION ARRAYS")
    print("-" * 65)

    for export_name, questions in arrays:
        print(
            f"  {export_name}: "
            f"{len(questions):,} questions"
        )

    print("\n" + "=" * 65)
    print("FINAL SUMMARY")
    print("=" * 65)

    print(f"  Total arrays: {len(arrays):,}")

    print(f"  Total questions: {total_questions:,}")

    print(
        f"  File size: "
        f"{OUTPUT_PATH.stat().st_size / 1000:.2f} KB"
    )

    print(
        f"  Output: "
        f"{OUTPUT_PATH.relative_to(ROOT)}"
    )

    print("  All validations passed.")


if __name__ == "__main__":
    main()