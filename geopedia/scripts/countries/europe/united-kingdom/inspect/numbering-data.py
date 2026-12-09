"""
Inspect Ofcom geographic telephone numbering allocation data.

Reports number block formats, allocation statuses, geographic
number lengths, duplicate blocks, overlapping datasets, and
potential geographic information in the Notes column.

Inputs:
    data/raw/countries/united-kingdom/area-codes/
        consolidated-numbering-updates/
            S1.csv
            sabcde11_12.csv
            sabcde13.csv
            sabcde14.csv
            sabcde15.csv
            sabcde16.csv
            sabcde17.csv
            sabcde18.csv
            sabcde19.csv
            sabcde2.csv

Usage:
    python scripts/countries/europe/united-kingdom/inspect/numbering-data.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import csv
import re


ROOT = Path(__file__).resolve().parents[5]

INPUT_DIR = (
    ROOT
    / "data/raw/countries/united-kingdom/area-codes"
    / "consolidated-numbering-updates"
)

FILENAMES = [
    "S1.csv",
    "sabcde11_12.csv",
    "sabcde13.csv",
    "sabcde14.csv",
    "sabcde15.csv",
    "sabcde16.csv",
    "sabcde17.csv",
    "sabcde18.csv",
    "sabcde19.csv",
    "sabcde2.csv",
]

BLOCK_FIELD = "NMS Number Block: Number Block"
STATUS_FIELD = "Block Status"
LENGTH_FIELD = "Geographic Number Length"
NOTES_FIELD = "Notes"

REQUIRED_FIELDS = {
    BLOCK_FIELD,
    STATUS_FIELD,
    LENGTH_FIELD,
    NOTES_FIELD,
}

SAMPLE_LIMIT = 5

SPECIAL_PREFIXES = [
    "113",
    "121",
    "20",
    "23",
    "24",
    "28",
    "29",
    "1697",
    "16977",
    "15394",
    "15395",
    "17683",
    "17684",
    "19467",
]


def normalize_block(value):
    """Remove whitespace while preserving all digits."""

    return re.sub(r"\s+", "", value.strip())


def detect_encoding(path):
    """Determine whether the file can be decoded as UTF-8."""

    try:
        path.read_text(encoding="utf-8-sig")
        return "utf-8-sig"

    except UnicodeDecodeError:
        return "cp1252"


def print_counter(counter, indent="  "):
    """Print a frequency distribution."""

    for value, count in counter.most_common():
        print(f"{indent}{value!r}: {count:,}")


def add_sample(samples, key, value):
    """Retain a limited number of representative samples."""

    if len(samples[key]) < SAMPLE_LIMIT:
        samples[key].append(value)


def inspect_file(path):
    """Inspect an individual numbering allocation CSV."""

    encoding = detect_encoding(path)

    statuses = Counter()
    number_lengths = Counter()
    block_lengths = Counter()
    block_formats = Counter()

    blocks = Counter()

    block_metadata = defaultdict(set)

    length_samples = defaultdict(list)
    special_samples = defaultdict(list)

    invalid_blocks = []
    note_samples = []

    populated_notes = 0
    total_rows = 0

    with path.open(
        "r",
        encoding=encoding,
        newline="",
    ) as file:

        reader = csv.DictReader(file)

        missing_fields = (
            REQUIRED_FIELDS - set(reader.fieldnames or [])
        )

        if missing_fields:
            raise ValueError(
                f"{path.name}: missing fields {missing_fields}"
            )

        for row in reader:
            total_rows += 1

            raw_block = (row.get(BLOCK_FIELD) or "").strip()

            status = (row.get(STATUS_FIELD) or "").strip()

            number_length = (
                row.get(LENGTH_FIELD) or ""
            ).strip()

            notes = (row.get(NOTES_FIELD) or "").strip()

            block = normalize_block(raw_block)

            statuses[status] += 1

            number_lengths[number_length] += 1

            block_format = re.sub(
                r"\d",
                "X",
                raw_block,
            )

            block_formats[block_format] += 1

            if notes:
                populated_notes += 1

                if len(note_samples) < SAMPLE_LIMIT:
                    note_samples.append((raw_block, notes))

            if not block or not block.isascii() or not block.isdigit():
                if len(invalid_blocks) < SAMPLE_LIMIT:
                    invalid_blocks.append(raw_block)

                continue

            blocks[block] += 1

            block_lengths[len(block)] += 1

            block_metadata[block].add((
                status,
                number_length,
            ))

            add_sample(
                length_samples,
                number_length,
                (raw_block, status),
            )

            for prefix in SPECIAL_PREFIXES:
                if block.startswith(prefix):
                    add_sample(
                        special_samples,
                        prefix,
                        (
                            raw_block,
                            status,
                            number_length,
                        ),
                    )

    duplicate_blocks = {
        block: count
        for block, count in blocks.items()
        if count > 1
    }

    conflicting_blocks = {
        block: metadata
        for block, metadata in block_metadata.items()
        if len(metadata) > 1
    }

    print(f"\n{path.name}")
    print("-" * 65)

    print(f"  Encoding: {encoding}")
    print(f"  Rows: {total_rows:,}")
    print(f"  Unique numeric blocks: {len(blocks):,}")
    print(f"  Duplicate blocks: {len(duplicate_blocks):,}")
    print(f"  Conflicting blocks: {len(conflicting_blocks):,}")

    print(
        f"  Invalid block rows: "
        f"{total_rows - sum(blocks.values()):,}"
    )

    print(f"  Populated notes: {populated_notes:,}")

    print("\n  Allocation statuses:")
    print_counter(statuses, "    ")

    print("\n  Geographic number lengths:")
    print_counter(number_lengths, "    ")

    print("\n  Number block lengths:")
    print_counter(block_lengths, "    ")

    print("\n  Number block formats:")
    print_counter(block_formats, "    ")

    if invalid_blocks:
        print("\n  Invalid block samples:")

        for block in invalid_blocks:
            print(f"    {block!r}")

    if note_samples:
        print("\n  Note samples:")

        for block, notes in note_samples:
            print(f"    {block}: {notes[:200]}")

    return {
        "rows": total_rows,
        "blocks": blocks,
        "block_metadata": block_metadata,
        "statuses": statuses,
        "number_lengths": number_lengths,
        "block_lengths": block_lengths,
        "block_formats": block_formats,
        "length_samples": length_samples,
        "special_samples": special_samples,
        "populated_notes": populated_notes,
    }


def inspect_overlaps(results):
    """Compare exact blocks and parent-prefix coverage."""

    print("\nDATASET OVERLAPS")
    print("-" * 65)

    s1_blocks = set(results["S1.csv"]["blocks"])

    detailed_blocks = set()

    for filename, result in results.items():
        if filename == "S1.csv":
            continue

        detailed_blocks.update(result["blocks"])

    exact_overlap = s1_blocks & detailed_blocks

    parent_matches = 0
    exact_matches = 0
    unmatched = 0

    unmatched_samples = []

    for block in detailed_blocks:
        if block in s1_blocks:
            exact_matches += 1

        elif any(
            block[:length] in s1_blocks
            for length in range(1, len(block))
        ):
            parent_matches += 1

        else:
            unmatched += 1

            if len(unmatched_samples) < 20:
                unmatched_samples.append(block)

    print(f"  S1 unique blocks: {len(s1_blocks):,}")

    print(
        f"  Detailed unique blocks: "
        f"{len(detailed_blocks):,}"
    )

    print(f"  Exact overlap: {len(exact_overlap):,}")

    print(
        f"  Detailed blocks matching S1 exactly: "
        f"{exact_matches:,}"
    )

    print(
        f"  Detailed blocks with an S1 parent prefix: "
        f"{parent_matches:,}"
    )

    print(
        f"  Detailed blocks without an S1 match: "
        f"{unmatched:,}"
    )

    if unmatched_samples:
        print("\n  Unmatched block samples:")

        for block in sorted(unmatched_samples):
            print(f"    {block}")

    print("\n  Overlaps between detailed files:")

    filenames = [
        filename
        for filename in results
        if filename != "S1.csv"
    ]

    found_overlap = False

    for index, first in enumerate(filenames):
        first_blocks = set(results[first]["blocks"])

        for second in filenames[index + 1:]:
            second_blocks = set(results[second]["blocks"])

            overlap = first_blocks & second_blocks

            if overlap:
                found_overlap = True

                print(
                    f"    {first} / {second}: "
                    f"{len(overlap):,}"
                )

    if not found_overlap:
        print("    None")


def inspect_special_prefixes(results):
    """Print examples of short and overlapping geographic prefixes."""

    print("\nSPECIAL PREFIX SAMPLES")
    print("-" * 65)

    for prefix in SPECIAL_PREFIXES:
        print(f"\n  Prefix: 0{prefix}")

        found = False

        for filename, result in results.items():
            samples = result["special_samples"].get(prefix, [])

            if not samples:
                continue

            found = True

            print(f"    {filename}:")

            for block, status, number_length in samples:
                print(
                    f"      {block!r} | "
                    f"{status} | "
                    f"{number_length}"
                )

        if not found:
            print("    No matching blocks")


def print_summary(results):
    """Print aggregate statistics."""

    statuses = Counter()
    number_lengths = Counter()
    block_lengths = Counter()
    block_formats = Counter()

    unique_blocks = set()

    length_samples = defaultdict(list)

    total_rows = 0
    populated_notes = 0

    for result in results.values():
        total_rows += result["rows"]

        populated_notes += result["populated_notes"]

        statuses.update(result["statuses"])
        number_lengths.update(result["number_lengths"])
        block_lengths.update(result["block_lengths"])
        block_formats.update(result["block_formats"])

        unique_blocks.update(result["blocks"])

        for number_length, samples in result["length_samples"].items():
            for sample in samples:
                add_sample(
                    length_samples,
                    number_length,
                    sample,
                )

    print("\n" + "=" * 65)
    print("FINAL SUMMARY")
    print("=" * 65)

    print(f"  Files inspected: {len(results):,}")
    print(f"  Total rows: {total_rows:,}")
    print(f"  Unique numeric blocks: {len(unique_blocks):,}")
    print(f"  Populated notes: {populated_notes:,}")

    print("\nALLOCATION STATUSES")
    print_counter(statuses)

    print("\nGEOGRAPHIC NUMBER LENGTHS")
    print_counter(number_lengths)

    print("\nNUMBER BLOCK LENGTHS")
    print_counter(block_lengths)

    print("\nNUMBER BLOCK FORMATS")
    print_counter(block_formats)

    print("\nGEOGRAPHIC NUMBER LENGTH SAMPLES")

    for number_length, samples in sorted(length_samples.items()):
        print(f"\n  {number_length!r}:")

        for block, status in samples:
            print(f"    {block!r} | {status}")


def main():
    print("UNITED KINGDOM NUMBERING DATA INSPECTION")

    results = {}

    for filename in FILENAMES:
        path = INPUT_DIR / filename

        if not path.is_file():
            raise FileNotFoundError(path)

        results[filename] = inspect_file(path)

    inspect_overlaps(results)

    inspect_special_prefixes(results)

    print_summary(results)


if __name__ == "__main__":
    main()