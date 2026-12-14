"""
Generate administrative quiz question data for Denmark.
"""

import json
import sys

from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_DIR = ROOT / "public/data/countries/denmark/geojson"

OUTPUT_PATH = (
    ROOT
    / "src/quiz/quizzes/countries/europe/denmark/data/admin.ts"
)

DATASETS = [
    {
        "filename": "regions.geojson",
        "constant": "DENMARK_REGION_QUESTIONS",
        "expected_count": 5,
    },
    {
        "filename": "municipalities.geojson",
        "constant": "DENMARK_MUNICIPALITY_QUESTIONS",
        "expected_count": 98,
    },
]


def ts_string(value):
    return json.dumps(
        value,
        ensure_ascii=False,
    )


def load_names(dataset):
    path = GEOJSON_DIR / dataset["filename"]

    data = json.loads(
        path.read_text(encoding="utf-8")
    )

    features = data["features"]

    if len(features) != dataset["expected_count"]:
        raise ValueError(
            f"{path.name}: Expected "
            f"{dataset['expected_count']} features, "
            f"found {len(features)}."
        )

    names = []

    for feature in features:
        name = feature["properties"]["name"]

        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                f"{path.name}: Invalid feature name."
            )

        if feature["id"] != name:
            raise ValueError(
                f"{path.name}: Feature ID mismatch for {name}."
            )

        names.append(name)

    if len(set(names)) != len(names):
        raise ValueError(
            f"{path.name}: Duplicate feature names."
        )

    return sorted(
        names,
        key=str.casefold,
    )


def generate_array(constant, names):
    lines = [
        f"export const {constant}: FeatureQuizQuestion[] = ["
    ]

    for name in names:
        value = ts_string(name)

        lines.append(f"  {{ answer: {value} }},")

    lines.append("];")

    return "\n".join(lines)


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print("Generating Denmark administrative quiz data...")

    sections = [
        "/**",
        " * Generated administrative quiz data for Denmark.",
        " * Do not edit manually.",
        " */",
        'import type { FeatureQuizQuestion } from "@/types/quiz";',
    ]

    output = "\n".join(sections)

    total_questions = 0

    for dataset in DATASETS:
        names = load_names(dataset)

        output += "\n\n" + generate_array(
            dataset["constant"],
            names,
        )

        total_questions += len(names)

        print(
            f"  {dataset['constant']}: "
            f"{len(names):,} questions"
        )

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.write_text(
        output + "\n",
        encoding="utf-8",
    )

    print(f"\nGenerated: {OUTPUT_PATH}")
    print(f"Total question arrays: {len(DATASETS)}")
    print(f"Total questions: {total_questions:,}")
    print("Generation complete.")


if __name__ == "__main__":
    main()