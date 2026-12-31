"""
Process Ukraine's regional internet domain zones.

Most oblasts have a 2-letter second-level domain (.ck.ua). Lviv, Crimea,
Sevastopol and Kyiv have no 2-letter domain and use their named one instead
(.lviv.ua, .crimea.ua, .sebastopol.ua, .kiev.ua). Kyiv Oblast has no
regional domain at all, so it is left out of the dataset rather than kept
as a feature with no answer.

Geometry is the processed oblast geometry, unchanged.

Inputs:
    public/data/countries/ukraine/geojson/oblasts.geojson

Outputs:
    public/data/countries/ukraine/geojson/domains.geojson
    data/intermediate/countries/ukraine/domains/previews/domains.png

Usage:
    python scripts/countries/europe/ukraine/process/domains.py
"""

import importlib.util
import json
import sys

from pathlib import Path

from shapely.geometry import shape

SCRIPT_DIR = Path(__file__).resolve().parent

# The export and preview helpers are shared with the admin levels.
_spec = importlib.util.spec_from_file_location("post_reform_admin", SCRIPT_DIR / "post-reform-admin.py")
post = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(post)


ROOT = Path(__file__).resolve().parents[5]

OBLASTS_PATH = ROOT / "public/data/countries/ukraine/geojson/oblasts.geojson"
PREVIEW_DIR = ROOT / "data/intermediate/countries/ukraine/domains/previews"

OBLAST_COUNT = 27

# Regions with no regional domain; left out of the dataset.
NO_DOMAIN = {"Kyiv Oblast"}

DOMAINS = {
    "Autonomous Republic of Crimea": "crimea",
    "Cherkasy Oblast": "ck",
    "Chernihiv Oblast": "cn",
    "Chernivtsi Oblast": "cv",
    "Dnipropetrovsk Oblast": "dp",
    "Donetsk Oblast": "dn",
    "Ivano-Frankivsk Oblast": "if",
    "Kharkiv Oblast": "kh",
    "Kherson Oblast": "ks",
    "Khmelnytskyi Oblast": "km",
    "Kirovohrad Oblast": "kr",
    "Kyiv": "kiev",
    "Luhansk Oblast": "lg",
    "Lviv Oblast": "lviv",
    "Mykolaiv Oblast": "mk",
    "Odesa Oblast": "od",
    "Poltava Oblast": "pl",
    "Rivne Oblast": "rv",
    "Sevastopol": "sebastopol",
    "Sumy Oblast": "sm",
    "Ternopil Oblast": "te",
    "Vinnytsia Oblast": "vn",
    "Volyn Oblast": "lt",
    "Zakarpattia Oblast": "uz",
    "Zaporizhzhia Oblast": "zp",
    "Zhytomyr Oblast": "zt",
}

EXPECTED_COUNT = OBLAST_COUNT - len(NO_DOMAIN)


def build_features():
    oblasts = json.loads(OBLASTS_PATH.read_text(encoding="utf-8"))["features"]

    if len(oblasts) != OBLAST_COUNT:
        raise ValueError(f"Expected {OBLAST_COUNT} oblasts, found {len(oblasts)}.")

    names = {feature["properties"]["name"] for feature in oblasts}

    if names != set(DOMAINS) | NO_DOMAIN or set(DOMAINS) & NO_DOMAIN:
        raise ValueError(
            f"Oblast names do not match DOMAINS + NO_DOMAIN. "
            f"Missing: {sorted((set(DOMAINS) | NO_DOMAIN) - names)}, "
            f"unknown: {sorted(names - set(DOMAINS) - NO_DOMAIN)}"
        )

    features = [
        {
            "type": "Feature",
            "id": DOMAINS[oblast["properties"]["name"]],
            "properties": {
                "domain": DOMAINS[oblast["properties"]["name"]],
                "oblast": oblast["properties"]["name"],
            },
            "geometry": oblast["geometry"],
        }
        for oblast in oblasts
        if oblast["properties"]["name"] in DOMAINS
    ]

    return sorted(features, key=lambda feature: feature["properties"]["domain"].casefold())


def validate(features):
    if len(features) != EXPECTED_COUNT:
        raise ValueError(f"Expected {EXPECTED_COUNT} features, found {len(features)}.")

    domains = [feature["properties"]["domain"] for feature in features]

    if len(set(domains)) != len(domains):
        raise ValueError("Duplicate domains.")

    for feature in features:
        domain = feature["properties"]["domain"]

        if not domain.isascii() or not domain.isalpha() or not domain.islower():
            raise ValueError(f"Invalid domain {domain!r}")

        if feature["id"] != domain:
            raise ValueError(f"{domain}: Feature ID does not match domain.")

        geometry = shape(feature["geometry"])

        if geometry.geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError(f"{domain}: Unsupported geometry {geometry.geom_type}.")

        if geometry.is_empty or not geometry.is_valid or geometry.area <= 0:
            raise ValueError(f"{domain}: Invalid or empty geometry.")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    post.PREVIEW_DIR = PREVIEW_DIR

    post.print_heading("UKRAINE INTERNET DOMAIN PROCESSING")

    features = build_features()

    post.print_heading("VALIDATING")

    validate(features)

    print("All checks passed.")

    post.print_heading("EXPORTING")

    post.write_geojson(features, "domains.geojson")

    post.print_heading("PREVIEWS")

    # The shared preview labels features by "name".
    labelled = [
        {**feature, "properties": {**feature["properties"], "name": feature["properties"]["domain"]}}
        for feature in features
    ]

    post.generate_preview(labelled, "domains.png", "Ukraine Internet Domains", labelled=True)

    post.print_heading("PROCESSING SUMMARY")

    print(f"Domain zones: {len(features)} (oblast geometry, unchanged)")
    print(f"Left out (no domain): {', '.join(sorted(NO_DOMAIN))}")


if __name__ == "__main__":
    main()
