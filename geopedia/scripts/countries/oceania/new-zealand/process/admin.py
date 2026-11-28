
"""
Process New Zealand's administrative boundary datasets.

Generates simplified GeoJSON files for:

    ADM1: Regions and Chatham Islands Territory
    ADM2: Territorial Authorities and Local Boards
    ADM3: Wards

Administrative names are cleaned by removing redundant suffixes.
Duplicate names are disambiguated using their parent divisions.

Parent divisions are determined using maximum spatial intersection
area in a New Zealand-centered equal-area projection.

All spatial matching is performed using original geometries before
simplification.

Features named "Area Outside Territorial Authority" or
"Area Outside Ward" are excluded because they do not represent
named administrative divisions.

Input:
    data/raw/countries/new-zealand/geoBoundaries-NZL-ADM1.geojson
    data/raw/countries/new-zealand/geoBoundaries-NZL-ADM2.geojson
    data/raw/countries/new-zealand/geoBoundaries-NZL-ADM3.geojson

Output:
    public/data/countries/new-zealand/geojson/regions.geojson
    public/data/countries/new-zealand/geojson/territorial-authorities.geojson
    public/data/countries/new-zealand/geojson/wards.geojson

Usage:
    python scripts/countries/oceania/new-zealand/process/admin.py
"""

import json
from collections import Counter, defaultdict
from pathlib import Path

import ijson
from pyproj import CRS, Transformer
from shapely import make_valid
from shapely.geometry import shape, mapping
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/new-zealand"
OUTPUT_DIR = ROOT / "public/data/countries/new-zealand/geojson"

INPUT_FILES = {
    1: RAW_DIR / "geoBoundaries-NZL-ADM1.geojson",
    2: RAW_DIR / "geoBoundaries-NZL-ADM2.geojson",
    3: RAW_DIR / "geoBoundaries-NZL-ADM3.geojson",
}

OUTPUT_FILES = {
    1: OUTPUT_DIR / "regions.geojson",
    2: OUTPUT_DIR / "territorial-authorities.geojson",
    3: OUTPUT_DIR / "wards.geojson",
}

EXPECTED_RAW_COUNTS = {
    1: 17,
    2: 88,
    3: 245,
}

EXPECTED_OUTPUT_COUNTS = {
    1: 17,
    2: 87,
    3: 232,
}

SIMPLIFY_TOLERANCES = {
    1: 0.005,
    2: 0.001,
    3: 0.001,
}

EXCLUDED_NAMES = {
    1: set(),
    2: {"Area Outside Territorial Authority"},
    3: {"Area Outside Ward"},
}

REGION_ISLANDS = {
    "Auckland": "North Island",
    "Bay of Plenty": "North Island",
    "Gisborne": "North Island",
    "Hawke's Bay": "North Island",
    "Manawatu-Wanganui": "North Island",
    "Northland": "North Island",
    "Taranaki": "North Island",
    "Waikato": "North Island",
    "Wellington": "North Island",

    "Canterbury": "South Island",
    "Marlborough": "South Island",
    "Nelson": "South Island",
    "Otago": "South Island",
    "Southland": "South Island",
    "Tasman": "South Island",
    "West Coast": "South Island",

    "Chatham Islands": "Chatham Islands",
}

# Lambert Azimuthal Equal Area projection centered on New Zealand.
# Supports both mainland New Zealand and the Chatham Islands.
EQUAL_AREA_CRS = CRS.from_proj4(
    "+proj=laea "
    "+lat_0=-41 "
    "+lon_0=173 "
    "+datum=WGS84 "
    "+units=m "
    "+no_defs"
)

PROJECT_TO_EQUAL_AREA = Transformer.from_crs(
    "EPSG:4326",
    EQUAL_AREA_CRS,
    always_xy=True,
).transform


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
    """Repair invalid geometry and retain polygonal components."""

    if not geometry.is_valid:
        geometry = make_valid(geometry)

    geometry = extract_polygonal_geometry(geometry)

    if geometry is None or geometry.is_empty:
        raise ValueError("Geometry has no polygonal components")

    if not geometry.is_valid:
        raise ValueError("Geometry remains invalid after repair")

    return geometry


def clean_name(raw_name, level):
    """Remove redundant administrative suffixes."""

    suffixes = {
        1: (
            " Region",
            " Territory",
        ),
        2: (
            " Local Board Area",
            " District",
            " City",
            " Territory",
        ),
        3: (
            " Ward",
        ),
    }

    name = raw_name.strip()

    for suffix in suffixes[level]:
        if name.endswith(suffix):
            return name[:-len(suffix)].strip()

    raise ValueError(
        f"Unexpected ADM{level} name: {raw_name}"
    )


def get_adm2_type(raw_name):
    """Determine the administrative type of an ADM2 feature."""

    suffix_types = {
        " Local Board Area": "Local Board",
        " District": "District",
        " City": "City",
        " Territory": "Territory",
    }

    for suffix, division_type in suffix_types.items():
        if raw_name.endswith(suffix):
            return division_type

    raise ValueError(
        f"Unknown ADM2 division type: {raw_name}"
    )


def read_dataset(level):
    """Read and prepare original administrative geometries."""

    path = INPUT_FILES[level]

    records = []
    seen_ids = set()

    raw_count = 0
    excluded_count = 0

    print(f"\n========== READING ADM{level} ==========")
    print(f"  File: {path.name}")

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            raw_count += 1

            props = feature["properties"]

            admin_id = props["shapeID"]
            raw_name = props["shapeName"].strip()

            if admin_id in seen_ids:
                raise ValueError(
                    f"Duplicate ADM{level} ID: {admin_id}"
                )

            seen_ids.add(admin_id)

            if raw_name in EXCLUDED_NAMES[level]:
                excluded_count += 1
                continue

            name = clean_name(raw_name, level)

            geometry = prepare_geometry(
                shape(feature["geometry"])
            )

            projected_geometry = prepare_geometry(
                transform(
                    PROJECT_TO_EQUAL_AREA,
                    geometry,
                )
            )

            properties = {
                "admin_id": admin_id,
                "name": name,
            }

            if level == 1:
                iso_code = props["shapeISO"]

                if not iso_code:
                    raise ValueError(
                        f"Missing ISO code for {name}"
                    )

                if name not in REGION_ISLANDS:
                    raise ValueError(
                        f"No island assigned to region: {name}"
                    )

                properties.update({
                    "iso_code": iso_code,
                    "island": REGION_ISLANDS[name],
                })

            elif level == 2:
                properties["type"] = get_adm2_type(
                    raw_name
                )

            records.append({
                "properties": properties,
                "raw_name": raw_name,
                "geometry": geometry,
                "projected_geometry": projected_geometry,
            })

    if raw_count != EXPECTED_RAW_COUNTS[level]:
        raise ValueError(
            f"Expected {EXPECTED_RAW_COUNTS[level]} "
            f"raw ADM{level} features, found {raw_count}"
        )

    if len(records) != EXPECTED_OUTPUT_COUNTS[level]:
        raise ValueError(
            f"Expected {EXPECTED_OUTPUT_COUNTS[level]} "
            f"retained ADM{level} features, "
            f"found {len(records)}"
        )

    print(f"  Raw features: {raw_count}")
    print(f"  Excluded features: {excluded_count}")
    print(f"  Retained features: {len(records)}")

    return records


def build_parent_index(parents):
    """Build a spatial index of projected parent geometries."""

    geometries = [
        record["projected_geometry"]
        for record in parents
    ]

    return STRtree(geometries)


def find_parent(child, parents, parent_index):
    """Find the parent with the largest intersection area."""

    geometry = child["projected_geometry"]

    candidate_indices = parent_index.query(
        geometry,
        predicate="intersects",
    )

    best_parent = None
    best_overlap = 0.0

    overlaps = []

    for index in candidate_indices:
        parent = parents[int(index)]

        parent_geometry = parent["projected_geometry"]

        overlap = geometry.intersection(
            parent_geometry
        ).area

        if overlap <= 0:
            continue

        overlaps.append({
            "name": parent["properties"]["name"],
            "area": overlap,
        })

        if overlap > best_overlap:
            best_overlap = overlap
            best_parent = parent

    if best_parent is None:
        raise ValueError(
            f"No overlapping parent found for "
            f"{child['raw_name']}"
        )

    overlap_percentage = (
        best_overlap / geometry.area * 100
    )

    overlaps.sort(
        key=lambda item: item["area"],
        reverse=True,
    )

    return best_parent, overlap_percentage, overlaps


def assign_regions(authorities, regions):
    """Assign each ADM2 feature its primary ADM1 region."""

    print("\n========== MATCHING ADM2 TO ADM1 ==========")

    parent_index = build_parent_index(regions)

    region_counts = Counter()
    low_overlap_matches = []

    for authority in authorities:
        parent, percentage, overlaps = find_parent(
            authority,
            regions,
            parent_index,
        )

        props = authority["properties"]
        parent_props = parent["properties"]

        props.update({
            "region": parent_props["name"],
            "region_id": parent_props["admin_id"],
            "island": parent_props["island"],
        })

        region_counts[parent_props["name"]] += 1

        if percentage < 90:
            low_overlap_matches.append((
                props["name"],
                parent_props["name"],
                percentage,
            ))

    print(f"  Matched features: {len(authorities)}")

    print("\n  Territorial authorities and local boards by region:")

    for region, count in sorted(region_counts.items()):
        print(f"    {region}: {count}")

    print("\n  Matches with less than 90% parent coverage:")

    if low_overlap_matches:
        for name, parent, percentage in sorted(
            low_overlap_matches
        ):
            print(
                f"    {name} -> {parent}: "
                f"{percentage:.2f}%"
            )
    else:
        print("    None")


def assign_territorial_authorities(wards, authorities):
    """Assign each ward its primary ADM2 division."""

    print("\n========== MATCHING ADM3 TO ADM2 ==========")

    parent_index = build_parent_index(authorities)

    authority_counts = Counter()
    low_overlap_matches = []

    for ward in wards:
        parent, percentage, overlaps = find_parent(
            ward,
            authorities,
            parent_index,
        )

        props = ward["properties"]
        parent_props = parent["properties"]

        props.update({
            "territorial_authority": parent_props["name"],
            "territorial_authority_id": parent_props["admin_id"],
            "region": parent_props["region"],
            "region_id": parent_props["region_id"],
            "island": parent_props["island"],
        })

        authority_counts[parent_props["name"]] += 1

        if percentage < 90:
            low_overlap_matches.append((
                props["name"],
                parent_props["name"],
                percentage,
            ))

    print(f"  Matched features: {len(wards)}")

    print("\n  Wards by territorial authority or local board:")

    for authority, count in sorted(
        authority_counts.items()
    ):
        print(f"    {authority}: {count}")

    print("\n  Matches with less than 90% parent coverage:")

    if low_overlap_matches:
        for name, parent, percentage in sorted(
            low_overlap_matches
        ):
            print(
                f"    {name} -> {parent}: "
                f"{percentage:.2f}%"
            )
    else:
        print("    None")


def disambiguate_names(records, parent_property, level):
    """Append parent names to duplicate administrative names."""

    print(f"\n========== DISAMBIGUATING ADM{level} ==========")

    records_by_name = defaultdict(list)

    for record in records:
        name = record["properties"]["name"]
        records_by_name[name].append(record)

    renamed_count = 0

    for name, duplicates in sorted(
        records_by_name.items()
    ):
        if len(duplicates) == 1:
            continue

        print(f"\n  Duplicate name: {name}")

        for record in duplicates:
            props = record["properties"]

            parent_name = props[parent_property]

            display_name = f"{name} ({parent_name})"

            props["name"] = display_name

            renamed_count += 1

            print(f"    {display_name}")

    final_names = Counter(
        record["properties"]["name"]
        for record in records
    )

    remaining_duplicates = {
        name: count
        for name, count in final_names.items()
        if count > 1
    }

    if remaining_duplicates:
        raise ValueError(
            f"Unresolved ADM{level} duplicate names: "
            f"{remaining_duplicates}"
        )

    print(f"\n  Renamed features: {renamed_count}")


def validate_records(records, level):
    """Validate processed administrative records."""

    expected_count = EXPECTED_OUTPUT_COUNTS[level]

    if len(records) != expected_count:
        raise ValueError(
            f"Expected {expected_count} ADM{level} records, "
            f"found {len(records)}"
        )

    ids = [
        record["properties"]["admin_id"]
        for record in records
    ]

    names = [
        record["properties"]["name"]
        for record in records
    ]

    if len(set(ids)) != len(ids):
        raise ValueError(
            f"Duplicate ADM{level} administrative IDs"
        )

    if len(set(names)) != len(names):
        raise ValueError(
            f"Duplicate ADM{level} administrative names"
        )

    required_properties = {
        1: {
            "admin_id",
            "name",
            "iso_code",
            "island",
        },
        2: {
            "admin_id",
            "name",
            "type",
            "region",
            "region_id",
            "island",
        },
        3: {
            "admin_id",
            "name",
            "territorial_authority",
            "territorial_authority_id",
            "region",
            "region_id",
            "island",
        },
    }

    for record in records:
        props = record["properties"]

        missing = required_properties[level] - set(props)

        if missing:
            raise ValueError(
                f"Missing properties for {props['name']}: "
                f"{sorted(missing)}"
            )

        for key in required_properties[level]:
            if not props[key]:
                raise ValueError(
                    f"Empty property {key} for {props['name']}"
                )


def write_dataset(records, level):
    """Simplify and write processed administrative geometries."""

    path = OUTPUT_FILES[level]
    tolerance = SIMPLIFY_TOLERANCES[level]

    print(f"\n========== WRITING ADM{level} ==========")
    print(f"  File: {path.name}")
    print(f"  Simplification tolerance: {tolerance}")

    validate_records(records, level)

    features = []

    for record in sorted(
        records,
        key=lambda item: item["properties"]["name"].casefold(),
    ):
        props = record["properties"]

        geometry = prepare_geometry(
            record["geometry"].simplify(
                tolerance,
                preserve_topology=True,
            )
        )

        features.append({
            "type": "Feature",
            "id": props["admin_id"],
            "properties": props,
            "geometry": mapping(geometry),
        })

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

    print(f"  Features: {len(features)}")
    print(f"  Size: {size_mb:.2f} MB")

    return size_mb


def print_summary(regions, authorities, wards, sizes):
    """Print final processing statistics."""

    print("\n========== ADM2 DIVISION TYPES ==========")

    type_counts = Counter(
        record["properties"]["type"]
        for record in authorities
    )

    for division_type, count in sorted(
        type_counts.items()
    ):
        print(f"  {division_type}: {count}")

    print("\n========== FEATURES BY ISLAND ==========")

    datasets = {
        "Regions": regions,
        "Territorial Authorities and Local Boards": authorities,
        "Wards": wards,
    }

    for label, records in datasets.items():
        print(f"\n  {label}:")

        island_counts = Counter(
            record["properties"]["island"]
            for record in records
        )

        for island, count in sorted(
            island_counts.items()
        ):
            print(f"    {island}: {count}")

    print("\n========== OUTPUT SUMMARY ==========")

    for level in (1, 2, 3):
        print(
            f"  {OUTPUT_FILES[level].name}: "
            f"{EXPECTED_OUTPUT_COUNTS[level]} features, "
            f"{sizes[level]:.2f} MB"
        )

    total_features = (
        len(regions)
        + len(authorities)
        + len(wards)
    )

    total_size = sum(sizes.values())

    print(f"\n  Total features: {total_features}")
    print(f"  Total size: {total_size:.2f} MB")


def main():
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    # Read original geometries.
    regions = read_dataset(1)
    authorities = read_dataset(2)

    # Resolve ADM2 parent relationships and duplicate names
    # before assigning wards to ADM2 features.
    assign_regions(authorities, regions)

    disambiguate_names(
        authorities,
        parent_property="region",
        level=2,
    )

    # ADM1 projected geometries are no longer required.
    for record in regions:
        del record["projected_geometry"]

    # Read and match wards using original geometries.
    wards = read_dataset(3)

    assign_territorial_authorities(
        wards,
        authorities,
    )

    disambiguate_names(
        wards,
        parent_property="territorial_authority",
        level=3,
    )

    # Release projected geometries before writing output.
    for records in (authorities, wards):
        for record in records:
            del record["projected_geometry"]

    # Simplification only occurs after all parent matching.
    sizes = {
        1: write_dataset(regions, 1),
        2: write_dataset(authorities, 2),
        3: write_dataset(wards, 3),
    }

    print_summary(
        regions,
        authorities,
        wards,
        sizes,
    )

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()
