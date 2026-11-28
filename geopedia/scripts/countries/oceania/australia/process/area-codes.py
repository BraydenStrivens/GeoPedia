
"""
Generate Australia's geographic telephone area code boundaries.

Groups original state and territory polygons by their primary
two-digit geographic telephone area codes.

Geometries are dissolved before simplification to prevent
internal seams caused by independently simplified state boundaries.

Jervis Bay Territory is included in area code 02.
External territories are excluded.

These boundaries approximate telephone area code regions using
administrative boundaries and do not account for local exceptions.

Input:
    data/raw/countries/australia/State_7951544372231039557.geojson

Output:
    public/data/countries/australia/geojson/area-codes.geojson

Usage:
    python scripts/countries/oceania/australia/process/area-codes.py
"""

import json
from collections import defaultdict
from pathlib import Path

import ijson
from shapely import make_valid
from shapely.geometry import shape, mapping
from shapely.ops import unary_union


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/raw/countries/australia"
    / "State_7951544372231039557.geojson"
)

OUTPUT_PATH = (
    ROOT
    / "public/data/countries/australia/geojson"
    / "area-codes.geojson"
)

SIMPLIFY_TOLERANCE = 0.005

STATE_AREA_CODES = {
    "NSW": "02",
    "ACT": "02",
    "VIC": "03",
    "TAS": "03",
    "QLD": "07",
    "SA": "08",
    "WA": "08",
    "NT": "08",
}

STATE_NAMES = {
    "NSW": "New South Wales",
    "ACT": "Australian Capital Territory",
    "VIC": "Victoria",
    "TAS": "Tasmania",
    "QLD": "Queensland",
    "SA": "South Australia",
    "WA": "Western Australia",
    "NT": "Northern Territory",
}

EXPECTED_AREA_CODES = {"02", "03", "07", "08"}


def extract_polygonal_geometry(geometry):
    """Extract polygonal components from a repaired geometry."""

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
    """Repair invalid geometry and retain polygonal components."""

    if not geometry.is_valid:
        geometry = make_valid(geometry)

    return extract_polygonal_geometry(geometry)


def is_jervis_bay(geometry):
    """Identify Jervis Bay polygons within Other Territories."""

    point = geometry.representative_point()

    return (
        150 <= point.x <= 151
        and -36 <= point.y <= -35
    )


def read_state_geometries():
    """Read and assign original state polygons to area codes."""

    geometries_by_code = defaultdict(list)
    states_by_code = defaultdict(set)
    polygon_counts = defaultdict(int)

    processed_states = set()

    total_features = 0
    excluded_features = 0
    jervis_bay_count = 0

    print("\n========== READING RAW STATE POLYGONS ==========")

    with INPUT_PATH.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            total_features += 1

            props = feature["properties"]

            abbreviation = props["state_abbrev"]
            state_id = str(props["state_pid"])

            geometry = prepare_geometry(
                shape(feature["geometry"])
            )

            if geometry is None or geometry.is_empty:
                raise ValueError(
                    f"Missing polygonal geometry in feature "
                    f"{props.get('objectid')}"
                )

            if state_id == "9":
                if is_jervis_bay(geometry):
                    area_code = "02"

                    # Match the existing eight-region dataset,
                    # where Jervis Bay is incorporated into NSW.
                    state_name = STATE_NAMES["NSW"]

                    jervis_bay_count += 1
                else:
                    excluded_features += 1
                    continue

            elif abbreviation in STATE_AREA_CODES:
                area_code = STATE_AREA_CODES[abbreviation]
                state_name = STATE_NAMES[abbreviation]

                processed_states.add(abbreviation)

            else:
                raise ValueError(
                    f"Unexpected state: "
                    f"{abbreviation} ({state_id})"
                )

            geometries_by_code[area_code].append(geometry)
            states_by_code[area_code].add(state_name)
            polygon_counts[area_code] += 1

    if processed_states != set(STATE_AREA_CODES):
        missing_states = (
            set(STATE_AREA_CODES) - processed_states
        )

        raise ValueError(
            f"Missing states: {sorted(missing_states)}"
        )

    if set(geometries_by_code) != EXPECTED_AREA_CODES:
        raise ValueError("Unexpected set of area codes")

    if jervis_bay_count != 3:
        raise ValueError(
            f"Expected 3 Jervis Bay polygons, "
            f"found {jervis_bay_count}"
        )

    print(f"  Raw features: {total_features}")
    print(f"  Excluded features: {excluded_features}")
    print(f"  Jervis Bay polygons: {jervis_bay_count}")

    print("\n========== POLYGONS BY AREA CODE ==========")

    for area_code in sorted(polygon_counts):
        print(
            f"  {area_code}: "
            f"{polygon_counts[area_code]} polygons"
        )

    return geometries_by_code, states_by_code


def print_geometry_summary(geometry):
    """Report polygon counts and largest polygon areas."""

    if geometry.geom_type == "Polygon":
        polygons = [geometry]
    else:
        polygons = list(geometry.geoms)

    polygons.sort(
        key=lambda polygon: polygon.area,
        reverse=True,
    )

    print(f"  Geometry type: {geometry.geom_type}")
    print(f"  Valid: {geometry.is_valid}")
    print(f"  Polygon count: {len(polygons)}")

    print(
        f"  Interior rings: "
        f"{sum(len(p.interiors) for p in polygons)}"
    )

    print("  Five largest polygons:")

    for index, polygon in enumerate(polygons[:5], 1):
        print(f"    {index}. {polygon.area:.8f}")


def generate_features(
    geometries_by_code,
    states_by_code,
):
    """Dissolve and simplify each area code region."""

    features = []

    print("\n========== DISSOLVING AREA CODE REGIONS ==========")

    for area_code in sorted(geometries_by_code):
        geometries = geometries_by_code[area_code]
        states = sorted(states_by_code[area_code])

        print(f"\nArea code: {area_code}")
        print(f"  States: {', '.join(states)}")
        print(f"  Input polygons: {len(geometries)}")

        print("  Dissolving original geometries...")

        merged_geometry = prepare_geometry(
            unary_union(geometries)
        )

        if merged_geometry is None:
            raise ValueError(
                f"Empty merged geometry for {area_code}"
            )

        print("  Simplifying merged geometry...")

        simplified_geometry = prepare_geometry(
            merged_geometry.simplify(
                SIMPLIFY_TOLERANCE,
                preserve_topology=True,
            )
        )

        if (
            simplified_geometry is None
            or simplified_geometry.is_empty
            or not simplified_geometry.is_valid
        ):
            raise ValueError(
                f"Invalid output geometry for {area_code}"
            )

        print_geometry_summary(simplified_geometry)

        features.append({
            "type": "Feature",
            "id": area_code,
            "properties": {
                "area_code": area_code,
                "states": states,
            },
            "geometry": mapping(simplified_geometry),
        })

    return features


def main():
    geometries_by_code, states_by_code = (
        read_state_geometries()
    )

    features = generate_features(
        geometries_by_code,
        states_by_code,
    )

    if len(features) != len(EXPECTED_AREA_CODES):
        raise ValueError(
            f"Expected {len(EXPECTED_AREA_CODES)} features, "
            f"found {len(features)}"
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

    size_mb = OUTPUT_PATH.stat().st_size / 1_000_000

    print("\n========== OUTPUT ==========")
    print(f"  File: {OUTPUT_PATH.name}")
    print(f"  Features: {len(features)}")
    print(f"  Size: {size_mb:.2f} MB")

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()
