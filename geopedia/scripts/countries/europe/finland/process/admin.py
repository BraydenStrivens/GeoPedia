"""
Process Finland's administrative boundaries.

ADM1: Regions (maakunnat / landskap), dissolved from municipalities
ADM2: Sub-regions (seutukunnat / ekonomiska regioner), dissolved from municipalities
ADM3: Municipalities (kunnat / kommuner)

The source is Statistics Finland's 2026 1:1,000,000 boundary layers
(data/raw/countries/finland/statfi/). Every municipality is placed in its
sub-region and region by testing its representative point against the raw
layers. Regions and sub-regions are then dissolved from the municipalities,
so all three levels share exactly the same borders.

Names follow the official language status of each municipality (government
decree for 2023-2032):
    - Finnish-only municipalities: Finnish name ("Tampere").
    - Bilingual: "Finnish / Swedish" ("Helsinki / Helsingfors", "Närpiö / Närpes").
      The Finnish name always comes first, whatever the majority language.
    - Swedish-only (Åland): Swedish name ("Mariehamn").
    - Finnish / Sámi bilingual: "Finnish / Northern Sámi" ("Inari / Anár").
    One name is used when both forms are the same ("Korsnäs").

A region or sub-region is given both names only when every member
municipality is Finnish-Swedish bilingual or Swedish-only and the names
differ, again Finnish first. When all members are Swedish-only (Åland), the
Swedish name is used alone. Every other
region and sub-region uses its Finnish name.

Inputs:
    data/raw/countries/finland/statfi/regions.geojson
    data/raw/countries/finland/statfi/sub-regions.geojson
    data/raw/countries/finland/statfi/municipalities.geojson

Outputs:
    public/data/countries/finland/geojson/regions.geojson
    public/data/countries/finland/geojson/sub-regions.geojson
    public/data/countries/finland/geojson/municipalities.geojson

    data/intermediate/countries/finland/admin/previews/
        regions.png
        sub-regions.png
        municipalities.png

Usage:
    python scripts/countries/europe/finland/process/admin.py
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

RAW_DIR = ROOT / "data/raw/countries/finland/statfi"

REGIONS_PATH = RAW_DIR / "regions.geojson"
SUB_REGIONS_PATH = RAW_DIR / "sub-regions.geojson"
MUNICIPALITIES_PATH = RAW_DIR / "municipalities.geojson"

OUTPUT_DIR = ROOT / "public/data/countries/finland/geojson"

PREVIEW_DIR = ROOT / "data/intermediate/countries/finland/admin/previews"

PROJECTED_CRS = "EPSG:3035"

COORDINATE_PRECISION = 1e-6

MIN_ALIGNMENT = 99.99

# Dissolved regions and sub-regions must match the raw Statistics Finland
# polygons to within this share of their area.
MIN_SOURCE_AGREEMENT = 99.9

REGION_COUNT = 19
SUB_REGION_COUNT = 69
MUNICIPALITY_COUNT = 308

# Official language status, keyed by municipality code (kunta).
# Every code not listed is Finnish-only.
SWEDISH = "sv"
SWEDISH_FINNISH = "sv-fi"
FINNISH_SWEDISH = "fi-sv"
FINNISH_SAMI = "fi-se"
FINNISH = "fi"

SWEDISH_MUNICIPALITIES = {
    "035",  # Brändö
    "043",  # Eckerö
    "060",  # Finström
    "062",  # Föglö
    "065",  # Geta
    "076",  # Hammarland
    "170",  # Jomala
    "295",  # Kumlinge
    "318",  # Kökar
    "417",  # Lemland
    "438",  # Lumparland
    "478",  # Mariehamn
    "736",  # Saltvik
    "766",  # Sottunga
    "771",  # Sund
    "941",  # Vårdö
}

SWEDISH_FINNISH_MUNICIPALITIES = {
    "149",  # Inkoo / Ingå
    "280",  # Korsnäs
    "287",  # Kristiinankaupunki / Kristinestad
    "288",  # Kruunupyy / Kronoby
    "322",  # Kemiönsaari / Kimitoön
    "440",  # Luoto / Larsmo
    "445",  # Parainen / Pargas
    "475",  # Maalahti / Malax
    "499",  # Mustasaari / Korsholm
    "545",  # Närpiö / Närpes
    "598",  # Pietarsaari / Jakobstad
    "599",  # Pedersören kunta / Pedersöre
    "710",  # Raasepori / Raseborg
    "893",  # Uusikaarlepyy / Nykarleby
    "946",  # Vöyri / Vörå
}

FINNISH_SWEDISH_MUNICIPALITIES = {
    "049",  # Espoo / Esbo
    "078",  # Hanko / Hangö
    "091",  # Helsinki / Helsingfors
    "092",  # Vantaa / Vanda
    "231",  # Kaskinen / Kaskö
    "235",  # Kauniainen / Grankulla
    "257",  # Kirkkonummi / Kyrkslätt
    "272",  # Kokkola / Karleby
    "407",  # Lapinjärvi / Lappträsk
    "434",  # Loviisa / Lovisa
    "444",  # Lohja / Lojo
    "504",  # Myrskylä / Mörskom
    "624",  # Pyhtää / Pyttis
    "638",  # Porvoo / Borgå
    "753",  # Sipoo / Sibbo
    "755",  # Siuntio / Sjundeå
    "853",  # Turku / Åbo
    "905",  # Vaasa / Vasa
}

# Northern Sámi names; the source data has no Sámi names.
SAMI_NAMES = {
    "047": "Eanodat",  # Enontekiö
    "148": "Anár",  # Inari
    "758": "Soađegilli",  # Sodankylä
    "890": "Ohcejohka",  # Utsjoki
}

# Finnish names that need correcting in the source data.
FINNISH_NAME_OVERRIDES = {
    "478": "Maarianhamina",  # Source: "Maarianhamina - Mariehamn"
}

EXPECTED_SUB_REGION_COUNTS = {
    "Etelä-Karjala": 2,
    "Etelä-Pohjanmaa": 4,
    "Etelä-Savo": 3,
    "Kainuu": 2,
    "Kanta-Häme": 3,
    "Keski-Pohjanmaa": 2,
    "Keski-Suomi": 6,
    "Kymenlaakso": 2,
    "Lappi": 6,
    "Pirkanmaa": 5,
    "Pohjanmaa": 3,
    "Pohjois-Karjala": 3,
    "Pohjois-Pohjanmaa": 7,
    "Pohjois-Savo": 5,
    "Päijät-Häme": 1,
    "Satakunta": 3,
    "Uusimaa": 4,
    "Varsinais-Suomi": 5,
    "Åland": 3,
}

EXPECTED_MUNICIPALITY_COUNTS = {
    "Etelä-Karjala": 9,
    "Etelä-Pohjanmaa": 18,
    "Etelä-Savo": 11,
    "Kainuu": 8,
    "Kanta-Häme": 11,
    "Keski-Pohjanmaa": 8,
    "Keski-Suomi": 22,
    "Kymenlaakso": 6,
    "Lappi": 21,
    "Pirkanmaa": 23,
    "Pohjanmaa": 14,
    "Pohjois-Karjala": 13,
    "Pohjois-Pohjanmaa": 30,
    "Pohjois-Savo": 19,
    "Päijät-Häme": 10,
    "Satakunta": 16,
    "Uusimaa": 26,
    "Varsinais-Suomi": 27,
    "Åland": 16,
}

EXPECTED_LANGUAGE_COUNTS = {
    FINNISH: 255,
    FINNISH_SAMI: 4,
    FINNISH_SWEDISH: 18,
    SWEDISH_FINNISH: 15,
    SWEDISH: 16,
}

# Regions and sub-regions that get two names (or a Swedish-only name).
EXPECTED_BILINGUAL_SUB_REGIONS = {
    "Loviisa / Lovisa",
    "Raasepori / Raseborg",
}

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


def clean(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Invalid name: {value!r}")

    return " ".join(value.split())


def combine(first, second):
    if first == second:
        return first

    return f"{first} / {second}"


def load_layer(path, code_property, expected_count):
    data = json.loads(path.read_text(encoding="utf-8"))

    records = []

    for feature in data["features"]:
        properties = feature["properties"]

        geometry = shape(feature["geometry"])

        if geometry.is_empty or not geometry.is_valid:
            raise ValueError(f"{path.name}: Invalid geometry.")

        records.append({
            "code": properties[code_property],
            "finnish": clean(properties["nimi"]),
            "swedish": clean(properties["namn"]),
            "geometry": geometry,
        })

    if len(records) != expected_count:
        raise ValueError(
            f"{path.name}: Expected {expected_count} features, "
            f"found {len(records)}."
        )

    if len({record["code"] for record in records}) != expected_count:
        raise ValueError(f"{path.name}: Duplicate codes.")

    print(f"{path.name}: {len(records)} features")

    return records


def language_status(code):
    if code in SWEDISH_MUNICIPALITIES:
        return SWEDISH

    if code in SWEDISH_FINNISH_MUNICIPALITIES:
        return SWEDISH_FINNISH

    if code in FINNISH_SWEDISH_MUNICIPALITIES:
        return FINNISH_SWEDISH

    if code in SAMI_NAMES:
        return FINNISH_SAMI

    return FINNISH


def validate_language_lists(municipalities):
    codes = {municipality["code"] for municipality in municipalities}

    listed = [
        *SWEDISH_MUNICIPALITIES,
        *SWEDISH_FINNISH_MUNICIPALITIES,
        *FINNISH_SWEDISH_MUNICIPALITIES,
        *SAMI_NAMES,
        *FINNISH_NAME_OVERRIDES,
    ]

    unknown = sorted(set(listed) - codes)

    if unknown:
        raise ValueError(f"Unknown municipality codes: {unknown}")

    status_lists = [
        SWEDISH_MUNICIPALITIES,
        SWEDISH_FINNISH_MUNICIPALITIES,
        FINNISH_SWEDISH_MUNICIPALITIES,
        set(SAMI_NAMES),
    ]

    if sum(len(item) for item in status_lists) != len(set().union(*status_lists)):
        raise ValueError("A municipality has more than one language status.")


def name_municipalities(municipalities):
    for municipality in municipalities:
        code = municipality["code"]

        finnish = FINNISH_NAME_OVERRIDES.get(code, municipality["finnish"])
        swedish = municipality["swedish"]

        status = language_status(code)

        if status == SWEDISH:
            name = swedish
        elif status in (SWEDISH_FINNISH, FINNISH_SWEDISH):
            name = combine(finnish, swedish)
        elif status == FINNISH_SAMI:
            name = combine(finnish, SAMI_NAMES[code])
        else:
            name = finnish

        municipality["status"] = status
        municipality["name"] = name

    counts = Counter(municipality["status"] for municipality in municipalities)

    if dict(counts) != EXPECTED_LANGUAGE_COUNTS:
        raise ValueError(f"Unexpected language status counts: {dict(counts)}")

    for code in FINNISH_NAME_OVERRIDES:
        municipality = next(m for m in municipalities if m["code"] == code)

        if FINNISH_NAME_OVERRIDES[code] == municipality["finnish"]:
            raise ValueError(f"{code}: Finnish name override was not needed.")

    for status in (
        FINNISH_SWEDISH,
        SWEDISH_FINNISH,
        SWEDISH,
        FINNISH_SAMI,
    ):
        names = sorted(
            (m["name"] for m in municipalities if m["status"] == status),
            key=str.casefold,
        )

        print(f"\n{status} ({len(names)}):")
        print("  " + ", ".join(names))

    print(f"\n{FINNISH}: {counts[FINNISH]} municipalities with the Finnish name only")


def assign_parent(children, parents, key):
    for child in children:
        point = child["geometry"].representative_point()

        matches = [
            parent
            for parent in parents
            if parent["geometry"].contains(point)
        ]

        if len(matches) != 1:
            raise ValueError(
                f"{child['name']}: Found {len(matches)} containing {key}s."
            )

        child[f"{key}_code"] = matches[0]["code"]


def name_parents(parents, municipalities, key, label):
    members = defaultdict(list)

    for municipality in municipalities:
        members[municipality[f"{key}_code"]].append(municipality["status"])

    bilingual = []

    for parent in parents:
        statuses = members[parent["code"]]

        if not statuses:
            raise ValueError(f"{parent['finnish']}: No member municipalities.")

        if all(status == SWEDISH for status in statuses):
            name = parent["swedish"]
        elif all(
            status in (SWEDISH, SWEDISH_FINNISH, FINNISH_SWEDISH)
            for status in statuses
        ):
            name = combine(parent["finnish"], parent["swedish"])
        else:
            name = parent["finnish"]

        if name != parent["finnish"]:
            bilingual.append(name)

        parent["name"] = name

    print(f"{label} not using the Finnish name alone: {len(bilingual)}")

    for name in sorted(bilingual, key=str.casefold):
        print(f"  {name}")

    return bilingual


def dissolve(municipalities, parents, key):
    groups = defaultdict(list)

    for municipality in municipalities:
        groups[municipality[f"{key}_code"]].append(municipality["geometry"])

    agreements = []

    for parent in parents:
        geometry = shapely.coverage_union_all(
            np.array(groups[parent["code"]], dtype=object)
        )

        source = transform(TO_METRIC.transform, parent["geometry"])
        dissolved = transform(TO_METRIC.transform, geometry)

        agreement = (
            source.intersection(dissolved).area
            / max(source.area, dissolved.area)
            * 100
        )

        agreements.append((parent["name"], agreement))

        parent["geometry"] = geometry

    minimum = min(agreements, key=lambda item: item[1])

    print(
        f"Minimum agreement with source {key}s: "
        f"{minimum[1]:.6f}% ({minimum[0]})"
    )

    if minimum[1] < MIN_SOURCE_AGREEMENT:
        raise ValueError(
            f"{minimum[0]}: Dissolved geometry agrees {minimum[1]:.6f}% "
            f"with the source, below {MIN_SOURCE_AGREEMENT}%."
        )


def attach_parent_names(municipalities, sub_regions, regions):
    sub_region_names = {item["code"]: item["name"] for item in sub_regions}
    region_names = {item["code"]: item["name"] for item in regions}

    sub_region_regions = defaultdict(set)

    for municipality in municipalities:
        municipality["sub_region"] = sub_region_names[municipality["sub_region_code"]]
        municipality["region"] = region_names[municipality["region_code"]]

        sub_region_regions[municipality["sub_region_code"]].add(
            municipality["region_code"]
        )

    for sub_region in sub_regions:
        region_codes = sub_region_regions[sub_region["code"]]

        if len(region_codes) != 1:
            raise ValueError(f"{sub_region['name']}: Spans several regions.")

        sub_region["region"] = region_names[next(iter(region_codes))]


def to_output_geometry(geometry):
    output = shapely.set_precision(geometry, COORDINATE_PRECISION)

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
    counts = Counter(record["region"] for record in records)

    if dict(sorted(counts.items())) != dict(sorted(expected.items())):
        raise ValueError(f"Unexpected {label} distribution: {dict(counts)}")

    print(f"{label} per region match expected counts")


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
                fontsize=7,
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
            linewidths=0.4 if show_labels else 0.15,
        )
    )

    ax.autoscale_view()
    ax.set_aspect("equal")
    ax.margins(0.025)
    ax.axis("off")

    fig.suptitle(title, fontsize=20, fontweight="bold", y=0.97)

    ax.set_title(
        f"{len(features):,} features | Statistics Finland 1:1,000,000 (2026)",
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

    print_heading("FINLAND ADMINISTRATIVE PROCESSING")

    print("\nLoading Statistics Finland layers...")

    regions = load_layer(REGIONS_PATH, "maakunta", REGION_COUNT)
    sub_regions = load_layer(SUB_REGIONS_PATH, "seutukunta", SUB_REGION_COUNT)
    municipalities = load_layer(MUNICIPALITIES_PATH, "kunta", MUNICIPALITY_COUNT)

    validate_coverage(
        [municipality["geometry"] for municipality in municipalities],
        "Input municipality",
    )

    print_heading("NAMING MUNICIPALITIES")

    validate_language_lists(municipalities)

    name_municipalities(municipalities)

    print_heading("ASSIGNING AND NAMING PARENTS")

    assign_parent(municipalities, sub_regions, "sub_region")
    assign_parent(municipalities, regions, "region")

    bilingual_regions = name_parents(regions, municipalities, "region", "Regions")
    bilingual_sub_regions = name_parents(
        sub_regions,
        municipalities,
        "sub_region",
        "Sub-regions",
    )

    if set(bilingual_regions) != {"Åland"}:
        raise ValueError(f"Unexpected region names: {bilingual_regions}")

    expected_sub_regions = EXPECTED_BILINGUAL_SUB_REGIONS | {
        item["swedish"]
        for item in sub_regions
        if item["finnish"] != item["swedish"]
        and item["name"] == item["swedish"]
    }

    if set(bilingual_sub_regions) != expected_sub_regions:
        raise ValueError(f"Unexpected sub-region names: {bilingual_sub_regions}")

    attach_parent_names(municipalities, sub_regions, regions)

    print_heading("DISSOLVING")

    dissolve(municipalities, sub_regions, "sub_region")
    dissolve(municipalities, regions, "region")

    print_heading("VALIDATING OUTPUT")

    region_features = create_features(regions, ["name"])

    sub_region_features = create_features(
        sub_regions,
        ["name", "region"],
    )

    municipality_features = create_features(
        municipalities,
        ["name", "region", "sub_region"],
    )

    validate_features(region_features, REGION_COUNT, "Regions")
    validate_features(sub_region_features, SUB_REGION_COUNT, "Sub-regions")
    validate_features(municipality_features, MUNICIPALITY_COUNT, "Municipalities")

    validate_counts(sub_regions, "Sub-regions", EXPECTED_SUB_REGION_COUNTS)
    validate_counts(municipalities, "Municipalities", EXPECTED_MUNICIPALITY_COUNTS)

    for label, records in (
        ("Exported region", regions),
        ("Exported sub-region", sub_regions),
        ("Exported municipality", municipalities),
    ):
        validate_coverage(
            [record["output_geometry"] for record in records],
            label,
        )

    validate_alignment(sub_regions, regions, "region", "Sub-regions -> Regions")
    validate_alignment(municipalities, sub_regions, "sub_region", "Municipalities -> Sub-regions")
    validate_alignment(municipalities, regions, "region", "Municipalities -> Regions")

    print("\nAll validation checks passed.")

    print_heading("EXPORTING")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    write_geojson(region_features, "regions.geojson")
    write_geojson(sub_region_features, "sub-regions.geojson")
    write_geojson(municipality_features, "municipalities.geojson")

    print("\nGenerating previews...")

    generate_preview(region_features, "regions.png", "Finland - Regions", show_labels=True)
    generate_preview(sub_region_features, "sub-regions.png", "Finland - Sub-regions")
    generate_preview(municipality_features, "municipalities.png", "Finland - Municipalities")

    print_heading("PROCESSING SUMMARY")

    print(f"Regions: {len(region_features)}")
    print(f"Sub-regions: {len(sub_region_features)}")
    print(f"Municipalities: {len(municipality_features)}")

    print(
        f"Total administrative questions: "
        f"{len(region_features) + len(sub_region_features) + len(municipality_features):,}"
    )

    print(
        "Geometry modifications: Regions and sub-regions dissolved from "
        "municipalities; original Statistics Finland geometry otherwise kept"
    )
    print("Coordinate rounding: 6 decimal places")
    print("PNG previews: 3")
    print(f"Processing time: {time.perf_counter() - start:.2f} seconds")

    print("\nProcessing complete.")


if __name__ == "__main__":
    main()
