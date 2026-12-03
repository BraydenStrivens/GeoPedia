"""
Generate autonomous community and city flag quiz questions for Spain.

Reuses the existing administrative GeoJSON to obtain stable
administrative identifiers and normalized division names.

Each autonomous community or city is associated with its
corresponding SVG flag image.

Inputs:
    public/data/countries/spain/geojson/autonomous-communities.geojson
    public/data/countries/spain/flags/*.svg

Output:
    src/quiz/quizzes/countries/europe/spain/data/flags.ts

Usage:
    python scripts/countries/europe/spain/generate/flag-quiz-data.py
"""

from pathlib import Path
import json
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_PATH = (
    ROOT
    / "public/data/countries/spain/geojson/autonomous-communities.geojson"
)

FLAGS_DIR = (
    ROOT / "public/data/countries/spain/flags"
)

OUTPUT_PATH = (
    ROOT
    / "src/quiz/quizzes/countries/europe/spain/data/flags.ts"
)

PUBLIC_FLAGS_PATH = "/data/countries/spain/flags"

EXPECTED_DIVISION_COUNT = 19


# Maps normalized administrative division names to their
# corresponding downloaded SVG flag filenames.
FLAG_FILENAMES = {
    "Andalucía": "andalucia.svg",
    "Aragón": "aragon.svg",
    "Asturias": "asturias.svg",
    "Canarias": "canarias.svg",
    "Cantabria": "cantabria.svg",
    "Castilla-La Mancha": "castilla-la-mancha.svg",
    "Castilla y León": "castilla-y-leon.svg",
    "Cataluña / Catalunya": "cataluna.svg",
    "Ceuta": "ceuta.svg",
    "Comunitat Valenciana": "comunitat-valenciana.svg",
    "Extremadura": "extremadura.svg",
    "Galicia": "galicia.svg",
    "Illes Balears": "illes-balears.svg",
    "La Rioja": "la-rioja.svg",
    "Madrid": "madrid.svg",
    "Melilla": "melilla.svg",
    "Murcia": "murcia.svg",
    "Navarra": "navarra.svg",
    "País Vasco / Euskadi": "pais-vasco.svg",
}


def load_divisions():
    """Load administrative identifiers and division names."""

    with GEOJSON_PATH.open("r", encoding="utf-8") as file:
        collection = json.load(file)

    if collection.get("type") != "FeatureCollection":
        raise ValueError("Invalid administrative FeatureCollection")

    divisions = []

    seen_ids = set()
    seen_names = set()

    for feature in collection["features"]:
        properties = feature["properties"]

        admin_id = properties.get("admin_id")
        name = properties.get("name")

        if not isinstance(admin_id, str) or not admin_id.strip():
            raise ValueError(f"Invalid administrative ID: {admin_id}")

        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Invalid division name: {name}")

        if admin_id in seen_ids:
            raise ValueError(f"Duplicate administrative ID: {admin_id}")

        if name in seen_names:
            raise ValueError(f"Duplicate division name: {name}")

        seen_ids.add(admin_id)
        seen_names.add(name)

        divisions.append({
            "admin_id": admin_id,
            "name": name,
        })

    if len(divisions) != EXPECTED_DIVISION_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_DIVISION_COUNT} divisions, "
            f"found {len(divisions)}"
        )

    return sorted(
        divisions,
        key=lambda division: (
            division["name"].casefold(),
            division["admin_id"],
        ),
    )


def validate_flag_mapping(divisions):
    """Ensure every administrative division has one flag mapping."""

    division_names = {
        division["name"]
        for division in divisions
    }

    mapped_names = set(FLAG_FILENAMES)

    missing = division_names - mapped_names
    unknown = mapped_names - division_names

    if missing or unknown:
        raise ValueError(
            "Flag mapping mismatch:\n"
            f"  Missing divisions: {sorted(missing)}\n"
            f"  Unknown divisions: {sorted(unknown)}"
        )

    filenames = list(FLAG_FILENAMES.values())

    if len(set(filenames)) != len(filenames):
        raise ValueError("Duplicate flag filenames")


def validate_flag_file(path):
    """Ensure the corresponding flag exists and is a valid SVG."""

    if not path.is_file():
        raise FileNotFoundError(f"Missing flag: {path.name}")

    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as error:
        raise ValueError(
            f"Invalid SVG file: {path.name}"
        ) from error

    if root.tag not in (
        "svg",
        "{http://www.w3.org/2000/svg}svg",
    ):
        raise ValueError(f"Invalid SVG root: {path.name}")


def build_questions(divisions):
    """Build one image-based question per administrative division."""

    questions = []

    for division in divisions:
        admin_id = division["admin_id"]
        name = division["name"]

        filename = FLAG_FILENAMES[name]

        validate_flag_file(FLAGS_DIR / filename)

        questions.append({
            "answer": admin_id,
            "display": name,
            "prompt": {
                "type": "image",
                "imageUrl": f"{PUBLIC_FLAGS_PATH}/{filename}",
                "alt": "Spanish autonomous community or city flag",
            },
        })

    return questions


def build_typescript(questions):
    """Generate the TypeScript flag question array."""

    lines = [
        "/**",
        " * Autonomous community and city flag quiz questions for Spain.",
        " *",
        " * Generated from the processed administrative GeoJSON",
        " * and downloaded SVG flag images.",
        " *",
        " * Do not edit manually.",
        " */",
        "",
        'import type { FeatureQuizQuestion } from "@/types/quiz";',
        "",
        "export const SPAIN_AUTONOMOUS_COMMUNITY_FLAG_QUESTIONS: FeatureQuizQuestion[] = [",
    ]

    for question in questions:
        answer = json.dumps(
            question["answer"],
            ensure_ascii=False,
        )

        display = json.dumps(
            question["display"],
            ensure_ascii=False,
        )

        image_url = json.dumps(
            question["prompt"]["imageUrl"],
            ensure_ascii=False,
        )

        alt = json.dumps(
            question["prompt"]["alt"],
            ensure_ascii=False,
        )

        lines.extend([
            "  {",
            f"    answer: {answer},",
            f"    display: {display},",
            "    prompt: {",
            '      type: "image",',
            f"      imageUrl: {image_url},",
            f"      alt: {alt},",
            "    },",
            "  },",
        ])

    lines.append("];")

    return "\n".join(lines) + "\n"


def main():
    print("Generating Spain flag quiz data...")

    divisions = load_divisions()

    print(f"\n  Administrative divisions: {len(divisions)}")

    validate_flag_mapping(divisions)

    print("  Flag mapping validation passed.")

    questions = build_questions(divisions)

    print(f"  Valid SVG flags: {len(questions)}")
    print(f"  Generated questions: {len(questions)}")

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    OUTPUT_PATH.write_text(
        build_typescript(questions),
        encoding="utf-8",
    )

    print("\nAll validation checks passed.")

    print(f"\n  Output: {OUTPUT_PATH.relative_to(ROOT)}")

    print("\nGeneration complete.")


if __name__ == "__main__":
    main()