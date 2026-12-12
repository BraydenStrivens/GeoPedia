"""
Generate administrative quiz questions for Germany.

Questions are generated from processed administrative GeoJSON
datasets to ensure that answer values match map feature properties.
"""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_DIR = ROOT / "public/data/countries/germany/geojson"

OUTPUT_PATH = (
    ROOT / "src/quiz/quizzes/countries/europe/germany/data/admin.ts"
)

DATASETS = [
    ("states.geojson", "GERMANY_STATE_QUESTIONS", 16),
    ("regions.geojson", "GERMANY_REGION_QUESTIONS", 38),
    ("districts.geojson", "GERMANY_DISTRICT_QUESTIONS", 401),
]


def ts_string(value):
    return json.dumps(value, ensure_ascii=False)


def generate_questions(filename, constant_name, expected_count):
    path = GEOJSON_DIR / filename

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    features = data["features"]

    if len(features) != expected_count:
        raise ValueError(
            f"{filename}: expected {expected_count} features, "
            f"found {len(features)}"
        )

    names = [
        feature["properties"]["name"]
        for feature in features
    ]

    if len(set(names)) != len(names):
        raise ValueError(
            f"{filename}: duplicate feature names"
        )

    names.sort(key=str.casefold)

    lines = [
        f"export const {constant_name}: FeatureQuizQuestion[] = ["
    ]

    for name in names:
        answer = ts_string(name)
        display = ts_string(name)

        lines.append(
            f"  {{ answer: {answer}, display: {display} }},"
        )

    lines.append("];")

    print(f"{constant_name}: {len(names)} questions")

    return "\n".join(lines)


def main():
    sections = [
        "/**\n"
        " * Administrative quiz questions for Germany.\n"
        " *\n"
        " * Includes historical administrative divisions.\n"
        " * Generated from processed administrative GeoJSON datasets.\n"
        " * Do not edit manually.\n"
        " */",
        'import type { FeatureQuizQuestion } from "@/types/quiz";',
    ]

    for filename, constant_name, expected_count in DATASETS:
        sections.append(
            generate_questions(
                filename,
                constant_name,
                expected_count,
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

    print(f"\nGenerated: {OUTPUT_PATH.relative_to(ROOT)}")
    print(f"Total questions: {sum(item[2] for item in DATASETS)}")
    print("\nGeneration complete.")


if __name__ == "__main__":
    main()