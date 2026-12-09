"""
Extract geographic telephone observations and settlements from UK OSM data.

Validates telephone numbers against Ofcom allocated number blocks.
Retains repeated telephone numbers for subsequent spatial filtering.

Inputs:
    data/raw/countries/united-kingdom/osm/
        united-kingdom-latest.osm.pbf

    data/raw/countries/united-kingdom/area-codes/
        consolidated-numbering-updates/S1.csv

Outputs:
    data/intermediate/countries/united-kingdom/area-codes/
        osm-phone-points.geojson
        osm-settlements.geojson
        osm-extraction-report.txt

Usage:
    python scripts/countries/europe/united-kingdom/process/extract-osm-area-code-points.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import csv
import importlib.util
import json
import math
import re
import time

import osmium


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/raw/countries/united-kingdom/osm"
    / "united-kingdom-latest.osm.pbf"
)

OUTPUT_DIR = (
    ROOT
    / "data/intermediate/countries/united-kingdom"
    / "area-codes"
)

NUMBERING_SCRIPT = (
    Path(__file__).resolve().parent.parent
    / "inspect/geographic-area-codes.py"
)

PHONE_TAGS = (
    "phone",
    "contact:phone",
    "fax",
    "contact:fax",
)

SETTLEMENT_TYPES = {
    "city",
    "town",
    "village",
    "hamlet",
    "isolated_dwelling",
    "suburb",
    "locality",
}

EXPECTED_AREA_CODE_COUNT = 608

PROGRESS_INTERVAL = 25_000

SAMPLE_LIMIT = 20


def load_numbering_module():
    """Load the existing Ofcom inspection module."""

    spec = importlib.util.spec_from_file_location(
        "uk_numbering",
        NUMBERING_SCRIPT,
    )

    if spec is None or spec.loader is None:
        raise ImportError(NUMBERING_SCRIPT)

    module = importlib.util.module_from_spec(spec)

    spec.loader.exec_module(module)

    return module


class NumberingLookup:
    """Validate telephone numbers using Ofcom number blocks."""

    def __init__(self):
        module = load_numbering_module()

        records = module.read_blocks()

        area_codes, unspecified = (
            module.derive_area_codes(records)
        )

        self.area_codes = area_codes

        self.dependency_codes = set(
            module.CROWN_DEPENDENCY_CODES
        )

        self.uk_codes = (
            set(area_codes) - self.dependency_codes
        )

        self.blocks = {}

        self.block_statuses = {}

        self.statistics = Counter()

        for record in records:
            block = record["block"]

            number_format = record["format"]

            if number_format == "(0)+10":
                continue

            code_length, subscriber_lengths = (
                module.NUMBER_FORMATS[number_format]
            )

            area_code = "0" + block[:code_length]

            self.blocks[block] = {
                "area_code": area_code,
                "subscriber_lengths": subscriber_lengths,
                "match_type": "explicit",
            }

            self.statistics["explicit_blocks"] += 1

        for record in unspecified:
            block = record["block"]

            national_block = "0" + block

            candidates = []

            for length in (3, 4, 5, 6):
                candidate = national_block[:length]

                if candidate not in area_codes:
                    continue

                subscriber_length = 11 - len(candidate)

                if subscriber_length not in (
                    area_codes[candidate]["subscriber_lengths"]
                ):
                    continue

                candidates.append(candidate)

            if len(candidates) == 1:
                area_code = candidates[0]

                self.blocks[block] = {
                    "area_code": area_code,
                    "subscriber_lengths": {
                        11 - len(area_code)
                    },
                    "match_type": "inferred",
                }

                self.statistics["inferred_blocks"] += 1

            elif len(candidates) > 1:
                self.blocks[block] = None

                self.statistics["ambiguous_blocks"] += 1

            else:
                self.blocks[block] = None

                self.statistics["unmatched_blocks"] += 1

        # Retain statuses for non-allocated blocks so that
        # rejected numbers can be classified accurately.
        with module.INPUT_PATH.open(
            "r",
            encoding="utf-8-sig",
            newline="",
        ) as file:

            reader = csv.DictReader(file)

            for row in reader:
                block = "".join(
                    row[module.BLOCK_FIELD].split()
                )

                status = row[module.STATUS_FIELD].strip()

                self.block_statuses[block] = status

        self.block_lengths = sorted(
            {
                len(block)
                for block in self.block_statuses
            },
            reverse=True,
        )

        if len(self.uk_codes) != EXPECTED_AREA_CODE_COUNT:
            raise ValueError(
                f"Expected {EXPECTED_AREA_CODE_COUNT} UK codes, "
                f"found {len(self.uk_codes)}"
            )

    def match(self, number):
        """Match a normalized national telephone number."""

        if not number.startswith(("01", "02")):
            return None, "non_geographic"

        national_number = number[1:]

        for length in self.block_lengths:
            if length > len(national_number):
                continue

            block = national_number[:length]

            if block not in self.block_statuses:
                continue

            status = self.block_statuses[block]

            if status != "Allocated":
                return None, f"block_{status.lower()}"

            metadata = self.blocks.get(block)

            if metadata is None:
                return None, "ambiguous_or_unmatched_block"

            area_code = metadata["area_code"]

            subscriber_length = (
                len(number) - len(area_code)
            )

            if subscriber_length not in (
                metadata["subscriber_lengths"]
            ):
                return None, "invalid_subscriber_length"

            if area_code in self.dependency_codes:
                return None, "crown_dependency"

            return {
                "area_code": area_code,
                "number_block": block,
                "match_type": metadata["match_type"],
            }, "accepted"

        return None, "unknown_number_block"


def normalize_phone(raw):
    """Normalize a complete UK telephone number."""

    value = raw.strip()

    if not value:
        return None, "empty"

    value = re.sub(
        r"^tel:",
        "",
        value,
        flags=re.IGNORECASE,
    ).strip()

    # Remove explicitly marked telephone extensions.
    value = re.sub(
        r"\s*(?:ext(?:ension)?\.?|x|#)\s*\d+\s*$",
        "",
        value,
        flags=re.IGNORECASE,
    )

    # Remove the optional national trunk prefix from
    # internationally formatted numbers.
    value = re.sub(
        r"^(\+44|0044)\s*\(0\)",
        r"\1",
        value,
    )

    if not re.fullmatch(
        r"[+0-9\s().\-]+",
        value,
    ):
        return None, "unsupported_format"

    value = re.sub(
        r"[\s().\-]",
        "",
        value,
    )

    if value.startswith("+44"):
        value = "0" + value[3:].removeprefix("0")

    elif value.startswith("0044"):
        value = "0" + value[4:].removeprefix("0")

    elif value.startswith("+") or value.startswith("00"):
        return None, "foreign_number"

    elif not value.startswith("0"):
        return None, "missing_national_prefix"

    if not value.isascii() or not value.isdigit():
        return None, "invalid_characters"

    if value.startswith("07"):
        return None, "07_number"

    if not value.startswith(("01", "02")):
        return None, "non_geographic"

    if len(value) not in (10, 11):
        return None, "invalid_number_length"

    return value, "normalized"


def split_phone_values(value):
    """Split explicitly separated telephone numbers."""

    return [
        part.strip()
        for part in re.split(r"[;,/\n|]+", value)
        if part.strip()
    ]


class GeoJSONWriter:
    """Write a GeoJSON FeatureCollection incrementally."""

    def __init__(self, path):
        self.path = path

        self.temp_path = path.with_suffix(
            path.suffix + ".tmp"
        )

        self.file = None

        self.count = 0

    def __enter__(self):
        self.file = self.temp_path.open(
            "w",
            encoding="utf-8",
        )

        self.file.write(
            '{"type":"FeatureCollection","features":[\n'
        )

        return self

    def write(self, feature):
        if self.count:
            self.file.write(",\n")

        json.dump(
            feature,
            self.file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

        self.count += 1

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is None:
            self.file.write("\n]}\n")

        self.file.close()

        if exc_type is None:
            self.temp_path.replace(self.path)

        else:
            self.temp_path.unlink(missing_ok=True)


def make_point_feature(
    feature_id,
    lon,
    lat,
    properties,
):
    """Construct a GeoJSON point feature."""

    return {
        "type": "Feature",
        "id": feature_id,
        "geometry": {
            "type": "Point",
            "coordinates": [
                round(lon, 7),
                round(lat, 7),
            ],
        },
        "properties": properties,
    }


def valid_coordinates(lon, lat):
    """Reject missing or invalid coordinates."""

    return (
        math.isfinite(lon)
        and math.isfinite(lat)
        and -180 <= lon <= 180
        and -90 <= lat <= 90
    )


class ExtractionHandler(osmium.SimpleHandler):
    """Extract telephone observations and settlements."""

    def __init__(
        self,
        lookup,
        phone_writer,
        settlement_writer,
    ):
        super().__init__()

        self.lookup = lookup

        self.phone_writer = phone_writer

        self.settlement_writer = settlement_writer

        self.statistics = Counter()

        self.rejections = Counter()

        self.rejection_samples = defaultdict(list)

        self.area_code_counts = Counter()

        self.area_code_numbers = defaultdict(set)

        self.number_counts = Counter()

        self.number_bounds = {}

        self.settlement_counts = Counter()

        self.source_counts = Counter()

        self.tag_counts = Counter()

        self.match_counts = Counter()

        self.seen_area_ids = set()

        self.start_time = time.perf_counter()

    def is_relevant(self, tags):
        return (
            any(tag in tags for tag in PHONE_TAGS)
            or tags.get("place") in SETTLEMENT_TYPES
        )

    def record_rejection(self, reason, raw):
        self.rejections[reason] += 1

        samples = self.rejection_samples[reason]

        if len(samples) < SAMPLE_LIMIT:
            samples.append(raw[:150])

    def record_number_location(
        self,
        number,
        lon,
        lat,
    ):
        self.number_counts[number] += 1

        if number not in self.number_bounds:
            self.number_bounds[number] = [
                lon, lat, lon, lat
            ]

            return

        bounds = self.number_bounds[number]

        bounds[0] = min(bounds[0], lon)
        bounds[1] = min(bounds[1], lat)
        bounds[2] = max(bounds[2], lon)
        bounds[3] = max(bounds[3], lat)

    def extract_phones(
        self,
        tags,
        osm_type,
        osm_id,
        lon,
        lat,
    ):
        present_tags = [
            tag
            for tag in PHONE_TAGS
            if tags.get(tag)
        ]

        if not present_tags:
            return

        self.statistics["elements_with_phone_tags"] += 1

        normalized_numbers = {}

        for tag in present_tags:
            self.tag_counts[tag] += 1

            for raw in split_phone_values(tags[tag]):
                self.statistics["raw_phone_values"] += 1

                number, reason = normalize_phone(raw)

                if number is None:
                    self.record_rejection(reason, raw)
                    continue

                normalized_numbers.setdefault(
                    number,
                    set(),
                ).add(tag)

        for number, source_tags in (
            normalized_numbers.items()
        ):
            self.statistics["unique_element_numbers"] += 1

            metadata, reason = self.lookup.match(number)

            if metadata is None:
                self.record_rejection(reason, number)
                continue

            area_code = metadata["area_code"]

            feature_id = (
                f"{osm_type}/{osm_id}/{number}"
            )

            properties = {
                "area_code": area_code,
                "phone": number,
                "number_block": metadata["number_block"],
                "match_type": metadata["match_type"],
                "source_tags": sorted(source_tags),
                "osm_type": osm_type,
                "osm_id": osm_id,
            }

            for tag in (
                "name",
                "brand",
                "operator",
                "amenity",
                "shop",
                "office",
                "tourism",
                "healthcare",
            ):
                value = tags.get(tag)

                if value:
                    properties[tag] = value

            feature = make_point_feature(
                feature_id,
                lon,
                lat,
                properties,
            )

            self.phone_writer.write(feature)

            self.area_code_counts[area_code] += 1

            self.area_code_numbers[area_code].add(
                number
            )

            self.record_number_location(
                number,
                lon,
                lat,
            )

            self.source_counts[osm_type] += 1

            self.match_counts[
                metadata["match_type"]
            ] += 1

            self.statistics["accepted_observations"] += 1

            count = self.statistics[
                "accepted_observations"
            ]

            if count % PROGRESS_INTERVAL == 0:
                elapsed = (
                    time.perf_counter()
                    - self.start_time
                )

                print(
                    f"  Observations: {count:,} | "
                    f"Codes: {len(self.area_code_counts):,} | "
                    f"Elapsed: {elapsed / 60:.1f} min",
                    flush=True,
                )

    def extract_settlement(
        self,
        tags,
        osm_type,
        osm_id,
        lon,
        lat,
    ):
        place = tags.get("place")

        name = tags.get("name")

        if place not in SETTLEMENT_TYPES or not name:
            return

        properties = {
            "name": name,
            "place": place,
            "osm_type": osm_type,
            "osm_id": osm_id,
        }

        for tag in (
            "name:en",
            "name:cy",
            "name:gd",
            "name:ga",
            "population",
            "wikidata",
            "alt_name",
            "official_name",
        ):
            value = tags.get(tag)

            if value:
                properties[tag] = value

        feature = make_point_feature(
            f"{osm_type}/{osm_id}",
            lon,
            lat,
            properties,
        )

        self.settlement_writer.write(feature)

        self.settlement_counts[place] += 1

    def extract(
        self,
        tags,
        osm_type,
        osm_id,
        lon,
        lat,
    ):
        if not valid_coordinates(lon, lat):
            self.statistics["invalid_coordinates"] += 1
            return

        self.extract_phones(
            tags,
            osm_type,
            osm_id,
            lon,
            lat,
        )

        self.extract_settlement(
            tags,
            osm_type,
            osm_id,
            lon,
            lat,
        )

    def node(self, node):
        if not self.is_relevant(node.tags):
            return

        self.statistics["relevant_nodes"] += 1

        if not node.location.valid():
            self.statistics["invalid_node_locations"] += 1
            return

        self.extract(
            node.tags,
            "node",
            node.id,
            node.location.lon,
            node.location.lat,
        )

    def way(self, way):
        if not self.is_relevant(way.tags):
            return

        self.statistics["relevant_ways"] += 1

        coordinates = []

        for node in way.nodes:
            if node.location.valid():
                coordinates.append((
                    node.location.lon,
                    node.location.lat,
                ))

        if not coordinates:
            self.statistics["missing_way_locations"] += 1
            return

        if (
            len(coordinates) > 1
            and coordinates[0] == coordinates[-1]
        ):
            coordinates.pop()

        lon = sum(
            point[0] for point in coordinates
        ) / len(coordinates)

        lat = sum(
            point[1] for point in coordinates
        ) / len(coordinates)

        self.extract(
            way.tags,
            "way",
            way.id,
            lon,
            lat,
        )

    def relation(self, relation):
        if self.is_relevant(relation.tags):
            self.statistics["relevant_relations"] += 1

    def area(self, area):
        # Ways have already been processed by way().
        # Only extract assembled relation geometries here.
        if area.from_way():
            return

        if not self.is_relevant(area.tags):
            return

        osm_id = area.orig_id()

        if osm_id in self.seen_area_ids:
            return

        from shapely import wkb

        try:
            factory = osmium.geom.WKBFactory()

            geometry = wkb.loads(
                factory.create_multipolygon(area),
                hex=True,
            )

            if geometry.is_empty:
                self.statistics["empty_relation_geometry"] += 1
                return

            point = geometry.representative_point()

        except Exception:
            self.statistics["relation_geometry_errors"] += 1
            return

        self.seen_area_ids.add(osm_id)

        self.statistics["assembled_relations"] += 1

        self.extract(
            area.tags,
            "relation",
            osm_id,
            point.x,
            point.y,
        )


def print_counter(file, title, counter):
    """Write a counter to the extraction report."""

    print(f"\n{title}", file=file)

    for key, count in counter.most_common():
        print(f"  {key}: {count:,}", file=file)


def approximate_spread_km(bounds):
    """Estimate the diagonal of a number's location bounds."""

    min_lon, min_lat, max_lon, max_lat = bounds

    mean_lat = math.radians(
        (min_lat + max_lat) / 2
    )

    dx = (
        (max_lon - min_lon)
        * 111.32
        * math.cos(mean_lat)
    )

    dy = (max_lat - min_lat) * 111.32

    return math.hypot(dx, dy)


def write_report(
    handler,
    lookup,
    phone_path,
    settlement_path,
    elapsed,
):
    """Write extraction statistics and area code coverage."""

    report_path = (
        OUTPUT_DIR / "osm-extraction-report.txt"
    )

    found_codes = set(handler.area_code_counts)

    missing_codes = lookup.uk_codes - found_codes

    repeated_numbers = {
        number: count
        for number, count in handler.number_counts.items()
        if count > 1
    }

    spread_numbers = []

    for number, count in repeated_numbers.items():
        spread = approximate_spread_km(
            handler.number_bounds[number]
        )

        spread_numbers.append((
            spread,
            number,
            count,
        ))

    spread_numbers.sort(reverse=True)

    with report_path.open(
        "w",
        encoding="utf-8",
    ) as file:

        print(
            "UNITED KINGDOM OSM AREA CODE EXTRACTION",
            file=file,
        )

        print("=" * 65, file=file)

        print(
            f"Processing time: {elapsed / 60:.2f} minutes",
            file=file,
        )

        print(
            f"Expected UK codes: {len(lookup.uk_codes):,}",
            file=file,
        )

        print(
            f"Recovered UK codes: {len(found_codes):,}",
            file=file,
        )

        print(
            f"Missing UK codes: {len(missing_codes):,}",
            file=file,
        )

        print(
            f"Coverage: "
            f"{len(found_codes) / len(lookup.uk_codes):.4%}",
            file=file,
        )

        print(
            f"Telephone observations: "
            f"{handler.phone_writer.count:,}",
            file=file,
        )

        print(
            f"Unique telephone numbers: "
            f"{len(handler.number_counts):,}",
            file=file,
        )

        print(
            f"Repeated telephone numbers: "
            f"{len(repeated_numbers):,}",
            file=file,
        )

        print(
            f"Settlement observations: "
            f"{handler.settlement_writer.count:,}",
            file=file,
        )

        print_counter(
            file,
            "OFcom LOOKUP STATISTICS",
            lookup.statistics,
        )

        print_counter(
            file,
            "EXTRACTION STATISTICS",
            handler.statistics,
        )

        print_counter(
            file,
            "OBSERVATION SOURCES",
            handler.source_counts,
        )

        print_counter(
            file,
            "TELEPHONE TAG COUNTS",
            handler.tag_counts,
        )

        print_counter(
            file,
            "NUMBER BLOCK MATCH TYPES",
            handler.match_counts,
        )

        print_counter(
            file,
            "REJECTION REASONS",
            handler.rejections,
        )

        print_counter(
            file,
            "SETTLEMENT TYPES",
            handler.settlement_counts,
        )

        print("\nREJECTION SAMPLES", file=file)

        for reason, samples in sorted(
            handler.rejection_samples.items()
        ):
            print(f"\n  {reason}:", file=file)

            for sample in samples:
                print(f"    {sample!r}", file=file)

        print("\nMISSING AREA CODES", file=file)

        if missing_codes:
            for code in sorted(missing_codes):
                print(f"  {code}", file=file)

        else:
            print("  None", file=file)

        print(
            "\nAREA CODES WITH FEWER THAN "
            "10 UNIQUE TELEPHONE NUMBERS",
            file=file,
        )

        for code in sorted(
            found_codes,
            key=lambda code: (
                len(handler.area_code_numbers[code]),
                code,
            ),
        ):
            unique_count = len(
                handler.area_code_numbers[code]
            )

            if unique_count >= 10:
                continue

            print(
                f"  {code}: "
                f"{handler.area_code_counts[code]:,} observations, "
                f"{unique_count:,} unique numbers",
                file=file,
            )

        print("\nALL AREA CODE COUNTS", file=file)

        for code in sorted(lookup.uk_codes):
            count = handler.area_code_counts[code]

            unique_count = len(
                handler.area_code_numbers[code]
            )

            print(
                f"  {code}: "
                f"{count:,} observations, "
                f"{unique_count:,} unique numbers",
                file=file,
            )

        print(
            "\nMOST FREQUENT REPEATED NUMBERS",
            file=file,
        )

        for number, count in sorted(
            repeated_numbers.items(),
            key=lambda item: (-item[1], item[0]),
        )[:30]:
            spread = approximate_spread_km(
                handler.number_bounds[number]
            )

            print(
                f"  {number}: {count:,} observations, "
                f"spread {spread:.2f} km",
                file=file,
            )

        print(
            "\nMOST GEOGRAPHICALLY DISPERSED NUMBERS",
            file=file,
        )

        for spread, number, count in spread_numbers[:30]:
            print(
                f"  {number}: {count:,} observations, "
                f"spread {spread:.2f} km",
                file=file,
            )

        print("\nOUTPUT FILES", file=file)

        for path in (phone_path, settlement_path):
            size = path.stat().st_size / 1_000_000

            print(
                f"  {path.name}: {size:.2f} MB",
                file=file,
            )

    return report_path


def main():
    start_time = time.perf_counter()

    print("UNITED KINGDOM OSM AREA CODE EXTRACTION")

    if not INPUT_PATH.is_file():
        raise FileNotFoundError(INPUT_PATH)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("\nLoading Ofcom numbering data...")

    lookup = NumberingLookup()

    print(f"  UK area codes: {len(lookup.uk_codes):,}")

    print(
        f"  Allocated block records: "
        f"{len(lookup.blocks):,}"
    )

    for key, count in lookup.statistics.items():
        print(f"  {key}: {count:,}")

    phone_path = (
        OUTPUT_DIR / "osm-phone-points.geojson"
    )

    settlement_path = (
        OUTPUT_DIR / "osm-settlements.geojson"
    )

    print("\nExtracting OSM observations...")

    with (
        GeoJSONWriter(phone_path) as phone_writer,
        GeoJSONWriter(settlement_path) as settlement_writer,
    ):
        handler = ExtractionHandler(
            lookup,
            phone_writer,
            settlement_writer,
        )

        handler.apply_file(
            str(INPUT_PATH.relative_to(ROOT)),
            locations=True,
            idx="flex_mem",
        )

    elapsed = time.perf_counter() - start_time

    report_path = write_report(
        handler,
        lookup,
        phone_path,
        settlement_path,
        elapsed,
    )

    print("\n" + "=" * 65)

    print("EXTRACTION COMPLETE")

    print("=" * 65)

    print(
        f"  Telephone observations: "
        f"{phone_writer.count:,}"
    )

    print(
        f"  Unique telephone numbers: "
        f"{len(handler.number_counts):,}"
    )

    print(
        f"  Area codes recovered: "
        f"{len(handler.area_code_counts):,} "
        f"/ {len(lookup.uk_codes):,}"
    )

    print(
        f"  Settlements: "
        f"{settlement_writer.count:,}"
    )

    print(
        f"  Processing time: "
        f"{elapsed / 60:.2f} minutes"
    )

    print("\nOutput files:")

    print(f"  {phone_path.relative_to(ROOT)}")
    print(f"  {settlement_path.relative_to(ROOT)}")
    print(f"  {report_path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()