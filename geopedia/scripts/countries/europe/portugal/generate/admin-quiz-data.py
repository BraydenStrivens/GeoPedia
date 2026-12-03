
"""
Generate administrative quiz question data for Portugal.

Reads the processed administrative GeoJSON datasets and
generates a single TypeScript file containing question arrays
for districts and autonomous regions, municipalities,
and civil parishes.

Questions are sorted alphabetically by display name.
Administrative codes are used as stable answer IDs.

Input:
    public/data/countries/portugal/geojson/districts-regions.geojson
    public/data/countries/portugal/geojson/municipalities.geojson
    public/data/countries/portugal/geojson/civil-parishes.geojson

Output:
    src/quiz/quizzes/countries/europe/portugal/data/admin.ts

Usage:
    python scripts/countries/europe/portugal/generate/admin-quiz-data.py
"""

import json
from collections import Counter
from pathlib import Path

import ijson


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_DIR = (
    ROOT / "public/data/countries/portugal/geojson"
)

OUTPUT_PATH = (
    ROOT
    / "src/quiz/quizzes/countries/europe/portugal/data/admin.ts"
)

DATASETS = [
    {
        "filename": "districts-regions.geojson",
        "constant": "PORTUGAL_DISTRICT_REGION_QUESTIONS",
        "description": "Districts and autonomous regions",
        "expected_count": 20,
    },
    {
        "filename": "municipalities.geojson",
        "constant": "PORTUGAL_MUNICIPALITY_QUESTIONS",
        "description": "Municipalities",
        "expected_count": 308,
    },
    {
        "filename": "civil-parishes.geojson",
        "constant": "PORTUGAL_CIVIL_PARISH_QUESTIONS",
        "description": "Civil parishes",
        "expected_count": 3092,
    },
]


def read_questions(path):
    """Extract quiz questions from a processed GeoJSON file."""

    questions = []
    feature_ids = set()

    with path.open("rb") as file:
        for props in ijson.items(
            file,
            "features.item.properties",
            use_float=True,
        ):
            admin_id = props["admin_id"]
            name = props["name"]

            if (
                not isinstance(admin_id, str)
                or not admin_id.strip()
            ):
                raise ValueError(
                    f"Invalid administrative ID in {path.name}: "
                    f"{admin_id!r}"
                )

            if (
                not isinstance(name, str)
                or not name.strip()
            ):
                raise ValueError(
                    f"Invalid administrative name in {path.name}: "
                    f"{name!r}"
                )

            if admin_id in feature_ids:
                raise ValueError(
                    f"Duplicate feature ID in {path.name}: "
                    f"{admin_id}"
                )

            feature_ids.add(admin_id)

            questions.append({
                "answer": admin_id,
                "display": name,
            })

    questions.sort(
        key=lambda question: (
            question["display"].casefold(),
            question["answer"],
        )
    )

    return questions, feature_ids


def validate_questions(
    questions,
    feature_ids,
    expected_count,
    filename,
):
    """Validate generated questions against their source dataset."""

    if len(questions) != expected_count:
        raise ValueError(
            f"{filename}: Expected {expected_count} questions, "
            f"found {len(questions)}"
        )

    answer_counts = Counter(
        question["answer"]
        for question in questions
    )

    duplicate_answers = {
        answer: count
        for answer, count in answer_counts.items()
        if count > 1
    }

    if duplicate_answers:
        raise ValueError(
            f"{filename}: Duplicate answers: "
            f"{duplicate_answers}"
        )

    display_counts = Counter(
        question["display"].casefold()
        for question in questions
    )

    duplicate_displays = {
        display: count
        for display, count in display_counts.items()
        if count > 1
    }

    if duplicate_displays:
        raise ValueError(
            f"{filename}: Duplicate display names: "
            f"{duplicate_displays}"
        )

    answer_ids = set(answer_counts)

    if answer_ids != feature_ids:
        raise ValueError(
            f"{filename}: Answer ID mismatch.\n"
            f"Missing: {sorted(feature_ids - answer_ids)}\n"
            f"Unexpected: {sorted(answer_ids - feature_ids)}"
        )

    print("  Validation passed.")


def format_question(question):
    """Format a quiz question as a TypeScript object."""

    answer = json.dumps(
        question["answer"],
        ensure_ascii=False,
    )

    display = json.dumps(
        question["display"],
        ensure_ascii=False,
    )

    return (
        f"  {{ answer: {answer}, "
        f"display: {display} }},"
    )


def write_typescript(datasets):
    """Write all administrative question arrays to one file."""

    lines = [
        "/**",
        " * Administrative quiz questions for Portugal.",
        " *",
        " * Includes districts and autonomous regions,",
        " * municipalities, and civil parishes.",
        " *",
        " * Generated by:",
        " * scripts/countries/europe/portugal/generate/admin-quiz-data.py",
        " *",
        " * Do not edit manually.",
        " */",
        "",
        'import type { FeatureQuizQuestion } from "@/types/quiz";',
        "",
    ]

    for dataset, questions in datasets:
        constant = dataset["constant"]
        description = dataset["description"]

        lines.extend([
            "/**",
            f" * {description} ({len(questions)} questions).",
            " */",
            f"export const {constant}: FeatureQuizQuestion[] = [",
        ])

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

    OUTPUT_PATH.write_text(
        "\n".join(lines),
        encoding="utf-8",
    )


def main():
    print("========== GENERATING PORTUGAL ADMIN QUIZ DATA ==========")

    generated_datasets = []

    for dataset in DATASETS:
        filename = dataset["filename"]
        path = GEOJSON_DIR / filename

        print(f"\n========== {filename} ==========")

        questions, feature_ids = read_questions(path)

        print(f"  Features: {len(feature_ids)}")
        print(f"  Questions: {len(questions)}")

        validate_questions(
            questions,
            feature_ids,
            dataset["expected_count"],
            filename,
        )

        generated_datasets.append(
            (dataset, questions)
        )

    # Keep exported arrays ordered by question count.
    generated_datasets.sort(
        key=lambda item: len(item[1])
    )

    write_typescript(generated_datasets)

    print("\n========== OUTPUT SUMMARY ==========")

    for dataset, questions in generated_datasets:
        print(
            f"  {dataset['constant']}: "
            f"{len(questions)} questions"
        )

    total_questions = sum(
        len(questions)
        for _, questions in generated_datasets
    )

    print(f"\n  Total questions: {total_questions}")
    print(
        f"  Output size: "
        f"{OUTPUT_PATH.stat().st_size / 1000:.2f} KB"
    )

    print(f"  Output: {OUTPUT_PATH.relative_to(ROOT)}")

    print("\nGeneration complete.")


if __name__ == "__main__":
    main()
