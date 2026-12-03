"""
Generate road prefix quiz questions for Spain.

Reads the processed autonomous community and provincial road
prefix GeoJSONs and generates one quiz question per unique
road prefix.

Shared prefixes are included only once per quiz. Capitalization
and punctuation are preserved exactly as represented in the
source GeoJSONs.

Inputs:
    public/data/countries/spain/geojson/autonomous-community-road-prefixes.geojson
    public/data/countries/spain/geojson/provincial-road-prefixes.geojson

Output:
    src/quiz/quizzes/countries/europe/spain/data/roadPrefixes.ts

Usage:
    python scripts/countries/europe/spain/generate/road-prefix-quiz-data.py
"""

from pathlib import Path
import json


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_DIR = (
    ROOT / "public/data/countries/spain/geojson"
)

OUTPUT_PATH = (
    ROOT
    / "src/quiz/quizzes/countries/europe/spain/data/roadPrefixes.ts"
)

DATASETS = [
    (
        "autonomous-community-road-prefixes.geojson",
        "SPAIN_AUTONOMOUS_COMMUNITY_ROAD_PREFIX_QUESTIONS",
    ),
    (
        "provincial-road-prefixes.geojson",
        "SPAIN_PROVINCIAL_ROAD_PREFIX_QUESTIONS",
    ),
]


def load_road_prefixes(path):
    """Extract unique road prefixes from a GeoJSON FeatureCollection."""

    with path.open("r", encoding="utf-8") as file:
        collection = json.load(file)

    if collection.get("type") != "FeatureCollection":
        raise ValueError(f"Invalid FeatureCollection: {path}")

    prefixes = set()

    for feature in collection["features"]:
        properties = feature["properties"]

        name = properties["name"]
        road_prefixes = properties.get("road_prefixes")

        if not isinstance(road_prefixes, list) or not road_prefixes:
            raise ValueError(f"Missing road prefixes: {name}")

        for prefix in road_prefixes:
            if not isinstance(prefix, str) or not prefix.strip():
                raise ValueError(
                    f"Invalid road prefix for {name}: {prefix}"
                )

            prefixes.add(prefix)

    if not prefixes:
        raise ValueError(f"No road prefixes found: {path}")

    return sorted(
        prefixes,
        key=lambda prefix: (prefix.casefold(), prefix),
    )


def build_question_array(name, prefixes):
    """Generate a TypeScript array of road prefix quiz questions."""

    lines = [
        f"export const {name}: FeatureQuizQuestion[] = [",
    ]

    for prefix in prefixes:
        answer = json.dumps(prefix, ensure_ascii=False)

        lines.append(
            f"  {{ answer: {answer} }},"
        )

    lines.append("];")

    return "\n".join(lines)


def main():
    print("Generating Spain road prefix quiz data...")

    sections = [
        (
            "/**\n"
            " * Road prefix quiz questions for Spain.\n"
            " *\n"
            " * Generated from the processed autonomous community\n"
            " * and provincial road prefix GeoJSONs.\n"
            " *\n"
            " * Each question represents a unique road prefix.\n"
            " * Prefix capitalization and punctuation are preserved.\n"
            " *\n"
            " * Do not edit manually.\n"
            " */"
        ),
        'import type { FeatureQuizQuestion } from "@/types/quiz";',
    ]

    total_questions = 0

    for filename, array_name in DATASETS:
        prefixes = load_road_prefixes(
            GEOJSON_DIR / filename
        )

        sections.append(
            build_question_array(array_name, prefixes)
        )

        total_questions += len(prefixes)

        print(f"  {array_name}: {len(prefixes):,} questions")

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.write_text(
        "\n\n".join(sections) + "\n",
        encoding="utf-8",
    )

    print("\nGeneration complete.")
    print(f"  Total questions: {total_questions:,}")
    print(f"  Output: {OUTPUT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()