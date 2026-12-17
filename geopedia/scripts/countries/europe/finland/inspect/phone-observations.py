"""
Inspect Finland's extracted OSM telephone observations.

Finnish numbers are dialled with a trunk 0, followed by an area code
(suuntanumero) of 1-2 digits and the subscriber number. Area codes are
stored without the trunk 0 ("9" Helsinki, "13" North Karelia).

Geographic area codes (Traficom numbering plan):
    2   Turku and Pori         13  North Karelia
    3   Häme                   14  Central Finland
    5   Kymi                   15  Mikkeli
    6   Vaasa                  16  Lapland
    8   Oulu                   17  Kuopio
    9   Helsinki               18  Åland
                               19  Uusimaa (outside Helsinki)

Mobile (04x, 050) and national numbers (010, 020, 029, 030, 0600, 0700,
071, 073, 075, 0800, ...) are classified and rejected. The national ranges
029 and 039 look like 02/03 numbers, so every 2-digit prefix is reported
with its regional spread to confirm which ones are geographic.

Normalizes common formats (+358, 00358, "+358 (0)9", spaces, dashes),
keeps observations inside Finland, and reports how each area code is
spread over the regions.

Inputs:
    data/intermediate/countries/finland/area-codes/
        raw-phone-observations.csv

    public/data/countries/finland/geojson/
        regions.geojson

Usage:
    python scripts/countries/europe/finland/inspect/phone-observations.py
"""

import csv
import json
import re
import sys

from collections import Counter, defaultdict
from pathlib import Path

from pyproj import Transformer
from shapely import STRtree
from shapely.geometry import Point, shape
from shapely.ops import transform, unary_union
from shapely.prepared import prep


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/finland/area-codes"

INPUT_PATH = DATA_DIR / "raw-phone-observations.csv"

REGIONS_PATH = ROOT / "public/data/countries/finland/geojson/regions.geojson"

MIN_NATIONAL_LENGTH = 5
MAX_NATIONAL_LENGTH = 10

NUMBER_SEPARATOR = re.compile(r"[;,/\n|]+")
ALLOWED_CHARACTERS = re.compile(r"^[+\d\s().\-]+$")

# Observations on bridges and quays can sit just outside the coastline.
BOUNDARY_BUFFER_M = 1000

TO_METRIC = Transformer.from_crs("EPSG:4326", "EPSG:3035", always_xy=True)

AREA_CODES = {
    "2": "Turku and Pori",
    "3": "Häme",
    "5": "Kymi",
    "6": "Vaasa",
    "8": "Oulu",
    "9": "Helsinki",
    "13": "North Karelia",
    "14": "Central Finland",
    "15": "Mikkeli",
    "16": "Lapland",
    "17": "Kuopio",
    "18": "Åland",
    "19": "Uusimaa",
}

# Non-geographic prefixes (without the trunk 0), checked longest first.
NON_GEOGRAPHIC_PREFIXES = {
    "4": "mobile",
    "50": "mobile",
    "10": "national",
    "20": "national",
    "29": "national",
    "30": "national",
    "39": "national",
    "60": "premium",
    "70": "premium",
    "71": "national",
    "73": "national",
    "75": "national",
    "800": "freephone",
}


def print_heading(title):
    print()
    print("=" * 70)
    print(title)
    print("=" * 70)


def normalize_number(raw_number):
    """Return (national significant number without the 0, format) or (None, reason)."""
    value = raw_number.strip()

    if not value:
        return None, "empty"

    if not ALLOWED_CHARACTERS.fullmatch(value):
        return None, "unsupported_characters"

    # "+358 (0)9 ..." keeps the trunk 0 in parentheses.
    value = re.sub(r"\(\s*0\s*\)", "", value)

    compact = re.sub(r"[\s().\-]", "", value)

    if compact.startswith("+358"):
        national = compact[4:]
        number_format = "international_plus358"
    elif compact.startswith("00358"):
        national = compact[5:]
        number_format = "international_00358"
    elif compact.startswith("+") or compact.startswith("00"):
        return None, "other_international"
    elif compact.startswith("0"):
        national = compact[1:]
        number_format = "domestic"
    elif compact.startswith("358") and len(compact) >= 3 + MIN_NATIONAL_LENGTH + 1:
        national = compact[3:]
        number_format = "missing_plus358"
    else:
        return None, "missing_trunk_prefix"

    if not national.isdigit():
        return None, "invalid_digits"

    # "+358 09 ..." with the trunk 0 kept.
    if national.startswith("0"):
        national = national[1:]

    if not MIN_NATIONAL_LENGTH <= len(national) <= MAX_NATIONAL_LENGTH:
        return None, f"length_{len(national)}"

    return national, number_format


def match_area_code(number):
    """Return (area code, None) or (None, rejection reason)."""
    for length in (3, 2, 1):
        prefix = number[:length]

        if prefix in NON_GEOGRAPHIC_PREFIXES:
            return None, f"non_geographic_{NON_GEOGRAPHIC_PREFIXES[prefix]}"

    for length in (1, 2):
        prefix = number[:length]

        if prefix in AREA_CODES:
            return prefix, None

    return None, "unknown_prefix"


def load_regions():
    data = json.loads(REGIONS_PATH.read_text(encoding="utf-8"))

    regions = [
        {
            "name": feature["properties"]["name"],
            "geometry": transform(TO_METRIC.transform, shape(feature["geometry"])),
        }
        for feature in data["features"]
    ]

    national = unary_union([region["geometry"] for region in regions])

    return regions, national


def iter_numbers(row):
    for value in NUMBER_SEPARATOR.split(row["value"]):
        value = value.strip()

        if value:
            yield value


def describe_spread(counter, limit=4):
    total = sum(counter.values())

    return ", ".join(
        f"{name} {count / total * 100:.0f}%"
        for name, count in counter.most_common(limit)
    )


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("FINLAND TELEPHONE OBSERVATIONS")

    print(f"Area codes: {len(AREA_CODES)}")

    regions, national = load_regions()

    boundary = prep(national.buffer(BOUNDARY_BUFFER_M))

    region_tree = STRtree([region["geometry"] for region in regions])

    statistics = Counter()
    formats = Counter()
    lengths = defaultdict(Counter)
    unknown_prefixes = Counter()
    observations = Counter()
    numbers = defaultdict(set)
    region_counts = defaultdict(Counter)
    prefix_regions = defaultdict(Counter)

    with INPUT_PATH.open("r", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            statistics["raw_rows"] += 1

            x, y = TO_METRIC.transform(
                float(row["longitude"]),
                float(row["latitude"]),
            )

            point = Point(x, y)

            if not boundary.contains(point):
                statistics["outside_finland"] += 1
                continue

            region_indices = region_tree.query(point, predicate="intersects")

            region = (
                regions[int(region_indices[0])]["name"]
                if len(region_indices)
                else "(coast buffer)"
            )

            for raw_number in iter_numbers(row):
                statistics["number_candidates"] += 1

                number, result = normalize_number(raw_number)

                if number is None:
                    statistics[result] += 1
                    continue

                formats[result] += 1

                prefix_regions[number[:2]][region] += 1

                code, reason = match_area_code(number)

                if code is None:
                    statistics[reason] += 1

                    if reason == "unknown_prefix":
                        unknown_prefixes[number[:3]] += 1

                    continue

                statistics["valid"] += 1

                observations[code] += 1
                numbers[code].add(number)
                region_counts[code][region] += 1
                lengths[code][len(number) - len(code)] += 1

    print_heading("VALIDATION")

    for key, count in statistics.most_common():
        print(f"  {key:<40} {count:>8,}")

    print("\nNumber formats:")

    for key, count in formats.most_common():
        print(f"  {key:<40} {count:>8,}")

    print("\nMost common unknown 3-digit prefixes:")

    for prefix, count in unknown_prefixes.most_common(15):
        print(f"  0{prefix:<8} {count:>6,}")

    print_heading("2-DIGIT PREFIXES BY REGION")

    print("(prefix, observations, top regions; national ranges spread widely)")

    for prefix in sorted(prefix_regions):
        counter = prefix_regions[prefix]
        total = sum(counter.values())

        if total < 5:
            continue

        status = "area code"

        for length in (2, 1):
            if prefix[:length] in NON_GEOGRAPHIC_PREFIXES:
                status = NON_GEOGRAPHIC_PREFIXES[prefix[:length]]
                break
        else:
            if prefix not in AREA_CODES and prefix[0] not in AREA_CODES:
                status = "unknown"

        print(f"  0{prefix:<4} {total:>6,}  {status:<10} {describe_spread(counter)}")

    print_heading("AREA CODE COVERAGE")

    missing = sorted(set(AREA_CODES) - set(observations), key=lambda code: code.ljust(2, "0"))

    print(f"Represented area codes: {len(observations)}/{len(AREA_CODES)}")
    print(f"Missing area codes: {len(missing)}")

    for code in missing:
        print(f"  0{code} {AREA_CODES[code]}")

    print("\nArea codes (code, name, observations, numbers, subscriber lengths, regions):")

    for code in sorted(AREA_CODES, key=lambda code: code.ljust(2, "0")):
        if not observations[code]:
            continue

        subscriber_lengths = ", ".join(
            f"{length}:{count}"
            for length, count in sorted(lengths[code].items())
        )

        print(
            f"  0{code:<3} {AREA_CODES[code]:<16} {observations[code]:>6,} "
            f"{len(numbers[code]):>6,}  [{subscriber_lengths}]"
        )
        print(f"        {describe_spread(region_counts[code], 6)}")

    print("\nInspection complete.")


if __name__ == "__main__":
    main()
