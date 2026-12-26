"""
Inspect Mongolia's OSM administrative boundaries.

ADM1: Provinces (aimags) and the capital Ulaanbaatar (OSM admin_level 4)
ADM2: Sums and the capital's districts (düüregs) (admin_level 6)

Reads the GeoJSON files written by process/extract-osm-admin.py. Units of
neighbouring countries that reach into the extract are left out: level 4 by
its ISO3166-2 code, level 6 by lying inside the national outline (level 2).

For each level it reports a property summary, a name summary, a geometry
summary and sample properties. Quiz labels use the Mongolian Cyrillic
names, so it also reports:

- How many units carry each name tag (name, name:mn, name:mn-Cyrl, ...).
  OSM's `name` holds the Cyrillic name followed by the traditional
  Mongolian script, so it checks whether `name:mn` is that Cyrillic part.
- Names holding letters outside the Mongolian Cyrillic alphabet.
- Type words in the names (сум, дүүрэг, аймаг, хот).
- Names used more than once, with the level-4 unit of each use.
- How many level-6 units lie in each level-4 unit, and how much of the
  country the level-6 units cover.

Usage:
    python scripts/countries/asia/mongolia/inspect/admin.py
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

ADMIN_DIR = ROOT / "data/intermediate/countries/mongolia/admin"

DATASETS = [
    {"level": 4, "label": "Provinces and the capital", "expected_count": 22},
    {"level": 6, "label": "Sums and capital districts", "expected_count": None},
]

NAME_TAGS = (
    "name",
    "name:mn",
    "name:mn-Cyrl",
    "name:mn-Mong",
    "name:en",
    "int_name",
    "official_name",
    "ISO3166-2",
    "ref",
)

# The Mongolian Cyrillic alphabet, plus space and hyphen.
MONGOLIAN_CYRILLIC = re.compile(r"^[А-ЯЁӨҮа-яёөү \-]+$")

TYPE_WORDS = ("аймаг", "сум", "дүүрэг", "хот", "сумын", "district")

# A level-6 unit belongs to Mongolia when at least this much of it lies
# inside the national outline.
MIN_INSIDE_SHARE = 0.5

# Equal-area projection for Mongolia, used for area shares.
EQUAL_AREA = "+proj=aea +lat_1=43 +lat_2=50 +lon_0=104 +datum=WGS84 +units=m"

MAX_LISTED_NAMES = 400


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def load(level):
    path = ADMIN_DIR / f"osm-admin-level-{level}.geojson"

    return json.loads(path.read_text(encoding="utf-8"))["features"]


def mongolia_features(level, outline):
    features = load(level)

    if level == 4:
        return [
            feature
            for feature in features
            if str(feature["properties"].get("ISO3166-2", "")).startswith("MN-")
        ]

    kept = []

    for feature in features:
        geometry = shape(feature["geometry"])

        if geometry.intersection(outline).area / geometry.area >= MIN_INSIDE_SHARE:
            kept.append(feature)

    print(f"Level {level}: kept {len(kept):,} of {len(features):,} units inside Mongolia")

    return kept


def cyrillic_part(name):
    """Return the Cyrillic part of an OSM name that also holds the traditional script."""
    return re.sub(r"[\u1800-\u18AF\u202F\u180E]+", " ", name).split("  ")[0].strip()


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
    names = [feature["properties"].get("name:mn") for feature in features]
    valid = [name for name in names if isinstance(name, str) and name.strip()]
    counts = Counter(valid)

    print(f"  Valid name:mn: {len(valid):,}/{len(names):,}")
    print(f"  Unique name:mn: {len(counts):,}")

    missing = [
        feature["properties"].get("name")
        for feature in features
        if not feature["properties"].get("name:mn")
    ]

    print(f"  Missing name:mn: {len(missing)}")

    for name in missing:
        print(f"    {name}")

    differs = [
        (feature["properties"]["name"], feature["properties"]["name:mn"])
        for feature in features
        if feature["properties"].get("name:mn")
        and cyrillic_part(feature["properties"]["name"]) != feature["properties"]["name:mn"]
    ]

    print(f"  Cyrillic part of name differs from name:mn: {len(differs)}")

    for name, mongolian in differs:
        print(f"    {name} | name:mn = {mongolian}")

    not_cyrillic = sorted(
        (name for name in counts if not MONGOLIAN_CYRILLIC.match(name)),
        key=str.casefold,
    )

    print(f"  name:mn with characters outside Mongolian Cyrillic: {len(not_cyrillic)}")

    for name in not_cyrillic:
        print(f"    {name!r}")

    if len(counts) <= MAX_LISTED_NAMES:
        print("  Names (name:mn | name:en):")

        for feature in sorted(
            features,
            key=lambda f: (f["properties"].get("name:mn") or f["properties"]["name"]).casefold(),
        ):
            properties = feature["properties"]
            print(f"    {properties.get('name:mn', '-')} | {properties.get('name:en', '-')}")


def unit_type_summary(features):
    types = Counter()

    for feature in features:
        words = (feature["properties"].get("name:mn") or "").casefold().split()
        found = [word for word in TYPE_WORDS if word in words]
        types[", ".join(found) or "(none)"] += 1

    print("  Type words in name:mn:")

    for unit_type, count in types.most_common():
        print(f"    {unit_type}: {count:,}")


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

    def label(feature):
        return feature["properties"].get("name:mn") or feature["properties"]["name"]

    region_shapes = [(label(feature), projected(feature)) for feature in regions]
    district_shapes = [(label(feature), projected(feature)) for feature in districts]

    children = Counter()
    parents = defaultdict(list)
    split = []

    for name, geometry in district_shapes:
        shares = sorted(
            ((region.intersection(geometry).area / geometry.area, region_name)
             for region_name, region in region_shapes),
            reverse=True,
        )

        children[shares[0][1]] += 1
        parents[name].append(shares[0][1])

        if shares[0][0] < 0.99:
            split.append((name, shares[0][1], shares[0][0]))

    print("  Level-6 units per level-4 unit:")

    for name, _ in sorted(region_shapes, key=lambda item: item[0].casefold()):
        print(f"    {name}: {children.get(name, 0)}")

    print(f"  Level-6 units less than 99% inside one level-4 unit: {len(split)}")

    for name, region, share in split:
        print(f"    {name}: {share:.1%} in {region}")

    repeated = {name: regions for name, regions in parents.items() if len(regions) > 1}
    same_parent = [name for name, regions in repeated.items() if len(set(regions)) < len(regions)]

    print(f"  Level-6 names used more than once: {len(repeated)}")

    for name, regions in sorted(repeated.items()):
        print(f"    {name}: {', '.join(sorted(regions))}")

    print(f"  Repeated names within the same level-4 unit: {len(same_parent)}")

    for name in same_parent:
        print(f"    {name}")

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

    return len(split), len(repeated), len(same_parent), len(gap_parts)


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("MONGOLIA OSM ADMIN INSPECTION")

    outline = shape(load(2)[0]["geometry"])

    loaded = {}
    results = []

    for dataset in DATASETS:
        features = mongolia_features(dataset["level"], outline)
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
    split, repeated, same_parent, gaps = parent_summary(loaded[4], loaded[6], outline)

    print_heading("INSPECTION SUMMARY")

    for dataset, count, invalid in results:
        print(f"Level {dataset['level']} ({dataset['label']}): {count:,} features, {invalid} invalid")

    print(f"Level-6 units split across level-4 units: {split}")
    print(f"Level-6 names used more than once: {repeated} ({same_parent} within one level-4 unit)")
    print(f"Coverage gaps larger than 1 km2: {gaps}")


if __name__ == "__main__":
    main()
