"""
Extract named places from Sweden's OSM PBF.

The places are used to anchor sparse area codes at the towns their
official names refer to (process/filter-phone-observations.py).

Input:
    data/raw/countries/sweden/osm/
        sweden-261214.osm.pbf

Output:
    data/intermediate/countries/sweden/area-codes/
        places.csv

Usage:
    python scripts/countries/europe/sweden/process/extract-places.py
"""

import csv
import os
import sys
import time

from collections import Counter
from pathlib import Path

import osmium


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = ROOT / "data/raw/countries/sweden/osm/sweden-261214.osm.pbf"

OUTPUT_DIR = ROOT / "data/intermediate/countries/sweden/area-codes"

OUTPUT_PATH = OUTPUT_DIR / "places.csv"

PLACE_TYPES = (
    "city",
    "town",
    "village",
    "hamlet",
    "suburb",
    "island",
    "locality",
)

FIELD_NAMES = (
    "osm_id",
    "name",
    "place",
    "population",
    "longitude",
    "latitude",
)


class PlaceHandler(osmium.SimpleHandler):
    def __init__(self, writer):
        super().__init__()

        self.writer = writer
        self.counts = Counter()

    def node(self, node):
        place = node.tags.get("place")

        if place not in PLACE_TYPES:
            return

        name = node.tags.get("name")

        if not name or not node.location.valid():
            return

        self.writer.writerow({
            "osm_id": node.id,
            "name": name.strip(),
            "place": place,
            "population": node.tags.get("population", ""),
            "longitude": f"{node.location.lon:.7f}",
            "latitude": f"{node.location.lat:.7f}",
        })

        self.counts[place] += 1


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    started = time.perf_counter()

    print("=" * 70)
    print("SWEDEN PLACE EXTRACTION")
    print("=" * 70)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    with OUTPUT_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELD_NAMES)
        writer.writeheader()

        handler = PlaceHandler(writer)

        # libosmium can't open non-ASCII absolute paths on Windows.
        original_directory = Path.cwd()

        try:
            os.chdir(ROOT)
            handler.apply_file(str(INPUT_PATH.relative_to(ROOT)))

        finally:
            os.chdir(original_directory)

    print("\nPlaces by type:")

    for place, count in handler.counts.most_common():
        print(f"  {place:<10} {count:>8,}")

    print("\n" + "=" * 70)
    print("PROCESSING SUMMARY")
    print("=" * 70)

    print(f"Places: {sum(handler.counts.values()):,}")
    print(f"Output: {OUTPUT_PATH.relative_to(ROOT)}")
    print(f"Elapsed: {time.perf_counter() - started:.2f}s")


if __name__ == "__main__":
    main()
