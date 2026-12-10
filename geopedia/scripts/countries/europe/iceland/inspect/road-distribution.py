"""
Inspect the geographic distribution of Iceland's numbered roads.

Inputs:
    data/intermediate/countries/iceland/road-numbering/
        raw-numbered-roads.geojson

    data/raw/countries/iceland/humdata/
        isl_admin0.geojson

Outputs:
    data/intermediate/countries/iceland/road-numbering/
        filtered-numbered-roads.geojson
        distribution-all.png
        distribution-ordinary.png
        distribution-four-digit.png
        distribution-f-roads.png

Dependencies:
    matplotlib
    numpy
    shapely
    pyproj
    inspect/humdata-coverage.py

Usage:
    python scripts/countries/europe/iceland/inspect/road-distribution.py
"""

import importlib.util
import json
import time
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from matplotlib.collections import LineCollection
from matplotlib.lines import Line2D

from shapely.geometry import mapping, shape
from shapely.ops import transform, unary_union
from shapely.prepared import prep


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = (
    ROOT
    / "data/intermediate/countries/iceland/road-numbering"
)

INPUT_PATH = DATA_DIR / "raw-numbered-roads.geojson"

OUTPUT_PATH = DATA_DIR / "filtered-numbered-roads.geojson"

INSPECTION_PATH = (
    Path(__file__).parent / "admin-coverage.py"
)

SPEC = importlib.util.spec_from_file_location(
    "humdata_coverage",
    INSPECTION_PATH,
)

inspection = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(inspection)


PREFIXES = tuple("23456789")

PREFIX_COLORS = {
    "2": "#E0C928",
    "3": "#7168CC",
    "4": "#59C34D",
    "5": "#E85ACD",
    "6": "#45DDA0",
    "7": "#F2A64B",
    "8": "#28C5E5",
    "9": "#F45E65",
}

ALLOWED_HIGHWAYS = {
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
    "living_street",
    "service",
}

INVERSE_TRANSFORMER = (
    inspection.Transformer.from_crs(
        inspection.EQUAL_AREA_CRS,
        "EPSG:4326",
        always_xy=True,
    )
)


def print_heading(title):
    inspection.print_heading(title)


def iter_lines(geometry):
    if geometry.is_empty:
        return

    if geometry.geom_type == "LineString":
        yield geometry

    elif geometry.geom_type in (
        "MultiLineString",
        "GeometryCollection",
    ):
        for part in geometry.geoms:
            yield from iter_lines(part)


def get_rejection_reason(properties):
    prefix = properties["prefix"]
    number = properties["number"]
    highway = properties["highway"]
    is_f_road = properties["is_f_road"]

    if prefix not in PREFIXES:
        return "Excluded prefix"

    if is_f_road:
        if len(number) not in (2, 3):
            return "Invalid F-road reference length"

    elif len(number) not in (2, 3, 4):
        return "Invalid ordinary reference length"

    if highway == "track":
        if not is_f_road:
            return "Non-F-road track"

    elif highway not in ALLOWED_HIGHWAYS:
        return f"Excluded highway: {highway}"

    return None


def get_road_category(properties):
    if properties["is_f_road"]:
        return "f_roads"

    if len(properties["number"]) == 4:
        return "four_digit"

    return "ordinary"


def create_statistics():
    return {
        "rows": 0,
        "references": set(),
        "length_km": 0.0,
    }


def update_statistics(statistics, record):
    statistics["rows"] += 1

    statistics["references"].add(
        record["properties"]["ref"]
    )

    statistics["length_km"] += (
        record["geometry"].length / 1000
    )


def load_national_boundary():
    adm0 = inspection.load_dataset(0)

    national = unary_union([
        record["geometry"]
        for record in adm0
    ])

    if national.is_empty or not national.is_valid:
        raise ValueError("Invalid national boundary")

    print(
        f"National area: "
        f"{national.area / 1e6:,.6f} km²"
    )

    return national


def load_and_filter_roads(national):
    print_heading("LOADING AND FILTERING ROADS")

    with INPUT_PATH.open(
        "r",
        encoding="utf-8",
    ) as file:
        data = json.load(file)

    prepared_national = prep(national)

    records = []

    rejected_counts = Counter()
    rejected_lengths = defaultdict(float)

    raw_length_km = 0.0
    preclip_length_km = 0.0
    clipped_length_km = 0.0

    fully_outside_count = 0
    partially_clipped_count = 0

    for feature in data["features"]:
        properties = feature["properties"]

        original_length = properties["length_km"]

        raw_length_km += original_length

        reason = get_rejection_reason(properties)

        if reason is not None:
            rejected_counts[reason] += 1
            rejected_lengths[reason] += original_length
            continue

        geometry = transform(
            inspection.TRANSFORMER.transform,
            shape(feature["geometry"]),
        )

        original_projected_length = geometry.length

        preclip_length_km += (
            original_projected_length / 1000
        )

        if prepared_national.covers(geometry):
            clipped = geometry

        elif prepared_national.intersects(geometry):
            clipped = geometry.intersection(national)

        else:
            fully_outside_count += 1
            continue

        parts = [
            part
            for part in iter_lines(clipped)
            if part.length > 0
        ]

        if not parts:
            fully_outside_count += 1
            continue

        retained_length = sum(
            part.length
            for part in parts
        )

        if (
            original_projected_length
            - retained_length
            > 0.001
        ):
            partially_clipped_count += 1

        clipped_length_km += retained_length / 1000

        for index, part in enumerate(parts, start=1):
            records.append({
                "id": f"{feature['id']}-{index}",

                "properties": {
                    **properties,

                    "length_km": part.length / 1000,

                    "category": get_road_category(
                        properties
                    ),
                },

                "geometry": part,
            })

    print(f"Raw road rows: {len(data['features']):,}")
    print(f"Raw road length: {raw_length_km:,.3f} km")

    print("\nRejected roads:")

    print(
        f"{'Reason':<38}"
        f"{'Rows':>10}"
        f"{'Length km':>15}"
    )

    print("-" * 63)

    for reason, count in sorted(
        rejected_counts.items(),
        key=lambda item: -item[1],
    ):
        print(
            f"{reason:<38}"
            f"{count:>10,}"
            f"{rejected_lengths[reason]:>15,.3f}"
        )

    print(
        f"\nTotal rejected rows: "
        f"{sum(rejected_counts.values()):,}"
    )

    print(
        f"Total rejected length: "
        f"{sum(rejected_lengths.values()):,.3f} km"
    )

    print("\nNational boundary clipping:")

    print(
        f"  Length before clipping: "
        f"{preclip_length_km:,.3f} km"
    )

    print(
        f"  Fully outside ways: "
        f"{fully_outside_count:,}"
    )

    print(
        f"  Partially clipped ways: "
        f"{partially_clipped_count:,}"
    )

    print(
        f"  Removed length: "
        f"{preclip_length_km - clipped_length_km:,.3f} km"
    )

    print(
        f"  Retained length: "
        f"{clipped_length_km:,.3f} km"
    )

    print(
        f"  Retained line features: "
        f"{len(records):,}"
    )

    if not records:
        raise ValueError("No roads retained")

    actual_prefixes = {
        record["properties"]["prefix"]
        for record in records
    }

    if actual_prefixes != set(PREFIXES):
        raise ValueError(
            f"Unexpected prefixes: {actual_prefixes}"
        )

    return records


def print_statistics(records):
    print_heading("FILTERED PREFIX DISTRIBUTION")

    statistics = defaultdict(create_statistics)

    for record in records:
        prefix = record["properties"]["prefix"]

        update_statistics(
            statistics[prefix],
            record,
        )

    print(
        f"{'Prefix':<10}"
        f"{'Rows':>10}"
        f"{'Refs':>10}"
        f"{'Length km':>15}"
    )

    print("-" * 45)

    for prefix in PREFIXES:
        values = statistics[prefix]

        print(
            f"{prefix:<10}"
            f"{values['rows']:>10,}"
            f"{len(values['references']):>10,}"
            f"{values['length_km']:>15,.3f}"
        )

    print_heading("PREFIX DISTRIBUTION BY ROAD CATEGORY")

    categories = defaultdict(
        lambda: defaultdict(create_statistics)
    )

    for record in records:
        properties = record["properties"]

        update_statistics(
            categories[properties["prefix"]][
                properties["category"]
            ],
            record,
        )

    print(
        f"{'Prefix':<10}"
        f"{'Ordinary km':>15}"
        f"{'Four-digit km':>16}"
        f"{'F-road km':>15}"
        f"{'Total km':>15}"
    )

    print("-" * 71)

    for prefix in PREFIXES:
        values = categories[prefix]

        ordinary = values["ordinary"]["length_km"]

        four_digit = (
            values["four_digit"]["length_km"]
        )

        f_roads = values["f_roads"]["length_km"]

        print(
            f"{prefix:<10}"
            f"{ordinary:>15,.3f}"
            f"{four_digit:>16,.3f}"
            f"{f_roads:>15,.3f}"
            f"{ordinary + four_digit + f_roads:>15,.3f}"
        )

    print_heading("ROAD CATEGORY TOTALS")

    totals = defaultdict(create_statistics)

    for record in records:
        update_statistics(
            totals[record["properties"]["category"]],
            record,
        )

    for category, values in sorted(totals.items()):
        print(f"\n{category}")

        print(f"  Rows: {values['rows']:,}")

        print(
            f"  Unique references: "
            f"{len(values['references']):,}"
        )

        print(
            f"  Length: "
            f"{values['length_km']:,.3f} km"
        )


def print_longest_f_roads(records):
    print_heading("F-ROAD REFERENCES")

    statistics = defaultdict(create_statistics)

    for record in records:
        properties = record["properties"]

        if not properties["is_f_road"]:
            continue

        update_statistics(
            statistics[properties["ref"]],
            record,
        )

    for reference, values in sorted(
        statistics.items(),
        key=lambda item: -item[1]["length_km"],
    ):
        print(
            f"  {reference:<10}"
            f"{values['length_km']:>12,.3f} km"
        )


def draw_national_boundary(ax, national):
    boundaries = []

    for polygon in inspection.iter_polygons(national):
        exterior = (
            np.asarray(polygon.exterior.coords)
            / 1000
        )

        ax.fill(
            exterior[:, 0],
            exterior[:, 1],
            facecolor="#EEEEEE",
            edgecolor="none",
            zorder=1,
        )

        boundaries.append(exterior)

        for interior in polygon.interiors:
            coordinates = (
                np.asarray(interior.coords)
                / 1000
            )

            ax.fill(
                coordinates[:, 0],
                coordinates[:, 1],
                facecolor="white",
                edgecolor="none",
                zorder=2,
            )

            boundaries.append(coordinates)

    ax.add_collection(
        LineCollection(
            boundaries,
            colors="#888888",
            linewidths=0.35,
            zorder=3,
        )
    )


def create_distribution_plot(
    national,
    records,
    filename,
    title,
    category=None,
):
    if category is None:
        selected = records

    else:
        selected = [
            record
            for record in records
            if record["properties"]["category"]
            == category
        ]

    if not selected:
        print(f"No roads for {filename}")
        return

    fig, ax = plt.subplots(
        figsize=(15, 11),
    )

    draw_national_boundary(
        ax,
        national,
    )

    total_length = 0.0

    legend_handles = []

    for prefix in PREFIXES:
        prefix_records = [
            record
            for record in selected
            if record["properties"]["prefix"]
            == prefix
        ]

        segments = [
            np.asarray(record["geometry"].coords)
            / 1000

            for record in prefix_records
        ]

        length_km = sum(
            record["geometry"].length / 1000
            for record in prefix_records
        )

        total_length += length_km

        if segments:
            ax.add_collection(
                LineCollection(
                    segments,
                    colors=PREFIX_COLORS[prefix],
                    linewidths=1.15,
                    alpha=0.95,
                    zorder=4,
                )
            )

        legend_handles.append(
            Line2D(
                [0],
                [0],
                color=PREFIX_COLORS[prefix],
                linewidth=3,
                label=(
                    f"{prefix} — "
                    f"{length_km:,.1f} km"
                ),
            )
        )

    min_x, min_y, max_x, max_y = (
        value / 1000
        for value in national.bounds
    )

    padding = 15

    ax.set_xlim(
        min_x - padding,
        max_x + padding,
    )

    ax.set_ylim(
        min_y - padding,
        max_y + padding,
    )

    ax.set_aspect("equal")
    ax.set_axis_off()

    ax.set_title(
        f"{title}\n"
        f"{len(selected):,} line features | "
        f"{total_length:,.1f} km",
        fontsize=16,
        pad=18,
    )

    ax.legend(
        handles=legend_handles,
        loc="lower center",
        bbox_to_anchor=(0.5, -0.09),
        ncol=4,
        frameon=False,
        fontsize=11,
    )

    fig.tight_layout()

    output_path = DATA_DIR / filename

    fig.savefig(
        output_path,
        dpi=180,
        bbox_inches="tight",
        facecolor="white",
    )

    plt.close(fig)

    print(
        f"{filename}: "
        f"{len(selected):,} features | "
        f"{total_length:,.3f} km"
    )


def write_filtered_roads(records):
    print_heading("WRITING FILTERED ROADS")

    features = []

    for record in records:
        geometry = transform(
            INVERSE_TRANSFORMER.transform,
            record["geometry"],
        )

        features.append({
            "type": "Feature",
            "id": record["id"],
            "properties": record["properties"],
            "geometry": mapping(geometry),
        })

    data = {
        "type": "FeatureCollection",
        "features": features,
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
    print(f"Features: {len(features):,}")

    print(
        f"File size: "
        f"{OUTPUT_PATH.stat().st_size / 1e6:.4f} MB"
    )


def main():
    start_time = time.perf_counter()

    print_heading("ICELAND ROAD DISTRIBUTION INSPECTION")

    national = load_national_boundary()

    records = load_and_filter_roads(national)

    print_statistics(records)

    print_longest_f_roads(records)

    print_heading("CREATING DISTRIBUTION PLOTS")

    create_distribution_plot(
        national,
        records,
        "distribution-all.png",
        "Iceland — All Retained Numbered Roads",
    )

    create_distribution_plot(
        national,
        records,
        "distribution-ordinary.png",
        "Iceland — Ordinary Two- and Three-Digit Roads",
        category="ordinary",
    )

    create_distribution_plot(
        national,
        records,
        "distribution-four-digit.png",
        "Iceland — Four-Digit Roads",
        category="four_digit",
    )

    create_distribution_plot(
        national,
        records,
        "distribution-f-roads.png",
        "Iceland — F-Roads",
        category="f_roads",
    )

    write_filtered_roads(records)

    print_heading("INSPECTION COMPLETE")

    print("No raw source files were modified.")

    print(
        f"Elapsed: "
        f"{time.perf_counter() - start_time:.2f}s"
    )


if __name__ == "__main__":
    main()