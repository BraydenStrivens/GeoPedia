"""
Process Norway's pre-reform (2020-2023) administrative boundary
datasets.

ADM1: Counties (fylker), 2020-2023
ADM2: Municipalities (kommuner), 2020-2023

Inputs:
    data/raw/countries/norway/geoboundaries/geoBoundaries-NOR-ADM1.geojson
    data/raw/countries/norway/geoboundaries/geoBoundaries-NOR-ADM2.geojson

Dependencies:
    inspect/pre-reform-admin-simplification.py

Outputs:
    public/data/countries/norway/geojson/pre-reform-counties.geojson
    public/data/countries/norway/geojson/pre-reform-municipalities.geojson

    data/intermediate/countries/norway/admin/previews/
        pre-reform-counties.png
        pre-reform-municipalities.png

Processing:
    - Merge duplicate-name municipality fragments (363 -> 356).
    - Reorder multilingual names so the Norwegian name comes first,
      separated with " / ".
    - Repair mismatched shared municipality edges.
    - Simplify municipal coverage at 50 metres.
    - Dissolve municipalities into counties.
    - Round coordinates to 6 decimal places.
    - Validate counts, hierarchy, geometry and coverage.

Usage:
    python scripts/countries/europe/norway/process/pre-reform-admin.py
"""

import importlib.util
import json
import sys

from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np

from matplotlib.collections import PatchCollection
from matplotlib.path import Path as MplPath
from matplotlib.patches import PathPatch

from shapely import (
    coverage_is_valid,
    get_num_coordinates,
    set_precision,
)
from shapely.geometry import mapping, shape
from shapely.geometry.polygon import orient
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/norway/geoboundaries"

ADM1_PATH = RAW_DIR / "geoBoundaries-NOR-ADM1.geojson"

OUTPUT_DIR = ROOT / "public/data/countries/norway/geojson"

PREVIEW_DIR = (
    ROOT / "data/intermediate/countries/norway/admin/previews"
)

SIMPLIFICATION_PATH = (
    Path(__file__).resolve().parent.parent
    / "inspect/pre-reform-admin-simplification.py"
)

SPEC = importlib.util.spec_from_file_location(
    "admin_simplification",
    SIMPLIFICATION_PATH,
)

simplification = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(simplification)


SIMPLIFICATION_TOLERANCE = 50

COORDINATE_PRECISION = 1e-6

COUNTY_COUNT = 11
MUNICIPALITY_COUNT = 356

EXPECTED_COUNTY_COUNTS = {
    "Agder": 25,
    "Innlandet": 46,
    "Møre og Romsdal": 26,
    "Nordland": 41,
    "Oslo": 1,
    "Rogaland": 23,
    "Troms og Finnmark": 39,
    "Trøndelag": 38,
    "Vestfold og Telemark": 23,
    "Vestland": 43,
    "Viken": 51,
}

# Official multilingual names, reordered so the Norwegian name comes
# first and separated with " / " (GeoPedia's multilingual label style),
# plus clean-ups of geoBoundaries naming notes.
MUNICIPALITY_NAME_OVERRIDES = {
    "Aarborte – Hattfjelldal": "Hattfjelldal / Aarborte",
    "Deatnu – Tana": "Tana / Deatnu",
    "Dielddanuorri – Tjeldsund": "Tjeldsund / Dielddanuorri",
    "Fauske – Fuossko": "Fauske / Fuossko",
    "Guovdageaidnu – Kautokeino": "Kautokeino / Guovdageaidnu",
    "Gáivuotna – Kåfjord – Kaivuono": "Kåfjord / Gáivuotna / Kaivuono",
    "Hammerfest – Hámmerfeasta": "Hammerfest / Hámmerfeasta",
    "Harstad – Hárstták": "Harstad / Hárstták",
    "Hábmer – Hamarøy": "Hamarøy / Hábmer",
    "Kárášjohka – Karasjok": "Karasjok / Kárášjohka",
    "Loabák – Lavangen": "Lavangen / Loabák",
    "Namsos – Nåavmesjenjaelmie": "Namsos / Nåavmesjenjaelmie",
    "Nordreisa – Ráisa – Raisi": "Nordreisa / Ráisa / Raisi",
    "Porsanger – Porsáŋgu – Porsanki": "Porsanger / Porsáŋgu / Porsanki",
    "Raarvihke – Røyrvik": "Røyrvik / Raarvihke",
    "Snåase – Snåsa": "Snåsa / Snåase",
    "Sortland – Suortá": "Sortland / Suortá",
    "Storfjord – Omasvuotna – Omasvuono": "Storfjord / Omasvuotna / Omasvuono",
    "Unjárga – Nesseby": "Nesseby / Unjárga",
    # geoBoundaries appends "formerly" notes to these two names.
    "Nes (tidligere Nes i Akershus)": "Nes",
    "Nesbyen (tidligere Nes i Buskerud)": "Nesbyen",
}


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def apply_name_overrides(municipalities):
    applied = set()
    renamed = []

    for item in municipalities:
        name = MUNICIPALITY_NAME_OVERRIDES.get(
            item["name"],
            item["name"],
        )

        if name != item["name"]:
            applied.add(item["name"])

            print(f"  Renamed: {item['name']} -> {name}")

        renamed.append({**item, "name": name})

    if applied != set(MUNICIPALITY_NAME_OVERRIDES):
        missing = set(MUNICIPALITY_NAME_OVERRIDES) - applied

        raise ValueError(
            f"Unapplied municipality name overrides: {sorted(missing)}"
        )

    return sorted(
        renamed,
        key=lambda item: item["name"].casefold(),
    )


def validate_county_alignment(municipalities, counties):
    """
    Compare against the raw ADM1 counties to confirm every
    municipality was assigned to the right county.

    The raw ADM1 coastline is coarser than ADM2 and omits many
    islands, so island municipalities can lie mostly outside every
    raw county. Assignment is therefore validated per municipality:
    its assigned county must be the raw county it overlaps most.
    County-level alignment is reported for information only.
    """

    data = json.loads(
        ADM1_PATH.read_text(encoding="utf-8")
    )

    raw_counties = {
        feature["properties"]["shapeName"]: transform(
            simplification.TO_METRIC.transform,
            shape(feature["geometry"]),
        )
        for feature in data["features"]
    }

    if set(raw_counties) != {item["name"] for item in counties}:
        raise ValueError(
            "Dissolved county names do not match raw ADM1 names."
        )

    lowest = []

    for item in municipalities:
        geometry = item["geometry"]

        shares = {
            county: geometry.intersection(raw).area / geometry.area * 100
            for county, raw in raw_counties.items()
            if raw.intersects(geometry)
        }

        if not shares:
            raise ValueError(
                f"{item['name']}: Does not overlap any raw county."
            )

        best = max(shares, key=shares.get)

        if best != item["county"]:
            raise ValueError(
                f"{item['name']}: Assigned to {item['county']}, "
                f"but overlaps {best} most."
            )

        lowest.append((shares[best], item["name"]))

    print(
        f"Municipalities matching their raw county: "
        f"{len(municipalities)}/{len(municipalities)}"
    )

    print("Lowest raw county overlap (coastline differences):")

    for share, name in sorted(lowest)[:5]:
        print(f"  {name}: {share:.2f}%")

    print("\nCounty alignment with raw ADM1 (information):")

    for item in counties:
        geometry = item["geometry"]

        alignment = (
            geometry.intersection(raw_counties[item["name"]]).area
            / geometry.area
            * 100
        )

        print(f"  {item['name']}: {alignment:.4f}%")


def to_output_geometry(geometry):
    wgs84 = transform(
        simplification.TO_WGS84.transform,
        geometry,
    )

    return set_precision(
        wgs84,
        COORDINATE_PRECISION,
    )


def validate_features(features, expected_count):
    if len(features) != expected_count:
        raise ValueError(
            f"Expected {expected_count} features, "
            f"found {len(features)}."
        )

    names = [
        feature["properties"]["name"]
        for feature in features
    ]

    if len(set(names)) != expected_count:
        raise ValueError("Duplicate feature names.")

    for feature in features:
        name = feature["properties"]["name"]

        if not isinstance(name, str) or not name.strip():
            raise ValueError("Missing or invalid feature name.")

        if feature["id"] != name:
            raise ValueError(
                f"{name}: Feature ID does not match name."
            )

        geometry = shape(feature["geometry"])

        if geometry.geom_type not in ("Polygon", "MultiPolygon"):
            raise ValueError(f"{name}: Unsupported geometry type.")

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(f"{name}: Invalid geometry.")

        if geometry.area <= 0:
            raise ValueError(f"{name}: Non-positive geometry area.")


def create_county_features(counties):
    features = [
        {
            "type": "Feature",
            "id": item["name"],
            "properties": {
                "name": item["name"],
            },
            "geometry": mapping(item["output_geometry"]),
        }
        for item in counties
    ]

    validate_features(features, COUNTY_COUNT)

    return features


def create_municipality_features(municipalities):
    features = [
        {
            "type": "Feature",
            "id": item["name"],
            "properties": {
                "name": item["name"],
                "county": item["county"],
            },
            "geometry": mapping(item["output_geometry"]),
        }
        for item in municipalities
    ]

    validate_features(features, MUNICIPALITY_COUNT)

    county_counts = Counter(
        feature["properties"]["county"]
        for feature in features
    )

    if dict(county_counts) != EXPECTED_COUNTY_COUNTS:
        raise ValueError(
            f"Unexpected municipality distribution: "
            f"{dict(county_counts)}"
        )

    print("\nMunicipalities by county:")

    for county, count in sorted(county_counts.items()):
        print(f"  {county}: {count}")

    return features


def validate_output_coverage(municipalities):
    geometries = np.array(
        [item["output_geometry"] for item in municipalities],
        dtype=object,
    )

    valid = bool(coverage_is_valid(geometries))

    print(f"\nExported municipality coverage valid: {valid}")

    if not valid:
        raise ValueError(
            "Exported municipality coverage is invalid."
        )


def count_coordinates(features):
    return sum(
        int(get_num_coordinates(shape(feature["geometry"])))
        for feature in features
    )


def write_geojson(features, filename):
    path = OUTPUT_DIR / filename

    data = {
        "type": "FeatureCollection",
        "features": features,
    }

    path.write_text(
        json.dumps(
            data,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print(f"\nExported: {path.name}")
    print(f"  Features: {len(features)}")
    print(f"  Coordinates: {count_coordinates(features):,}")
    print(
        f"  File size: "
        f"{path.stat().st_size / 1_000_000:.4f} MB"
    )


def polygon_to_patch(polygon):
    polygon = orient(
        polygon,
        sign=1.0,
    )

    vertices = []
    codes = []

    rings = [
        polygon.exterior,
        *polygon.interiors,
    ]

    for ring in rings:
        coordinates = list(ring.coords)

        vertices.extend(coordinates)

        codes.extend(
            [MplPath.MOVETO]
            + [MplPath.LINETO] * (len(coordinates) - 2)
            + [MplPath.CLOSEPOLY]
        )

    return PathPatch(
        MplPath(vertices, codes)
    )


def generate_preview(
    features,
    filename,
    title,
    show_labels=False,
):
    fig, ax = plt.subplots(
        figsize=(10, 12),
        dpi=240,
    )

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
            simplification.TO_METRIC.transform,
            shape(feature["geometry"]),
        )

        polygons = (
            [geometry]
            if geometry.geom_type == "Polygon"
            else list(geometry.geoms)
        )

        for polygon in polygons:
            patches.append(
                polygon_to_patch(polygon)
            )

            colors.append(palette[index])

        if show_labels:
            largest_polygon = max(
                polygons,
                key=lambda polygon: polygon.area,
            )

            point = largest_polygon.representative_point()

            ax.text(
                point.x,
                point.y,
                feature["properties"]["name"],
                fontsize=9,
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

    collection = PatchCollection(
        patches,
        facecolors=colors,
        edgecolors="#333333",
        linewidths=0.4 if show_labels else 0.2,
    )

    ax.add_collection(collection)

    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.margins(0.025)
    ax.axis("off")

    fig.suptitle(
        title,
        fontsize=20,
        fontweight="bold",
        y=0.96,
    )

    ax.set_title(
        f"{len(features)} features | "
        f"Simplified at {SIMPLIFICATION_TOLERANCE} m",
        fontsize=11,
        pad=12,
    )

    fig.subplots_adjust(
        left=0.03,
        right=0.97,
        bottom=0.03,
        top=0.90,
    )

    path = PREVIEW_DIR / filename

    fig.savefig(
        path,
        dpi=240,
        facecolor="white",
    )

    plt.close(fig)

    print(f"Generated preview: {path.name}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("NORWAY PRE-REFORM ADMINISTRATIVE PROCESSING")

    print("\nLoading municipalities and merging fragments...")

    municipalities = simplification.load_municipalities()

    print(f"  Municipalities: {len(municipalities)}")

    print("\nApplying name overrides...")

    municipalities = apply_name_overrides(municipalities)

    print_heading("REPAIRING MUNICIPAL COVERAGE")

    municipalities = simplification.repair_coverage(municipalities)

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

    print_heading("VALIDATING HIERARCHY")

    validate_county_alignment(municipalities, counties)

    for item in municipalities + counties:
        item["output_geometry"] = to_output_geometry(
            item["geometry"]
        )

    county_features = create_county_features(counties)

    municipality_features = create_municipality_features(
        municipalities
    )

    validate_output_coverage(municipalities)

    print("\nAll validation checks passed.")

    print_heading("EXPORTING")

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    PREVIEW_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    write_geojson(
        county_features,
        "pre-reform-counties.geojson",
    )

    write_geojson(
        municipality_features,
        "pre-reform-municipalities.geojson",
    )

    print("\nGenerating previews...")

    generate_preview(
        county_features,
        "pre-reform-counties.png",
        "Norway - Pre-reform Counties (2020-2023)",
        show_labels=True,
    )

    generate_preview(
        municipality_features,
        "pre-reform-municipalities.png",
        "Norway - Pre-reform Municipalities (2020-2023)",
    )

    print_heading("PROCESSING SUMMARY")

    print(f"Counties: {len(county_features)}")
    print(f"Municipalities: {len(municipality_features)}")

    print(
        f"Total administrative questions: "
        f"{len(county_features) + len(municipality_features)}"
    )

    print(
        "Geometry modifications: Fragments merged, "
        "10 shared borders repaired, counties dissolved "
        "from municipalities"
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
