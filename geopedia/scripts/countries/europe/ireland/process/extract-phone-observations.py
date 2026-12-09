"""
Extract telephone number observations from Ireland's OSM PBF.

Extracts phone and fax tags from nodes and ways without applying
telephone numbering validation.

Northern Ireland observations are retained at this stage and
excluded during subsequent geographic filtering.

Input:
    data/raw/countries/ireland/
        ireland-and-northern-ireland-261208.osm.pbf

Output:
    data/intermediate/countries/ireland/area-codes/
        raw-phone-observations.csv

Usage:
    python scripts/countries/europe/ireland/process/extract-phone-observations.py
"""

import csv
import os
import time

from collections import Counter
from pathlib import Path

import osmium


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/raw/countries/ireland"
    / "ireland-and-northern-ireland-261208.osm.pbf"
)

OUTPUT_DIR = (
    ROOT
    / "data/intermediate/countries/ireland/area-codes"
)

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


# ---------------------------------------------------------------------------
# OSM extraction
# ---------------------------------------------------------------------------

class PhoneObservationHandler(osmium.SimpleHandler):
    def __init__(self, writer):
        super().__init__()

        self.writer = writer

        self.scanned_nodes = 0
        self.scanned_ways = 0
        self.scanned_relations = 0

        self.tagged_objects = Counter()
        self.observations_by_type = Counter()
        self.observations_by_tag = Counter()

        self.skipped_invalid_locations = Counter()
        self.skipped_relations = 0

        self.total_observations = 0

        self.started = time.perf_counter()

    def get_phone_tags(self, tags):
        values = []

        for key in PHONE_TAGS:
            value = tags.get(key)

            if value is None:
                continue

            value = value.strip()

            if value:
                values.append((key, value))

        return values

    def write_observations(
        self,
        osm_type,
        osm_id,
        longitude,
        latitude,
        phone_tags,
    ):
        for tag, value in phone_tags:
            self.writer.writerow({
                "osm_type": osm_type,
                "osm_id": osm_id,
                "longitude": f"{longitude:.7f}",
                "latitude": f"{latitude:.7f}",
                "tag": tag,
                "value": value,
            })

            self.observations_by_type[osm_type] += 1
            self.observations_by_tag[tag] += 1

            self.total_observations += 1

    def node(self, node):
        self.scanned_nodes += 1

        if self.scanned_nodes % 5_000_000 == 0:
            self.print_progress()

        phone_tags = self.get_phone_tags(node.tags)

        if not phone_tags:
            return

        self.tagged_objects["node"] += 1

        if not node.location.valid():
            self.skipped_invalid_locations["node"] += 1
            return

        self.write_observations(
            "node",
            node.id,
            node.location.lon,
            node.location.lat,
            phone_tags,
        )

    def way(self, way):
        self.scanned_ways += 1

        if self.scanned_ways % 1_000_000 == 0:
            self.print_progress()

        phone_tags = self.get_phone_tags(way.tags)

        if not phone_tags:
            return

        self.tagged_objects["way"] += 1

        coordinates = []

        for node in way.nodes:
            if node.location.valid():
                coordinates.append((
                    node.location.lon,
                    node.location.lat,
                ))

        if not coordinates:
            self.skipped_invalid_locations["way"] += 1
            return

        # Use the bounding-box center as a representative
        # location for the OSM way.
        longitudes = [
            coordinate[0]
            for coordinate in coordinates
        ]

        latitudes = [
            coordinate[1]
            for coordinate in coordinates
        ]

        longitude = (
            min(longitudes) + max(longitudes)
        ) / 2

        latitude = (
            min(latitudes) + max(latitudes)
        ) / 2

        self.write_observations(
            "way",
            way.id,
            longitude,
            latitude,
            phone_tags,
        )

    def relation(self, relation):
        self.scanned_relations += 1

        phone_tags = self.get_phone_tags(
            relation.tags
        )

        if phone_tags:
            self.tagged_objects["relation"] += 1
            self.skipped_relations += 1

    def print_progress(self):
        elapsed = (
            time.perf_counter() - self.started
        )

        print(
            f"Nodes: {self.scanned_nodes:>12,} | "
            f"Ways: {self.scanned_ways:>10,} | "
            f"Observations: {self.total_observations:>8,} | "
            f"Elapsed: {elapsed:.1f}s",
            flush=True,
        )


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

def print_heading(title):
    print()
    print("=" * 80)
    print(title)
    print("=" * 80)


def print_counter(counter):
    for key, count in sorted(counter.items()):
        print(f"  {key:<25} {count:>12,}")


def print_summary(handler):
    print_heading("OSM OBJECT COUNTS")

    print(f"Nodes scanned:     {handler.scanned_nodes:,}")
    print(f"Ways scanned:      {handler.scanned_ways:,}")
    print(f"Relations scanned: {handler.scanned_relations:,}")

    print_heading("OBJECTS WITH TELEPHONE TAGS")

    print_counter(handler.tagged_objects)

    print_heading("OBSERVATIONS BY OBJECT TYPE")

    print_counter(handler.observations_by_type)

    print_heading("OBSERVATIONS BY TAG")

    print_counter(handler.observations_by_tag)

    print_heading("SKIPPED OBJECTS")

    print("Invalid locations:")

    if handler.skipped_invalid_locations:
        print_counter(
            handler.skipped_invalid_locations
        )
    else:
        print("  None")

    print(
        "Relations with telephone tags: "
        f"{handler.skipped_relations:,}"
    )

    print_heading("OUTPUT SUMMARY")

    print(
        f"Total observations: "
        f"{handler.total_observations:,}"
    )

    print(
        f"Output: "
        f"{OUTPUT_PATH.relative_to(ROOT)}"
    )

    print(
        f"File size: "
        f"{OUTPUT_PATH.stat().st_size / 1e6:.4f} MB"
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    started = time.perf_counter()

    if not INPUT_PATH.is_file():
        raise FileNotFoundError(INPUT_PATH)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print_heading("INPUT DATASET")

    print(f"File: {INPUT_PATH.relative_to(ROOT)}")

    print(
        f"Size: "
        f"{INPUT_PATH.stat().st_size / 1e6:.2f} MB"
    )

    print_heading("EXTRACTING TELEPHONE OBSERVATIONS")

    with OUTPUT_PATH.open(
        "w",
        encoding="utf-8",
        newline="",
    ) as file:
        writer = csv.DictWriter(
            file,
            fieldnames=FIELD_NAMES,
        )

        writer.writeheader()

        handler = PhoneObservationHandler(
            writer
        )

        # Use a relative path to avoid the Windows Unicode
        # path issue encountered during UK processing.
        original_directory = Path.cwd()

        try:
            os.chdir(ROOT)

            handler.apply_file(
                str(INPUT_PATH.relative_to(ROOT)),
                locations=True,
                idx="flex_mem",
            )

        finally:
            os.chdir(original_directory)

    if handler.total_observations == 0:
        raise ValueError(
            "No telephone observations extracted"
        )

    print_summary(handler)

    print_heading("EXTRACTION COMPLETE")

    print(
        f"Elapsed: "
        f"{time.perf_counter() - started:.2f}s"
    )


if __name__ == "__main__":
    main()