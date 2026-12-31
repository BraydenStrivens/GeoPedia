"""
Process Ukraine's raions as they were before the July 2020 reform.

ADM2: The 490 old raions (райони) and the cities of oblast significance
      (міста обласного значення), which were not part of any raion, plus
      Kyiv and Sevastopol

The input is the OpenStreetMap snapshot of 1 July 2020, extracted from the
full-history file by extract-pre-reform-osm-admin.py:
    - admin_level 4: the 27 units with an ISO 3166-2 code, used to place
      each unit in its oblast. The Russian duplicates of Crimea and
      Sevastopol have none.
    - admin_level 6: the raions ("... район") and the city councils. City
      councils are named after their city: OSM names them "Лубенська міська
      рада" with the city in alt_name, or by the city itself. Crimea's city
      councils ("... городской совет") are kept and the Russian urban okrugs
      drawn over them ("городской округ ...") are left out.
    - Kyiv and Sevastopol, which have no level-6 units, are one unit each.

Units are clipped to the OSM land polygons and re-noded into one exact
coverage the same way as the post-reform levels (see post-reform-admin.py):
a city drawn over its raion keeps its area, and gaps go to the unit of the
same oblast sharing the longest border.

Labels leave out the unit type and are given in Ukrainian and in English,
romanized with Ukraine's official transliteration: "Києво-Святошинський
район" -> Києво-Святошинський / Kyievo-Sviatoshynskyi, "Лубенська міська
рада" -> Лубни / Lubny. Names are those of 2020, before later renamings
(Новоград-Волинський, now Звягель). Units sharing a name get their oblast
in brackets: "Іванівський (Херсонська область)" /
"Ivanivskyi (Kherson Oblast)", and a city and raion sharing a name in one
oblast also get their kind: "Pervomaiskyi (Kharkiv Oblast, City)".

Mykolaiv and Lyman were not mapped at admin_level 6 in 2020, so they are
taken from other levels (see EXTRA_CITIES).

Inputs:
    data/intermediate/countries/ukraine/admin/pre-reform/osm-admin-level-4.geojson
    data/intermediate/countries/ukraine/admin/pre-reform/osm-admin-level-6.geojson
    data/raw/countries/sweden/osm/land-polygons-split-4326/land_polygons.shp

Outputs:
    public/data/countries/ukraine/geojson/pre-reform-raions.geojson
    data/intermediate/countries/ukraine/admin/previews/pre-reform-raions.png

Usage:
    python scripts/countries/europe/ukraine/process/pre-reform-admin.py
"""

import importlib.util
import re
import sys
import time

from collections import Counter, defaultdict
from pathlib import Path

import shapely

SCRIPT_DIR = Path(__file__).resolve().parent

sys.path.insert(0, str(SCRIPT_DIR))

from romanization import romanize_place, split_unit  # noqa: E402

# The geometry steps are shared with the post-reform levels.
_spec = importlib.util.spec_from_file_location("post_reform_admin", SCRIPT_DIR / "post-reform-admin.py")
post = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(post)


ROOT = Path(__file__).resolve().parents[5]

ADMIN_DIR = ROOT / "data/intermediate/countries/ukraine/admin/pre-reform"

OBLASTS_PATH = ADMIN_DIR / "osm-admin-level-4.geojson"
UNITS_PATH = ADMIN_DIR / "osm-admin-level-6.geojson"

OUTPUT_FILENAME = "pre-reform-raions.geojson"

RAION_COUNT = 490
CITY_COUNT = 187
UNIT_COUNT = RAION_COUNT + CITY_COUNT + len(post.CITY_PREFIXES)

# Old raions per oblast (KATOTTH-style prefix).
EXPECTED_RAIONS_PER_OBLAST = {
    "UA01": 14, "UA05": 27, "UA07": 16, "UA12": 22, "UA14": 18, "UA18": 23,
    "UA21": 13, "UA23": 20, "UA26": 14, "UA32": 25, "UA35": 21, "UA44": 18,
    "UA46": 20, "UA48": 19, "UA51": 26, "UA53": 25, "UA56": 16, "UA59": 18,
    "UA61": 17, "UA63": 27, "UA65": 18, "UA68": 20, "UA71": 20, "UA73": 11,
    "UA74": 22,
}

# Russian urban okrugs in Crimea, drawn over the Ukrainian city councils.
DROPPED_PREFIX = "городской округ "

# City council names, by the end of the OSM name; the city is in alt_name.
COUNCIL_SUFFIXES = (
    "міська рада",
    "мiська рада",
    "городской совет",
    "територіальна громада",
)

# City names where OSM has none, or has the Russian one (Crimea), by OSM name.
CITY_NAME_OVERRIDES = {
    "Торезька міська рада": "Чистякове",
    "Джанкойский городской совет": "Джанкой",
    "Сакский городской совет": "Саки",
    "Ялтинский городской совет": "Ялта",
    "Армянский городской совет": "Армянськ",
    "Алуштинский городской совет": "Алушта",
    "Судакский городской совет": "Судак",
    "Феодосийский городской совет": "Феодосія",
    "Красноперекопский городской совет": "Красноперекопськ",
    "Евпаторийский городской совет": "Євпаторія",
    "Симферопольский городской совет": "Сімферополь",
    "Керченский городской совет": "Керч",
}

# Cities of oblast significance not mapped at admin_level 6 in 2020:
# (level, relation id) -> city. Only the part outside the level-6 units is
# used: Lyman's relation is its 2018 hromada, which also holds villages of
# Lyman Raion.
EXTRA_CITIES = {
    ("8", 1418322): "Миколаїв",
    ("7", 9228065): "Лиман",
}

# A city and a raion sharing a name in the same oblast get their kind.
KIND_LABELS = {
    "city": ("місто", "City"),
    "raion": ("район", "Raion"),
}

EXPECTED_DISAMBIGUATED = 49

SOURCE = "OpenStreetMap (2020-07-01 snapshot)"


def load_oblasts():
    oblasts = []

    for feature in post.load_features(OBLASTS_PATH):
        properties = feature["properties"]
        code = properties.get("ISO3166-2", "")

        # The Russian duplicates of Crimea and Sevastopol have RU- codes.
        if not code.startswith("UA-"):
            continue

        prefix, name = post.OBLASTS[code]

        oblasts.append({
            "prefix": prefix,
            "name": name,
            "name_uk": properties.get("name:uk") or properties["name"],
            "geometry": post.prepare(feature["geometry"]),
        })

    if len(oblasts) != post.OBLAST_COUNT:
        raise ValueError(f"Expected {post.OBLAST_COUNT} oblasts, found {len(oblasts)}.")

    print(f"Oblasts: {len(oblasts)}")

    return {oblast["prefix"]: oblast for oblast in oblasts}


def ukrainian_name(properties):
    # name:uk, unless it holds Latin letters (Ківерцівський район has
    # name:uk "Rajon Kiwerzi").
    native = properties.get("name:uk")

    if native and not re.search("[A-Za-z]", native):
        return native

    return properties["name"]


def city_name(properties, used_overrides):
    name = " ".join(properties["name"].split())

    if name in CITY_NAME_OVERRIDES:
        used_overrides.add(name)
        return CITY_NAME_OVERRIDES[name]

    if name.endswith(COUNCIL_SUFFIXES):
        if "alt_name" not in properties:
            raise ValueError(f"No city name for {name}.")

        return properties["alt_name"]

    return ukrainian_name(properties)


def load_units(oblasts):
    tree = shapely.STRtree([oblast["geometry"] for oblast in oblasts.values()])
    prefixes = list(oblasts)

    units = []
    dropped = []
    used_overrides = set()

    for feature in post.load_features(UNITS_PATH):
        properties = feature["properties"]

        if properties["name"].startswith(DROPPED_PREFIX):
            dropped.append(properties["name"])
            continue

        geometry = post.prepare(feature["geometry"])
        hits = tree.query(geometry.representative_point(), predicate="within")

        if len(hits) != 1:
            raise ValueError(f"{properties['name']}: In {len(hits)} oblasts.")

        native = ukrainian_name(properties)
        place, kind = split_unit(native)

        if kind == "raion":
            base = place
        else:
            kind = "city"
            base = city_name(properties, used_overrides)

        units.append({
            "kind": kind,
            "osm_name": properties["name"],
            "base_uk": base,
            "prefix": prefixes[int(hits[0])],
            "geometry": geometry,
        })

    covered = shapely.union_all([unit["geometry"] for unit in units])

    for (level, relation_id), name in EXTRA_CITIES.items():
        feature = next(
            feature
            for feature in post.load_features(ADMIN_DIR / f"osm-admin-level-{level}.geojson")
            if feature["properties"]["osm_id"] == relation_id
        )

        geometry = post.polygonal(shapely.make_valid(post.prepare(feature["geometry"]).difference(covered)))
        hits = tree.query(geometry.representative_point(), predicate="within")

        units.append({
            "kind": "city",
            "osm_name": feature["properties"]["name"],
            "base_uk": name,
            "prefix": prefixes[int(hits[0])],
            "geometry": geometry,
        })

        print(f"  Added {name}: {post.area_km2(geometry):,.1f} km2 outside the level-6 units")

    if used_overrides != set(CITY_NAME_OVERRIDES):
        raise ValueError(f"City name overrides not applied: {set(CITY_NAME_OVERRIDES) - used_overrides}")

    for prefix in sorted(post.CITY_PREFIXES):
        oblast = oblasts[prefix]

        units.append({
            "kind": "special city",
            "osm_name": oblast["name_uk"],
            "base_uk": oblast["name_uk"],
            "prefix": prefix,
            "geometry": oblast["geometry"],
        })

    counts = Counter(unit["kind"] for unit in units)

    print(f"Units: {len(units)} ({dict(counts)}), Russian urban okrugs left out: {len(dropped)}")

    if counts["raion"] != RAION_COUNT or counts["city"] != CITY_COUNT or len(units) != UNIT_COUNT:
        raise ValueError(f"Expected {RAION_COUNT} raions and {CITY_COUNT} cities, found {dict(counts)}.")

    raions_per_oblast = Counter(unit["prefix"] for unit in units if unit["kind"] == "raion")

    if dict(raions_per_oblast) != EXPECTED_RAIONS_PER_OBLAST:
        raise ValueError(f"Unexpected raions per oblast: {dict(sorted(raions_per_oblast.items()))}")

    return units


def name_units(units, oblasts):
    for unit in units:
        unit["base_en"] = romanize_place(unit["base_uk"])

    groups = defaultdict(list)

    for unit in units:
        groups[unit["base_en"]].append(unit)

    disambiguated = 0

    for members in groups.values():
        if len(members) == 1:
            continue

        by_prefix = defaultdict(list)

        for member in members:
            by_prefix[member["prefix"]].append(member)

        for same_oblast in by_prefix.values():
            kinds = [member["kind"] for member in same_oblast]

            if len(same_oblast) > 1 and sorted(kinds) != ["city", "raion"]:
                raise ValueError(f"Name repeated within an oblast: {[m['osm_name'] for m in same_oblast]}")

            for member in same_oblast:
                oblast = oblasts[member["prefix"]]
                suffix_uk = oblast["name_uk"]
                suffix_en = oblast["name"]

                if len(same_oblast) > 1:
                    kind_uk, kind_en = KIND_LABELS[member["kind"]]
                    suffix_uk += f", {kind_uk}"
                    suffix_en += f", {kind_en}"

                member["base_uk"] += f" ({suffix_uk})"
                member["base_en"] += f" ({suffix_en})"
                disambiguated += 1

    print(f"Units sharing a name, told apart by oblast: {disambiguated}")

    if disambiguated != EXPECTED_DISAMBIGUATED:
        raise ValueError(f"Expected {EXPECTED_DISAMBIGUATED} disambiguated units, found {disambiguated}.")

    for unit in units:
        unit["name"] = unit["base_en"]
        unit["name_uk"] = unit["base_uk"]
        unit["oblast"] = oblasts[unit["prefix"]]["name"]


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    start = time.perf_counter()

    post.print_heading("UKRAINE PRE-REFORM ADMINISTRATIVE PROCESSING")

    oblasts = load_oblasts()
    units = load_units(oblasts)
    land = post.load_land()

    post.print_heading("CLIPPING TO LAND")

    oblast_list = list(oblasts.values())

    post.clip_to_land(oblast_list, land, "oblasts")
    post.clip_to_land(units, land, "units")

    post.print_heading("BUILDING COVERAGE")

    post.build_coverage(units, oblast_list)

    post.print_heading("NAMING")

    name_units(units, oblasts)

    post.print_heading("SIMPLIFYING")

    post.simplify(units)

    oblast_geometries = post.dissolve(units, "prefix")
    oblast_records = [
        {"name": oblast["name"], "geometry": oblast_geometries[prefix]}
        for prefix, oblast in oblasts.items()
    ]

    post.print_heading("VALIDATING")

    features = post.create_features(units, ("name", "name_uk", "oblast"))

    post.validate_features(features, UNIT_COUNT, "Raions")
    post.validate_alignment(units, oblast_records, "oblast", "Raions in oblasts")

    post.print_heading("EXPORTING")

    post.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    post.write_geojson(features, OUTPUT_FILENAME)

    post.print_heading("PREVIEWS")

    post.generate_preview(
        features, "pre-reform-raions.png", "Ukraine: Raions (Pre-Reform)", True, SOURCE,
    )

    post.print_heading("PROCESSING SUMMARY")

    print(f"Raions: {len(features)} ({RAION_COUNT} raions, {CITY_COUNT} cities of oblast significance, Kyiv and Sevastopol)")
    print("Geometry: clipped to OSM land polygons; overlaps and gaps resolved;")
    print(f"          coverage-simplified ({post.SIMPLIFY_TOLERANCE} m), rounded to {post.COORDINATE_DECIMALS} decimals.")
    print(f"Time: {time.perf_counter() - start:.1f} s")


if __name__ == "__main__":
    main()
