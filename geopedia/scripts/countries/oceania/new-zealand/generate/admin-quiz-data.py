
"""
Generate administrative quiz question data for New Zealand.

Reads processed administrative GeoJSON files and generates
TypeScript question arrays for:

    - Regions
    - Territorial Authorities and Local Boards
    - Wards

Question answers use stable administrative IDs, while display
values use the cleaned and disambiguated administrative names.

Question arrays are ordered by question count, and questions
within each array are sorted alphabetically by display name.

Input:
    public/data/countries/new-zealand/geojson/regions.geojson
    public/data/countries/new-zealand/geojson/territorial-authorities.geojson
    public/data/countries/new-zealand/geojson/wards.geojson

Output:
    src/quiz/quizzes/countries/oceania/new-zealand/data/admin.ts

Usage:
    python scripts/countries/oceania/new-zealand/generate/admin-quiz-data.py
"""

import json
from collections import Counter
from pathlib import Path

import ijson


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_DIR = (
    ROOT
    / "public/data/countries/new-zealand/geojson"
)

OUTPUT_PATH = (
    ROOT
    / "src/quiz/quizzes/countries/oceania/new-zealand"
    / "data/admin.ts"
)

DATASETS = [
    {
        "filename": "regions.geojson",
        "constant": "NEW_ZEALAND_REGION_QUESTIONS",
        "label": "Regions",
        "expected_count": 17,
    },
    {
        "filename": "territorial-authorities.geojson",
        "constant": "NEW_ZEALAND_TERRITORIAL_AUTHORITY_QUESTIONS",
        "label": "Territorial Authorities and Local Boards",
        "expected_count": 87,
    },
    {
        "filename": "wards.geojson",
        "constant": "NEW_ZEALAND_WARD_QUESTIONS",
        "label": "Wards",
        "expected_count": 232,
    },
]


def read_properties(path):
    """Read feature properties without loading geometries."""

    properties = []

    with path.open("rb") as file:
        for props in ijson.items(
            file,
            "features.item.properties",
            use_float=True,
        ):
            properties.append(props)

    return properties


def generate_questions(properties):
    """Generate alphabetically sorted quiz questions."""

    questions = []

    for props in properties:
        admin_id = props.get("admin_id")
        name = props.get("name")

        if not isinstance(admin_id, str) or not admin_id.strip():
            raise ValueError(
                f"Missing or invalid administrative ID: {props}"
            )

        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                f"Missing or invalid administrative name: {props}"
            )

        questions.append({
            "answer": admin_id,
            "display": name,
        })

    questions.sort(
        key=lambda question: question["display"].casefold()
    )

    return questions


def validate_questions(
    questions,
    properties,
    expected_count,
    label,
):
    """Validate question counts, answers, and display names."""

    if len(questions) != expected_count:
        raise ValueError(
            f"{label}: Expected {expected_count} questions, "
            f"found {len(questions)}"
        )

    answer_counts = Counter(
        question["answer"]
        for question in questions
    )

    display_counts = Counter(
        question["display"]
        for question in questions
    )

    duplicate_answers = {
        answer: count
        for answer, count in answer_counts.items()
        if count > 1
    }

    duplicate_displays = {
        display: count
        for display, count in display_counts.items()
        if count > 1
    }

    if duplicate_answers:
        raise ValueError(
            f"{label}: Duplicate answers: "
            f"{duplicate_answers}"
        )

    if duplicate_displays:
        raise ValueError(
            f"{label}: Duplicate display names: "
            f"{duplicate_displays}"
        )

    expected_answers = {
        props["admin_id"]
        for props in properties
    }

    actual_answers = set(answer_counts)

    if expected_answers != actual_answers:
        missing = expected_answers - actual_answers
        unexpected = actual_answers - expected_answers

        raise ValueError(
            f"{label}: Answer set mismatch.\n"
            f"Missing: {sorted(missing)}\n"
            f"Unexpected: {sorted(unexpected)}"
        )

    print(f"  Questions: {len(questions)}")
    print(f"  Unique answers: {len(answer_counts)}")
    print(f"  Unique display names: {len(display_counts)}")
    print("  Validation passed.")


def format_question(question):
    """Format a question as a TypeScript object."""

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


def format_array(constant, label, questions):
    """Format a documented TypeScript question array."""

    lines = [
        "/**",
        f" * {label} quiz questions.",
        f" * Contains {len(questions)} questions.",
        " */",
        (
            f"export const {constant}: "
            f"FeatureQuizQuestion[] = ["
        ),
    ]

    for question in questions:
        lines.append(format_question(question))

    lines.append("];")

    return "\n".join(lines)


def write_typescript(datasets):
    """Write all administrative question arrays."""

    sections = [
        (
            "/**\n"
            " * Administrative quiz question data for New Zealand.\n"
            " *\n"
            " * Generated from processed administrative GeoJSON files.\n"
            " * Contains questions for regions, territorial authorities,\n"
            " * local boards, and wards.\n"
            " *\n"
            " * This file is automatically generated by:\n"
            " * scripts/countries/oceania/new-zealand/"
            "generate/admin-quiz-data.py\n"
            " *\n"
            " * Do not edit manually.\n"
            " */"
        ),
        'import type { FeatureQuizQuestion } from "@/types/quiz";',
    ]

    for dataset in datasets:
        sections.append(
            format_array(
                dataset["constant"],
                dataset["label"],
                dataset["questions"],
            )
        )

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.write_text(
        "\n\n".join(sections) + "\n",
        encoding="utf-8",
    )


def main():
    generated_datasets = []

    print("\n========== GENERATING QUIZ DATA ==========")

    for dataset in DATASETS:
        label = dataset["label"]
        path = GEOJSON_DIR / dataset["filename"]

        print(f"\n{label}:")
        print(f"  Input: {path.name}")

        properties = read_properties(path)

        questions = generate_questions(properties)

        validate_questions(
            questions,
            properties,
            dataset["expected_count"],
            label,
        )

        generated_datasets.append({
            **dataset,
            "questions": questions,
        })

    generated_datasets.sort(
        key=lambda dataset: len(dataset["questions"])
    )

    write_typescript(generated_datasets)

    print("\n========== OUTPUT SUMMARY ==========")

    total_questions = 0

    for dataset in generated_datasets:
        count = len(dataset["questions"])
        total_questions += count

        print(f"  {dataset['constant']}: {count}")

    print(f"\n  Total questions: {total_questions}")
    print(f"  Output: {OUTPUT_PATH.relative_to(ROOT)}")
    print(f"  Size: {OUTPUT_PATH.stat().st_size / 1000:.2f} KB")

    print("\nGeneration complete.")


if __name__ == "__main__":
    main()
