
"""
Generate approximate geographic phone code boundaries for New Zealand.

Phone code regions are constructed from administrative boundaries
based on the Plonk It New Zealand phone code reference map.

Most phone codes follow ADM1 regional boundaries. The 04 phone code
is constructed from five ADM2 divisions within the Wellington region:

    - Wellington City
    - Lower Hutt City
    - Upper Hutt City
    - Porirua City
    - Kapiti Coast District

The remainder of Wellington is assigned to 06.

Original geometries are dissolved before simplification to avoid
internal boundary artifacts caused by independent simplification.

Input:
    data/raw/countries/new-zealand/geoBoundaries-NZL-ADM1.geojson
    data/raw/countries/new-zealand/geoBoundaries-NZL-ADM2.geojson

Output:
    public/data/countries/new-zealand/geojson/area-codes.geojson

Usage:
    python scripts/countries/oceania/new-zealand/process/area-codes.py
"""

import json
from collections import defaultdict
from pathlib import Path

import ijson
from shapely import make_valid
from shapely.geometry import shape, mapping
from shapely.ops import unary_union


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/new-zealand"

ADM1_PATH = RAW_DIR / "geoBoundaries-NZL-ADM1.geojson"
ADM2_PATH = RAW_DIR / "geoBoundaries-NZL-ADM2.geojson"

OUTPUT_PATH = (
    ROOT
    / "public/data/countries/new-zealand/geojson"
    / "area-codes.geojson"
)

SIMPLIFY_TOLERANCE = 0.005

EXPECTED_CODES = {
    "03",
    "04",
    "06",
    "07",
    "09",
}

REGION_AREA_CODES = {
    "Auckland Region": "09",
    "Northland Region": "09",

    "Waikato Region": "07",
    "Bay of Plenty Region": "07",

    "Gisborne Region": "06",
    "Hawke's Bay Region": "06",
    "Manawatu-Wanganui Region": "06",
    "Taranaki Region": "06",

    "Canterbury Region": "03",
    "Marlborough Region": "03",
    "Nelson Region": "03",
    "Otago Region": "03",
    "Southland Region": "03",
    "Tasman Region": "03",
    "West Coast Region": "03",
    "Chatham Islands Territory": "03",
}

WELLINGTON_REGION = "Wellington Region"

AREA_CODE_04_DIVISIONS = {
    "Wellington City",
    "Lower Hutt City",
    "Upper Hutt City",
    "Porirua City",
    "Kapiti Coast District",
}


def extract_polygonal_geometry(geometry):
    """Extract polygonal components from a geometry."""

    if geometry.is_empty:
        return None

    if geometry.geom_type in {"Polygon", "MultiPolygon"}:
        return geometry

    if geometry.geom_type == "GeometryCollection":
        polygons = []

        for part in geometry.geoms:
            polygonal = extract_polygonal_geometry(part)

            if polygonal is not None:
                polygons.append(polygonal)

        if polygons:
            return unary_union(polygons)

    return None


def prepare_geometry(geometry):
    """Repair invalid geometries and retain polygonal components."""

    if not geometry.is_valid:
        geometry = make_valid(geometry)

    geometry = extract_polygonal_geometry(geometry)

    if geometry is None or geometry.is_empty:
        raise ValueError(
            "Geometry has no polygonal components"
        )

    if not geometry.is_valid:
        raise ValueError(
            "Geometry remains invalid after repair"
        )

    return geometry


def read_regions():
    """Read original ADM1 regional geometries."""

    regions = {}

    print("\n========== READING REGIONS ==========")

    with ADM1_PATH.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            name = feature["properties"]["shapeName"]

            if name in regions:
                raise ValueError(
                    f"Duplicate region: {name}"
                )

            regions[name] = prepare_geometry(
                shape(feature["geometry"])
            )

    expected_regions = (
        set(REGION_AREA_CODES)
        | {WELLINGTON_REGION}
    )

    actual_regions = set(regions)

    if actual_regions != expected_regions:
        raise ValueError(
            "Region set mismatch.\n"
            f"Missing: {sorted(expected_regions - actual_regions)}\n"
            f"Unexpected: {sorted(actual_regions - expected_regions)}"
        )

    print(f"  Regions loaded: {len(regions)}")

    return regions


def read_area_code_04_divisions():
    """Read the five ADM2 divisions belonging to phone code 04."""

    divisions = {}

    print("\n========== READING 04 DIVISIONS ==========")

    with ADM2_PATH.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            name = feature["properties"]["shapeName"]

            if name not in AREA_CODE_04_DIVISIONS:
                continue

            if name in divisions:
                raise ValueError(
                    f"Duplicate 04 division: {name}"
                )

            divisions[name] = prepare_geometry(
                shape(feature["geometry"])
            )

    missing = AREA_CODE_04_DIVISIONS - set(divisions)

    if missing:
        raise ValueError(
            f"Missing 04 divisions: {sorted(missing)}"
        )

    for name in sorted(divisions):
        print(f"  {name}")

    print(f"\n  Divisions loaded: {len(divisions)}")

    return divisions


def split_wellington(wellington, divisions):
    """Split Wellington into its 04 and 06 phone code areas."""

    print("\n========== SPLITTING WELLINGTON ==========")

    dissolved_divisions = prepare_geometry(
        unary_union(list(divisions.values()))
    )

    # Clip ADM2 geometries to the original ADM1 boundary.
    area_04 = prepare_geometry(
        wellington.intersection(dissolved_divisions)
    )

    # Assign the remainder of Wellington to 06.
    area_06 = prepare_geometry(
        wellington.difference(area_04)
    )

    overlap = area_04.intersection(area_06).area

    if overlap > 1e-9:
        raise ValueError(
            f"Wellington phone code areas overlap: {overlap}"
        )

    reconstructed = unary_union([area_04, area_06])

    difference = wellington.symmetric_difference(
        reconstructed
    ).area

    if difference > 1e-9:
        raise ValueError(
            f"Wellington reconstruction mismatch: {difference}"
        )

    print(
        f"  04 coverage: "
        f"{area_04.area / wellington.area * 100:.2f}%"
    )

    print(
        f"  06 coverage: "
        f"{area_06.area / wellington.area * 100:.2f}%"
    )

    print("  Wellington split validated.")

    return area_04, area_06


def build_area_codes(regions, divisions):
    """Group original administrative geometries by phone code."""

    grouped_geometries = defaultdict(list)
    grouped_regions = defaultdict(set)

    for region_name, area_code in REGION_AREA_CODES.items():
        grouped_geometries[area_code].append(
            regions[region_name]
        )

        display_name = (
            region_name
            .removesuffix(" Region")
            .removesuffix(" Territory")
        )

        grouped_regions[area_code].add(display_name)

    area_04, area_06 = split_wellington(
        regions[WELLINGTON_REGION],
        divisions,
    )

    grouped_geometries["04"].append(area_04)
    grouped_geometries["06"].append(area_06)

    grouped_regions["04"].add("Wellington")
    grouped_regions["06"].add("Wellington")

    if set(grouped_geometries) != EXPECTED_CODES:
        raise ValueError(
            "Unexpected phone code set"
        )

    print("\n========== DISSOLVING PHONE CODES ==========")

    records = []

    for area_code in sorted(grouped_geometries):
        geometries = grouped_geometries[area_code]

        dissolved = prepare_geometry(
            unary_union(geometries)
        )

        region_names = sorted(
            grouped_regions[area_code],
            key=str.casefold,
        )

        records.append({
            "area_code": area_code,
            "regions": region_names,
            "geometry": dissolved,
        })

        print(f"\n  {area_code}:")
        print(f"    Regions: {', '.join(region_names)}")
        print(f"    Geometry type: {dissolved.geom_type}")

        if dissolved.geom_type == "MultiPolygon":
            print(
                f"    Polygon count: "
                f"{len(dissolved.geoms)}"
            )

    return records


def validate_coverage(records, regions):
    """Validate coverage before simplifying the geometries."""

    print("\n========== VALIDATING COVERAGE ==========")

    original_union = unary_union(
        list(regions.values())
    )

    area_code_union = unary_union([
        record["geometry"]
        for record in records
    ])

    difference = original_union.symmetric_difference(
        area_code_union
    ).area

    if difference > 1e-8:
        raise ValueError(
            f"Phone code coverage mismatch: {difference}"
        )

    print("  All original regional areas are covered.")

    for index, first in enumerate(records):
        for second in records[index + 1:]:
            overlap = first["geometry"].intersection(
                second["geometry"]
            ).area

            if overlap > 1e-8:
                raise ValueError(
                    f"Unexpected overlap between "
                    f"{first['area_code']} and "
                    f"{second['area_code']}: {overlap}"
                )

    print("  No significant phone code overlaps.")


def write_geojson(records):
    """Simplify dissolved geometries and write the GeoJSON."""

    print("\n========== WRITING GEOJSON ==========")

    features = []

    for record in records:
        area_code = record["area_code"]

        simplified = prepare_geometry(
            record["geometry"].simplify(
                SIMPLIFY_TOLERANCE,
                preserve_topology=True,
            )
        )

        features.append({
            "type": "Feature",
            "id": area_code,
            "properties": {
                "area_code": area_code,
                "regions": record["regions"],
            },
            "geometry": mapping(simplified),
        })

    if len(features) != len(EXPECTED_CODES):
        raise ValueError(
            f"Unexpected feature count: {len(features)}"
        )

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT_PATH.open("w", encoding="utf-8") as file:
        json.dump(
            {
                "type": "FeatureCollection",
                "features": features,
            },
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    print(f"  Features: {len(features)}")
    print(f"  Simplification tolerance: {SIMPLIFY_TOLERANCE}")
    print(f"  Output: {OUTPUT_PATH.relative_to(ROOT)}")
    print(f"  Size: {OUTPUT_PATH.stat().st_size / 1_000_000:.2f} MB")


def main():
    regions = read_regions()

    divisions = read_area_code_04_divisions()

    records = build_area_codes(
        regions,
        divisions,
    )

    validate_coverage(
        records,
        regions,
    )

    write_geojson(records)

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()
