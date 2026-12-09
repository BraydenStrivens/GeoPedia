"""
Inspect Ireland's extracted OSM telephone observations.

Normalizes common telephone number formats, excludes observations
outside the Republic of Ireland, and inspects potential geographic
area codes and subscriber number lengths.

The area code list is provisional and includes historical codes
for diagnostic purposes.

Inputs:
    data/intermediate/countries/ireland/area-codes/
        raw-phone-observations.csv

    public/data/countries/ireland/geojson/
        counties.geojson

Usage:
    python scripts/countries/europe/ireland/inspect/phone-observations.py
"""

import csv
import json
import re
import time

from collections import Counter, defaultdict
from pathlib import Path

from shapely import (
    intersects_xy,
    prepare,
)

from shapely.geometry import shape
from shapely.ops import unary_union


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/intermediate/countries/ireland/area-codes"
    / "raw-phone-observations.csv"
)

COUNTIES_PATH = (
    ROOT
    / "public/data/countries/ireland/geojson"
    / "counties.geojson"
)

# Provisional geographic area codes.
# Historical codes are included for inspection only.
AREA_CODES = (
    "01",

    "021",
    "022",
    "023",
    "025",
    "026",
    "027",
    "028",
    "029",

    "0402",
    "0404",
    "041",
    "042",
    "043",
    "044",
    "045",
    "046",
    "047",
    "049",

    "0504",
    "0505",
    "051",
    "052",
    "053",
    "056",
    "057",
    "058",
    "059",

    "061",
    "062",
    "063",
    "064",
    "065",
    "066",
    "067",
    "068",
    "069",

    "071",
    "074",

    "090",
    "091",
    "093",
    "094",
    "095",
    "096",
    "097",
    "098",
    "099",
)

SORTED_AREA_CODES = sorted(
    AREA_CODES,
    key=lambda code: (-len(code), code),
)

NUMBER_SEPARATOR = re.compile(r"[;,/\n|]+")

EXTENSION_PATTERN = re.compile(
    r"\s*(?:ext\.?|extension|x)\s*[:.]?\s*\d+\s*$",
    re.IGNORECASE,
)

ALLOWED_CHARACTERS = re.compile(
    r"^[+\d\s().\-]+$"
)

MAX_EXAMPLES = 15


# ---------------------------------------------------------------------------
# Reporting utilities
# ---------------------------------------------------------------------------

def print_heading(title):
    print()
    print("=" * 80)
    print(title)
    print("=" * 80)


def print_counter(counter):
    for key, count in sorted(
        counter.items(),
        key=lambda item: (-item[1], str(item[0])),
    ):
        print(f"  {str(key):<35} {count:>8,}")


# ---------------------------------------------------------------------------
# National boundary
# ---------------------------------------------------------------------------

def load_national_boundary():
    with COUNTIES_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        collection = json.load(file)

    features = collection["features"]

    if len(features) != 26:
        raise ValueError(
            f"Expected 26 counties, found {len(features)}"
        )

    boundary = unary_union([
        shape(feature["geometry"])
        for feature in features
    ])

    if boundary.is_empty or not boundary.is_valid:
        raise ValueError("Invalid national boundary")

    prepare(boundary)

    return boundary


# ---------------------------------------------------------------------------
# Telephone number normalization
# ---------------------------------------------------------------------------

def normalize_number(raw_number):
    value = raw_number.strip()

    if not value:
        return None, "empty"

    value = EXTENSION_PATTERN.sub("", value)

    if not ALLOWED_CHARACTERS.fullmatch(value):
        return None, "unsupported_characters"

    # Handle international numbers containing an optional
    # domestic trunk prefix, e.g. +353 (0)21 ...
    value = re.sub(
        r"^(\+353|00353)\s*\(0\)",
        r"\1",
        value,
    )

    compact = re.sub(
        r"[\s().\-]",
        "",
        value,
    )

    if compact.startswith("+353"):
        national = compact[4:]
        number_format = "international_plus353"

    elif compact.startswith("00353"):
        national = compact[5:]
        number_format = "international_00353"

    elif compact.startswith("+44"):
        return None, "uk_plus44"

    elif compact.startswith("0044"):
        return None, "uk_0044"

    elif compact.startswith("+"):
        return None, "other_international"

    elif compact.startswith("00"):
        return None, "other_international"

    elif compact.startswith("0"):
        national = compact[1:]
        number_format = "domestic"

    elif compact.startswith("353"):
        return None, "possible_missing_plus353"

    else:
        return None, "missing_prefix"

    if not national.isdigit():
        return None, "invalid_digits"

    # Some incorrectly formatted international numbers
    # retain the domestic trunk prefix.
    if national.startswith("0"):
        if number_format.startswith("international"):
            national = national[1:]
            number_format += "_extra_zero"

        else:
            return None, "invalid_domestic_prefix"

    if not national:
        return None, "empty_national_number"

    return "0" + national, number_format


def classify_number(number):
    if number.startswith("048"):
        return None, "northern_ireland_048"

    if number.startswith("08"):
        return None, "08_service"

    for area_code in SORTED_AREA_CODES:
        if number.startswith(area_code):
            subscriber = number[len(area_code):]

            if not subscriber:
                return None, "missing_subscriber"

            return area_code, "geographic_candidate"

    return None, "unknown_prefix"


# ---------------------------------------------------------------------------
# Observation inspection
# ---------------------------------------------------------------------------

def inspect_observations(boundary):
    row_counts = Counter()
    number_formats = Counter()
    classifications = Counter()

    rejection_examples = defaultdict(list)
    unknown_prefixes = Counter()

    observations_by_code = Counter()
    numbers_by_code = defaultdict(set)
    locations_by_code = defaultdict(set)

    subscriber_lengths = defaultdict(Counter)
    number_locations = defaultdict(set)

    multi_number_tags = 0

    def add_example(category, value):
        examples = rejection_examples[category]

        if (
            len(examples) < MAX_EXAMPLES
            and value not in examples
        ):
            examples.append(value)

    with INPUT_PATH.open(
        "r",
        encoding="utf-8",
        newline="",
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            row_counts["total"] += 1

            longitude = float(row["longitude"])
            latitude = float(row["latitude"])

            if not intersects_xy(
                boundary,
                longitude,
                latitude,
            ):
                row_counts["outside_republic"] += 1
                continue

            row_counts["inside_republic"] += 1

            raw_value = row["value"]

            raw_numbers = [
                value.strip()
                for value in NUMBER_SEPARATOR.split(raw_value)
                if value.strip()
            ]

            if len(raw_numbers) > 1:
                multi_number_tags += 1

            for raw_number in raw_numbers:
                row_counts["number_candidates"] += 1

                number, number_format = normalize_number(
                    raw_number
                )

                number_formats[number_format] += 1

                if number is None:
                    add_example(number_format, raw_number)
                    continue

                area_code, classification = classify_number(
                    number
                )

                classifications[classification] += 1

                if area_code is None:
                    add_example(classification, raw_number)

                    if classification == "unknown_prefix":
                        unknown_prefixes[number[:4]] += 1

                    continue

                subscriber_length = (
                    len(number) - len(area_code)
                )

                location = (
                    longitude,
                    latitude,
                )

                observations_by_code[area_code] += 1

                numbers_by_code[area_code].add(number)

                locations_by_code[area_code].add(location)

                subscriber_lengths[area_code][
                    subscriber_length
                ] += 1

                number_locations[number].add(location)

    return {
        "row_counts": row_counts,
        "number_formats": number_formats,
        "classifications": classifications,
        "rejection_examples": rejection_examples,
        "unknown_prefixes": unknown_prefixes,
        "observations_by_code": observations_by_code,
        "numbers_by_code": numbers_by_code,
        "locations_by_code": locations_by_code,
        "subscriber_lengths": subscriber_lengths,
        "number_locations": number_locations,
        "multi_number_tags": multi_number_tags,
    }


# ---------------------------------------------------------------------------
# Inspection results
# ---------------------------------------------------------------------------

def print_results(results):
    row_counts = results["row_counts"]

    print_heading("GEOGRAPHIC FILTERING")

    print(f"Total raw observations: {row_counts['total']:,}")

    print(
        f"Inside Republic of Ireland: "
        f"{row_counts['inside_republic']:,}"
    )

    print(
        f"Outside Republic of Ireland: "
        f"{row_counts['outside_republic']:,}"
    )

    print(
        f"Tags containing multiple numbers: "
        f"{results['multi_number_tags']:,}"
    )

    print(
        f"Individual number candidates: "
        f"{row_counts['number_candidates']:,}"
    )

    print_heading("NUMBER FORMATS")

    print_counter(results["number_formats"])

    print_heading("NORMALIZED NUMBER CLASSIFICATIONS")

    print_counter(results["classifications"])

    print_heading("GEOGRAPHIC AREA CODE OBSERVATIONS")

    observations = results["observations_by_code"]
    numbers = results["numbers_by_code"]
    locations = results["locations_by_code"]
    lengths = results["subscriber_lengths"]

    print(
        f"{'Code':<8}"
        f"{'Observations':>14}"
        f"{'Numbers':>12}"
        f"{'Locations':>12}"
        f"  Subscriber lengths"
    )

    print("-" * 80)

    for code in sorted(AREA_CODES):
        length_summary = ", ".join(
            f"{length}: {count:,}"
            for length, count in sorted(
                lengths[code].items()
            )
        )

        print(
            f"{code:<8}"
            f"{observations[code]:>14,}"
            f"{len(numbers[code]):>12,}"
            f"{len(locations[code]):>12,}"
            f"  {length_summary or '-'}"
        )

    print("-" * 80)

    print(
        f"{'TOTAL':<8}"
        f"{sum(observations.values()):>14,}"
        f"{sum(len(v) for v in numbers.values()):>12,}"
        f"{sum(len(v) for v in locations.values()):>12,}"
    )

    print_heading("AREA CODE COVERAGE")

    represented = [
        code
        for code in AREA_CODES
        if observations[code] > 0
    ]

    missing = [
        code
        for code in AREA_CODES
        if observations[code] == 0
    ]

    sparse = [
        code
        for code in AREA_CODES
        if 0 < len(locations[code]) < 10
    ]

    print(f"Candidate area codes: {len(AREA_CODES)}")
    print(f"Represented area codes: {len(represented)}")
    print(f"Missing area codes: {len(missing)}")

    if missing:
        print("  " + ", ".join(sorted(missing)))

    print(f"\nArea codes with fewer than 10 locations: {len(sparse)}")

    for code in sorted(sparse):
        print(
            f"  {code}: "
            f"{len(locations[code])} locations"
        )

    print_heading("REPEATED TELEPHONE NUMBERS")

    location_counts = Counter(
        len(locations)
        for locations in results["number_locations"].values()
    )

    print(
        f"Unique geographic telephone numbers: "
        f"{len(results['number_locations']):,}"
    )

    print("\nNumber of distinct locations per telephone number:")

    for count, frequency in sorted(location_counts.items()):
        print(f"  {count:>4} locations: {frequency:>8,}")

    print_heading("UNKNOWN PREFIXES")

    if results["unknown_prefixes"]:
        for prefix, count in (
            results["unknown_prefixes"].most_common(30)
        ):
            print(f"  {prefix:<8} {count:>8,}")

    else:
        print("None")

    print_heading("REJECTED NUMBER EXAMPLES")

    for category, examples in sorted(
        results["rejection_examples"].items()
    ):
        print(f"\n{category}")

        for example in examples:
            print(f"  {example}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    started = time.perf_counter()

    print_heading("INPUT DATASETS")

    print(f"Observations: {INPUT_PATH.relative_to(ROOT)}")
    print(f"Boundary: {COUNTIES_PATH.relative_to(ROOT)}")

    boundary = load_national_boundary()

    results = inspect_observations(boundary)

    print_results(results)

    print_heading("INSPECTION COMPLETE")

    print(
        f"Elapsed: "
        f"{time.perf_counter() - started:.2f}s"
    )


if __name__ == "__main__":
    main()