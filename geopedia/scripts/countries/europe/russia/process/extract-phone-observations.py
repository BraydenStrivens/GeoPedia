"""
Extract telephone number observations from Russia's OSM PBF.

Extracts phone and fax tags from nodes and ways without applying
telephone numbering validation. Ways are placed at the centre of their
bounding box.

Russia's extract is too large to keep a location index for every node, so
pass 1 copies only the tagged nodes and ways (with the nodes the ways use)
into a small PBF, and pass 2 reads the observations from it.

Input:
    data/raw/countries/russia/osm/russia-261216.osm.pbf

Outputs:
    data/intermediate/countries/russia/area-codes/
        phone-objects.osm.pbf
        raw-phone-observations.csv

Usage:
    python scripts/countries/europe/russia/process/extract-phone-observations.py
"""

import csv
import os
import sys
import time

from collections import Counter
from pathlib import Path

import osmium


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = ROOT / "data/raw/countries/russia/osm/russia-261216.osm.pbf"

OUTPUT_DIR = ROOT / "data/intermediate/countries/russia/area-codes"

FILTERED_PATH = OUTPUT_DIR / "phone-objects.osm.pbf"
OUTPUT_PATH = OUTPUT_DIR / "raw-phone-observations.csv"

PHONE_TAGS = (
    "phone",
    "contact:phone",
    "fax",
    "contact:fax",
)

FIELD_NAMES = (
    "osm_type",
    "osm_id",
    "longitude",
    "latitude",
    "tag",
    "value",
)


def print_heading(title):
    print()
    print("=" * 70)
    print(title)
    print("=" * 70)


def relative(path):
    # libosmium cannot open non-ASCII absolute paths on Windows.
    return os.path.relpath(path)


def phone_tags(tags):
    values = []

    for key in PHONE_TAGS:
        value = tags.get(key)

        if value and value.strip():
            values.append((key, value.strip()))

    return values


def filter_objects():
    print_heading("PASS 1: FILTERING TAGGED OBJECTS")

    started = time.perf_counter()
    counts = Counter()

    with osmium.BackReferenceWriter(
        relative(FILTERED_PATH),
        ref_src=relative(INPUT_PATH),
        overwrite=True,
    ) as writer:
        processor = (
            osmium.FileProcessor(relative(INPUT_PATH), osmium.osm.NODE | osmium.osm.WAY)
            .with_filter(osmium.filter.KeyFilter(*PHONE_TAGS))
        )

        for obj in processor:
            counts["node" if obj.is_node() else "way"] += 1
            writer.add(obj)

    for kind, count in sorted(counts.items()):
        print(f"  Tagged {kind}s: {count:,}")

    print(f"Filtered file: {FILTERED_PATH.stat().st_size / 1e6:,.1f} MB")
    print(f"Elapsed: {time.perf_counter() - started:,.1f} s")


def extract_observations():
    print_heading("PASS 2: EXTRACTING OBSERVATIONS")

    started = time.perf_counter()

    by_type = Counter()
    by_tag = Counter()
    skipped = Counter()

    with OUTPUT_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELD_NAMES)
        writer.writeheader()

        processor = (
            osmium.FileProcessor(relative(FILTERED_PATH), osmium.osm.NODE | osmium.osm.WAY)
            .with_locations()
        )

        for obj in processor:
            tags = phone_tags(obj.tags)

            if not tags:
                continue

            if obj.is_node():
                osm_type = "node"

                if not obj.location.valid():
                    skipped[osm_type] += 1
                    continue

                longitude = obj.location.lon
                latitude = obj.location.lat
            else:
                osm_type = "way"

                locations = [node.location for node in obj.nodes if node.location.valid()]

                if not locations:
                    skipped[osm_type] += 1
                    continue

                longitudes = [location.lon for location in locations]
                latitudes = [location.lat for location in locations]

                longitude = (min(longitudes) + max(longitudes)) / 2
                latitude = (min(latitudes) + max(latitudes)) / 2

            for tag, value in tags:
                writer.writerow({
                    "osm_type": osm_type,
                    "osm_id": obj.id,
                    "longitude": f"{longitude:.7f}",
                    "latitude": f"{latitude:.7f}",
                    "tag": tag,
                    "value": value,
                })

                by_type[osm_type] += 1
                by_tag[tag] += 1

    print("Observations by object type:")

    for key, count in sorted(by_type.items()):
        print(f"  {key:<15} {count:>10,}")

    print("Observations by tag:")

    for key, count in sorted(by_tag.items()):
        print(f"  {key:<15} {count:>10,}")

    print(f"Skipped (no valid location): {dict(skipped) or 'none'}")
    print(f"Elapsed: {time.perf_counter() - started:,.1f} s")

    total = sum(by_type.values())

    if total == 0:
        raise ValueError("No telephone observations extracted.")

    return total


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    if not INPUT_PATH.is_file():
        raise FileNotFoundError(INPUT_PATH)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    started = time.perf_counter()

    filter_objects()
    total = extract_observations()

    print_heading("PROCESSING SUMMARY")

    print(f"Total observations: {total:,}")
    print(f"Output: {OUTPUT_PATH.relative_to(ROOT)}")
    print(f"File size: {OUTPUT_PATH.stat().st_size / 1e6:.2f} MB")
    print(f"Total elapsed: {time.perf_counter() - started:,.1f} s")


if __name__ == "__main__":
    main()
