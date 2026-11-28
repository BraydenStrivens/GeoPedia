
"""
Process Australia's state, territory, and local government area boundaries.

The full state and territory dataset contains 12 administrative regions.
The simplified eight-region state dataset excludes external territories
and incorporates Jervis Bay Territory into New South Wales for use in
state abbreviation and visual recognition quizzes.

Inputs:
    data/raw/countries/australia/State_7951544372231039557.geojson
    data/raw/countries/australia/LGA_-3461880443421261487.geojson

Outputs:
    public/data/countries/australia/geojson/states-territories.geojson
    public/data/countries/australia/geojson/states.geojson
    public/data/countries/australia/geojson/local-government-areas.geojson

Usage:
    python scripts/countries/oceania/australia/process/admin.py
"""

import json
from collections import defaultdict
from pathlib import Path

import ijson
from shapely import make_valid
from shapely.geometry import shape, mapping
from shapely.ops import unary_union


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/australia"
OUTPUT_DIR = ROOT / "public/data/countries/australia/geojson"

STATE_PATH = RAW_DIR / "State_7951544372231039557.geojson"
LGA_PATH = RAW_DIR / "LGA_-3461880443421261487.geojson"

STATE_TOLERANCE = 0.005
LGA_TOLERANCE = 0.001

EXPECTED_STATE_TERRITORY_COUNT = 12
EXPECTED_STATE_COUNT = 8
EXPECTED_LGA_COUNT = 564


STATE_METADATA = {
    "1": ("New South Wales", "NSW", "State"),
    "2": ("Victoria", "VIC", "State"),
    "3": ("Queensland", "QLD", "State"),
    "4": ("South Australia", "SA", "State"),
    "5": ("Western Australia", "WA", "State"),
    "6": ("Tasmania", "TAS", "State"),
    "7": ("Northern Territory", "NT", "Internal Territory"),
    "8": ("Australian Capital Territory", "ACT", "Internal Territory"),
    "9-cc": ("Cocos (Keeling) Islands", None, "External Territory"),
    "9-cx": ("Christmas Island", None, "External Territory"),
    "9-jbt": ("Jervis Bay Territory", None, "Internal Territory"),
    "9-nf": ("Norfolk Island", None, "External Territory"),
}

MAIN_STATE_IDS = (
    "1",
    "2",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
)

STATE_IDS_BY_ABBREVIATION = {
    abbreviation: state_id
    for state_id, (_, abbreviation, _) in STATE_METADATA.items()
    if abbreviation is not None
}

OTHER_TERRITORY_LGA_PARENTS = {
    "lgaVgu0GvW1EC5u": "9-cc",
    "lga68fdd0066f94": "9-cx",
}


def read_features(path):
    """Stream features from a GeoJSON file."""

    with path.open("rb") as file:
        yield from ijson.items(
            file,
            "features.item",
            use_float=True,
        )


def polygon_parts(geometry):
    """Extract polygonal components from a geometry."""

    if geometry.is_empty:
        return []

    if geometry.geom_type == "Polygon":
        return [geometry]

    if geometry.geom_type in (
        "MultiPolygon",
        "GeometryCollection",
    ):
        parts = []

        for component in geometry.geoms:
            parts.extend(polygon_parts(component))

        return parts

    return []


def repair_geometry(geometry):
    """Repair invalid geometries and retain polygonal components."""

    if not geometry.is_valid:
        geometry = make_valid(geometry)

    parts = polygon_parts(geometry)

    if not parts:
        raise ValueError("Geometry has no polygonal components.")

    return unary_union(parts)


def classify_other_territory(geometry):
    """
    Identify an Other Territories polygon using its geographic location.

    The source dataset assigns all four territories the same state_pid.
    """

    point = geometry.representative_point()

    lon = point.x
    lat = point.y

    # Cocos (Keeling) Islands.
    if 96 <= lon <= 98 and -13 <= lat <= -11:
        return "9-cc"

    # Christmas Island.
    if 105 <= lon <= 106 and -11 <= lat <= -10:
        return "9-cx"

    # Jervis Bay Territory.
    if 150 <= lon <= 151 and -36 <= lat <= -35:
        return "9-jbt"

    # Norfolk Island.
    if 167 <= lon <= 169 and -30 <= lat <= -28:
        return "9-nf"

    raise ValueError(
        f"Unrecognized Other Territories polygon: {lon}, {lat}"
    )


def consolidate_geometry(geometries, tolerance):
    """Merge component polygons and simplify the resulting geometry."""

    merged = repair_geometry(unary_union(geometries))

    simplified = merged.simplify(
        tolerance,
        preserve_topology=True,
    )

    return repair_geometry(simplified)


def create_feature(admin_id, properties, geometry):
    """Create a GeoJSON feature with a stable administrative ID."""

    return {
        "type": "Feature",
        "id": admin_id,
        "properties": {
            "admin_id": admin_id,
            **properties,
        },
        "geometry": mapping(geometry),
    }


def process_states_and_territories():
    """Process all 12 state and territory boundaries."""

    print("\n========== PROCESSING STATES AND TERRITORIES ==========")

    geometries_by_state = defaultdict(list)

    for feature in read_features(STATE_PATH):
        props = feature["properties"]

        if props.get("date_retired"):
            continue

        geometry = repair_geometry(shape(feature["geometry"]))
        state_id = str(props["state_pid"])

        if state_id == "9":
            state_id = classify_other_territory(geometry)

        if state_id not in STATE_METADATA:
            raise ValueError(f"Unknown state ID: {state_id}")

        geometries_by_state[state_id].append(geometry)

    features = []

    for state_id, metadata in STATE_METADATA.items():
        name, abbreviation, region_type = metadata

        geometries = geometries_by_state.get(state_id)

        if not geometries:
            raise ValueError(f"No polygons found for {name}")

        geometry = consolidate_geometry(
            geometries,
            STATE_TOLERANCE,
        )

        features.append(
            create_feature(
                state_id,
                {
                    "name": name,
                    "abbreviation": abbreviation,
                    "type": region_type,
                },
                geometry,
            )
        )

        print(f"  {name}: {len(geometries)} source polygons")

    return features


def create_states(states_and_territories):
    """
    Create the eight-region state dataset.

    Jervis Bay Territory is incorporated into New South Wales
    for quiz purposes. External territories are excluded.
    """

    print("\n========== CREATING STATES ==========")

    states_by_id = {
        feature["id"]: feature
        for feature in states_and_territories
    }

    features = []

    for state_id in MAIN_STATE_IDS:
        feature = states_by_id[state_id]

        geometry = shape(feature["geometry"])

        if state_id == "1":
            jervis_bay = shape(
                states_by_id["9-jbt"]["geometry"]
            )

            geometry = repair_geometry(
                unary_union([geometry, jervis_bay])
            )

        properties = {
            key: value
            for key, value in feature["properties"].items()
            if key != "admin_id"
        }

        features.append(
            create_feature(
                state_id,
                properties,
                geometry,
            )
        )

    print(f"  Created {len(features)} states and major territories")
    print("  Incorporated Jervis Bay Territory into New South Wales")
    print("  Excluded Cocos (Keeling) Islands")
    print("  Excluded Christmas Island")
    print("  Excluded Norfolk Island")

    return features


def resolve_lga_parent(lga_id, abbreviation):
    """Resolve an LGA's parent state or territory."""

    if abbreviation == "OT":
        if lga_id not in OTHER_TERRITORY_LGA_PARENTS:
            raise ValueError(
                f"Unknown Other Territories LGA: {lga_id}"
            )

        return OTHER_TERRITORY_LGA_PARENTS[lga_id]

    if abbreviation not in STATE_IDS_BY_ABBREVIATION:
        raise ValueError(
            f"Unknown state abbreviation: {abbreviation}"
        )

    return STATE_IDS_BY_ABBREVIATION[abbreviation]


def process_lgas():
    """Process local government area boundaries."""

    print("\n========== PROCESSING LGAs ==========")

    records = {}

    for feature in read_features(LGA_PATH):
        props = feature["properties"]

        lga_id = props["lga_pid"]

        state_id = resolve_lga_parent(
            lga_id,
            props["state"],
        )

        state_name, state_abbreviation, _ = STATE_METADATA[state_id]

        properties = {
            "name": props["lga_name"],
            "short_name": props["abb_name"],
            "state": state_name,
            "state_id": state_id,
            "state_abbreviation": state_abbreviation,
        }

        if lga_id not in records:
            records[lga_id] = {
                "properties": properties,
                "geometries": [],
            }

        record = records[lga_id]

        if record["properties"] != properties:
            raise ValueError(
                f"Inconsistent properties for LGA: {lga_id}"
            )

        geometry = repair_geometry(shape(feature["geometry"]))

        record["geometries"].append(geometry)

    features = []

    for lga_id, record in records.items():
        geometry = consolidate_geometry(
            record["geometries"],
            LGA_TOLERANCE,
        )

        features.append(
            create_feature(
                lga_id,
                record["properties"],
                geometry,
            )
        )

    features.sort(
        key=lambda feature: (
            feature["properties"]["state"],
            feature["properties"]["short_name"],
        )
    )

    print(f"  Processed {len(features)} unique LGAs")

    return features


def validate_features(features, expected_count):
    """Validate feature counts, identifiers, and geometries."""

    if len(features) != expected_count:
        raise ValueError(
            f"Expected {expected_count} features, "
            f"found {len(features)}"
        )

    seen_ids = set()

    for feature in features:
        admin_id = feature["properties"]["admin_id"]

        if admin_id in seen_ids:
            raise ValueError(f"Duplicate admin ID: {admin_id}")

        if feature["id"] != admin_id:
            raise ValueError(f"Mismatched feature ID: {admin_id}")

        seen_ids.add(admin_id)

        geometry = shape(feature["geometry"])

        if (
            geometry.is_empty
            or not geometry.is_valid
            or geometry.geom_type not in ("Polygon", "MultiPolygon")
        ):
            raise ValueError(f"Invalid geometry: {admin_id}")


def validate_lga_parents(lgas, states_and_territories):
    """Ensure every LGA references an existing state or territory."""

    state_ids = {
        feature["id"]
        for feature in states_and_territories
    }

    for feature in lgas:
        state_id = feature["properties"]["state_id"]

        if state_id not in state_ids:
            raise ValueError(
                f"Missing parent state for {feature['id']}"
            )


def write_geojson(path, features):
    """Write a compact GeoJSON FeatureCollection."""

    with path.open("w", encoding="utf-8") as file:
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

    size_mb = path.stat().st_size / 1_000_000

    print(
        f"  {path.name}: "
        f"{len(features)} features, "
        f"{size_mb:.2f} MB"
    )


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    states_and_territories = process_states_and_territories()
    states = create_states(states_and_territories)
    lgas = process_lgas()

    print("\n========== VALIDATING FEATURES ==========")

    validate_features(
        states_and_territories,
        EXPECTED_STATE_TERRITORY_COUNT,
    )

    validate_features(
        states,
        EXPECTED_STATE_COUNT,
    )

    validate_features(
        lgas,
        EXPECTED_LGA_COUNT,
    )

    validate_lga_parents(
        lgas,
        states_and_territories,
    )

    print("  All features passed validation")

    print("\n========== WRITING OUTPUTS ==========")

    write_geojson(
        OUTPUT_DIR / "states-territories.geojson",
        states_and_territories,
    )

    write_geojson(
        OUTPUT_DIR / "states.geojson",
        states,
    )

    write_geojson(
        OUTPUT_DIR / "local-government-areas.geojson",
        lgas,
    )

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()
