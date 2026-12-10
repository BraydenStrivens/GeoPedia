"""
Generate Iceland's administrative quiz question arrays.

Inputs:
    public/data/countries/iceland/geojson/regions.geojson
    public/data/countries/iceland/geojson/municipalities.geojson

Outputs:
    src/quiz/quizzes/countries/europe/iceland/data/admin.ts

Usage:
    python scripts/countries/europe/iceland/generate/admin-quiz-data.py
"""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_DIR = (
    ROOT / "public/data/countries/iceland/geojson"
)

OUTPUT_PATH = (
    ROOT
    / "src/quiz/quizzes/countries/europe/iceland/data/admin.ts"
)

DATASETS = [
    {
        "filename": "regions.geojson",
        "constant": "ICELAND_REGION_QUESTIONS",
        "expected_count": 8,
    },
    {
        "filename": "municipalities.geojson",
        "constant": "ICELAND_MUNICIPALITY_QUESTIONS",
        "expected_count": 62,
    },
]


def load_questions(dataset):
    path = GEOJSON_DIR / dataset["filename"]

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if data.get("type") != "FeatureCollection":
        raise ValueError(
            f"Invalid FeatureCollection: {path.name}"
        )

    questions = []
    seen_ids = set()
    seen_names = set()

    for feature in data["features"]:
        properties = feature["properties"]

        admin_id = properties["admin_id"]
        name = properties["name"]

        if not isinstance(admin_id, str) or not admin_id.strip():
            raise ValueError(
                f"Invalid admin ID in {path.name}"
            )

        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                f"Invalid name in {path.name}"
            )

        if feature.get("id") != admin_id:
            raise ValueError(
                f"Feature ID mismatch: {name}"
            )

        if admin_id in seen_ids:
            raise ValueError(
                f"Duplicate admin ID: {admin_id}"
            )

        if name.casefold() in seen_names:
            raise ValueError(
                f"Duplicate name: {name}"
            )

        seen_ids.add(admin_id)
        seen_names.add(name.casefold())

        question = {
            "answer": admin_id,
        }

        if name != admin_id:
            question["display"] = name

        questions.append(question)

    if len(questions) != dataset["expected_count"]:
        raise ValueError(
            f"{path.name}: expected "
            f"{dataset['expected_count']} questions, "
            f"found {len(questions)}"
        )

    questions.sort(
        key=lambda question: question.get(
            "display",
            question["answer"],
        ).casefold()
    )

    return questions


def format_question(question):
    properties = ", ".join(
        f"{key}: {json.dumps(value, ensure_ascii=False)}"
        for key, value in question.items()
    )

    return f"    {{ {properties} }},"


def format_array(constant, questions):
    lines = [
        f"export const {constant}: FeatureQuizQuestion[] = ["
    ]

    lines.extend(
        format_question(question)
        for question in questions
    )

    lines.append("];")

    return "\n".join(lines)


def main():
    sections = [
        "/**\n"
        " * Administrative quiz questions for Iceland.\n"
        " *\n"
        " * Generated from the processed administrative GeoJSON files.\n"
        " * Do not edit manually.\n"
        " */",

        'import type { FeatureQuizQuestion } from "@/types/quiz";',
    ]

    total_questions = 0

    for dataset in DATASETS:
        questions = load_questions(dataset)

        sections.append(
            format_array(
                dataset["constant"],
                questions,
            )
        )

        total_questions += len(questions)

        print(
            f"{dataset['constant']}: "
            f"{len(questions):,} questions"
        )

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.write_text(
        "\n\n".join(sections) + "\n",
        encoding="utf-8",
    )

    print()
    print(f"Output: {OUTPUT_PATH.relative_to(ROOT)}")
    print(f"Total questions: {total_questions:,}")
    print(
        f"File size: "
        f"{OUTPUT_PATH.stat().st_size / 1e3:.2f} KB"
    )


if __name__ == "__main__":
    main()