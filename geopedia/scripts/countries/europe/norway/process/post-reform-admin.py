"""
Process Norway's post-reform (2024+) administrative boundaries.

ADM1: Counties (fylker), dissolved from municipalities
ADM2: Municipalities (kommuner)

Geonorge municipalities are administrative areas that include sea
territory. They are clipped to the land outline of the pre-reform
geoBoundaries municipalities, so both reform versions share the same
coastline while island ownership follows the 2024 boundaries.

Inputs:
    data/raw/countries/norway/geonorge/
        Basisdata_0000_Norge_25833_Kommuner_GeoJSON.geojson

    data/raw/countries/norway/geoboundaries/
        geoBoundaries-NOR-ADM2.geojson (land outline)

Dependencies:
    inspect/pre-reform-admin-simplification.py
    process/pre-reform-admin.py

Outputs:
    public/data/countries/norway/geojson/post-reform-counties.geojson
    public/data/countries/norway/geojson/post-reform-municipalities.geojson

    data/intermediate/countries/norway/admin/previews/
        post-reform-counties.png
        post-reform-municipalities.png

Processing:
    - Build multilingual names with the Norwegian name first,
      separated with " / ".
    - Distinguish duplicate names the Norwegian way ("Herøy i Nordland").
    - Assign counties from the first two digits of kommunenummer.
    - Clip municipalities to the geoBoundaries land outline
      (with microscopic sliver holes filled).
    - Simplify municipal coverage at 50 metres.
    - Dissolve municipalities into counties.
    - Round coordinates to 6 decimal places.
    - Validate counts, hierarchy, geometry and coverage.

Usage:
    python scripts/countries/europe/norway/process/post-reform-admin.py
"""

import importlib.util
import json
import sys

from collections import Counter
from pathlib import Path

import numpy as np

from pyproj import Transformer
from shapely import coverage_is_valid, get_parts
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.ops import transform, unary_union


ROOT = Path(__file__).resolve().parents[5]

RAW_PATH = (
    ROOT
    / "data/raw/countries/norway/geonorge"
    / "Basisdata_0000_Norge_25833_Kommuner_GeoJSON.geojson"
)


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)

    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    return module


SCRIPTS_DIR = Path(__file__).resolve().parent.parent

simplification = load_module(
    "pre_reform_admin_simplification",
    SCRIPTS_DIR / "inspect/pre-reform-admin-simplification.py",
)

pre_reform = load_module(
    "pre_reform_admin",
    SCRIPTS_DIR / "process/pre-reform-admin.py",
)


SOURCE_CRS = "EPSG:25833"

MUNICIPALITY_OBJTYPE = "Kommune"

NORWEGIAN_LANGUAGE = "nor"

SIMPLIFICATION_TOLERANCE = 50

COUNTY_COUNT = 15
MUNICIPALITY_COUNT = 357

MAX_UNCOVERED_LAND_KM2 = 5.0

MAX_FILLED_HOLE_M2 = 1.0
EXPECTED_LAND_HOLES = 3

# County numbers (first two digits of kommunenummer) from 2024.
COUNTY_NAMES = {
    "03": "Oslo",
    "11": "Rogaland",
    "15": "Møre og Romsdal",
    "18": "Nordland",
    "31": "Østfold",
    "32": "Akershus",
    "33": "Buskerud",
    "34": "Innlandet",
    "39": "Vestfold",
    "40": "Telemark",
    "42": "Agder",
    "46": "Vestland",
    "50": "Trøndelag",
    "55": "Troms",
    "56": "Finnmark",
}

EXPECTED_COUNTY_COUNTS = {
    "Agder": 25,
    "Akershus": 21,
    "Buskerud": 18,
    "Finnmark": 18,
    "Innlandet": 46,
    "Møre og Romsdal": 27,
    "Nordland": 41,
    "Oslo": 1,
    "Rogaland": 23,
    "Telemark": 17,
    "Troms": 21,
    "Trøndelag": 38,
    "Vestfold": 6,
    "Vestland": 43,
    "Østfold": 12,
}

EXPECTED_DISAMBIGUATED_NAMES = {
    "Herøy i Møre og Romsdal",
    "Herøy i Nordland",
    "Våler i Innlandet",
    "Våler i Østfold",
}

EXPECTED_MULTILINGUAL_COUNT = 22

TO_METRIC = Transformer.from_crs(
    SOURCE_CRS,
    "EPSG:3035",
    always_xy=True,
)


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def build_name(properties):
    """
    Build a " / "-separated label with the Norwegian name first,
    followed by the remaining official names in source order.
    """

    entries = sorted(
        properties["administrativenhetnavn"],
        key=lambda entry: int(entry["rekkefolge"]),
    )

    norwegian = [
        entry
        for entry in entries
        if entry["sprak"] == NORWEGIAN_LANGUAGE
    ]

    if len(norwegian) != 1:
        raise ValueError(
            f"{properties['kommunenummer']}: Expected exactly one "
            f"Norwegian name, found {len(norwegian)}."
        )

    others = [
        entry
        for entry in entries
        if entry["sprak"] != NORWEGIAN_LANGUAGE
    ]

    return " / ".join(
        entry["navn"].strip()
        for entry in norwegian + others
    )


def load_municipalities():
    data = json.loads(
        RAW_PATH.read_text(encoding="utf-8-sig")
    )

    if data["crs"]["properties"]["name"] != SOURCE_CRS:
        raise ValueError("Unexpected source CRS.")

    records = []

    for feature in data["features"]:
        properties = feature["properties"]

        if properties["objtype"] != MUNICIPALITY_OBJTYPE:
            continue

        number = properties["kommunenummer"]
        county_number = number[:2]

        if county_number not in COUNTY_NAMES:
            raise ValueError(
                f"{number}: Unknown county number {county_number}."
            )

        geometry = shape(feature["geometry"])

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(f"{number}: Invalid source geometry.")

        records.append({
            "number": number,
            "name": build_name(properties),
            "county": COUNTY_NAMES[county_number],
            "geometry": transform(TO_METRIC.transform, geometry),
        })

    if len(records) != MUNICIPALITY_COUNT:
        raise ValueError(
            f"Expected {MUNICIPALITY_COUNT} municipalities, "
            f"found {len(records)}."
        )

    used_counties = {
        record["number"][:2]
        for record in records
    }

    if used_counties != set(COUNTY_NAMES):
        raise ValueError(
            f"County numbers do not match: {sorted(used_counties)}"
        )

    multilingual = [
        record["name"]
        for record in records
        if " / " in record["name"]
    ]

    if len(multilingual) != EXPECTED_MULTILINGUAL_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_MULTILINGUAL_COUNT} multilingual "
            f"names, found {len(multilingual)}."
        )

    print(f"Municipalities: {len(records)}")
    print(f"Multilingual names: {len(multilingual)}")

    for name in sorted(multilingual, key=str.casefold):
        print(f"  {name}")

    return records


def disambiguate_names(records):
    counts = Counter(record["name"] for record in records)

    renamed = set()

    for record in records:
        if counts[record["name"]] > 1:
            record["name"] = f"{record['name']} i {record['county']}"

            renamed.add(record["name"])

    if renamed != EXPECTED_DISAMBIGUATED_NAMES:
        raise ValueError(
            f"Unexpected disambiguated names: {sorted(renamed)}"
        )

    print("\nDisambiguated duplicate names:")

    for name in sorted(renamed):
        print(f"  {name}")

    return sorted(
        records,
        key=lambda record: record["name"].casefold(),
    )


def polygonal(geometry):
    polygons = [
        part
        for part in get_parts(geometry)
        if part.geom_type == "Polygon" and not part.is_empty
    ]

    if not polygons:
        return MultiPolygon()

    return unary_union(polygons)


def load_land_outline():
    """
    Merge the pre-reform geoBoundaries municipalities into one land
    outline.

    Mismatched pre-reform municipality borders leave microscopic
    sliver holes in the merged outline. These are filled, otherwise
    they would be copied into the clipped post-reform municipalities
    and break the coverage once coordinates are rounded.
    """

    municipalities = simplification.load_municipalities()

    merged = unary_union([
        municipality["geometry"]
        for municipality in municipalities
    ])

    polygons = []
    filled = 0
    kept = 0

    for polygon in get_parts(merged):
        interiors = []

        for ring in polygon.interiors:
            if Polygon(ring).area < MAX_FILLED_HOLE_M2:
                filled += 1
            else:
                interiors.append(ring)
                kept += 1

        polygons.append(Polygon(polygon.exterior, interiors))

    land = unary_union(polygons)

    if not land.is_valid:
        raise ValueError("Invalid land outline.")

    print(f"Land outline area: {land.area / 1_000_000:,.1f} km²")
    print(f"Sliver holes filled: {filled}")
    print(f"Holes kept: {kept}")

    if kept != EXPECTED_LAND_HOLES:
        raise ValueError(
            f"Expected {EXPECTED_LAND_HOLES} land holes, found {kept}."
        )

    return land


def clip_to_land(records, land):
    clipped = []

    for record in records:
        geometry = polygonal(
            record["geometry"].intersection(land)
        )

        if geometry.is_empty:
            raise ValueError(
                f"{record['name']}: No land after clipping."
            )

        if not geometry.is_valid:
            raise ValueError(
                f"{record['name']}: Invalid geometry after clipping."
            )

        clipped.append({**record, "geometry": geometry})

    covered = unary_union([
        record["geometry"]
        for record in clipped
    ])

    uncovered = land.difference(covered).area / 1_000_000

    print(f"Land not covered by any municipality: {uncovered:.3f} km²")

    if uncovered > MAX_UNCOVERED_LAND_KM2:
        raise ValueError(
            f"Too much uncovered land ({uncovered:.3f} km²)."
        )

    sea_removed = sum(
        record["geometry"].area - item["geometry"].area
        for record, item in zip(records, clipped)
    ) / 1_000_000

    print(f"Sea area removed: {sea_removed:,.1f} km²")

    valid = bool(
        coverage_is_valid(
            np.array(
                [record["geometry"] for record in clipped],
                dtype=object,
            )
        )
    )

    print(f"Clipped coverage valid: {valid}")

    if not valid:
        raise ValueError("Clipped coverage is invalid.")

    return clipped


def validate_county_counts(records):
    counts = Counter(record["county"] for record in records)

    if dict(counts) != EXPECTED_COUNTY_COUNTS:
        raise ValueError(
            f"Unexpected municipality distribution: {dict(counts)}"
        )

    print("\nMunicipalities by county:")

    for county, count in sorted(counts.items()):
        print(f"  {county}: {count}")


def create_features(records, include_county):
    features = []

    for record in records:
        properties = {"name": record["name"]}

        if include_county:
            properties["county"] = record["county"]

        features.append({
            "type": "Feature",
            "id": record["name"],
            "properties": properties,
            "geometry": pre_reform.mapping(record["output_geometry"]),
        })

    return features


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("NORWAY POST-REFORM ADMINISTRATIVE PROCESSING")

    print("\nLoading Geonorge municipalities...")

    municipalities = load_municipalities()

    municipalities = disambiguate_names(municipalities)

    validate_county_counts(municipalities)

    print_heading("CLIPPING TO LAND")

    land = load_land_outline()

    municipalities = clip_to_land(municipalities, land)

    print_heading("SIMPLIFYING MUNICIPAL COVERAGE")

    print(
        f"Simplification tolerance: "
        f"{SIMPLIFICATION_TOLERANCE} metres"
    )

    municipalities = simplification.simplify(
        municipalities,
        SIMPLIFICATION_TOLERANCE,
    )

    counties = simplification.dissolve_counties(municipalities)

    print_heading("VALIDATING OUTPUT")

    for record in municipalities + counties:
        record["output_geometry"] = pre_reform.to_output_geometry(
            record["geometry"]
        )

    county_features = create_features(counties, include_county=False)

    municipality_features = create_features(
        municipalities,
        include_county=True,
    )

    pre_reform.validate_features(county_features, COUNTY_COUNT)
    pre_reform.validate_features(municipality_features, MUNICIPALITY_COUNT)

    pre_reform.validate_output_coverage(municipalities)

    print("\nAll validation checks passed.")

    print_heading("EXPORTING")

    pre_reform.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    pre_reform.PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    pre_reform.write_geojson(
        county_features,
        "post-reform-counties.geojson",
    )

    pre_reform.write_geojson(
        municipality_features,
        "post-reform-municipalities.geojson",
    )

    print("\nGenerating previews...")

    pre_reform.generate_preview(
        county_features,
        "post-reform-counties.png",
        "Norway - Post-reform Counties (2024+)",
        show_labels=True,
    )

    pre_reform.generate_preview(
        municipality_features,
        "post-reform-municipalities.png",
        "Norway - Post-reform Municipalities (2024+)",
    )

    print_heading("PROCESSING SUMMARY")

    print(f"Counties: {len(county_features)}")
    print(f"Municipalities: {len(municipality_features)}")

    print(
        f"Total administrative questions: "
        f"{len(county_features) + len(municipality_features)}"
    )

    print(
        "Geometry modifications: Clipped to geoBoundaries land "
        "outline, counties dissolved from municipalities"
    )
    print(
        f"Coordinate simplification: "
        f"{SIMPLIFICATION_TOLERANCE} m coverage simplification"
    )
    print("Coordinate rounding: 6 decimal places")
    print("PNG previews: 2")

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()
