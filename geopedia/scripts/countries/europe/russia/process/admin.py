"""
Process Russia's administrative boundaries.

ADM0.5: Federal districts (федеральные округа), dissolved from subjects
ADM1: Federal subjects (субъекты), dissolved from districts
ADM2: Districts (районы и округа): municipal raions, municipal okrugs,
      urban okrugs and closed cities, plus Moscow's 12 administrative
      okrugs and Saint Petersburg's 18 districts

The input is the land-clipped coverage written by clip-admin-to-land.py
from OpenStreetMap. Subjects and federal districts are dissolved from the
districts, so all three levels share exactly the same borders. Crimea and
Sevastopol are not included (83 subjects).

Every feature has an English and a Russian name. District labels leave out
the unit type ("Одинцовский городской округ" -> Одинцовский / Odintsovsky,
"ЗАТО Североморск" -> Североморск / Severomorsk). English names are
romanized with BGN/PCGN (see romanization.py), matching GeoGuessr's map.

Duplicate district names are told apart in two steps:
    1. A city and the district around it with the same name in the same
       subject get "(City)" / "(District)", in Russian "(город)" /
       "(район)": "Permsky (City)" and "Permsky (District)".
    2. Names still found in more than one subject get the subject:
       "Kirovsky (Kaluga Oblast)" / "Кировский (Калужская область)".

Moscow's okrugs named after a direction get "District" ("Northern
District" / "Северный округ"); the others are named like any district.

Geometry is simplified as a coverage in an equal-area projection, so
shared borders stay shared, and coordinates are rounded to 5 decimals.
Chukotka's longitudes past the antimeridian stay above 180.

Input:
    data/intermediate/countries/russia/admin/land-units.geojson

Outputs:
    public/data/countries/russia/geojson/federal-districts.geojson
    public/data/countries/russia/geojson/subjects.geojson
    public/data/countries/russia/geojson/districts.geojson

    data/intermediate/countries/russia/admin/previews/
        federal-districts.png
        subjects.png
        districts.png

Usage:
    python scripts/countries/europe/russia/process/admin.py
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

sys.path.insert(0, str(Path(__file__).resolve().parent))

from romanization import romanize_place, split_unit  # noqa: E402


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = ROOT / "data/intermediate/countries/russia/admin/land-units.geojson"

OUTPUT_DIR = ROOT / "public/data/countries/russia/geojson"
PREVIEW_DIR = ROOT / "data/intermediate/countries/russia/admin/previews"

FEDERAL_DISTRICT_COUNT = 8
SUBJECT_COUNT = 83
DISTRICT_COUNT = 2297

# Simplification tolerance in metres, and output coordinate precision.
SIMPLIFY_TOLERANCE = 250
COORDINATE_DECIMALS = 5
COORDINATE_PRECISION = 10 ** -COORDINATE_DECIMALS

MIN_ALIGNMENT = 99.99

FEDERAL_DISTRICTS = {
    "central": ("Central Federal District", "Центральный федеральный округ"),
    "northwestern": ("Northwestern Federal District", "Северо-Западный федеральный округ"),
    "southern": ("Southern Federal District", "Южный федеральный округ"),
    "north-caucasian": ("North Caucasian Federal District", "Северо-Кавказский федеральный округ"),
    "volga": ("Volga Federal District", "Приволжский федеральный округ"),
    "ural": ("Ural Federal District", "Уральский федеральный округ"),
    "siberian": ("Siberian Federal District", "Сибирский федеральный округ"),
    "far-eastern": ("Far Eastern Federal District", "Дальневосточный федеральный округ"),
}

# OSM name -> (English, Russian, federal district). Republics use their
# short common name; other subjects keep their type.
SUBJECTS = {
    # Central
    "Белгородская область": ("Belgorod Oblast", "Белгородская область", "central"),
    "Брянская область": ("Bryansk Oblast", "Брянская область", "central"),
    "Владимирская область": ("Vladimir Oblast", "Владимирская область", "central"),
    "Воронежская область": ("Voronezh Oblast", "Воронежская область", "central"),
    "Ивановская область": ("Ivanovo Oblast", "Ивановская область", "central"),
    "Калужская область": ("Kaluga Oblast", "Калужская область", "central"),
    "Костромская область": ("Kostroma Oblast", "Костромская область", "central"),
    "Курская область": ("Kursk Oblast", "Курская область", "central"),
    "Липецкая область": ("Lipetsk Oblast", "Липецкая область", "central"),
    "Москва": ("Moscow", "Москва", "central"),
    "Московская область": ("Moscow Oblast", "Московская область", "central"),
    "Орловская область": ("Oryol Oblast", "Орловская область", "central"),
    "Рязанская область": ("Ryazan Oblast", "Рязанская область", "central"),
    "Смоленская область": ("Smolensk Oblast", "Смоленская область", "central"),
    "Тамбовская область": ("Tambov Oblast", "Тамбовская область", "central"),
    "Тверская область": ("Tver Oblast", "Тверская область", "central"),
    "Тульская область": ("Tula Oblast", "Тульская область", "central"),
    "Ярославская область": ("Yaroslavl Oblast", "Ярославская область", "central"),
    # Northwestern
    "Архангельская область": ("Arkhangelsk Oblast", "Архангельская область", "northwestern"),
    "Вологодская область": ("Vologda Oblast", "Вологодская область", "northwestern"),
    "Калининградская область": ("Kaliningrad Oblast", "Калининградская область", "northwestern"),
    "Карелия": ("Karelia", "Карелия", "northwestern"),
    "Республика Коми": ("Komi Republic", "Республика Коми", "northwestern"),
    "Ленинградская область": ("Leningrad Oblast", "Ленинградская область", "northwestern"),
    "Мурманская область": ("Murmansk Oblast", "Мурманская область", "northwestern"),
    "Ненецкий автономный округ": ("Nenets Autonomous Okrug", "Ненецкий автономный округ", "northwestern"),
    "Новгородская область": ("Novgorod Oblast", "Новгородская область", "northwestern"),
    "Псковская область": ("Pskov Oblast", "Псковская область", "northwestern"),
    "Санкт-Петербург": ("Saint Petersburg", "Санкт-Петербург", "northwestern"),
    # Southern
    "Адыгея": ("Adygea", "Адыгея", "southern"),
    "Астраханская область": ("Astrakhan Oblast", "Астраханская область", "southern"),
    "Волгоградская область": ("Volgograd Oblast", "Волгоградская область", "southern"),
    "Калмыкия": ("Kalmykia", "Калмыкия", "southern"),
    "Краснодарский край": ("Krasnodar Krai", "Краснодарский край", "southern"),
    "Ростовская область": ("Rostov Oblast", "Ростовская область", "southern"),
    # North Caucasian
    "Дагестан": ("Dagestan", "Дагестан", "north-caucasian"),
    "Ингушетия": ("Ingushetia", "Ингушетия", "north-caucasian"),
    "Кабардино-Балкария": ("Kabardino-Balkaria", "Кабардино-Балкария", "north-caucasian"),
    "Карачаево-Черкесия": ("Karachay-Cherkessia", "Карачаево-Черкесия", "north-caucasian"),
    "Северная Осетия — Алания": ("North Ossetia–Alania", "Северная Осетия — Алания", "north-caucasian"),
    "Ставропольский край": ("Stavropol Krai", "Ставропольский край", "north-caucasian"),
    "Чечня": ("Chechnya", "Чечня", "north-caucasian"),
    # Volga
    "Башкортостан": ("Bashkortostan", "Башкортостан", "volga"),
    "Кировская область": ("Kirov Oblast", "Кировская область", "volga"),
    "Марий Эл": ("Mari El", "Марий Эл", "volga"),
    "Мордовия": ("Mordovia", "Мордовия", "volga"),
    "Нижегородская область": ("Nizhny Novgorod Oblast", "Нижегородская область", "volga"),
    "Оренбургская область": ("Orenburg Oblast", "Оренбургская область", "volga"),
    "Пензенская область": ("Penza Oblast", "Пензенская область", "volga"),
    "Пермский край": ("Perm Krai", "Пермский край", "volga"),
    "Самарская область": ("Samara Oblast", "Самарская область", "volga"),
    "Саратовская область": ("Saratov Oblast", "Саратовская область", "volga"),
    "Татарстан": ("Tatarstan", "Татарстан", "volga"),
    "Удмуртия": ("Udmurtia", "Удмуртия", "volga"),
    "Ульяновская область": ("Ulyanovsk Oblast", "Ульяновская область", "volga"),
    "Чувашия": ("Chuvashia", "Чувашия", "volga"),
    # Ural
    "Курганская область": ("Kurgan Oblast", "Курганская область", "ural"),
    "Свердловская область": ("Sverdlovsk Oblast", "Свердловская область", "ural"),
    "Тюменская область": ("Tyumen Oblast", "Тюменская область", "ural"),
    "Ханты-Мансийский автономный округ — Югра": (
        "Khanty-Mansi Autonomous Okrug", "Ханты-Мансийский автономный округ", "ural",
    ),
    "Челябинская область": ("Chelyabinsk Oblast", "Челябинская область", "ural"),
    "Ямало-Ненецкий автономный округ": (
        "Yamalo-Nenets Autonomous Okrug", "Ямало-Ненецкий автономный округ", "ural",
    ),
    # Siberian
    "Алтайский край": ("Altai Krai", "Алтайский край", "siberian"),
    "Иркутская область": ("Irkutsk Oblast", "Иркутская область", "siberian"),
    "Кемеровская область": ("Kemerovo Oblast", "Кемеровская область", "siberian"),
    "Красноярский край": ("Krasnoyarsk Krai", "Красноярский край", "siberian"),
    "Новосибирская область": ("Novosibirsk Oblast", "Новосибирская область", "siberian"),
    "Омская область": ("Omsk Oblast", "Омская область", "siberian"),
    "Республика Алтай": ("Altai Republic", "Республика Алтай", "siberian"),
    "Республика Тыва": ("Tuva", "Тыва", "siberian"),
    "Республика Хакасия": ("Khakassia", "Хакасия", "siberian"),
    "Томская область": ("Tomsk Oblast", "Томская область", "siberian"),
    # Far Eastern
    "Амурская область": ("Amur Oblast", "Амурская область", "far-eastern"),
    "Еврейская автономная область": (
        "Jewish Autonomous Oblast", "Еврейская автономная область", "far-eastern",
    ),
    "Забайкальский край": ("Zabaykalsky Krai", "Забайкальский край", "far-eastern"),
    "Камчатский край": ("Kamchatka Krai", "Камчатский край", "far-eastern"),
    "Магаданская область": ("Magadan Oblast", "Магаданская область", "far-eastern"),
    "Приморский край": ("Primorsky Krai", "Приморский край", "far-eastern"),
    "Республика Бурятия": ("Buryatia", "Бурятия", "far-eastern"),
    "Республика Саха (Якутия)": ("Sakha (Yakutia)", "Саха (Якутия)", "far-eastern"),
    "Сахалинская область": ("Sakhalin Oblast", "Сахалинская область", "far-eastern"),
    "Хабаровский край": ("Khabarovsk Krai", "Хабаровский край", "far-eastern"),
    "Чукотский автономный округ": (
        "Chukotka Autonomous Okrug", "Чукотский автономный округ", "far-eastern",
    ),
}

EXPECTED_SUBJECTS_PER_FEDERAL_DISTRICT = {
    "central": 18,
    "northwestern": 11,
    "southern": 6,
    "north-caucasian": 7,
    "volga": 14,
    "ural": 6,
    "siberian": 10,
    "far-eastern": 11,
}

# Moscow's administrative okrugs: (Russian label, English label). Those
# named after a direction get "District", the others are named like any
# district.
MOSCOW_OKRUGS = {
    "Центральный административный округ": ("Центральный округ", "Central District"),
    "Северный административный округ": ("Северный округ", "Northern District"),
    "Северо-Восточный административный округ": ("Северо-Восточный округ", "North-Eastern District"),
    "Восточный административный округ": ("Восточный округ", "Eastern District"),
    "Юго-Восточный административный округ": ("Юго-Восточный округ", "South-Eastern District"),
    "Южный административный округ": ("Южный округ", "Southern District"),
    "Юго-Западный административный округ": ("Юго-Западный округ", "South-Western District"),
    "Западный административный округ": ("Западный округ", "Western District"),
    "Северо-Западный административный округ": ("Северо-Западный округ", "North-Western District"),
    "Зеленоградский административный округ": ("Зеленоградский", "Zelenogradsky"),
    "Новомосковский административный округ": ("Новомосковский", "Novomoskovsky"),
    "Троицкий административный округ": ("Троицкий", "Troitsky"),
}

# OSM names that match no unit type pattern: (Russian place, kind).
PLACE_OVERRIDES = {
    "Зиминское городское муниципальное образование": ("Зима", "city"),
    "Комаровский": ("Комаровский", "city"),
    "Дзержинский": ("Дзержинский", "city"),
}

# Russian place -> English, where the English exonym differs from the
# romanization.
ENGLISH_OVERRIDES = {
    "Ростов-на-Дону": "Rostov-on-Don",
    "Комсомольск-на-Амуре": "Komsomolsk-on-Amur",
}

CITY_DISTRICT_TAGS = {
    "city": ("город", "City"),
    "district": ("район", "District"),
}

EXPECTED_CITY_DISTRICT_PAIRS = 13

TO_METRIC = Transformer.from_crs(
    "EPSG:4326",
    "+proj=aea +lat_1=52 +lat_2=64 +lon_0=105 +datum=WGS84 +units=m",
    always_xy=True,
)

TO_WGS84 = Transformer.from_crs(
    "+proj=aea +lat_1=52 +lat_2=64 +lon_0=105 +datum=WGS84 +units=m",
    "EPSG:4326",
    always_xy=True,
)


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def project(geometry, transformer):
    def apply(coords):
        x, y = transformer.transform(coords[:, 0], coords[:, 1])

        # pyproj returns longitudes in -180..180. Russia has no longitudes
        # below 0, so Chukotka's are shifted back past the antimeridian.
        if transformer is TO_WGS84:
            x = np.where(x < 0, x + 360, x)

        return np.column_stack([x, y])

    return shapely.transform(geometry, apply)


def polygon_parts(geometry):
    return [
        part
        for part in shapely.get_parts(geometry)
        if part.geom_type == "Polygon" and not part.is_empty
    ]


def as_polygonal(parts):
    if len(parts) == 1:
        return parts[0]

    return shapely.MultiPolygon(parts)


def load_districts():
    features = json.loads(INPUT_PATH.read_text(encoding="utf-8"))["features"]

    if len(features) != DISTRICT_COUNT:
        raise ValueError(f"Expected {DISTRICT_COUNT} units, found {len(features)}.")

    districts = []

    for feature in features:
        properties = feature["properties"]

        if properties["subject"] not in SUBJECTS:
            raise ValueError(f"Unknown subject: {properties['subject']}")

        districts.append({
            "osm_name": properties["osm_name"],
            "osm_subject": properties["subject"],
            "geometry": shape(feature["geometry"]),
        })

    subjects = {district["osm_subject"] for district in districts}

    if subjects != set(SUBJECTS):
        raise ValueError(f"Subjects without districts: {set(SUBJECTS) - subjects}")

    print(f"Districts: {len(districts):,} in {len(subjects)} subjects")

    return districts


def validate_subject_table():
    if len(SUBJECTS) != SUBJECT_COUNT:
        raise ValueError(f"Expected {SUBJECT_COUNT} subjects in the table, found {len(SUBJECTS)}.")

    counts = Counter(federal_district for _, _, federal_district in SUBJECTS.values())

    if dict(counts) != EXPECTED_SUBJECTS_PER_FEDERAL_DISTRICT:
        raise ValueError(f"Unexpected subjects per federal district: {dict(counts)}")

    for index in (0, 1):
        names = [entry[index] for entry in SUBJECTS.values()]

        if len(set(names)) != SUBJECT_COUNT:
            raise ValueError("Duplicate subject names.")

    print("Subject table: 83 subjects in 8 federal districts")


def name_districts(districts):
    used_places = set()
    used_okrugs = set()

    for district in districts:
        osm_name = district["osm_name"]

        if district["osm_subject"] == "Москва":
            district["base_ru"], district["base_en"] = MOSCOW_OKRUGS[osm_name]
            district["kind"] = "district"
            used_okrugs.add(osm_name)
            continue

        if osm_name in PLACE_OVERRIDES:
            place, kind = PLACE_OVERRIDES[osm_name]
            used_places.add(osm_name)
        else:
            place, kind = split_unit(osm_name)

        district["base_ru"] = place
        district["base_en"] = ENGLISH_OVERRIDES.get(place) or romanize_place(place)
        district["kind"] = kind

    if used_places != set(PLACE_OVERRIDES):
        raise ValueError(f"Place overrides not applied: {set(PLACE_OVERRIDES) - used_places}")

    if used_okrugs != set(MOSCOW_OKRUGS):
        raise ValueError(f"Moscow okrugs not found: {set(MOSCOW_OKRUGS) - used_okrugs}")

    english_places = {district["base_ru"] for district in districts}

    for place in ENGLISH_OVERRIDES:
        if place not in english_places:
            raise ValueError(f"English override not applied: {place}")

    # 1. A city and a district with the same name in the same subject.
    groups = defaultdict(list)

    for district in districts:
        groups[(district["osm_subject"], district["base_ru"])].append(district)

    pairs = 0

    for (subject, place), members in groups.items():
        if len(members) == 1:
            continue

        kinds = sorted(member["kind"] for member in members)

        if kinds != ["city", "district"]:
            raise ValueError(f"{subject}: {len(members)} units named {place} ({kinds}).")

        pairs += 1

        for member in members:
            russian, english = CITY_DISTRICT_TAGS[member["kind"]]

            member["base_ru"] += f" ({russian})"
            member["base_en"] += f" ({english})"

    if pairs != EXPECTED_CITY_DISTRICT_PAIRS:
        raise ValueError(f"Expected {EXPECTED_CITY_DISTRICT_PAIRS} city/district pairs, found {pairs}.")

    print(f"City / district pairs tagged: {pairs}")

    # 2. Names found in more than one subject get the subject.
    english_counts = Counter(district["base_en"] for district in districts)
    russian_counts = Counter(district["base_ru"] for district in districts)

    disambiguated = 0

    for district in districts:
        subject_en, subject_ru, federal_district = SUBJECTS[district["osm_subject"]]

        district["subject"] = subject_en
        district["subject_ru"] = subject_ru
        district["federal_district"] = FEDERAL_DISTRICTS[federal_district][0]

        if english_counts[district["base_en"]] > 1 or russian_counts[district["base_ru"]] > 1:
            district["name"] = f"{district['base_en']} ({subject_en})"
            district["name_ru"] = f"{district['base_ru']} ({subject_ru})"
            disambiguated += 1
        else:
            district["name"] = district["base_en"]
            district["name_ru"] = district["base_ru"]

    print(f"Districts given their subject: {disambiguated}")

    for key in ("name", "name_ru"):
        duplicates = [
            name
            for name, count in Counter(district[key] for district in districts).items()
            if count > 1
        ]

        if duplicates:
            raise ValueError(f"Duplicate district {key}: {duplicates}")


def simplify(districts):
    metric = [project(district["geometry"], TO_METRIC) for district in districts]

    simplified = shapely.coverage_simplify(
        metric,
        tolerance=SIMPLIFY_TOLERANCE,
        simplify_boundary=True,
    )

    repaired = []

    for district, geometry in zip(districts, simplified):
        # Rounding each coordinate keeps shared vertices shared.
        output = shapely.transform(
            project(geometry, TO_WGS84),
            lambda coords: np.round(coords, COORDINATE_DECIMALS),
        )

        if not output.is_valid:
            output = shapely.make_valid(output)
            repaired.append(district["osm_name"])

        parts = [
            part
            for member in shapely.get_parts(output)
            for part in polygon_parts(member)
        ]

        if not parts:
            raise ValueError(f"{district['osm_name']}: Lost in simplification.")

        district["geometry"] = as_polygonal(parts)

    print(f"Simplified with {SIMPLIFY_TOLERANCE} m tolerance, rounded to {COORDINATE_DECIMALS} decimals")
    print(f"Repaired after rounding: {len(repaired)} {repaired[:10]}")


def dissolve(children, key, extra):
    groups = defaultdict(list)

    for child in children:
        groups[child[key]].append(child)

    parents = []

    for name, members in groups.items():
        geometry = shapely.union_all(
            [member["geometry"] for member in members],
            grid_size=COORDINATE_PRECISION,
        )

        record = {
            "name": name,
            "geometry": as_polygonal(polygon_parts(geometry)),
        }

        record.update(extra(members[0]))
        parents.append(record)

    return parents


def create_features(records, property_keys):
    features = []

    for record in sorted(records, key=lambda item: item["name"].casefold()):
        features.append({
            "type": "Feature",
            "id": record["name"],
            "properties": {key: record[key] for key in property_keys},
            "geometry": mapping(record["geometry"]),
        })

    return features


def validate_features(features, expected_count, label):
    if len(features) != expected_count:
        raise ValueError(f"{label}: Expected {expected_count} features, found {len(features)}.")

    for key in ("name", "name_ru"):
        names = [feature["properties"][key] for feature in features]

        if len(set(names)) != expected_count:
            raise ValueError(f"{label}: Duplicate {key}.")

        for name in names:
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"{label}: Missing or invalid {key}.")

    for feature in features:
        name = feature["properties"]["name"]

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


def validate_alignment(children, parents, parent_key, label):
    parents_by_name = {
        # Reprojecting can make tiny rings self-intersect, so the projected
        # copies are repaired before measuring.
        parent["name"]: shapely.make_valid(project(parent["geometry"], TO_METRIC))
        for parent in parents
    }

    worst = (None, 100.0)

    for child in children:
        geometry = shapely.make_valid(project(child["geometry"], TO_METRIC))
        share = geometry.intersection(parents_by_name[child[parent_key]]).area / geometry.area * 100

        if share < worst[1]:
            worst = (child["name"], share)

    print(f"{label} minimum alignment: {worst[1]:.6f}% ({worst[0]})")

    if worst[1] < MIN_ALIGNMENT:
        raise ValueError(f"{label}: {worst[0]} alignment {worst[1]:.6f}% is below {MIN_ALIGNMENT}%.")


def count_coordinates(features):
    return sum(int(shapely.get_num_coordinates(shape(feature["geometry"]))) for feature in features)


def write_geojson(features, filename):
    path = OUTPUT_DIR / filename

    path.write_text(
        json.dumps(
            {"type": "FeatureCollection", "features": features},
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
    fig, ax = plt.subplots(figsize=(20, 11), dpi=200)

    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    rng = np.random.default_rng(42)
    palette = plt.get_cmap("turbo")(np.linspace(0.05, 0.95, len(features)))
    rng.shuffle(palette)

    patches = []
    colors = []

    for index, feature in enumerate(features):
        polygons = polygon_parts(project(shape(feature["geometry"]), TO_METRIC))

        for polygon in polygons:
            patches.append(polygon_to_patch(polygon))
            colors.append(palette[index])

        if show_labels:
            point = max(polygons, key=lambda polygon: polygon.area).representative_point()

            ax.text(
                point.x,
                point.y,
                feature["properties"]["name"],
                fontsize=6,
                ha="center",
                va="center",
                color="black",
                zorder=3,
                bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.75, "pad": 1.5},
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
    ax.margins(0.02)
    ax.axis("off")

    fig.suptitle(title, fontsize=22, fontweight="bold", y=0.97)
    ax.set_title(f"{len(features):,} features | OpenStreetMap (2026-12-16)", fontsize=12, pad=10)
    fig.subplots_adjust(left=0.02, right=0.98, bottom=0.02, top=0.92)

    path = PREVIEW_DIR / filename
    fig.savefig(path, dpi=200, facecolor="white")
    plt.close(fig)

    print(f"Generated preview: {path.name}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    start = time.perf_counter()

    print_heading("RUSSIA ADMINISTRATIVE PROCESSING")

    validate_subject_table()
    districts = load_districts()

    print_heading("NAMING DISTRICTS")

    name_districts(districts)

    print_heading("SIMPLIFYING")

    simplify(districts)

    print_heading("DISSOLVING")

    subjects = dissolve(
        districts,
        "subject",
        lambda district: {
            "name_ru": district["subject_ru"],
            "federal_district": district["federal_district"],
        },
    )

    russian_federal_districts = {english: russian for english, russian in FEDERAL_DISTRICTS.values()}

    federal_districts = dissolve(
        subjects,
        "federal_district",
        lambda subject: {"name_ru": russian_federal_districts[subject["federal_district"]]},
    )

    print(f"Subjects: {len(subjects)}")
    print(f"Federal districts: {len(federal_districts)}")

    print_heading("VALIDATING")

    district_features = create_features(
        districts, ("name", "name_ru", "subject", "federal_district"),
    )
    subject_features = create_features(subjects, ("name", "name_ru", "federal_district"))
    federal_district_features = create_features(federal_districts, ("name", "name_ru"))

    validate_features(district_features, DISTRICT_COUNT, "Districts")
    validate_features(subject_features, SUBJECT_COUNT, "Subjects")
    validate_features(federal_district_features, FEDERAL_DISTRICT_COUNT, "Federal districts")

    validate_alignment(districts, subjects, "subject", "Districts in subjects")
    validate_alignment(subjects, federal_districts, "federal_district", "Subjects in federal districts")

    print_heading("EXPORTING")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)

    write_geojson(federal_district_features, "federal-districts.geojson")
    write_geojson(subject_features, "subjects.geojson")
    write_geojson(district_features, "districts.geojson")

    print_heading("PREVIEWS")

    generate_preview(federal_district_features, "federal-districts.png", "Russia: Federal Districts", True)
    generate_preview(subject_features, "subjects.png", "Russia: Federal Subjects", True)
    generate_preview(district_features, "districts.png", "Russia: Districts")

    print_heading("PROCESSING SUMMARY")

    print(f"Federal districts: {len(federal_district_features)}")
    print(f"Subjects: {len(subject_features)}")
    print(f"Districts: {len(district_features):,}")
    print(f"Geometry: coverage-simplified ({SIMPLIFY_TOLERANCE} m), rounded to {COORDINATE_DECIMALS} decimals;")
    print("          subjects and federal districts dissolved from districts.")
    print(f"Time: {time.perf_counter() - start:.1f} s")


if __name__ == "__main__":
    main()
