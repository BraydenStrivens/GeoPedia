"""
Inspect Norway's extracted OSM telephone observations.

Norwegian numbers have 8 digits and no trunk prefix. Landline numbers
begin with 2, 3, 5, 6 or 7, and their first two digits are regional
(Oslo uses the whole 2 series). Numbers beginning with 4 or 9 are mobile
and 8 is used for special services.

Normalizes common formats (+47, 0047, spaces, dashes), keeps observations
inside mainland Norway, and reports how each landline prefix is spread
over the post-reform counties, including whether the Oslo 2 series splits
into regional 2-digit prefixes.

Inputs:
    data/intermediate/countries/norway/area-codes/
        raw-phone-observations.csv

    public/data/countries/norway/geojson/
        post-reform-counties.geojson

Outputs:
    data/intermediate/countries/norway/area-codes/
        prefix-distribution.png

Usage:
    python scripts/countries/europe/norway/inspect/phone-observations.py
"""

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from pyproj import Transformer
from shapely import STRtree
from shapely.geometry import Point, shape
from shapely.ops import transform, unary_union
from shapely.prepared import prep


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/norway/area-codes"

INPUT_PATH = DATA_DIR / "raw-phone-observations.csv"
PLOT_PATH = DATA_DIR / "prefix-distribution.png"

COUNTIES_PATH = ROOT / "public/data/countries/norway/geojson/post-reform-counties.geojson"

LANDLINE_DIGITS = ("2", "3", "5", "6", "7")
MOBILE_DIGITS = ("4", "9")

NUMBER_SEPARATOR = re.compile(r"[;,/\n|]+")
ALLOWED_CHARACTERS = re.compile(r"^[+\d\s().\-]+$")

# Observations on bridges and quays can sit just outside the simplified coastline.
BOUNDARY_BUFFER_M = 1000

TO_METRIC = Transformer.from_crs("EPSG:4326", "EPSG:3035", always_xy=True)

FIRST_DIGIT_COLORS = {
    "2": "#E0C928",
    "3": "#59C34D",
    "5": "#45DDA0",
    "6": "#F2A64B",
    "7": "#F45E65",
}


def print_heading(title):
    print()
    print("=" * 80)
    print(title)
    print("=" * 80)


def normalize_number(raw_number):
    """Return (8-digit national number, format) or (None, rejection reason)."""
    value = raw_number.strip()

    if not value:
        return None, "empty"

    if not ALLOWED_CHARACTERS.fullmatch(value):
        return None, "unsupported_characters"

    compact = re.sub(r"[\s().\-]", "", value)

    if compact.startswith("+47"):
        national = compact[3:]
        number_format = "international_plus47"
    elif compact.startswith("0047"):
        national = compact[4:]
        number_format = "international_0047"
    elif compact.startswith("+") or compact.startswith("00"):
        return None, "other_international"
    elif len(compact) == 10 and compact.startswith("47"):
        national = compact[2:]
        number_format = "missing_plus47"
    else:
        national = compact
        number_format = "domestic"

    if not national.isdigit():
        return None, "invalid_digits"

    if len(national) != 8:
        return None, f"length_{len(national)}"

    return national, number_format


def classify_number(number):
    first = number[0]

    if first in LANDLINE_DIGITS:
        return "landline"

    if first in MOBILE_DIGITS:
        return "mobile"

    if first == "8":
        return "special"

    return f"other_{first}"


def load_counties():
    data = json.loads(COUNTIES_PATH.read_text(encoding="utf-8"))

    counties = [
        {
            "name": feature["properties"]["name"],
            "geometry": transform(TO_METRIC.transform, shape(feature["geometry"])),
        }
        for feature in data["features"]
    ]

    national = unary_union([county["geometry"] for county in counties])

    return counties, national


def inspect_observations(counties, national):
    print_heading("NORMALIZATION")

    boundary = prep(national.buffer(BOUNDARY_BUFFER_M))
    county_tree = STRtree([county["geometry"] for county in counties])

    raw_numbers = 0
    formats = Counter()
    rejections = Counter()
    rejection_examples = defaultdict(list)
    classes = Counter()
    outside = Counter()

    landlines = []

    with INPUT_PATH.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            x, y = TO_METRIC.transform(float(row["longitude"]), float(row["latitude"]))
            point = Point(x, y)
            inside = boundary.contains(point)

            for part in NUMBER_SEPARATOR.split(row["value"]):
                if not part.strip():
                    continue

                raw_numbers += 1
                number, result = normalize_number(part)

                if number is None:
                    rejections[result] += 1

                    if len(rejection_examples[result]) < 6:
                        rejection_examples[result].append(part.strip())
                    continue

                formats[result] += 1
                number_class = classify_number(number)
                classes[number_class] += 1

                if not inside:
                    outside[number_class] += 1
                    continue

                if number_class != "landline":
                    continue

                county = counties[int(county_tree.nearest(point))]["name"]

                landlines.append({
                    "number": number,
                    "prefix": number[:2],
                    "x": x,
                    "y": y,
                    "longitude": float(row["longitude"]),
                    "latitude": float(row["latitude"]),
                    "county": county,
                })

    print(f"Raw numbers: {raw_numbers:,}")
    print("\nAccepted formats:")
    for key, count in formats.most_common():
        print(f"  {key:<24} {count:>8,}")

    print("\nRejections:")
    for key, count in rejections.most_common():
        print(f"  {key:<24} {count:>8,}  e.g. {rejection_examples[key][:4]}")

    print("\nNumber classes:")
    for key, count in classes.most_common():
        print(f"  {key:<24} {count:>8,} (outside mainland: {outside[key]:,})")

    return landlines


def print_prefix_counties(landlines):
    print_heading("LANDLINE PREFIXES BY COUNTY (unique numbers, observation share)")

    by_prefix = defaultdict(list)

    for record in landlines:
        by_prefix[record["prefix"]].append(record)

    print(f"{'Prefix':<7}{'Obs':>7}{'Numbers':>9}{'Lat':>7}{'Lon':>7}  Counties")

    for prefix in sorted(by_prefix):
        records = by_prefix[prefix]
        numbers = {record["number"] for record in records}
        counties = Counter(record["county"] for record in records)
        lat = np.median([record["latitude"] for record in records])
        lon = np.median([record["longitude"] for record in records])

        listed = ", ".join(
            f"{county} {count / len(records):.0%}"
            for county, count in counties.most_common()
            if count / len(records) >= 0.03
        )

        print(f"{prefix:<7}{len(records):>7,}{len(numbers):>9,}{lat:>7.2f}{lon:>7.2f}  {listed}")


def print_county_prefixes(landlines):
    print_heading("COUNTIES BY LANDLINE PREFIX (observation share)")

    by_county = defaultdict(Counter)

    for record in landlines:
        by_county[record["county"]][record["prefix"]] += 1

    for county in sorted(by_county, key=str.casefold):
        counts = by_county[county]
        total = sum(counts.values())

        listed = ", ".join(
            f"{prefix} {count / total:.0%}"
            for prefix, count in counts.most_common()
            if count / total >= 0.03
        )

        print(f"{county:<18}{total:>6,} | {listed}")


def print_oslo_series(landlines):
    """Show where each 2x prefix is observed, to judge whether 2 can be split."""
    print_heading("OSLO 2 SERIES: 2-DIGIT PREFIXES (observation share by county)")

    by_prefix = defaultdict(list)

    for record in landlines:
        if record["prefix"].startswith("2"):
            by_prefix[record["prefix"]].append(record)

    for prefix in sorted(by_prefix):
        records = by_prefix[prefix]
        counties = Counter(record["county"] for record in records)

        listed = ", ".join(
            f"{county} {count / len(records):.0%}"
            for county, count in counties.most_common(5)
        )

        print(f"{prefix}: {len(records):>6,} obs | {listed}")


def create_plot(landlines, national):
    fig, axes = plt.subplots(1, 2, figsize=(18, 12), gridspec_kw={"width_ratios": [1.3, 1]})

    polygons = national.geoms if national.geom_type == "MultiPolygon" else [national]

    for ax in axes:
        for polygon in polygons:
            if polygon.area < 5e6:
                continue
            x, y = polygon.exterior.xy
            ax.fill(x, y, color="#EFEFEF", linewidth=0)

    xs = np.array([record["x"] for record in landlines])
    ys = np.array([record["y"] for record in landlines])
    firsts = np.array([record["prefix"][0] for record in landlines])

    for digit, color in FIRST_DIGIT_COLORS.items():
        mask = firsts == digit
        axes[0].scatter(xs[mask], ys[mask], s=2, color=color, label=f"{digit}x")

    minx, miny, maxx, maxy = national.bounds
    axes[0].set_xlim(minx, maxx)
    axes[0].set_ylim(miny, maxy)
    axes[0].set_title("Landline observations by first digit")

    # Oslo area: 2x prefixes coloured individually.
    prefixes = sorted({record["prefix"] for record in landlines if record["prefix"].startswith("2")})
    cmap = plt.get_cmap("tab10")
    handles = []

    for index, prefix in enumerate(prefixes):
        mask = np.array([record["prefix"] == prefix for record in landlines])
        color = cmap(index % 10)
        axes[1].scatter(xs[mask], ys[mask], s=4, color=color)
        handles.append(Line2D([0], [0], marker="o", linestyle="", color=color, label=prefix))

    oslo_x, oslo_y = TO_METRIC.transform(10.75, 59.91)
    axes[1].set_xlim(oslo_x - 90_000, oslo_x + 90_000)
    axes[1].set_ylim(oslo_y - 90_000, oslo_y + 90_000)
    axes[1].set_title("2x prefixes around Oslo (±90 km)")
    axes[1].legend(handles=handles, loc="lower right")

    axes[0].legend(markerscale=6, loc="lower right")

    for ax in axes:
        ax.set_aspect("equal")
        ax.axis("off")

    fig.tight_layout()
    fig.savefig(PLOT_PATH, dpi=130)
    plt.close(fig)

    print(f"Wrote {PLOT_PATH.relative_to(ROOT)}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    counties, national = load_counties()
    landlines = inspect_observations(counties, national)

    print_prefix_counties(landlines)
    print_county_prefixes(landlines)
    print_oslo_series(landlines)

    print_heading("OUTPUT")
    create_plot(landlines, national)

    print_heading("INSPECTION SUMMARY")
    print(f"Mainland landline observations: {len(landlines):,}")
    print(f"Unique landline numbers: {len({record['number'] for record in landlines}):,}")
    print(f"Landline prefixes: {len({record['prefix'] for record in landlines})}")


if __name__ == "__main__":
    main()
