"""
Derive geographic telephone area codes from Ofcom allocation data.

Uses explicitly formatted allocated number blocks to establish
geographic area code candidates and permitted subscriber lengths.

Investigates unspecified number lengths and overlapping area codes.

Input:
    data/raw/countries/united-kingdom/area-codes/
        consolidated-numbering-updates/S1.csv

Usage:
    python scripts/countries/europe/united-kingdom/inspect/geographic-area-codes.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import csv


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/raw/countries/united-kingdom/area-codes"
    / "consolidated-numbering-updates/S1.csv"
)

BLOCK_FIELD = "NMS Number Block: Number Block"
STATUS_FIELD = "Block Status"
LENGTH_FIELD = "Geographic Number Length"

NUMBER_FORMATS = {
    "2+8": (2, {8}),
    "3+7": (3, {7}),
    "4+6": (4, {6}),
    "4+5": (4, {5}),
    "5+5": (5, {5}),
    "5+4": (5, {4}),
    "Mixed 4+5 & 4+6": (4, {5, 6}),
}

CROWN_DEPENDENCY_CODES = {
    "01481": "Guernsey",
    "01534": "Jersey",
    "01624": "Isle of Man",
}


def read_blocks():
    """Read allocated number blocks from S1.csv."""

    records = []

    with INPUT_PATH.open(
        "r",
        encoding="utf-8-sig",
        newline="",
    ) as file:
        reader = csv.DictReader(file)

        for row in reader:
            status = row[STATUS_FIELD].strip()

            if status != "Allocated":
                continue

            block = "".join(
                row[BLOCK_FIELD].split()
            )

            number_format = row[LENGTH_FIELD].strip()

            if not block.isascii() or not block.isdigit():
                raise ValueError(
                    f"Invalid number block: {block!r}"
                )

            records.append({
                "block": block,
                "format": number_format,
            })

    return records


def derive_area_codes(records):
    """Derive candidate codes from explicit number formats."""

    area_codes = {}

    unspecified = []

    unexpected_formats = Counter()

    for record in records:
        block = record["block"]

        number_format = record["format"]

        if number_format == "(0)+10":
            unspecified.append(record)
            continue

        if number_format not in NUMBER_FORMATS:
            unexpected_formats[number_format] += 1
            continue

        code_length, subscriber_lengths = (
            NUMBER_FORMATS[number_format]
        )

        if len(block) < code_length:
            raise ValueError(
                f"Block too short: {block}"
            )

        area_code = "0" + block[:code_length]

        if area_code not in area_codes:
            area_codes[area_code] = {
                "subscriber_lengths": set(),
                "formats": Counter(),
                "explicit_blocks": 0,
                "unspecified_blocks": 0,
            }

        data = area_codes[area_code]

        data["subscriber_lengths"].update(
            subscriber_lengths
        )

        data["formats"][number_format] += 1

        data["explicit_blocks"] += 1

    if unexpected_formats:
        raise ValueError(
            f"Unexpected formats: {unexpected_formats}"
        )

    return area_codes, unspecified


def inspect_unspecified_blocks(
    area_codes,
    unspecified,
):
    """Find possible area codes for unspecified blocks."""

    unmatched = []

    ambiguous = []

    matched = 0

    for record in unspecified:
        block = "0" + record["block"]

        candidates = []

        for length in (3, 4, 5, 6):
            candidate = block[:length]

            if candidate not in area_codes:
                continue

            subscriber_length = 11 - len(candidate)

            if subscriber_length not in (
                area_codes[candidate]["subscriber_lengths"]
            ):
                continue

            candidates.append(candidate)

        if not candidates:
            unmatched.append(block)

        elif len(candidates) > 1:
            ambiguous.append((
                block,
                candidates,
            ))

        else:
            area_code = candidates[0]

            area_codes[area_code]["unspecified_blocks"] += 1

            matched += 1

    print("\nUNSPECIFIED NUMBER FORMATS")
    print("-" * 65)

    print(f"  Total blocks: {len(unspecified):,}")
    print(f"  Unique candidate: {matched:,}")
    print(f"  Ambiguous candidates: {len(ambiguous):,}")
    print(f"  No candidate: {len(unmatched):,}")

    if unmatched:
        prefix_counts = Counter(
            block[:5]
            for block in unmatched
        )

        print("\n  Unmatched block prefixes:")

        for prefix, count in sorted(
            prefix_counts.items()
        ):
            print(f"    {prefix}: {count:,}")

        print("\n  Unmatched block samples:")

        for block in sorted(unmatched)[:30]:
            print(f"    {block}")

    if ambiguous:
        candidate_counts = Counter(
            tuple(candidates)
            for _, candidates in ambiguous
        )

        print("\n  Ambiguous candidate combinations:")

        for candidates, count in sorted(
            candidate_counts.items()
        ):
            print(
                f"    {' / '.join(candidates)}: "
                f"{count:,}"
            )

        print("\n  Ambiguous block samples:")

        for block, candidates in sorted(ambiguous)[:30]:
            print(
                f"    {block}: "
                f"{', '.join(candidates)}"
            )


def inspect_overlapping_codes(area_codes):
    """Identify area codes sharing a shorter prefix."""

    print("\nOVERLAPPING AREA CODES")
    print("-" * 65)

    overlaps = defaultdict(list)

    for area_code in sorted(area_codes):
        for length in range(3, len(area_code)):
            prefix = area_code[:length]

            if prefix in area_codes:
                overlaps[prefix].append(area_code)

    for prefix, codes in sorted(overlaps.items()):
        print(
            f"  {prefix}: "
            f"{', '.join(codes)}"
        )

    print(
        f"\n  Shorter overlapping codes: "
        f"{len(overlaps):,}"
    )

    print(
        f"  Overlapping code pairs: "
        f"{sum(map(len, overlaps.values())):,}"
    )


def print_area_codes(area_codes):
    """Print all derived area code candidates."""

    print("\nDERIVED GEOGRAPHIC AREA CODES")
    print("-" * 65)

    for area_code, data in sorted(area_codes.items()):
        subscriber_lengths = ", ".join(
            str(length)
            for length in sorted(
                data["subscriber_lengths"]
            )
        )

        explicit = data["explicit_blocks"]

        unspecified = data["unspecified_blocks"]

        dependency = CROWN_DEPENDENCY_CODES.get(
            area_code
        )

        suffix = (
            f" | {dependency}"
            if dependency
            else ""
        )

        print(
            f"  {area_code} | "
            f"Subscriber lengths: {subscriber_lengths} | "
            f"Explicit: {explicit:,} | "
            f"Unspecified: {unspecified:,}"
            f"{suffix}"
        )


def print_summary(area_codes, records):
    """Print aggregate area code statistics."""

    length_counts = Counter()

    subscriber_counts = Counter()

    for area_code, data in area_codes.items():
        length_counts[len(area_code)] += 1

        lengths = tuple(
            sorted(data["subscriber_lengths"])
        )

        subscriber_counts[lengths] += 1

    dependency_codes = (
        set(area_codes)
        & set(CROWN_DEPENDENCY_CODES)
    )

    uk_codes = (
        set(area_codes)
        - dependency_codes
    )

    print("\n" + "=" * 65)
    print("FINAL SUMMARY")
    print("=" * 65)

    print(
        f"  Allocated number blocks: "
        f"{len(records):,}"
    )

    print(
        f"  Derived area code candidates: "
        f"{len(area_codes):,}"
    )

    print(
        f"  Crown Dependency codes: "
        f"{len(dependency_codes):,}"
    )

    print(
        f"  Remaining area code candidates: "
        f"{len(uk_codes):,}"
    )

    print("\nAREA CODE LENGTH DISTRIBUTION")

    for length, count in sorted(
        length_counts.items()
    ):
        print(
            f"  {length} digits including 0: "
            f"{count:,}"
        )

    print("\nSUBSCRIBER LENGTH DISTRIBUTION")

    for lengths, count in sorted(
        subscriber_counts.items()
    ):
        label = " / ".join(
            str(length)
            for length in lengths
        )

        print(f"  {label} digits: {count:,}")

    print("\nCROWN DEPENDENCIES")

    for area_code, name in sorted(
        CROWN_DEPENDENCY_CODES.items()
    ):
        status = (
            "Found"
            if area_code in area_codes
            else "Missing"
        )

        print(
            f"  {area_code}: {name} — {status}"
        )

    print("\nMAJOR CITY CODE VALIDATION")

    major_codes = {
        "020": "London",
        "023": "Southampton / Portsmouth",
        "024": "Coventry",
        "028": "Northern Ireland",
        "029": "Cardiff",
        "0113": "Leeds",
        "0114": "Sheffield",
        "0115": "Nottingham",
        "0116": "Leicester",
        "0117": "Bristol",
        "0118": "Reading",
        "0121": "Birmingham",
        "0131": "Edinburgh",
        "0141": "Glasgow",
        "0151": "Liverpool",
        "0161": "Manchester",
        "0191": "Tyneside / Wearside / Durham",
    }

    for area_code, name in major_codes.items():
        status = (
            "Found"
            if area_code in area_codes
            else "Missing"
        )

        print(
            f"  {area_code}: {name} — {status}"
        )


def main():
    print("UNITED KINGDOM GEOGRAPHIC AREA CODE INSPECTION")

    records = read_blocks()

    area_codes, unspecified = derive_area_codes(
        records
    )

    inspect_unspecified_blocks(
        area_codes,
        unspecified,
    )

    inspect_overlapping_codes(area_codes)

    print_area_codes(area_codes)

    print_summary(area_codes, records)


if __name__ == "__main__":
    main()