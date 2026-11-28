
"""
Generate administrative quiz question data for Australia.

Generates questions for:
    - State Abbreviations
    - States and Territories
    - Local Government Areas

All question arrays are exported from a single TypeScript file,
ordered from smallest to largest.

Duplicate local government area short names are disambiguated
using their parent state abbreviations.

Inputs:
    public/data/countries/australia/geojson/states.geojson
    public/data/countries/australia/geojson/states-territories.geojson
    public/data/countries/australia/geojson/local-government-areas.geojson

Output:
    src/quiz/quizzes/countries/oceania/australia/data/admin.ts

Usage:
    python scripts/countries/oceania/australia/generate/admin-quiz-data.py
"""

import json
from collections import Counter
from pathlib import Path

import ijson


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_DIR = (
    ROOT / "public/data/countries/australia/geojson"
)

OUTPUT_DIR = (
    ROOT / "src/quiz/quizzes/countries/oceania/australia/data"
)

OUTPUT_PATH = OUTPUT_DIR / "admin.ts"

STATES_PATH = GEOJSON_DIR / "states.geojson"
STATES_TERRITORIES_PATH = GEOJSON_DIR / "states-territories.geojson"
LGAS_PATH = GEOJSON_DIR / "local-government-areas.geojson"

EXPECTED_STATE_ABBREVIATIONS_COUNT = 8
EXPECTED_STATES_TERRITORIES_COUNT = 12
EXPECTED_LGA_COUNT = 564


def read_properties(path):
    """Read feature properties without retaining geometry data."""

    with path.open("rb") as file:
        return list(
            ijson.items(
                file,
                "features.item.properties",
                use_float=True,
            )
        )


def sort_questions(questions):
    """Sort questions alphabetically by display name and answer ID."""

    return sorted(
        questions,
        key=lambda question: (
            question["display"].casefold(),
            question["answer"],
        ),
    )


def generate_state_abbreviation_questions():
    """Generate abbreviation questions for the eight main regions."""

    properties = read_properties(STATES_PATH)

    questions = []

    for props in properties:
        abbreviation = props.get("abbreviation")

        if not abbreviation:
            raise ValueError(
                f"Missing abbreviation for {props['name']}"
            )

        questions.append({
            "answer": props["admin_id"],
            "display": abbreviation,
        })

    return sort_questions(questions)


def generate_states_territories_questions():
    """Generate questions for all 12 states and territories."""

    properties = read_properties(STATES_TERRITORIES_PATH)

    questions = [
        {
            "answer": props["admin_id"],
            "display": props["name"],
        }
        for props in properties
    ]

    return sort_questions(questions)


def generate_lga_questions():
    """
    Generate local government area questions.

    Use short names and append the parent state abbreviation
    when multiple LGAs share the same short name.
    """

    properties = read_properties(LGAS_PATH)

    name_counts = Counter(
        props["short_name"].strip().casefold()
        for props in properties
    )

    questions = []

    print("\n========== DISAMBIGUATING LGA NAMES ==========")

    for props in properties:
        short_name = props["short_name"].strip()
        display = short_name

        if name_counts[short_name.casefold()] > 1:
            parent = (
                props.get("state_abbreviation")
                or props["state"]
            )

            display = f"{short_name} ({parent})"

            print(f"  {display}")

        questions.append({
            "answer": props["admin_id"],
            "display": display,
        })

    return sort_questions(questions)


def validate_questions(questions, source_path, expected_count):
    """
    Validate question counts, answer IDs, and display names.

    Ensure that every question corresponds to exactly one
    source feature and that no source features are omitted.
    """

    if len(questions) != expected_count:
        raise ValueError(
            f"Expected {expected_count} questions, "
            f"found {len(questions)}"
        )

    properties = read_properties(source_path)

    source_ids = [
        props["admin_id"]
        for props in properties
    ]

    if len(source_ids) != len(set(source_ids)):
        raise ValueError(
            f"Duplicate feature IDs in {source_path.name}"
        )

    seen_answers = set()
    seen_displays = set()

    for question in questions:
        answer = question["answer"]
        display = question["display"]

        if not isinstance(answer, str) or not answer.strip():
            raise ValueError(f"Invalid answer ID: {answer}")

        if not isinstance(display, str) or not display.strip():
            raise ValueError(
                f"Invalid display for answer: {answer}"
            )

        if answer in seen_answers:
            raise ValueError(f"Duplicate answer ID: {answer}")

        normalized_display = display.strip().casefold()

        if normalized_display in seen_displays:
            raise ValueError(
                f"Duplicate question display: {display}"
            )

        seen_answers.add(answer)
        seen_displays.add(normalized_display)

    missing_answers = set(source_ids) - seen_answers
    unknown_answers = seen_answers - set(source_ids)

    if missing_answers:
        raise ValueError(
            f"Missing questions for feature IDs: "
            f"{sorted(missing_answers)}"
        )

    if unknown_answers:
        raise ValueError(
            f"Questions reference unknown feature IDs: "
            f"{sorted(unknown_answers)}"
        )


def format_question(question):
    """Format a question as a single-line TypeScript object."""

    answer = json.dumps(
        question["answer"],
        ensure_ascii=False,
    )

    display = json.dumps(
        question["display"],
        ensure_ascii=False,
    )

    return f"  {{ answer: {answer}, display: {display} }},"


def format_question_array(constant_name, questions):
    """Format a typed, exported TypeScript question array."""

    lines = [
        f"export const {constant_name}: FeatureQuizQuestion[] = ["
    ]

    for question in questions:
        lines.append(format_question(question))

    lines.append("];")

    return "\n".join(lines)


def write_typescript(question_sets):
    """
    Write all administrative question arrays to one TypeScript file.

    Arrays are ordered from smallest to largest.
    """

    question_sets = sorted(
        question_sets,
        key=lambda item: len(item[1]),
    )

    sections = [
        "/**",
        " * Administrative quiz question data for Australia.",
        " *",
        " * Contains state abbreviation, state and territory,",
        " * and local government area questions.",
        " *",
        " * Generated by:",
        " * scripts/countries/oceania/australia/generate/admin-quiz-data.py",
        " *",
        " * Do not edit manually.",
        " */",
        "",
        'import type { FeatureQuizQuestion } from "@/types/quiz";',
    ]

    for constant_name, questions in question_sets:
        sections.append("")
        sections.append(
            format_question_array(
                constant_name,
                questions,
            )
        )

    OUTPUT_PATH.write_text(
        "\n".join(sections) + "\n",
        encoding="utf-8",
    )

    print(f"\n  Output: {OUTPUT_PATH.relative_to(ROOT)}")

    for constant_name, questions in question_sets:
        print(f"  {constant_name}: {len(questions)} questions")

    total = sum(
        len(questions)
        for _, questions in question_sets
    )

    print(f"\nTotal questions generated: {total}")


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("\n========== GENERATING QUESTIONS ==========")

    state_abbreviations = generate_state_abbreviation_questions()
    states_territories = generate_states_territories_questions()
    lgas = generate_lga_questions()

    print("\n========== VALIDATING QUESTIONS ==========")

    validate_questions(
        state_abbreviations,
        STATES_PATH,
        EXPECTED_STATE_ABBREVIATIONS_COUNT,
    )

    validate_questions(
        states_territories,
        STATES_TERRITORIES_PATH,
        EXPECTED_STATES_TERRITORIES_COUNT,
    )

    validate_questions(
        lgas,
        LGAS_PATH,
        EXPECTED_LGA_COUNT,
    )

    print("  All questions passed validation")

    print("\n========== WRITING OUTPUT ==========")

    write_typescript([
        (
            "AUSTRALIA_STATE_ABBREVIATION_QUESTIONS",
            state_abbreviations,
        ),
        (
            "AUSTRALIA_STATES_TERRITORIES_QUESTIONS",
            states_territories,
        ),
        (
            "AUSTRALIA_LGA_QUESTIONS",
            lgas,
        ),
    ])

    print("Generation complete.")


if __name__ == "__main__":
    main()
