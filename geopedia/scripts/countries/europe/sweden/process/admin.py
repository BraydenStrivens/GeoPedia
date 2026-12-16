"""
Process Sweden's administrative boundaries.

ADM1: Counties (län), dissolved from municipalities
ADM2: Municipalities (kommuner), dissolved from districts
ADM3: Districts (distrikt)

The districts come from Lantmäteriet, clipped to the OpenStreetMap land
polygons by process/clip-districts.py. The district coverage is simplified
once, then dissolved into municipalities and counties, so all three levels
share the same borders and coastline.

Inputs:
    data/intermediate/countries/sweden/admin/clipped-districts.geojson

Dependencies:
    process/clip-districts.py

Outputs:
    public/data/countries/sweden/geojson/counties.geojson
    public/data/countries/sweden/geojson/municipalities.geojson
    public/data/countries/sweden/geojson/districts.geojson

    data/intermediate/countries/sweden/admin/previews/
        counties.png
        municipalities.png
        districts.png

Processing:
    - Simplify the district coverage at SIMPLIFICATION_TOLERANCE metres.
    - Dissolve districts into municipalities, and municipalities into
      counties.
    - Distinguish duplicate district names with the municipality
      ("Ekeby (Uppsala)").
    - Round coordinates to 6 decimal places.
    - Validate counts, hierarchy, alignment, geometry and coverage.

Usage:
    python scripts/countries/europe/sweden/process/admin.py
"""

import json
import sys
import time

from collections import Counter, defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import shapely

from matplotlib.collections import PatchCollection
from matplotlib.patches import PathPatch
from matplotlib.path import Path as MplPath
from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.geometry.polygon import orient
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[5]

INTERMEDIATE_DIR = ROOT / "data/intermediate/countries/sweden/admin"

INPUT_PATH = INTERMEDIATE_DIR / "clipped-districts.geojson"

OUTPUT_DIR = ROOT / "public/data/countries/sweden/geojson"

PREVIEW_DIR = INTERMEDIATE_DIR / "previews"

PROJECTED_CRS = "EPSG:3035"

SIMPLIFICATION_TOLERANCE = 25

COORDINATE_PRECISION = 1e-6

MIN_ALIGNMENT = 99.99

COUNTY_COUNT = 21
MUNICIPALITY_COUNT = 290
DISTRICT_COUNT = 2523

EXPECTED_DISAMBIGUATED_COUNT = 206

EXPECTED_MUNICIPALITY_COUNTS = {
    "Blekinge län": 5,
    "Dalarnas län": 15,
    "Gotlands län": 1,
    "Gävleborgs län": 10,
    "Hallands län": 6,
    "Jämtlands län": 8,
    "Jönköpings län": 13,
    "Kalmar län": 12,
    "Kronobergs län": 8,
    "Norrbottens län": 14,
    "Skåne län": 33,
    "Stockholms län": 26,
    "Södermanlands län": 9,
    "Uppsala län": 8,
    "Värmlands län": 16,
    "Västerbottens län": 15,
    "Västernorrlands län": 7,
    "Västmanlands län": 10,
    "Västra Götalands län": 49,
    "Örebro län": 12,
    "Östergötlands län": 13,
}

EXPECTED_DISTRICT_COUNTS = {
    "Blekinge län": 38,
    "Dalarnas län": 53,
    "Gotlands län": 92,
    "Gävleborgs län": 61,
    "Hallands län": 99,
    "Jämtlands län": 65,
    "Jönköpings län": 128,
    "Kalmar län": 109,
    "Kronobergs län": 86,
    "Norrbottens län": 38,
    "Skåne län": 382,
    "Stockholms län": 138,
    "Södermanlands län": 70,
    "Uppsala län": 113,
    "Värmlands län": 93,
    "Västerbottens län": 44,
    "Västernorrlands län": 64,
    "Västmanlands län": 58,
    "Västra Götalands län": 567,
    "Örebro län": 61,
    "Östergötlands län": 164,
}

TO_WGS84 = Transformer.from_crs(
    PROJECTED_CRS,
    "EPSG:4326",
    always_xy=True,
)

TO_METRIC = Transformer.from_crs(
    "EPSG:4326",
    PROJECTED_CRS,
    always_xy=True,
)


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def polygon_parts(geometry):
    return [
        part
        for part in shapely.get_parts(geometry)
        if part.geom_type == "Polygon" and not part.is_empty
    ]


def validate_coverage(geometries, label):
    valid = bool(
        shapely.coverage_is_valid(np.array(geometries, dtype=object))
    )

    print(f"{label} coverage valid: {valid}")

    if not valid:
        raise ValueError(f"{label} coverage is invalid.")


def load_districts():
    data = json.loads(INPUT_PATH.read_text(encoding="utf-8"))

    if data["crs"]["properties"]["name"] != PROJECTED_CRS:
        raise ValueError("Unexpected intermediate CRS.")

    districts = []

    for feature in data["features"]:
        properties = feature["properties"]

        geometry = shape(feature["geometry"])

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(f"{properties['code']}: Invalid geometry.")

        districts.append({
            **properties,
            "geometry": geometry,
        })

    if len(districts) != DISTRICT_COUNT:
        raise ValueError(
            f"Expected {DISTRICT_COUNT} districts, found {len(districts)}."
        )

    print(f"Districts: {len(districts):,}")

    print(
        f"Coordinates: "
        f"{sum(int(shapely.get_num_coordinates(d['geometry'])) for d in districts):,}"
    )

    validate_coverage(
        [district["geometry"] for district in districts],
        "Input district",
    )

    return districts


def disambiguate_names(districts):
    counts = Counter(district["name"] for district in districts)

    renamed = []

    for district in districts:
        if counts[district["name"]] > 1:
            district["name"] = f"{district['name']} ({district['municipality']})"
            renamed.append(district["name"])

    if len(renamed) != EXPECTED_DISAMBIGUATED_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_DISAMBIGUATED_COUNT} disambiguated names, "
            f"found {len(renamed)}."
        )

    if len({district["name"] for district in districts}) != DISTRICT_COUNT:
        raise ValueError("District names are still duplicated.")

    print(f"Disambiguated duplicate names: {len(renamed)}")

    for name in sorted(renamed, key=str.casefold)[:20]:
        print(f"  {name}")

    print(f"  ... {len(renamed) - 20} more")


def simplify(districts):
    start = time.perf_counter()

    original = [district["geometry"] for district in districts]

    simplified = shapely.coverage_simplify(
        np.array(original, dtype=object),
        tolerance=SIMPLIFICATION_TOLERANCE,
        simplify_boundary=True,
    )

    changes = []
    lost_parts = 0

    for district, before, after in zip(districts, original, simplified):
        parts = polygon_parts(after)

        if not parts:
            raise ValueError(f"{district['name']}: Empty after simplification.")

        after = shapely.MultiPolygon(parts)

        if not after.is_valid:
            raise ValueError(f"{district['name']}: Invalid after simplification.")

        lost_parts += len(polygon_parts(before)) - len(parts)

        changes.append((
            district["name"],
            abs(after.area - before.area) / before.area * 100,
        ))

        district["geometry"] = after

    coordinates_before = sum(
        int(shapely.get_num_coordinates(geometry)) for geometry in original
    )

    coordinates_after = sum(
        int(shapely.get_num_coordinates(district["geometry"]))
        for district in districts
    )

    values = np.array([change for _, change in changes])

    print(f"Tolerance: {SIMPLIFICATION_TOLERANCE} m")
    print(f"Coordinates: {coordinates_before:,} -> {coordinates_after:,}")
    print(f"Polygon parts removed: {lost_parts:,}")
    print(f"Mean area change: {values.mean():.4f}%")
    print(f"Maximum area change: {values.max():.4f}%")

    print("\nLargest area changes:")

    for name, change in sorted(changes, key=lambda item: -item[1])[:10]:
        print(f"  {name}: {change:.4f}%")

    print(f"Simplification time: {time.perf_counter() - start:.2f} seconds")

    validate_coverage(
        [district["geometry"] for district in districts],
        "Simplified district",
    )


def dissolve(children, key, parent_keys):
    groups = defaultdict(list)

    for child in children:
        groups[child[key]].append(child)

    parents = []

    for name, members in groups.items():
        geometry = shapely.coverage_union_all(
            np.array([member["geometry"] for member in members], dtype=object)
        )

        parts = polygon_parts(geometry)

        if not parts:
            raise ValueError(f"{name}: Empty dissolved geometry.")

        parents.append({
            "name": name,
            **{
                parent_key: members[0][parent_key]
                for parent_key in parent_keys
            },
            "geometry": shapely.MultiPolygon(parts),
        })

    return sorted(parents, key=lambda item: item["name"].casefold())


def to_output_geometry(geometry):
    wgs84 = transform(TO_WGS84.transform, geometry)

    output = shapely.set_precision(wgs84, COORDINATE_PRECISION)

    parts = polygon_parts(output)

    if len(parts) == 1:
        return parts[0]

    return shapely.MultiPolygon(parts)


def create_features(records, property_keys):
    features = []

    for record in sorted(records, key=lambda item: item["name"].casefold()):
        record["output_geometry"] = to_output_geometry(record["geometry"])

        features.append({
            "type": "Feature",
            "id": record["name"],
            "properties": {
                key: record[key]
                for key in property_keys
            },
            "geometry": mapping(record["output_geometry"]),
        })

    return features


def validate_features(features, expected_count, label):
    if len(features) != expected_count:
        raise ValueError(
            f"{label}: Expected {expected_count} features, found {len(features)}."
        )

    names = [feature["properties"]["name"] for feature in features]

    if len(set(names)) != expected_count:
        raise ValueError(f"{label}: Duplicate feature names.")

    for feature in features:
        name = feature["properties"]["name"]

        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{label}: Missing or invalid feature name.")

        if feature["id"] != name:
            raise ValueError(f"{name}: Feature ID does not match name.")

        geometry = shape(feature["geometry"])

        if geometry.geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError(f"{name}: Unsupported geometry type.")

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(f"{name}: Invalid geometry.")

        if geometry.area <= 0:
            raise ValueError(f"{name}: Non-positive geometry area.")

    print(f"{label}: {len(features):,} features valid")


def validate_counts(records, label, expected):
    counts = Counter(record["county"] for record in records)

    if dict(counts) != expected:
        raise ValueError(f"Unexpected {label} distribution: {dict(counts)}")

    print(f"{label} per county match expected counts")


def validate_alignment(children, parents, parent_key, label):
    parents_by_name = {
        parent["name"]: transform(TO_METRIC.transform, parent["output_geometry"])
        for parent in parents
    }

    alignments = []

    for child in children:
        geometry = transform(TO_METRIC.transform, child["output_geometry"])

        parent = parents_by_name[child[parent_key]]

        alignments.append((
            child["name"],
            geometry.intersection(parent).area / geometry.area * 100,
        ))

    minimum = min(alignments, key=lambda item: item[1])

    print(f"{label} minimum alignment: {minimum[1]:.6f}% ({minimum[0]})")

    if minimum[1] < MIN_ALIGNMENT:
        raise ValueError(
            f"{label}: {minimum[0]} alignment {minimum[1]:.6f}% "
            f"is below {MIN_ALIGNMENT}%."
        )


def count_coordinates(features):
    return sum(
        int(shapely.get_num_coordinates(shape(feature["geometry"])))
        for feature in features
    )


def write_geojson(features, filename):
    path = OUTPUT_DIR / filename

    path.write_text(
        json.dumps(
            {
                "type": "FeatureCollection",
                "features": features,
            },
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(f"\nExported: {path.name}")
    print(f"  Features: {len(features):,}")
    print(f"  Coordinates: {count_coordinates(features):,}")
    print(f"  File size: {path.stat().st_size / 1_000_000:.4f} MB")


def polygon_to_patch(polygon):
    polygon = orient(polygon, sign=1.0)

    vertices = []
    codes = []

    for ring in (polygon.exterior, *polygon.interiors):
        coordinates = list(ring.coords)

        vertices.extend(coordinates)

        codes.extend(
            [MplPath.MOVETO]
            + [MplPath.LINETO] * (len(coordinates) - 2)
            + [MplPath.CLOSEPOLY]
        )

    return PathPatch(MplPath(vertices, codes))


def generate_preview(features, filename, title, show_labels=False):
    fig, ax = plt.subplots(figsize=(8, 14), dpi=240)

    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    rng = np.random.default_rng(42)

    palette = plt.get_cmap("turbo")(
        np.linspace(0.05, 0.95, len(features))
    )

    rng.shuffle(palette)

    patches = []
    colors = []

    for index, feature in enumerate(features):
        geometry = transform(
            TO_METRIC.transform,
            shape(feature["geometry"]),
        )

        polygons = polygon_parts(geometry)

        for polygon in polygons:
            patches.append(polygon_to_patch(polygon))
            colors.append(palette[index])

        if show_labels:
            point = max(polygons, key=lambda polygon: polygon.area).representative_point()

            ax.text(
                point.x,
                point.y,
                feature["properties"]["name"],
                fontsize=8,
                ha="center",
                va="center",
                color="black",
                zorder=3,
                bbox={
                    "facecolor": "white",
                    "edgecolor": "none",
                    "alpha": 0.75,
                    "pad": 2,
                },
            )

    ax.add_collection(
        PatchCollection(
            patches,
            facecolors=colors,
            edgecolors="#333333",
            linewidths=0.4 if show_labels else 0.1,
        )
    )

    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.margins(0.025)
    ax.axis("off")

    fig.suptitle(title, fontsize=20, fontweight="bold", y=0.97)

    ax.set_title(
        f"{len(features):,} features | "
        f"Simplified at {SIMPLIFICATION_TOLERANCE} m",
        fontsize=11,
        pad=12,
    )

    fig.subplots_adjust(left=0.03, right=0.97, bottom=0.02, top=0.93)

    path = PREVIEW_DIR / filename

    fig.savefig(path, dpi=240, facecolor="white")

    plt.close(fig)

    print(f"Generated preview: {path.name}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    start = time.perf_counter()

    print_heading("SWEDEN ADMINISTRATIVE PROCESSING")

    print("\nLoading clipped districts...")

    districts = load_districts()

    disambiguate_names(districts)

    print_heading("SIMPLIFYING DISTRICT COVERAGE")

    simplify(districts)

    print_heading("DISSOLVING")

    municipalities = dissolve(districts, "municipality", ["county"])
    counties = dissolve(municipalities, "county", [])

    print(f"Municipalities: {len(municipalities)}")
    print(f"Counties: {len(counties)}")

    print_heading("VALIDATING OUTPUT")

    county_features = create_features(counties, ["name"])

    municipality_features = create_features(
        municipalities,
        ["name", "county"],
    )

    district_features = create_features(
        districts,
        ["name", "municipality", "county"],
    )

    validate_features(county_features, COUNTY_COUNT, "Counties")
    validate_features(municipality_features, MUNICIPALITY_COUNT, "Municipalities")
    validate_features(district_features, DISTRICT_COUNT, "Districts")

    validate_counts(municipalities, "Municipalities", EXPECTED_MUNICIPALITY_COUNTS)
    validate_counts(districts, "Districts", EXPECTED_DISTRICT_COUNTS)

    for label, records in (
        ("Exported municipality", municipalities),
        ("Exported district", districts),
    ):
        validate_coverage(
            [record["output_geometry"] for record in records],
            label,
        )

    validate_alignment(municipalities, counties, "county", "Municipalities -> Counties")
    validate_alignment(districts, municipalities, "municipality", "Districts -> Municipalities")

    print("\nAll validation checks passed.")

    print_heading("EXPORTING")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    write_geojson(county_features, "counties.geojson")
    write_geojson(municipality_features, "municipalities.geojson")
    write_geojson(district_features, "districts.geojson")

    print("\nGenerating previews...")

    generate_preview(county_features, "counties.png", "Sweden - Counties", show_labels=True)
    generate_preview(municipality_features, "municipalities.png", "Sweden - Municipalities")
    generate_preview(district_features, "districts.png", "Sweden - Districts")

    print_heading("PROCESSING SUMMARY")

    print(f"Counties: {len(county_features)}")
    print(f"Municipalities: {len(municipality_features)}")
    print(f"Districts: {len(district_features):,}")

    print(
        f"Total administrative questions: "
        f"{len(county_features) + len(municipality_features) + len(district_features):,}"
    )

    print(
        "Geometry modifications: Districts clipped to OSM land polygons "
        "(process/clip-districts.py), municipalities and counties dissolved "
        "from districts"
    )
    print(f"Coordinate simplification: {SIMPLIFICATION_TOLERANCE} m coverage simplification")
    print("Coordinate rounding: 6 decimal places")
    print("PNG previews: 3")
    print(f"Processing time: {time.perf_counter() - start:.2f} seconds")

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()
