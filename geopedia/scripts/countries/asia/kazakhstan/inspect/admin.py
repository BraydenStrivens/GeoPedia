"""
Inspect Kazakhstan's OSM administrative boundaries.

ADM1: Regions (oblystar) and cities of republican significance (OSM admin_level 4)
ADM2: Districts (audandar) and cities of regional significance (admin_level 6)

Reads the GeoJSON files written by process/extract-osm-admin.py. Units of
neighbouring countries that reach into the extract are left out: level 4 by
its ISO3166-2 code, level 6 by lying inside the national outline (level 2).

For each level it reports a property summary, a name summary, a geometry
summary and sample properties. Quiz labels use the Kazakh names, so it
also reports:

- How many units carry each name tag (name, name:kk, name:kk-Latn, ...),
  whether `name` equals `name:kk`, and which names hold no Kazakh-only
  letters (Ә Ғ Қ Ң Ө Ұ Ү Һ І), which may be Russian rather than Kazakh.
- The unit type words at the end of the Kazakh names (ауданы, Қ.Ә., ...).
- Place names that repeat once the type word is left out.
- How many level-6 units lie in each level-4 unit, and how much of the
  country the level-6 units cover.

Usage:
    python scripts/countries/asia/kazakhstan/inspect/admin.py
"""

import json
import re
import sys

from collections import Counter, defaultdict
from pathlib import Path

import shapely
import shapely.ops

from pyproj import Transformer
from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[5]

ADMIN_DIR = ROOT / "data/intermediate/countries/kazakhstan/admin"

DATASETS = [
    {"level": 4, "label": "Regions and republican cities", "expected_count": 20},
    {"level": 6, "label": "Districts and regional cities", "expected_count": None},
]

NAME_TAGS = (
    "name",
    "name:kk",
    "name:kk-Cyrl",
    "name:kk-Latn",
    "official_name:kk",
    "name:ru",
    "name:en",
    "kato",
    "ISO3166-2",
    "addr:region",
)

# Letters used in Kazakh but not in Russian.
KAZAKH_LETTERS = re.compile(r"[ӘәҒғҚқҢңӨөҰұҮүҺһІі]")

# A level-6 unit belongs to Kazakhstan when at least this much of it lies
# inside the national outline.
MIN_INSIDE_SHARE = 0.5

# Equal-area projection for Kazakhstan, used for area shares.
EQUAL_AREA = "+proj=aea +lat_1=43 +lat_2=53 +lon_0=67 +datum=WGS84 +units=m"

MAX_LISTED_NAMES = 260


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def load(level):
    path = ADMIN_DIR / f"osm-admin-level-{level}.geojson"

    return json.loads(path.read_text(encoding="utf-8"))["features"]


def kazakhstan_features(level, outline):
    features = load(level)

    if level == 4:
        return [
            feature
            for feature in features
            if str(feature["properties"].get("ISO3166-2", "")).startswith("KZ-")
        ]

    kept = []

    for feature in features:
        geometry = shape(feature["geometry"])

        if geometry.intersection(outline).area / geometry.area >= MIN_INSIDE_SHARE:
            kept.append(feature)

    print(f"Level {level}: kept {len(kept):,} of {len(features):,} units inside Kazakhstan")

    return kept


def property_summary(features):
    keys = Counter(key for feature in features for key in feature["properties"])

    print(f"  {len(keys):,} property keys; the name and code tags:")

    for key in NAME_TAGS:
        values = [feature["properties"].get(key) for feature in features]
        present = [value for value in values if value not in (None, "")]
        examples = ", ".join(sorted(set(map(str, present)))[:3])

        print(
            f"    {key}: {len(present):,}/{len(features):,} present, "
            f"{len(set(present)):,} unique | {examples[:90]}"
        )


def name_summary(features):
    names = [feature["properties"].get("name") for feature in features]
    valid = [name for name in names if isinstance(name, str) and name.strip()]
    counts = Counter(valid)
    duplicates = sorted(name for name, count in counts.items() if count > 1)

    print(f"  Valid names: {len(valid):,}/{len(names):,}")
    print(f"  Unique names: {len(counts):,}")
    print(f"  Duplicate names: {len(duplicates)}")

    for name in duplicates:
        print(f"    {name} x{counts[name]}")

    differs = [
        (feature["properties"].get("name"), feature["properties"].get("name:kk"))
        for feature in features
        if feature["properties"].get("name:kk")
        and feature["properties"]["name:kk"] != feature["properties"].get("name")
    ]

    print(f"  name differs from name:kk: {len(differs)}")

    for name, kazakh in differs:
        print(f"    {name} | name:kk = {kazakh}")

    missing_kazakh = [
        feature["properties"].get("name")
        for feature in features
        if not feature["properties"].get("name:kk")
    ]

    print(f"  Missing name:kk: {len(missing_kazakh)}")

    for name in missing_kazakh:
        print(f"    {name}")

    no_kazakh_letters = sorted(
        (name for name in counts if not KAZAKH_LETTERS.search(name)),
        key=str.casefold,
    )

    print(f"  Names without Kazakh-only letters: {len(no_kazakh_letters)}")

    for name in no_kazakh_letters:
        print(f"    {name}")

    if len(counts) <= MAX_LISTED_NAMES:
        print("  Names (name | name:en):")

        for feature in sorted(features, key=lambda f: f["properties"]["name"].casefold()):
            properties = feature["properties"]
            print(f"    {properties['name']} | {properties.get('name:en', '-')}")


def split_type(name):
    """Return (place, type word) for a Kazakh unit name."""
    for suffix in (" облысы", " ауданы", " Қ.Ә.", " қ.ә.", " қаласы", " қ."):
        if name.endswith(suffix):
            return name[: -len(suffix)], suffix.strip()

    return name, ""


def unit_type_summary(features):
    types = Counter()
    places = defaultdict(list)

    for feature in features:
        place, unit_type = split_type(feature["properties"]["name"])
        types[unit_type or "(none)"] += 1
        places[place].append(feature["properties"]["name"])

    print("  Type words:")

    for unit_type, count in types.most_common():
        print(f"    {unit_type}: {count:,}")

    untyped = sorted(
        feature["properties"]["name"]
        for feature in features
        if not split_type(feature["properties"]["name"])[1]
    )

    if untyped:
        print("  Names without a type word:")

        for name in untyped:
            print(f"    {name}")

    repeated = {place: names for place, names in places.items() if len(names) > 1}

    print(f"  Place names used more than once (type left out): {len(repeated)}")

    for place, names in sorted(repeated.items()):
        print(f"    {place}: {', '.join(sorted(names))}")


def geometry_summary(features):
    geometries = [shape(feature["geometry"]) for feature in features]
    types = Counter(geometry.geom_type for geometry in geometries)
    invalid = sum(1 for geometry in geometries if not geometry.is_valid)
    empty = sum(1 for geometry in geometries if geometry.is_empty)
    coordinates = sum(int(shapely.get_num_coordinates(geometry)) for geometry in geometries)
    bounds = shapely.total_bounds(geometries)

    print(f"  Types: {dict(types)}")
    print(f"  Invalid: {invalid} | Empty: {empty}")
    print(f"  Coordinates: {coordinates:,}")
    print(f"  Bounds: {tuple(round(float(value), 4) for value in bounds)}")

    return invalid


def parent_summary(regions, districts, outline):
    transformer = Transformer.from_crs("EPSG:4326", EQUAL_AREA, always_xy=True)
    to_wgs84 = Transformer.from_crs(EQUAL_AREA, "EPSG:4326", always_xy=True)

    def projected(feature):
        return shapely.ops.transform(transformer.transform, shape(feature["geometry"]))

    region_shapes = [(feature["properties"]["name"], projected(feature)) for feature in regions]
    district_shapes = [(feature["properties"]["name"], projected(feature)) for feature in districts]

    children = Counter()
    split = []

    for name, geometry in district_shapes:
        shares = sorted(
            ((region.intersection(geometry).area / geometry.area, region_name)
             for region_name, region in region_shapes),
            reverse=True,
        )

        children[shares[0][1]] += 1

        if shares[0][0] < 0.99:
            split.append((name, shares[0][1], shares[0][0]))

    print("  Level-6 units per level-4 unit:")

    for name, _ in sorted(region_shapes, key=lambda item: item[0].casefold()):
        print(f"    {name}: {children.get(name, 0)}")

    print(f"  Level-6 units less than 99% inside one level-4 unit: {len(split)}")

    for name, region, share in split:
        print(f"    {name}: {share:.1%} in {region}")

    country = shapely.ops.transform(transformer.transform, outline)
    covered = shapely.union_all([geometry for _, geometry in district_shapes])

    gaps = country.difference(covered)
    gap_parts = [part for part in getattr(gaps, "geoms", [gaps]) if part.area > 1e6]

    print(f"  Country area covered by level 6: {covered.intersection(country).area / country.area:.4%}")
    print(f"  Gaps larger than 1 km2: {len(gap_parts)}")

    for part in sorted(gap_parts, key=lambda part: -part.area)[:20]:
        point = shapely.ops.transform(to_wgs84.transform, part.representative_point())
        region = next(
            (name for name, geometry in region_shapes if geometry.contains(part.representative_point())),
            "-",
        )
        print(f"    {part.area / 1e6:,.1f} km2 at ({point.x:.3f}, {point.y:.3f}) in {region}")

    return len(split), len(gap_parts)


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("KAZAKHSTAN OSM ADMIN INSPECTION")

    outline = shape(load(2)[0]["geometry"])

    loaded = {}
    results = []

    for dataset in DATASETS:
        features = kazakhstan_features(dataset["level"], outline)
        loaded[dataset["level"]] = features

        print_heading(f"LEVEL {dataset['level']}: {dataset['label'].upper()}")
        print(f"Features: {len(features):,} (expected: {dataset['expected_count'] or 'not pinned'})")

        print("\nProperty summary:")
        property_summary(features)

        print("\nName summary:")
        name_summary(features)

        print("\nUnit types:")
        unit_type_summary(features)

        print("\nGeometry summary:")
        invalid = geometry_summary(features)

        print("\nSample properties:")

        for feature in features[:2]:
            properties = {
                key: value
                for key, value in feature["properties"].items()
                if key in NAME_TAGS or key in ("osm_id", "admin_level", "wikidata")
            }
            print(f"  {json.dumps(properties, ensure_ascii=False)}")

        results.append((dataset, len(features), invalid))

    print_heading("PARENTS AND COVERAGE")
    split, gaps = parent_summary(loaded[4], loaded[6], outline)

    print_heading("INSPECTION SUMMARY")

    for dataset, count, invalid in results:
        print(f"Level {dataset['level']} ({dataset['label']}): {count:,} features, {invalid} invalid")

    print(f"Level-6 units split across level-4 units: {split}")
    print(f"Coverage gaps larger than 1 km2: {gaps}")


if __name__ == "__main__":
    main()
