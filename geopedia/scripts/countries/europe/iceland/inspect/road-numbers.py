"""
Extract and inspect Iceland's numbered OpenStreetMap roads.

Inputs:
    data/raw/countries/iceland/iceland-261209.osm.pbf

Outputs:
    data/intermediate/countries/iceland/road-numbering/
        raw-numbered-roads.geojson

Dependencies:
    osmium
    shapely
    pyproj
    inspect/humdata-coverage.py

Usage:
    python scripts/countries/europe/iceland/inspect/road-numbers.py
"""

import importlib.util
import json
import os
import re
import time
from collections import Counter, defaultdict
from pathlib import Path

import osmium

from shapely.geometry import LineString, mapping
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/raw/countries/iceland/iceland-261209.osm.pbf"
)

OUTPUT_DIR = (
    ROOT
    / "data/intermediate/countries/iceland/road-numbering"
)

OUTPUT_PATH = OUTPUT_DIR / "raw-numbered-roads.geojson"

INSPECTION_PATH = (
    Path(__file__).parent / "admin-coverage.py"
)

SPEC = importlib.util.spec_from_file_location(
    "humdata_coverage",
    INSPECTION_PATH,
)

inspection = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(inspection)


REFERENCE_PATTERN = re.compile(
    r"^(F?)\s*([1-9][0-9]*)$",
    re.IGNORECASE,
)

REFERENCE_SEPARATOR = re.compile(r"[;,/]")


def print_heading(title):
    inspection.print_heading(title)


def parse_references(raw_reference):
    references = []
    rejected = []

    for token in REFERENCE_SEPARATOR.split(raw_reference):
        token = token.strip()

        if not token:
            continue

        match = REFERENCE_PATTERN.fullmatch(token)

        if not match:
            rejected.append(token)
            continue

        letter, number = match.groups()

        is_f_road = letter.upper() == "F"

        reference = (
            f"F{number}"
            if is_f_road
            else number
        )

        references.append({
            "ref": reference,
            "number": number,
            "prefix": number[0],
            "is_f_road": is_f_road,
            "is_ring_road": (
                number == "1"
                and not is_f_road
            ),
        })

    unique_references = {
        reference["ref"]: reference
        for reference in references
    }

    return list(unique_references.values()), rejected


def create_statistics():
    return {
        "rows": 0,
        "length_km": 0.0,
        "references": set(),
        "highway_counts": Counter(),
        "highway_lengths": defaultdict(float),
    }


def update_statistics(
    statistics,
    reference,
    highway,
    length_km,
):
    statistics["rows"] += 1
    statistics["length_km"] += length_km
    statistics["references"].add(reference)
    statistics["highway_counts"][highway] += 1
    statistics["highway_lengths"][highway] += length_km


class RoadHandler(osmium.SimpleHandler):
    def __init__(self):
        super().__init__()

        self.node_count = 0
        self.way_count = 0
        self.relation_count = 0

        self.highway_way_count = 0
        self.referenced_highway_count = 0
        self.accepted_way_count = 0

        self.invalid_geometry_count = 0
        self.zero_length_count = 0
        self.unrecognized_way_count = 0

        self.multiple_reference_way_count = 0

        self.rejected_references = Counter()

        self.features = []

        self.prefix_statistics = defaultdict(
            create_statistics
        )

        self.reference_statistics = defaultdict(
            create_statistics
        )

        self.road_type_statistics = defaultdict(
            create_statistics
        )

        self.highway_counts = Counter()
        self.highway_lengths = defaultdict(float)

        self.unique_way_length_km = 0.0
        self.reference_row_length_km = 0.0

    def node(self, node):
        self.node_count += 1

    def relation(self, relation):
        self.relation_count += 1

    def way(self, way):
        self.way_count += 1

        highway = way.tags.get("highway")

        if not highway:
            return

        self.highway_way_count += 1

        raw_reference = way.tags.get("ref")

        if not raw_reference:
            return

        self.referenced_highway_count += 1

        references, rejected = parse_references(
            raw_reference
        )

        self.rejected_references.update(rejected)

        if not references:
            self.unrecognized_way_count += 1
            return

        coordinates = []

        try:
            for node in way.nodes:
                if not node.location.valid():
                    self.invalid_geometry_count += 1
                    return

                coordinate = (
                    node.location.lon,
                    node.location.lat,
                )

                if (
                    not coordinates
                    or coordinates[-1] != coordinate
                ):
                    coordinates.append(coordinate)

        except osmium.InvalidLocationError:
            self.invalid_geometry_count += 1
            return

        if len(coordinates) < 2:
            self.invalid_geometry_count += 1
            return

        geometry = LineString(coordinates)

        if geometry.is_empty or not geometry.is_valid:
            self.invalid_geometry_count += 1
            return

        projected_geometry = transform(
            inspection.TRANSFORMER.transform,
            geometry,
        )

        length_km = projected_geometry.length / 1000

        if length_km <= 0:
            self.zero_length_count += 1
            return

        self.accepted_way_count += 1
        self.unique_way_length_km += length_km

        if len(references) > 1:
            self.multiple_reference_way_count += 1

        self.highway_counts[highway] += 1
        self.highway_lengths[highway] += length_km

        geometry_data = mapping(geometry)

        for reference in references:
            ref = reference["ref"]
            prefix = reference["prefix"]

            if reference["is_ring_road"]:
                road_type = "Ring Road"
            elif reference["is_f_road"]:
                road_type = "F-road"
            else:
                road_type = "Ordinary numbered road"

            properties = {
                "osm_id": str(way.id),
                "ref": ref,
                "raw_ref": raw_reference,
                "number": reference["number"],
                "prefix": prefix,
                "is_f_road": reference["is_f_road"],
                "is_ring_road": reference["is_ring_road"],
                "highway": highway,
                "length_km": length_km,
                "reference_count": len(references),
            }

            self.features.append({
                "type": "Feature",
                "id": f"{way.id}-{ref}",
                "properties": properties,
                "geometry": geometry_data,
            })

            self.reference_row_length_km += length_km

            update_statistics(
                self.prefix_statistics[prefix],
                ref,
                highway,
                length_km,
            )

            update_statistics(
                self.reference_statistics[ref],
                ref,
                highway,
                length_km,
            )

            update_statistics(
                self.road_type_statistics[road_type],
                ref,
                highway,
                length_km,
            )


def print_extraction_summary(handler):
    print_heading("OSM EXTRACTION SUMMARY")

    print(f"Nodes: {handler.node_count:,}")
    print(f"Ways: {handler.way_count:,}")
    print(f"Relations: {handler.relation_count:,}")

    print()

    print(
        f"Highway ways: "
        f"{handler.highway_way_count:,}"
    )

    print(
        f"Highway ways with references: "
        f"{handler.referenced_highway_count:,}"
    )

    print(
        f"Accepted numbered highway ways: "
        f"{handler.accepted_way_count:,}"
    )

    print(
        f"Ways with unrecognized references: "
        f"{handler.unrecognized_way_count:,}"
    )

    print(
        f"Invalid geometries: "
        f"{handler.invalid_geometry_count:,}"
    )

    print(
        f"Zero-length geometries: "
        f"{handler.zero_length_count:,}"
    )

    print(
        f"Ways with multiple accepted references: "
        f"{handler.multiple_reference_way_count:,}"
    )

    print()

    print(
        f"Exported road rows: "
        f"{len(handler.features):,}"
    )

    print(
        f"Unique references: "
        f"{len(handler.reference_statistics):,}"
    )

    print(
        f"Unique way length: "
        f"{handler.unique_way_length_km:,.3f} km"
    )

    print(
        f"Reference row length: "
        f"{handler.reference_row_length_km:,.3f} km"
    )


def print_statistics_table(statistics, label):
    print(
        f"{label:<28}"
        f"{'Rows':>10}"
        f"{'Refs':>10}"
        f"{'Length km':>16}"
    )

    print("-" * 64)

    for key, values in sorted(statistics.items()):
        print(
            f"{key:<28}"
            f"{values['rows']:>10,}"
            f"{len(values['references']):>10,}"
            f"{values['length_km']:>16,.3f}"
        )


def print_prefix_statistics(handler):
    print_heading("ROAD NUMBER PREFIX DISTRIBUTION")

    print_statistics_table(
        handler.prefix_statistics,
        "Prefix",
    )

    print_heading("ROAD TYPE DISTRIBUTION")

    print_statistics_table(
        handler.road_type_statistics,
        "Road type",
    )


def print_highway_statistics(handler):
    print_heading("HIGHWAY CLASSIFICATION DISTRIBUTION")

    print(
        f"{'Highway':<28}"
        f"{'Ways':>12}"
        f"{'Length km':>16}"
    )

    print("-" * 56)

    for highway, length in sorted(
        handler.highway_lengths.items(),
        key=lambda item: -item[1],
    ):
        print(
            f"{highway:<28}"
            f"{handler.highway_counts[highway]:>12,}"
            f"{length:>16,.3f}"
        )


def print_prefix_breakdown(handler):
    print_heading("PREFIX BREAKDOWN BY ROAD TYPE")

    statistics = defaultdict(
        lambda: defaultdict(create_statistics)
    )

    for feature in handler.features:
        properties = feature["properties"]

        prefix = properties["prefix"]

        if properties["is_ring_road"]:
            road_type = "Ring Road"
        elif properties["is_f_road"]:
            road_type = "F-road"
        else:
            road_type = "Ordinary"

        update_statistics(
            statistics[prefix][road_type],
            properties["ref"],
            properties["highway"],
            properties["length_km"],
        )

    for prefix, road_types in sorted(
        statistics.items()
    ):
        print(f"\nPrefix {prefix}")

        print_statistics_table(
            road_types,
            "Road type",
        )


def print_reference_length_breakdown(handler):
    print_heading("REFERENCE LENGTH BREAKDOWN")

    statistics = defaultdict(
        create_statistics
    )

    for feature in handler.features:
        properties = feature["properties"]

        road_type = (
            "F-road"
            if properties["is_f_road"]
            else "Ordinary"
        )

        digit_count = len(properties["number"])

        label = (
            f"{road_type}, "
            f"{digit_count} digit(s)"
        )

        update_statistics(
            statistics[label],
            properties["ref"],
            properties["highway"],
            properties["length_km"],
        )

    print_statistics_table(
        statistics,
        "Reference format",
    )


def print_prefix_one_references(handler):
    print_heading("PREFIX 1 REFERENCES")

    references = []

    for reference, statistics in (
        handler.reference_statistics.items()
    ):
        number = reference.removeprefix("F")

        if number.startswith("1"):
            references.append(
                (reference, statistics)
            )

    references.sort(
        key=lambda item: (
            int(item[0].removeprefix("F")),
            item[0],
        )
    )

    print(
        f"{'Reference':<14}"
        f"{'Rows':>10}"
        f"{'Length km':>16}"
        f"  Highway classifications"
    )

    print("-" * 80)

    for reference, statistics in references:
        highway_classes = ", ".join(
            sorted(statistics["highway_counts"])
        )

        print(
            f"{reference:<14}"
            f"{statistics['rows']:>10,}"
            f"{statistics['length_km']:>16,.3f}"
            f"  {highway_classes}"
        )


def print_longest_references(handler):
    print_heading("LONGEST REFERENCES BY PREFIX")

    for prefix in sorted(handler.prefix_statistics):
        references = [
            (reference, statistics)
            for reference, statistics
            in handler.reference_statistics.items()
            if reference.removeprefix("F").startswith(
                prefix
            )
        ]

        references.sort(
            key=lambda item: -item[1]["length_km"]
        )

        print(f"\nPrefix {prefix}")

        for reference, statistics in references[:10]:
            print(
                f"  {reference:<10}"
                f"{statistics['length_km']:>12,.3f} km"
            )


def print_rejected_references(handler):
    print_heading("UNRECOGNIZED REFERENCES")

    if not handler.rejected_references:
        print("None")
        return

    print(
        f"Unique unrecognized references: "
        f"{len(handler.rejected_references):,}"
    )

    print(
        f"Total unrecognized reference occurrences: "
        f"{sum(handler.rejected_references.values()):,}"
    )

    print()

    for reference, count in (
        handler.rejected_references.most_common(30)
    ):
        print(f"  {reference:<30} {count:>8,}")


def write_geojson(handler):
    print_heading("WRITING EXTRACTED ROADS")

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    data = {
        "type": "FeatureCollection",
        "features": handler.features,
    }

    with OUTPUT_PATH.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    print(f"Output: {OUTPUT_PATH.relative_to(ROOT)}")

    print(
        f"Features: "
        f"{len(handler.features):,}"
    )

    print(
        f"File size: "
        f"{OUTPUT_PATH.stat().st_size / 1e6:.4f} MB"
    )


def main():
    start_time = time.perf_counter()

    if not INPUT_PATH.is_file():
        raise FileNotFoundError(INPUT_PATH)

    print_heading("ICELAND ROAD NUMBER EXTRACTION")

    print(f"Input: {INPUT_PATH.relative_to(ROOT)}")

    print(
        f"Input size: "
        f"{INPUT_PATH.stat().st_size / 1e6:.4f} MB"
    )

    print("\nExtracting numbered roads...")

    handler = RoadHandler()

    # Use a relative path to avoid Windows Unicode
    # path issues when opening the PBF through osmium.
    os.chdir(ROOT)

    handler.apply_file(
        str(INPUT_PATH.relative_to(ROOT)),
        locations=True,
        idx="flex_mem",
    )

    print_extraction_summary(handler)

    if not handler.features:
        raise ValueError("No numbered roads extracted")

    print_prefix_statistics(handler)
    print_highway_statistics(handler)
    print_prefix_breakdown(handler)
    print_reference_length_breakdown(handler)
    print_prefix_one_references(handler)
    print_longest_references(handler)
    print_rejected_references(handler)

    write_geojson(handler)

    print_heading("EXTRACTION COMPLETE")

    print("No raw source files were modified.")

    print(
        f"Elapsed: "
        f"{time.perf_counter() - start_time:.2f}s"
    )


if __name__ == "__main__":
    main()