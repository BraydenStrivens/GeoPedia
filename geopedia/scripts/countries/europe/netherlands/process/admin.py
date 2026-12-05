"""
Process administrative boundary datasets for the Netherlands.

Processing:
    - Preserves all 12 provinces and 344 municipalities.
    - Uses ISO codes as province identifiers.
    - Uses geoBoundaries shape IDs as municipality identifiers.
    - Assigns municipalities to provinces using maximum
      geographic overlap in an equal-area projection.
    - Simplifies geometries after establishing parent relationships.
    - Validates identifiers, names, geometries, and parent coverage.

Inputs:
    data/raw/countries/netherlands/geoBoundaries-NLD-ADM1.geojson
    data/raw/countries/netherlands/geoBoundaries-NLD-ADM2.geojson

Outputs:
    public/data/countries/netherlands/geojson/provinces.geojson
    public/data/countries/netherlands/geojson/municipalities.geojson

Usage:
    python scripts/countries/europe/netherlands/process/admin.py
"""

from collections import Counter
from pathlib import Path
import json
import unicodedata

import ijson

from pyproj import Transformer

from shapely import get_num_coordinates, make_valid
from shapely.geometry import shape, mapping
from shapely.ops import transform, unary_union
from shapely.prepared import prep
from shapely.strtree import STRtree
from shapely.validation import explain_validity


ROOT = Path(__file__).resolve().parents[5]

INPUT_DIR = (
    ROOT / "data/raw/countries/netherlands"
)

OUTPUT_DIR = (
    ROOT / "public/data/countries/netherlands/geojson"
)

DATASETS = {
    1: "geoBoundaries-NLD-ADM1.geojson",
    2: "geoBoundaries-NLD-ADM2.geojson",
}

OUTPUT_FILENAMES = {
    1: "provinces.geojson",
    2: "municipalities.geojson",
}

EXPECTED_COUNTS = {
    1: 12,
    2: 344,
}

EXPECTED_PROVINCE_IDS = {
    "NL-DR",
    "NL-FL",
    "NL-FR",
    "NL-GE",
    "NL-GR",
    "NL-LI",
    "NL-NB",
    "NL-NH",
    "NL-OV",
    "NL-UT",
    "NL-ZE",
    "NL-ZH",
}

SIMPLIFY_TOLERANCES = {
    1: 0.002,
    2: 0.0005,
}

LOW_OVERLAP_THRESHOLD = 90.0

TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    (
        "+proj=laea "
        "+lat_0=52 "
        "+lon_0=5.5 "
        "+datum=WGS84 "
        "+units=m "
        "+no_defs"
    ),
    always_xy=True,
)


# ---------------------------------------------------------------------
# Geometry utilities
# ---------------------------------------------------------------------

def polygon_parts(geometry):
    """Recursively extract polygonal components."""

    if geometry.is_empty:
        return []

    if geometry.geom_type == "Polygon":
        return [geometry]

    if hasattr(geometry, "geoms"):
        parts = []

        for component in geometry.geoms:
            parts.extend(
                polygon_parts(component)
            )

        return parts

    return []


def validate_geometry(geometry, label):
    """Validate a nonempty polygonal geometry."""

    if geometry.is_empty:
        raise ValueError(
            f"Empty geometry: {label}"
        )

    if geometry.geom_type not in {
        "Polygon",
        "MultiPolygon",
    }:
        raise ValueError(
            f"Unexpected geometry type for {label}: "
            f"{geometry.geom_type}"
        )

    if not geometry.is_valid:
        raise ValueError(
            f"Invalid geometry for {label}: "
            f"{explain_validity(geometry)}"
        )

    if geometry.area <= 0:
        raise ValueError(
            f"Nonpositive geometry area: {label}"
        )


def prepare_geometry(geometry, label):
    """Repair invalid geometries and retain polygonal components."""

    if geometry.is_empty:
        raise ValueError(
            f"Empty geometry: {label}"
        )

    if (
        geometry.is_valid
        and geometry.geom_type in {
            "Polygon",
            "MultiPolygon",
        }
    ):
        validate_geometry(
            geometry,
            label,
        )

        return geometry

    print(
        f"  Repairing geometry: {label} "
        f"({explain_validity(geometry)})"
    )

    repaired = make_valid(geometry)

    parts = polygon_parts(repaired)

    if not parts:
        raise ValueError(
            f"No polygonal components after repair: {label}"
        )

    repaired = unary_union(parts)

    validate_geometry(
        repaired,
        label,
    )

    return repaired


def project_geometry(geometry, label):
    """Project geometry into an equal-area coordinate system."""

    projected = transform(
        TRANSFORMER.transform,
        geometry,
    )

    return prepare_geometry(
        projected,
        f"{label} (projected)",
    )


# ---------------------------------------------------------------------
# Property utilities
# ---------------------------------------------------------------------

def get_string(properties, key):
    """Extract a required nonempty string property."""

    value = properties.get(key)

    if not isinstance(value, str) or not value.strip():
        raise ValueError(
            f"Invalid property {key}: {value!r}"
        )

    return value.strip()


def normalize_name(name):
    """Normalize administrative names without translating them."""

    return unicodedata.normalize(
        "NFC",
        name.strip(),
    )


# ---------------------------------------------------------------------
# Source loading
# ---------------------------------------------------------------------

def load_dataset(level):
    """Load an administrative dataset using streaming reads."""

    filename = DATASETS[level]

    path = INPUT_DIR / filename

    records = []

    with path.open("rb") as file:
        features = ijson.items(
            file,
            "features.item",
            use_float=True,
        )

        for feature in features:
            properties = feature.get("properties") or {}

            if properties.get("shapeGroup") != "NLD":
                raise ValueError(
                    f"Unexpected country in {filename}"
                )

            if properties.get("shapeType") != f"ADM{level}":
                raise ValueError(
                    f"Unexpected administrative level in {filename}"
                )

            name = normalize_name(
                get_string(
                    properties,
                    "shapeName",
                )
            )

            id_property = (
                "shapeISO"
                if level == 1
                else "shapeID"
            )

            admin_id = get_string(
                properties,
                id_property,
            )

            geometry_data = feature.get("geometry")

            if geometry_data is None:
                raise ValueError(
                    f"Missing geometry: {name}"
                )

            geometry = prepare_geometry(
                shape(geometry_data),
                name,
            )

            records.append({
                "admin_id": admin_id,
                "name": name,
                "geometry": geometry,
            })

    validate_dataset(
        records,
        level,
    )

    print(
        f"  ADM{level}: "
        f"{len(records):,} features"
    )

    return records


# ---------------------------------------------------------------------
# Dataset validation
# ---------------------------------------------------------------------

def validate_dataset(records, level):
    """Validate feature counts, identifiers, names, and geometries."""

    expected_count = EXPECTED_COUNTS[level]

    if len(records) != expected_count:
        raise ValueError(
            f"ADM{level}: expected {expected_count} features, "
            f"got {len(records)}"
        )

    ids = Counter(
        record["admin_id"]
        for record in records
    )

    duplicate_ids = {
        admin_id: count
        for admin_id, count in ids.items()
        if count > 1
    }

    if duplicate_ids:
        raise ValueError(
            f"Duplicate ADM{level} identifiers: "
            f"{duplicate_ids}"
        )

    names = Counter(
        record["name"].casefold()
        for record in records
    )

    duplicate_names = {
        name: count
        for name, count in names.items()
        if count > 1
    }

    if duplicate_names:
        raise ValueError(
            f"Duplicate ADM{level} names: "
            f"{duplicate_names}"
        )

    if level == 1:
        actual_ids = set(ids)

        if actual_ids != EXPECTED_PROVINCE_IDS:
            raise ValueError(
                "Unexpected province identifiers: "
                f"missing={EXPECTED_PROVINCE_IDS - actual_ids}, "
                f"unexpected={actual_ids - EXPECTED_PROVINCE_IDS}"
            )

    for record in records:
        validate_geometry(
            record["geometry"],
            record["name"],
        )


# ---------------------------------------------------------------------
# Administrative hierarchy
# ---------------------------------------------------------------------

def assign_provinces(provinces, municipalities):
    """Assign each municipality to its maximum-overlap province."""

    projected_provinces = [
        project_geometry(
            province["geometry"],
            province["name"],
        )
        for province in provinces
    ]

    prepared_provinces = [
        prep(geometry)
        for geometry in projected_provinces
    ]

    tree = STRtree(projected_provinces)

    low_overlap_matches = []

    overlap_percentages = []

    for municipality in municipalities:
        geometry = project_geometry(
            municipality["geometry"],
            municipality["name"],
        )

        municipality_area = geometry.area

        candidate_indices = tree.query(
            geometry,
            predicate="intersects",
        )

        best_index = None

        best_overlap = 0.0

        for index in sorted(candidate_indices):
            index = int(index)

            province_geometry = projected_provinces[index]

            if prepared_provinces[index].covers(geometry):
                best_index = index
                best_overlap = municipality_area
                break

            overlap = geometry.intersection(
                province_geometry
            ).area

            if overlap > best_overlap:
                best_index = index
                best_overlap = overlap

        if best_index is None or best_overlap <= 0:
            raise ValueError(
                f"No matching province for "
                f"{municipality['name']}"
            )

        province = provinces[best_index]

        municipality["province"] = province["name"]

        municipality["province_id"] = province["admin_id"]

        overlap_percentage = (
            100 * best_overlap / municipality_area
        )

        overlap_percentages.append(
            overlap_percentage
        )

        if overlap_percentage < LOW_OVERLAP_THRESHOLD:
            low_overlap_matches.append({
                "municipality": municipality["name"],
                "province": province["name"],
                "overlap": overlap_percentage,
            })

    print("\nPARENT MATCHING")
    print("-" * 65)

    print(
        f"  Matched municipalities: "
        f"{len(municipalities):,}"
    )

    print(
        f"  Minimum overlap: "
        f"{min(overlap_percentages):.4f}%"
    )

    print(
        f"  Average overlap: "
        f"{sum(overlap_percentages) / len(overlap_percentages):.4f}%"
    )

    print(
        f"  Matches below {LOW_OVERLAP_THRESHOLD:.0f}%: "
        f"{len(low_overlap_matches)}"
    )

    for match in sorted(
        low_overlap_matches,
        key=lambda match: match["overlap"],
    ):
        print(
            f"    {match['municipality']} -> "
            f"{match['province']} "
            f"({match['overlap']:.4f}%)"
        )


def validate_hierarchy(provinces, municipalities):
    """Validate parent relationships and complete province coverage."""

    provinces_by_id = {
        province["admin_id"]: province
        for province in provinces
    }

    represented_provinces = set()

    for municipality in municipalities:
        province_id = municipality.get("province_id")

        if province_id not in provinces_by_id:
            raise ValueError(
                f"Invalid province ID for "
                f"{municipality['name']}: {province_id}"
            )

        province = provinces_by_id[province_id]

        if municipality.get("province") != province["name"]:
            raise ValueError(
                f"Province name mismatch for "
                f"{municipality['name']}"
            )

        represented_provinces.add(
            province_id
        )

    missing_provinces = (
        set(provinces_by_id)
        - represented_provinces
    )

    if missing_provinces:
        raise ValueError(
            f"Provinces without municipalities: "
            f"{missing_provinces}"
        )

    print("  Administrative hierarchy: passed")
    print("  Parent coverage: passed")


# ---------------------------------------------------------------------
# Output preparation
# ---------------------------------------------------------------------

def prepare_output(records, level):
    """Simplify geometries and create GeoJSON features."""

    tolerance = SIMPLIFY_TOLERANCES[level]

    features = []

    original_coordinates = 0

    simplified_coordinates = 0

    for record in sorted(
        records,
        key=lambda record: (
            record["name"].casefold(),
            record["admin_id"],
        ),
    ):
        geometry = record["geometry"]

        original_coordinates += get_num_coordinates(
            geometry
        )

        simplified = geometry.simplify(
            tolerance,
            preserve_topology=True,
        )

        simplified = prepare_geometry(
            simplified,
            f"{record['name']} (simplified)",
        )

        simplified_coordinates += get_num_coordinates(
            simplified
        )

        properties = {
            "admin_id": record["admin_id"],
            "name": record["name"],
        }

        if level == 2:
            properties.update({
                "province": record["province"],
                "province_id": record["province_id"],
            })

        features.append({
            "type": "Feature",
            "id": record["admin_id"],
            "properties": properties,
            "geometry": mapping(simplified),
        })

    if len(features) != EXPECTED_COUNTS[level]:
        raise ValueError(
            f"Unexpected output count for ADM{level}"
        )

    return {
        "features": features,
        "original_coordinates": original_coordinates,
        "simplified_coordinates": simplified_coordinates,
    }


def write_geojson(filename, features):
    """Write a compact GeoJSON FeatureCollection."""

    path = OUTPUT_DIR / filename

    temporary_path = path.with_suffix(
        ".geojson.tmp"
    )

    collection = {
        "type": "FeatureCollection",
        "features": features,
    }

    with temporary_path.open(
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            collection,
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    temporary_path.replace(path)

    return path.stat().st_size


# ---------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------

def print_hierarchy(provinces, municipalities):
    """Print municipality counts by province."""

    counts = Counter(
        municipality["province_id"]
        for municipality in municipalities
    )

    print("\nMUNICIPALITIES BY PROVINCE")
    print("-" * 65)

    for province in sorted(
        provinces,
        key=lambda province: province["name"].casefold(),
    ):
        admin_id = province["admin_id"]

        print(
            f"  {admin_id} | "
            f"{province['name']}: "
            f"{counts[admin_id]}"
        )

    print(
        f"\n  Total municipalities: "
        f"{sum(counts.values()):,}"
    )


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main():
    print("NETHERLANDS ADMINISTRATIVE DATA PROCESSING")

    print("\nLoading source datasets...")

    provinces = load_dataset(1)

    municipalities = load_dataset(2)

    print("\nEstablishing administrative hierarchy...")

    assign_provinces(
        provinces,
        municipalities,
    )

    print("\nVALIDATION")
    print("-" * 65)

    validate_dataset(
        provinces,
        1,
    )

    print("  Provinces: passed")

    validate_dataset(
        municipalities,
        2,
    )

    print("  Municipalities: passed")

    validate_hierarchy(
        provinces,
        municipalities,
    )

    print_hierarchy(
        provinces,
        municipalities,
    )

    print("\nPreparing output geometries...")

    datasets = {
        1: prepare_output(provinces, 1),
        2: prepare_output(municipalities, 2),
    }

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("\nOUTPUT DATASETS")
    print("-" * 65)

    total_features = 0

    total_size = 0

    for level, dataset in datasets.items():
        filename = OUTPUT_FILENAMES[level]

        features = dataset["features"]

        original = dataset["original_coordinates"]

        simplified = dataset["simplified_coordinates"]

        reduction = (
            100 * (1 - simplified / original)
        )

        size = write_geojson(
            filename,
            features,
        )

        total_features += len(features)

        total_size += size

        print(f"\n{filename}")

        print(
            f"  Features: "
            f"{len(features):,}"
        )

        print(
            f"  Simplification tolerance: "
            f"{SIMPLIFY_TOLERANCES[level]}"
        )

        print(
            f"  Coordinates: "
            f"{original:,} -> {simplified:,}"
        )

        print(
            f"  Coordinate reduction: "
            f"{reduction:.2f}%"
        )

        print(
            f"  Size: "
            f"{size / 1_000_000:.2f} MB"
        )

    print("\n" + "=" * 65)
    print("FINAL SUMMARY")
    print("=" * 65)

    print(
        f"  Total features: "
        f"{total_features:,}"
    )

    print(
        f"  Total size: "
        f"{total_size / 1_000_000:.2f} MB"
    )

    print("  All structural and hierarchy validations passed.")


if __name__ == "__main__":
    main()