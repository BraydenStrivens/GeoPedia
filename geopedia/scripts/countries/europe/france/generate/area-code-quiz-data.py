"""
Generate quiz questions for France's geographic telephone area codes.

Generates two question arrays:
    - 1-digit area code prefixes (0X-)
    - 3-digit area code prefixes (0X-XX-)

The leading zero is retained in answers and display values but
is not counted when naming the quizzes.

Île-de-France uses 01- in both quizzes.

Gironde has two unique questions that share the same geographic
feature.

Inputs:
    public/data/countries/france/geojson/area-code-prefixes.geojson
    public/data/countries/france/geojson/area-codes.geojson

Output:
    src/quiz/quizzes/countries/europe/france/data/areaCodes.ts

Usage:
    python scripts/countries/europe/france/generate/area-code-quiz-data.py
"""

from collections import Counter
from pathlib import Path
import json
import re

import ijson


ROOT = Path(__file__).resolve().parents[5]

INPUT_DIR = ROOT / "public/data/countries/france/geojson"

OUTPUT_PATH = (
    ROOT
    / "src/quiz/quizzes/countries/europe/france/data/areaCodes.ts"
)

EXPECTED_PREFIXES = {
    "01",
    "02",
    "03",
    "04",
    "05",
}

EXPECTED_DETAILED_COUNTS = {
    "01": 1,
    "02": 17,
    "03": 21,
    "04": 21,
    "05": 13,
}

EXPECTED_PREFIX_FEATURE_COUNT = 5

EXPECTED_DETAILED_FEATURE_COUNT = 72


# ---------------------------------------------------------------------
# Prefix questions
# ---------------------------------------------------------------------

def load_prefix_codes():
    """Load and validate the five geographic telephone prefixes."""

    path = INPUT_DIR / "area-code-prefixes.geojson"

    codes = set()

    feature_count = 0

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            feature_count += 1

            code = feature["properties"]["area_code"]

            if code not in EXPECTED_PREFIXES:
                raise ValueError(
                    f"Unexpected telephone prefix: {code}"
                )

            if feature["id"] != code:
                raise ValueError(
                    f"Prefix feature ID mismatch: {code}"
                )

            if code in codes:
                raise ValueError(
                    f"Duplicate telephone prefix: {code}"
                )

            codes.add(code)

    if feature_count != EXPECTED_PREFIX_FEATURE_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_PREFIX_FEATURE_COUNT} "
            f"prefix features, found {feature_count}"
        )

    if codes != EXPECTED_PREFIXES:
        raise ValueError(
            "Telephone prefix coverage mismatch: "
            f"missing={EXPECTED_PREFIXES - codes}, "
            f"unexpected={codes - EXPECTED_PREFIXES}"
        )

    return sorted(codes)


# ---------------------------------------------------------------------
# Detailed area code questions
# ---------------------------------------------------------------------

def load_detailed_codes():
    """Load and validate all unique detailed area codes."""

    path = INPUT_DIR / "area-codes.geojson"

    codes = set()

    feature_ids = set()

    multi_answer_features = []

    counts_by_prefix = Counter()

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            properties = feature["properties"]

            feature_id = properties["id"]

            prefix = properties["prefix"]

            area_codes = properties["area_codes"]

            if feature["id"] != feature_id:
                raise ValueError(
                    f"Feature ID mismatch: {feature_id}"
                )

            if feature_id in feature_ids:
                raise ValueError(
                    f"Duplicate feature ID: {feature_id}"
                )

            feature_ids.add(feature_id)

            if prefix not in EXPECTED_PREFIXES:
                raise ValueError(
                    f"Invalid telephone prefix: {prefix}"
                )

            if not isinstance(area_codes, list) or not area_codes:
                raise ValueError(
                    f"Missing area codes: {feature_id}"
                )

            if len(area_codes) > 1:
                multi_answer_features.append(properties)

            for code in area_codes:
                if not isinstance(code, str):
                    raise ValueError(
                        f"Invalid area code: {code}"
                    )

                if code != "01" and not re.fullmatch(
                    r"0[2-5]-[0-9]{2}",
                    code,
                ):
                    raise ValueError(
                        f"Invalid area code format: {code}"
                    )

                if code[:2] != prefix:
                    raise ValueError(
                        f"Area code prefix mismatch: {code}"
                    )

                if code in codes:
                    raise ValueError(
                        f"Duplicate area code: {code}"
                    )

                codes.add(code)

                counts_by_prefix[prefix] += 1

    if len(feature_ids) != EXPECTED_DETAILED_FEATURE_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_DETAILED_FEATURE_COUNT} "
            f"detailed features, found {len(feature_ids)}"
        )

    if dict(counts_by_prefix) != EXPECTED_DETAILED_COUNTS:
        raise ValueError(
            "Unexpected detailed question counts: "
            f"{dict(counts_by_prefix)}"
        )

    if len(multi_answer_features) != 1:
        raise ValueError(
            "Expected exactly one multi-answer feature"
        )

    gironde = multi_answer_features[0]

    if (
        gironde["name"] != "Gironde"
        or set(gironde["area_codes"]) != {"05-56", "05-57"}
    ):
        raise ValueError(
            "Unexpected multi-answer feature"
        )

    return sorted(codes)


# ---------------------------------------------------------------------
# TypeScript generation
# ---------------------------------------------------------------------

def format_string(value):
    """Format a string as a TypeScript-compatible literal."""

    return json.dumps(
        value,
        ensure_ascii=False,
    )


def generate_question_array(export_name, codes):
    """Generate a TypeScript question array."""

    lines = [
        f"export const {export_name}: FeatureQuizQuestion[] = ["
    ]

    for code in codes:
        answer = format_string(code)

        display = format_string(f"{code}-")

        lines.append(
            f"  {{ answer: {answer}, display: {display} }},"
        )

    lines.append("];")

    return "\n".join(lines)


def write_quiz_data(prefix_codes, detailed_codes):
    """Write both area code question arrays to one TypeScript file."""

    sections = [
        """/**
 * Quiz questions for France's geographic telephone area codes.
 *
 * Includes 1-digit and 3-digit geographic prefixes, excluding
 * the leading national trunk prefix (0) from the digit count.
 *
 * Answers retain the leading zero and match the corresponding
 * GeoJSON properties. Display values include a trailing hyphen.
 *
 * Generated by:
 * scripts/countries/europe/france/generate/area-code-quiz-data.py
 */""",

        'import type { FeatureQuizQuestion } from "@/types/quiz";',

        generate_question_array(
            "FRANCE_AREA_CODE_PREFIX_QUESTIONS",
            prefix_codes,
        ),

        generate_question_array(
            "FRANCE_AREA_CODE_QUESTIONS",
            detailed_codes,
        ),
    ]

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.write_text(
        "\n\n".join(sections) + "\n",
        encoding="utf-8",
    )


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main():
    print("FRANCE AREA CODE QUIZ QUESTION GENERATION")

    prefix_codes = load_prefix_codes()

    detailed_codes = load_detailed_codes()

    write_quiz_data(
        prefix_codes,
        detailed_codes,
    )

    print("\n1-DIGIT AREA CODE PREFIXES")
    print("-" * 60)

    print(f"  Questions: {len(prefix_codes)}")

    print(
        f"  Prefixes: "
        f"{', '.join(f'{code}-' for code in prefix_codes)}"
    )

    print("\n3-DIGIT AREA CODE PREFIXES")
    print("-" * 60)

    for prefix in prefix_codes:
        members = [
            code
            for code in detailed_codes
            if code.startswith(prefix)
        ]

        print(f"  {prefix}: {len(members)} questions")

        print(
            f"    {', '.join(f'{code}-' for code in members)}"
        )

    print("\nFINAL OUTPUT SUMMARY")
    print("-" * 60)

    print(
        f"  1-digit prefix questions: "
        f"{len(prefix_codes)}"
    )

    print(
        f"  3-digit prefix questions: "
        f"{len(detailed_codes)}"
    )

    print(
        f"  Total questions: "
        f"{len(prefix_codes) + len(detailed_codes)}"
    )

    print(
        f"\nOutput: {OUTPUT_PATH.relative_to(ROOT)}"
    )

    print("\nAll validation checks passed.")


if __name__ == "__main__":
    main()