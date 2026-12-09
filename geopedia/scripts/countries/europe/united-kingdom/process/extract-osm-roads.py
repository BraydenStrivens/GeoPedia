"""
Extract numbered A and B roads from the United Kingdom OpenStreetMap
PBF dataset.

Input:
    data/raw/countries/united-kingdom/osm/
        united-kingdom-latest.osm.pbf

Output:
    data/intermediate/countries/united-kingdom/roads/
        osm-numbered-roads.geojson

Usage:
    python scripts/countries/europe/united-kingdom/process/extract-osm-roads.py
"""

import json
import re
import time
from collections import Counter
from pathlib import Path

import osmium


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/raw/countries/united-kingdom/osm"
    / "united-kingdom-latest.osm.pbf"
)

OUTPUT_PATH = (
    ROOT
    / "data/intermediate/countries/united-kingdom/roads"
    / "osm-numbered-roads.geojson"
)

ROAD_REF_PATTERN = re.compile(r"^([AB])\s*([1-9]\d*)$", re.IGNORECASE)

HIGHWAY_TYPES = {
    "motorway",
    "motorway_link",
    "trunk",
    "trunk_link",
    "primary",
    "primary_link",
    "secondary",
    "secondary_link",
    "tertiary",
    "tertiary_link",
    "unclassified",
    "residential",
    "service",
    "living_street",
    "road",
}


def parse_road_refs(raw_ref):
    """Extract unique, normalized A and B road references."""
    refs = set()

    for part in re.split(r"[;,/]", raw_ref):
        match = ROAD_REF_PATTERN.fullmatch(part.strip())

        if match is None:
            continue

        road_class = match.group(1).upper()
        number = match.group(2)

        refs.add(f"{road_class}{number}")

    return sorted(refs)


class RoadHandler(osmium.SimpleHandler):
    """Extract numbered road ways and stream them to GeoJSON."""

    def __init__(self, output_file):
        super().__init__()

        self.output_file = output_file

        self.total_ways = 0
        self.numbered_ways = 0
        self.written_features = 0
        self.invalid_geometries = 0
        self.multiple_ref_ways = 0

        self.road_refs = set()
        self.class_counts = Counter()
        self.zone_counts = Counter()
        self.highway_counts = Counter()

        self.first_feature = True

    def write_feature(self, feature):
        """Write a GeoJSON feature without retaining it in memory."""
        if not self.first_feature:
            self.output_file.write(",\n")

        json.dump(
            feature,
            self.output_file,
            ensure_ascii=False,
            separators=(",", ":"),
        )

        self.first_feature = False
        self.written_features += 1

    def way(self, way):
        self.total_ways += 1

        highway = way.tags.get("highway")
        raw_ref = way.tags.get("ref")

        if highway not in HIGHWAY_TYPES or not raw_ref:
            return

        refs = parse_road_refs(raw_ref)

        if not refs:
            return

        self.numbered_ways += 1

        if len(refs) > 1:
            self.multiple_ref_ways += 1

        coordinates = []

        for node in way.nodes:
            if not node.location.valid():
                self.invalid_geometries += 1
                return

            coordinate = [
                round(node.location.lon, 7),
                round(node.location.lat, 7),
            ]

            if not coordinates or coordinates[-1] != coordinate:
                coordinates.append(coordinate)

        if len(coordinates) < 2:
            self.invalid_geometries += 1
            return

        for ref in refs:
            road_class = ref[0]
            zone = ref[1]

            self.road_refs.add(ref)
            self.class_counts[road_class] += 1
            self.zone_counts[zone] += 1
            self.highway_counts[highway] += 1

            feature = {
                "type": "Feature",
                "id": f"{way.id}-{ref}",
                "properties": {
                    "osm_id": way.id,
                    "ref": ref,
                    "road_class": road_class,
                    "zone": zone,
                    "highway": highway,
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": coordinates,
                },
            }

            self.write_feature(feature)


def main():
    start_time = time.perf_counter()

    if not INPUT_PATH.exists():
        raise FileNotFoundError(INPUT_PATH)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    print("Extracting numbered UK roads")
    print(f"Input:  {INPUT_PATH.relative_to(ROOT)}")
    print(f"Output: {OUTPUT_PATH.relative_to(ROOT)}")
    print()

    with OUTPUT_PATH.open("w", encoding="utf-8") as output_file:
        output_file.write(
            '{"type":"FeatureCollection","features":[\n'
        )

        handler = RoadHandler(output_file)

        handler.apply_file(
            str(INPUT_PATH.relative_to(ROOT)),
            locations=True,
            idx="flex_mem",
        )

        output_file.write("\n]}\n")

    elapsed = time.perf_counter() - start_time
    size_mb = OUTPUT_PATH.stat().st_size / (1024 * 1024)

    print("EXTRACTION SUMMARY")
    print("=" * 60)

    print(f"Total OSM ways:       {handler.total_ways:,}")
    print(f"Numbered road ways:   {handler.numbered_ways:,}")
    print(f"Written features:     {handler.written_features:,}")
    print(f"Unique road refs:     {len(handler.road_refs):,}")
    print(f"Multiple-ref ways:    {handler.multiple_ref_ways:,}")
    print(f"Invalid geometries:   {handler.invalid_geometries:,}")

    print("\nROAD CLASSES")
    print("-" * 60)

    for road_class in ("A", "B"):
        unique_count = sum(
            ref.startswith(road_class)
            for ref in handler.road_refs
        )

        print(
            f"{road_class}: "
            f"{handler.class_counts[road_class]:,} features, "
            f"{unique_count:,} unique refs"
        )

    print("\nFIRST-DIGIT DISTRIBUTION")
    print("-" * 60)

    for zone in "123456789":
        unique_count = sum(
            ref[1] == zone
            for ref in handler.road_refs
        )

        print(
            f"Zone {zone}: "
            f"{handler.zone_counts[zone]:,} features, "
            f"{unique_count:,} unique refs"
        )

    print("\nHIGHWAY TYPES")
    print("-" * 60)

    for highway, count in handler.highway_counts.most_common():
        print(f"{highway:<20} {count:>12,}")

    print("\nPRINCIPAL A ROADS")
    print("-" * 60)

    for number in range(1, 10):
        ref = f"A{number}"
        status = "Found" if ref in handler.road_refs else "Missing"

        print(f"{ref}: {status}")

    print("\nOUTPUT")
    print("-" * 60)

    print(f"File size:    {size_mb:,.2f} MB")
    print(f"Elapsed time: {elapsed:,.2f} seconds")


if __name__ == "__main__":
    main()