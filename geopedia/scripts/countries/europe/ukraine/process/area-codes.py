"""
Process Ukraine's telephone area code zones.

Each oblast, Kyiv and Sevastopol has its own 2-digit area code (the digits
after the trunk 0 or the country code +380), so the zones are the oblasts
themselves. The codes are taken from the Plonkit reference map
(data/raw/countries/ukraine/area-codes/plonkit-reference.webp):

    2-digit: the 27 codes, one per oblast-level unit (44 Kyiv, 45 Kyiv Oblast)
    1-digit: the first digits 3-6, dissolved from the 2-digit zones so both
             levels share boundaries

Geometry is the processed oblast geometry, unchanged for the 2-digit level.

Inputs:
    public/data/countries/ukraine/geojson/oblasts.geojson

Outputs:
    public/data/countries/ukraine/geojson/area-codes-2-digit.geojson
    public/data/countries/ukraine/geojson/area-codes-1-digit.geojson
    data/intermediate/countries/ukraine/area-codes/previews/area-codes-2-digit.png
    data/intermediate/countries/ukraine/area-codes/previews/area-codes-1-digit.png

Usage:
    python scripts/countries/europe/ukraine/process/area-codes.py
"""

import importlib.util
import json
import sys

from collections import Counter
from pathlib import Path

from shapely.geometry import mapping, shape

SCRIPT_DIR = Path(__file__).resolve().parent

# The dissolve, export and preview helpers are shared with the admin levels.
_spec = importlib.util.spec_from_file_location("post_reform_admin", SCRIPT_DIR / "post-reform-admin.py")
post = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(post)


ROOT = Path(__file__).resolve().parents[5]

OBLASTS_PATH = ROOT / "public/data/countries/ukraine/geojson/oblasts.geojson"
PREVIEW_DIR = ROOT / "data/intermediate/countries/ukraine/area-codes/previews"

OBLAST_COUNT = 27

AREA_CODES = {
    "Autonomous Republic of Crimea": "65",
    "Cherkasy Oblast": "47",
    "Chernihiv Oblast": "46",
    "Chernivtsi Oblast": "37",
    "Dnipropetrovsk Oblast": "56",
    "Donetsk Oblast": "62",
    "Ivano-Frankivsk Oblast": "34",
    "Kharkiv Oblast": "57",
    "Kherson Oblast": "55",
    "Khmelnytskyi Oblast": "38",
    "Kirovohrad Oblast": "52",
    "Kyiv": "44",
    "Kyiv Oblast": "45",
    "Luhansk Oblast": "64",
    "Lviv Oblast": "32",
    "Mykolaiv Oblast": "51",
    "Odesa Oblast": "48",
    "Poltava Oblast": "53",
    "Rivne Oblast": "36",
    "Sevastopol": "69",
    "Sumy Oblast": "54",
    "Ternopil Oblast": "35",
    "Vinnytsia Oblast": "43",
    "Volyn Oblast": "33",
    "Zakarpattia Oblast": "31",
    "Zaporizhzhia Oblast": "61",
    "Zhytomyr Oblast": "41",
}

EXPECTED_CODES_PER_PREFIX = {"3": 8, "4": 7, "5": 7, "6": 5}


def load_zones():
    features = json.loads(OBLASTS_PATH.read_text(encoding="utf-8"))["features"]

    if len(features) != OBLAST_COUNT:
        raise ValueError(f"Expected {OBLAST_COUNT} oblasts, found {len(features)}.")

    names = {feature["properties"]["name"] for feature in features}

    if names != set(AREA_CODES):
        raise ValueError(
            f"Oblast names do not match AREA_CODES. Missing: {sorted(set(AREA_CODES) - names)}, "
            f"unknown: {sorted(names - set(AREA_CODES))}"
        )

    zones = []

    for feature in features:
        name = feature["properties"]["name"]
        code = AREA_CODES[name]

        zones.append(
            {
                "code": code,
                "prefix1": code[0],
                "oblast": name,
                "geometry": shape(feature["geometry"]),
            }
        )

    return sorted(zones, key=lambda zone: zone["code"])


def validate(features, expected_count, label):
    if len(features) != expected_count:
        raise ValueError(f"{label}: Expected {expected_count} features, found {len(features)}.")

    codes = [feature["properties"]["code"] for feature in features]

    if len(set(codes)) != len(codes):
        raise ValueError(f"{label}: Duplicate codes.")

    for feature in features:
        code = feature["properties"]["code"]

        if not code.isdigit():
            raise ValueError(f"{label}: Invalid code {code!r}")

        if feature["id"] != code:
            raise ValueError(f"{label} {code}: Feature ID does not match code.")

        geometry = shape(feature["geometry"])

        if geometry.geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError(f"{label} {code}: Unsupported geometry {geometry.geom_type}.")

        if geometry.is_empty or not geometry.is_valid or geometry.area <= 0:
            raise ValueError(f"{label} {code}: Invalid or empty geometry.")


def create_feature(properties, geometry):
    return {
        "type": "Feature",
        "id": properties["code"],
        "properties": properties,
        "geometry": mapping(geometry),
    }


def preview(features, filename, title):
    # The shared preview labels features by "name".
    labelled = [
        {**feature, "properties": {**feature["properties"], "name": feature["properties"]["code"]}}
        for feature in features
    ]

    post.generate_preview(labelled, filename, title, labelled=True)


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    post.PREVIEW_DIR = PREVIEW_DIR

    post.print_heading("UKRAINE AREA CODE PROCESSING")

    zones = load_zones()

    counts = Counter(zone["prefix1"] for zone in zones)

    if dict(counts) != EXPECTED_CODES_PER_PREFIX:
        raise ValueError(f"Codes per prefix {dict(counts)} do not match {EXPECTED_CODES_PER_PREFIX}.")

    two_digit = [
        create_feature(
            {"code": zone["code"], "prefix1": zone["prefix1"], "oblast": zone["oblast"]},
            zone["geometry"],
        )
        for zone in zones
    ]

    prefix_geometries = post.dissolve(zones, "prefix1")

    one_digit = [
        create_feature({"code": prefix}, prefix_geometries[prefix]) for prefix in sorted(prefix_geometries)
    ]

    post.print_heading("VALIDATING")

    validate(two_digit, OBLAST_COUNT, "2-digit")
    validate(one_digit, len(EXPECTED_CODES_PER_PREFIX), "1-digit")

    print("All checks passed.")

    post.print_heading("EXPORTING")

    post.write_geojson(two_digit, "area-codes-2-digit.geojson")
    post.write_geojson(one_digit, "area-codes-1-digit.geojson")

    post.print_heading("PREVIEWS")

    preview(two_digit, "area-codes-2-digit.png", "Ukraine Area Codes (2 Digits)")
    preview(one_digit, "area-codes-1-digit.png", "Ukraine Area Codes (1 Digit)")

    post.print_heading("PROCESSING SUMMARY")

    print(f"2-digit zones: {len(two_digit)} (oblast geometry, unchanged)")
    print(f"1-digit zones: {len(one_digit)} (dissolved from the 2-digit zones)")

    for prefix, count in sorted(counts.items()):
        codes = ", ".join(zone["code"] for zone in zones if zone["prefix1"] == prefix)
        print(f"  {prefix}: {count} codes ({codes})")


if __name__ == "__main__":
    main()
