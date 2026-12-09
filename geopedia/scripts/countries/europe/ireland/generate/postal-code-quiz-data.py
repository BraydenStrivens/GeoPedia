"""
Generate Eircode routing key quiz questions for Ireland.

Input:
    public/data/countries/ireland/geojson/eircode-routing-keys.geojson

Output:
    src/quiz/quizzes/countries/europe/ireland/data/postalCodes.ts

Usage:
    python scripts/countries/europe/ireland/generate/postal-code-quiz-data.py
"""

import json
import re
import time

from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "public/data/countries/ireland/geojson/eircode-routing-keys.geojson"
)

OUTPUT_PATH = (
    ROOT
    / "src/quiz/quizzes/countries/europe/ireland/data/postalCodes.ts"
)

EXPECTED_COUNT = 139

ROUTING_KEY_PATTERN = re.compile(
    r"^(?:[AC-FHKNPRTVWXY]\d{2}|D6W)$"
)


def main():
    started = time.perf_counter()

    with INPUT_PATH.open("r", encoding="utf-8") as file:
        collection = json.load(file)

    if collection.get("type") != "FeatureCollection":
        raise ValueError("Expected a GeoJSON FeatureCollection")

    routing_keys = set()

    for feature in collection["features"]:
        properties = feature["properties"]

        routing_key = properties["routing_key"]

        if not ROUTING_KEY_PATTERN.fullmatch(routing_key):
            raise ValueError(
                f"Invalid routing key: {routing_key}"
            )

        if feature.get("id") != routing_key:
            raise ValueError(
                f"Feature ID mismatch: {routing_key}"
            )

        if routing_key in routing_keys:
            raise ValueError(
                f"Duplicate routing key: {routing_key}"
            )

        routing_keys.add(routing_key)

    if len(routing_keys) != EXPECTED_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_COUNT} routing keys, "
            f"found {len(routing_keys)}"
        )

    lines = [
        "/**",
        " * Eircode routing key quiz questions for Ireland.",
        " *",
        " * Generated from the processed CSO Eircode area dataset.",
        " * Do not edit manually.",
        " */",
        "",
        'import type { FeatureQuizQuestion } from "@/types/quiz";',
        "",
        "export const IRELAND_EIRCODE_ROUTING_KEY_QUESTIONS: FeatureQuizQuestion[] = [",
    ]

    for routing_key in sorted(routing_keys):
        lines.append(
            f'  {{ answer: "{routing_key}" }},'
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

    print("Generating Ireland postal code quiz data")
    print("=" * 70)
    print(f"Routing keys: {len(routing_keys):,}")
    print(f"Output: {OUTPUT_PATH.relative_to(ROOT)}")
    print(f"File size: {OUTPUT_PATH.stat().st_size / 1000:.2f} KB")
    print(f"Elapsed: {time.perf_counter() - started:.2f}s")


if __name__ == "__main__":
    main()