"""
Extract and inspect Finland's numbered OpenStreetMap roads.

Finnish road references on highway ways are plain numbers:

    1-2 digits:  main roads (valtatiet 1-29, kantatiet 40-99)
    3 digits:    regional roads (seututiet 100-999)
    4-5 digits:  connecting roads (yhdystiet 1000-19999)

The first digit of the 3- and 4-digit roads follows nine zones from the
south coast (1) to Lapland (9). 5-digit roads (11000-19999) are counted
for comparison. Åland has its own numbering and is excluded later.

Plain numbers on paths and service ways are extracted here and filtered
out in road-distribution.py.

European routes ("E 75") are counted but not extracted.

Inputs:
    data/raw/countries/finland/osm/finland-261216.osm.pbf

Outputs:
    data/intermediate/countries/finland/road-numbering/
        raw-numbered-roads.geojson

Usage:
    python scripts/countries/europe/finland/inspect/road-numbers.py
"""

import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import osmium
from pyproj import Transformer


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = ROOT / "data/raw/countries/finland/osm/finland-261216.osm.pbf"

OUTPUT_DIR = ROOT / "data/intermediate/countries/finland/road-numbering"
OUTPUT_PATH = OUTPUT_DIR / "raw-numbered-roads.geojson"

REFERENCE_PATTERN = re.compile(r"^[0-9]{1,5}$")
EUROPEAN_PATTERN = re.compile(r"^E\s*[0-9]+$", re.IGNORECASE)
REFERENCE_SEPARATOR = re.compile(r"[;,/]")

TO_METRIC = Transformer.from_crs("EPSG:4326", "EPSG:3035", always_xy=True)


def print_heading(title):
    print()
    print("=" * 70)
    print(title)
    print("=" * 70)


def parse_references(raw_reference):
    """Split a ref tag into numeric references, European routes and rejects."""
    references = []
    european = []
    rejected = []

    for token in REFERENCE_SEPARATOR.split(raw_reference):
        token = token.strip()

        if not token:
            continue

        if REFERENCE_PATTERN.fullmatch(token):
            number = str(int(token))

            if number not in references:
                references.append(number)
        elif EUROPEAN_PATTERN.fullmatch(token):
            european.append(token)
        else:
            rejected.append(token)

    return references, european, rejected


def metric_length_km(coordinates):
    xs, ys = TO_METRIC.transform(
        [coordinate[0] for coordinate in coordinates],
        [coordinate[1] for coordinate in coordinates],
    )

    length = 0.0

    for index in range(1, len(xs)):
        dx = xs[index] - xs[index - 1]
        dy = ys[index] - ys[index - 1]
        length += (dx * dx + dy * dy) ** 0.5

    return length / 1000


class RoadHandler(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()

        self.way_count = 0
        self.highway_way_count = 0
        self.referenced_way_count = 0
        self.accepted_way_count = 0
        self.european_only_way_count = 0
        self.unrecognized_way_count = 0
        self.invalid_geometry_count = 0
        self.multiple_reference_way_count = 0

        self.rejected_references = Counter()
        self.features = []

    def way(self, way):
        self.way_count += 1

        highway = way.tags.get("highway")

        if not highway:
            return

        self.highway_way_count += 1

        raw_reference = way.tags.get("ref")

        if not raw_reference:
            return

        self.referenced_way_count += 1

        references, european, rejected = parse_references(raw_reference)
        self.rejected_references.update(rejected)

        if not references:
            if european:
                self.european_only_way_count += 1
            else:
                self.unrecognized_way_count += 1
            return

        coordinates = []

        try:
            for node in way.nodes:
                coordinate = (
                    round(node.location.lon, 7),
                    round(node.location.lat, 7),
                )

                if not coordinates or coordinates[-1] != coordinate:
                    coordinates.append(coordinate)
        except osmium.InvalidLocationError:
            self.invalid_geometry_count += 1
            return

        if len(coordinates) < 2:
            self.invalid_geometry_count += 1
            return

        length_km = metric_length_km(coordinates)

        if length_km <= 0:
            self.invalid_geometry_count += 1
            return

        self.accepted_way_count += 1

        if len(references) > 1:
            self.multiple_reference_way_count += 1

        for number in references:
            self.features.append({
                "type": "Feature",
                "id": f"{way.id}-{number}",
                "properties": {
                    "osm_id": str(way.id),
                    "ref": number,
                    "raw_ref": raw_reference,
                    "digits": len(number),
                    "prefix": number[0],
                    "highway": highway,
                    "length_km": round(length_km, 6),
                    "reference_count": len(references),
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": coordinates,
                },
            })


def print_extraction_summary(handler):
    print_heading("OSM EXTRACTION SUMMARY")

    print(f"Ways:                      {handler.way_count:,}")
    print(f"Highway ways:              {handler.highway_way_count:,}")
    print(f"Highway ways with ref:     {handler.referenced_way_count:,}")
    print(f"Accepted numbered ways:    {handler.accepted_way_count:,}")
    print(f"European-route-only ways:  {handler.european_only_way_count:,}")
    print(f"Unrecognized ref ways:     {handler.unrecognized_way_count:,}")
    print(f"Invalid geometries:        {handler.invalid_geometry_count:,}")
    print(f"Multiple-reference ways:   {handler.multiple_reference_way_count:,}")
    print(f"Reference rows:            {len(handler.features):,}")


def print_length_breakdown(features):
    print_heading("NUMBER LENGTH BREAKDOWN")

    rows = Counter()
    lengths = defaultdict(float)
    references = defaultdict(set)
    highways = defaultdict(lambda: defaultdict(float))

    for feature in features:
        properties = feature["properties"]
        digits = properties["digits"]

        rows[digits] += 1
        lengths[digits] += properties["length_km"]
        references[digits].add(properties["ref"])
        highways[digits][properties["highway"]] += properties["length_km"]

    for digits in sorted(rows):
        print(
            f"{digits} digits: {rows[digits]:>7,} rows, "
            f"{len(references[digits]):>5,} refs, "
            f"{lengths[digits]:>10,.1f} km"
        )

        top = sorted(
            highways[digits].items(),
            key=lambda item: item[1],
            reverse=True,
        )[:6]

        print(
            "          "
            + ", ".join(f"{highway} {km:,.0f} km" for highway, km in top)
        )


def print_prefix_geography(features):
    print_heading("FIRST DIGIT BY NUMBER LENGTH (length-weighted centre and spread)")

    groups = defaultdict(lambda: {
        "km": 0.0,
        "refs": set(),
        "lon": 0.0,
        "lat": 0.0,
        "lat_min": 90.0,
        "lat_max": -90.0,
    })

    for feature in features:
        properties = feature["properties"]
        coordinates = feature["geometry"]["coordinates"]
        lon, lat = coordinates[len(coordinates) // 2]
        km = properties["length_km"]

        group = groups[(properties["digits"], properties["prefix"])]
        group["km"] += km
        group["refs"].add(properties["ref"])
        group["lon"] += lon * km
        group["lat"] += lat * km
        group["lat_min"] = min(group["lat_min"], lat)
        group["lat_max"] = max(group["lat_max"], lat)

    print(
        f"{'Digits':>6} {'First':>5} {'Refs':>6} {'Km':>10} "
        f"{'Lon':>7} {'Lat':>7} {'Lat range':>15}"
    )

    for (digits, prefix), group in sorted(groups.items()):
        km = group["km"]

        print(
            f"{digits:>6} {prefix:>5} {len(group['refs']):>6,} "
            f"{km:>10,.1f} {group['lon'] / km:>7.2f} {group['lat'] / km:>7.2f} "
            f"{group['lat_min']:>7.2f}-{group['lat_max']:<7.2f}"
        )


def print_rejected_references(handler):
    print_heading("REJECTED REFERENCE TOKENS (top 25)")

    for token, count in handler.rejected_references.most_common(25):
        print(f"{count:>6,} {token!r}")


def write_geojson(features):
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    collection = {
        "type": "FeatureCollection",
        "features": features,
    }

    OUTPUT_PATH.write_text(
        json.dumps(
            collection,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    size_mb = OUTPUT_PATH.stat().st_size / (1024 * 1024)

    print_heading("OUTPUT")
    print(f"Wrote {len(features):,} features to {OUTPUT_PATH.relative_to(ROOT)}")
    print(f"Size: {size_mb:,.2f} MB")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    if not INPUT_PATH.exists():
        raise FileNotFoundError(INPUT_PATH)

    start_time = time.perf_counter()

    handler = RoadHandler()
    # libosmium cannot open non-ASCII absolute paths on Windows, so pass a relative one.
    handler.apply_file(
        os.path.relpath(INPUT_PATH),
        locations=True,
        idx="flex_mem",
    )

    print_extraction_summary(handler)
    print_length_breakdown(handler.features)
    print_prefix_geography(handler.features)
    print_rejected_references(handler)
    write_geojson(handler.features)

    elapsed = time.perf_counter() - start_time

    print_heading("INSPECTION SUMMARY")
    print(f"Numbered reference rows: {len(handler.features):,}")
    print(f"Elapsed time: {elapsed:,.1f} seconds")


if __name__ == "__main__":
    main()
