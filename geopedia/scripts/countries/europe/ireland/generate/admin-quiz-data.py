"""
Generate administrative quiz questions for Ireland.

Reads the six processed administrative GeoJSON datasets and
generates TypeScript question arrays using stable administrative
identifiers as answers and administrative names as display values.

Input:
    public/data/countries/ireland/geojson/

Output:
    src/quiz/quizzes/countries/europe/ireland/data/admin.ts

Usage:
    python scripts/countries/europe/ireland/generate/admin-quiz-data.py
"""

import json
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]

INPUT_DIR = ROOT / "public/data/countries/ireland/geojson"

OUTPUT_PATH = (
    ROOT
    / "src/quiz/quizzes/countries/europe/ireland/data/admin.ts"
)

DATASETS = (
    (
        "provinces.geojson",
        "IRELAND_PROVINCE_QUESTIONS",
        4,
    ),
    (
        "counties.geojson",
        "IRELAND_COUNTY_QUESTIONS",
        26,
    ),
    (
        "local-authorities.geojson",
        "IRELAND_LOCAL_AUTHORITY_QUESTIONS",
        31,
    ),
    (
        "municipal-districts.geojson",
        "IRELAND_MUNICIPAL_DISTRICT_QUESTIONS",
        106,
    ),
    (
        "local-electoral-areas.geojson",
        "IRELAND_LOCAL_ELECTORAL_AREA_QUESTIONS",
        166,
    ),
    (
        "electoral-divisions.geojson",
        "IRELAND_ELECTORAL_DIVISION_QUESTIONS",
        3409,
    ),
)


def load_questions(filename, expected_count):
    path = INPUT_DIR / filename

    with path.open("r", encoding="utf-8") as file:
        collection = json.load(file)

    if collection.get("type") != "FeatureCollection":
        raise ValueError(f"Invalid FeatureCollection: {filename}")

    features = collection["features"]

    if len(features) != expected_count:
        raise ValueError(
            f"{filename}: expected {expected_count:,} features, "
            f"found {len(features):,}"
        )

    questions = []
    seen_ids = set()
    seen_names = set()

    for feature in features:
        properties = feature["properties"]

        admin_id = properties["admin_id"]
        name = properties["name"]

        if not isinstance(admin_id, str) or not admin_id.strip():
            raise ValueError(f"Invalid administrative ID: {admin_id}")

        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Invalid administrative name: {name}")

        if feature.get("id") != admin_id:
            raise ValueError(
                f"Feature ID mismatch: {name}"
            )

        if admin_id in seen_ids:
            raise ValueError(
                f"Duplicate administrative ID: {admin_id}"
            )

        if name.casefold() in seen_names:
            raise ValueError(
                f"Duplicate administrative name: {name}"
            )

        if name.casefold() == "northern ireland":
            raise ValueError(
                "Unexpected Northern Ireland feature"
            )

        seen_ids.add(admin_id)
        seen_names.add(name.casefold())

        question = {
            "answer": admin_id,
        }

        if name != admin_id:
            question["display"] = name

        questions.append(question)

    questions.sort(
        key=lambda question: question.get(
            "display",
            question["answer"],
        ).casefold()
    )

    return questions


def ts_string(value):
    return json.dumps(value, ensure_ascii=False)


def format_question(question):
    properties = [
        f'answer: {ts_string(question["answer"])}'
    ]

    if "display" in question:
        properties.append(
            f'display: {ts_string(question["display"])}'
        )

    return "  { " + ", ".join(properties) + " },"


def generate_array(constant_name, questions):
    lines = [
        f"export const {constant_name}: FeatureQuizQuestion[] = ["
    ]

    lines.extend(
        format_question(question)
        for question in questions
    )

    lines.append("];")

    return "\n".join(lines)


def main():
    started = time.perf_counter()

    sections = [
        "/**",
        " * Administrative quiz questions for Ireland.",
        " *",
        " * Includes only the Republic of Ireland.",
        " * Generated from processed administrative GeoJSON datasets.",
        " * Do not edit manually.",
        " */",
        "",
        'import type { FeatureQuizQuestion } from "@/types/quiz";',
        "",
    ]

    total_questions = 0

    print("Generating Ireland administrative quiz data")
    print("=" * 70)

    for filename, constant_name, expected_count in DATASETS:
        questions = load_questions(
            filename,
            expected_count,
        )

        sections.append(
            generate_array(constant_name, questions)
        )

        sections.append("")

        total_questions += len(questions)

        print(
            f"{filename:<32}"
            f"{len(questions):>6,} questions"
        )

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.write_text(
        "\n".join(sections),
        encoding="utf-8",
    )

    print("=" * 70)
    print(f"Total questions: {total_questions:,}")
    print(f"Output: {OUTPUT_PATH.relative_to(ROOT)}")
    print(f"File size: {OUTPUT_PATH.stat().st_size / 1000:.2f} KB")
    print(f"Elapsed: {time.perf_counter() - started:.2f}s")


if __name__ == "__main__":
    main()