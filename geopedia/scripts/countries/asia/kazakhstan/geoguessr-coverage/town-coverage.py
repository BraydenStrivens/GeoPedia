"""
Mark which towns in Kazakhstan's default town quiz have GeoGuessr (official
Google Street View) coverage.

Each town in public/data/global/towns/countries/kaz.json gets
"geoguessr": true/false, which turns on the GeoGuessr Only filter in the
town quiz. Towns are single GeoNames points with no boundary, so a town has
coverage when an official Google panorama lies within a search radius of its
point. The radius grows with population (TOWN_RADII_M): the point is a town
centre, panoramas sit on roads, and a larger town spreads further.

For each town:

    1. A known official panorama within BORDERLINE_SHARE of the radius
       settles it with no call (the cache is shared with geojson-coverage.py).
    2. Otherwise one metadata lookup at the town point with the radius.
       Nothing found means no panorama of any kind within the radius.
    3. The endpoint only returns the nearest panorama, and town centres are
       full of user photospheres (Kyiv's 2 km lookup and four more around it
       all returned one). When the answer is not an official panorama, up to
       30 road points within the radius (from extract-road-points.py) are
       looked up at the normal 50 m, nearest to the centre first: a panorama
       on the street is nearer to them than the photospheres in squares and
       courtyards.

Only panoramas credited to Google count, and only inside Kazakhstan and more
than BORDER_M from its border, so a border town does not pick up the
neighbour's coverage.

Covered towns whose nearest panorama found is further than BORDERLINE_SHARE
of the radius from the point are listed as borderline: the ones worth
checking by hand, since a passing highway or a neighbouring town may be what
was found. The check keeps looking for a closer panorama before settling on
a far one, so a borderline town really has nothing closer among its samples.

When every town is covered the property is left out, so the filter stays
hidden. Configured town quizzes (images on chosen towns) need no check:
their towns all have coverage.

Run this after town-quiz-data.ts, which rewrites the town file without the
property.

Inputs:
    public/data/global/towns/countries/kaz.json
    public/data/countries/kazakhstan/geojson/regions.geojson  (outline)
    data/intermediate/countries/kazakhstan/geoguessr/road-points.npz

Outputs:
    public/data/global/towns/countries/kaz.json  ("geoguessr" property)
    data/intermediate/countries/kazakhstan/geoguessr/metadata-cache.jsonl
    data/intermediate/countries/kazakhstan/geoguessr/results/towns.csv

Usage:
    python scripts/countries/asia/kazakhstan/geoguessr-coverage/town-coverage.py
"""

import csv
import importlib.util
import json
import math
import sys
import time
import zlib

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import shapely

SCRIPT_DIR = Path(__file__).resolve().parent

# The metadata client, border filter, sampling, cache, outline and road points
# are shared with the GeoJSON coverage check.
sys.dont_write_bytecode = True  # no __pycache__ next to the scripts
_spec = importlib.util.spec_from_file_location("geojson_coverage", SCRIPT_DIR / "geojson-coverage.py")
coverage = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(coverage)


ROOT = Path(__file__).resolve().parents[5]

TOWNS_PATH = ROOT / "public/data/global/towns/countries/kaz.json"
RESULTS_PATH = coverage.OUTPUT_DIR / "results" / "towns.csv"

# (population below, search radius in metres); the last entry covers the rest.
TOWN_RADII_M = [
    (10_000, 500),
    (100_000, 1_000),
    (math.inf, 2_000),
]

BORDERLINE_SHARE = 0.6

# Towns checked by hand on map-making.app, as {name: has_coverage}. These
# replace the computed result; every entry must match a town.
TOWN_OVERRIDES = {
    "Dossor": True,  # coverage only on the highway through town, 539 m from the point
}
OVERRIDE_REASON = "override (checked by hand)"

WORKERS = 16

PROPERTY = "geoguessr"

EARTH_RADIUS_M = 6_371_000


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def town_radius(population):
    return next(radius for limit, radius in TOWN_RADII_M if population < limit)


def distance_m(lon1, lat1, lon2, lat2):
    lon1, lat1, lon2, lat2 = map(np.radians, (lon1, lat1, lon2, lat2))

    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2

    return 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(a))


def offset(lon, lat, north_m, east_m):
    return (
        lon + math.degrees(east_m / (EARTH_RADIUS_M * math.cos(math.radians(lat)))),
        lat + math.degrees(north_m / EARTH_RADIUS_M),
    )


class CountryFilter:
    """
    Allows panoramas inside Kazakhstan and more than BORDER_M from its border.

    Unlike a feature, a town's search radius can reach across the border, so
    a panorama must also be inside the outline, not just away from its edge.
    """

    def __init__(self, outline):
        self.outline = outline
        self.border = coverage.BorderFilter(outline)
        shapely.prepare(self.outline)

    def allows(self, lon, lat):
        return self.outline.contains(shapely.Point(lon, lat)) and self.border.allows(lon, lat)


def road_points_near(lon, lat, radius, points):
    lons, lats, _classes, tree = points

    north_east = offset(lon, lat, radius, radius)
    south_west = offset(lon, lat, -radius, -radius)
    box = shapely.box(south_west[0], south_west[1], north_east[0], north_east[1])

    candidates = tree.query(box)

    return box, candidates[distance_m(lon, lat, lons[candidates], lats[candidates]) <= radius]


def check_town(town, client, panoramas, points):
    lon, lat = town["longitude"], town["latitude"]
    radius = town_radius(town["population"])

    close = BORDERLINE_SHARE * radius

    # The nearest panorama found so far within the radius. A far one is kept
    # while looking for a closer one, so a borderline result really is one.
    best = None

    if len(panoramas):
        nearest = float(distance_m(lon, lat, panoramas[:, 0], panoramas[:, 1]).min())

        if nearest <= close:
            return True, "cached panorama", radius, nearest, 0

        if nearest <= radius:
            best = nearest

    def result(reason, calls):
        if best is not None:
            return True, f"{reason} (borderline)", radius, best, calls

        return False, reason, radius, None, calls

    def found_within(entry):
        if not client.counts(entry):
            return None

        found = float(distance_m(lon, lat, entry["lng"], entry["lat"]))

        return found if found <= radius else None

    # One lookup over the whole radius: nothing at all means no coverage.
    entry = client.lookup(lon, lat, radius)
    calls = 1

    if entry["status"] != "OK":
        return result("no panoramas", calls)

    if (found := found_within(entry)) is not None:
        # The nearest panorama of any kind is official: none can be closer.
        return True, "found", radius, found, calls

    # The nearest panorama is a user photosphere or across the border. Look
    # from road points instead: spread over the town, nearest to the centre
    # first.
    lons, lats, classes, _tree = points
    box, candidates = road_points_near(lon, lat, radius, points)

    if len(candidates) == 0:
        return result("no roads", calls)

    seed = zlib.crc32(town["id"].encode("utf-8"))
    sample = coverage.sample_indices(candidates, classes, lons, lats, box, seed)
    sample.sort(key=lambda index: float(distance_m(lon, lat, lons[index], lats[index])))

    for index in sample:
        entry = client.lookup(float(lons[index]), float(lats[index]))
        calls += 1

        if (found := found_within(entry)) is None:
            continue

        if found <= close:
            return True, "found", radius, found, calls

        best = found if best is None else min(best, found)

    return result("no official panoramas", calls)


def apply_overrides(towns, results):
    applied = set()
    updated = []

    for town, result in zip(towns, results):
        if town["name"] in TOWN_OVERRIDES:
            applied.add(town["name"])
            result = (TOWN_OVERRIDES[town["name"]], OVERRIDE_REASON, *result[2:])

        updated.append(result)

    if applied != set(TOWN_OVERRIDES):
        raise ValueError(f"Town overrides not applied: {sorted(set(TOWN_OVERRIDES) - applied)}")

    return updated


def is_borderline(result):
    has_coverage, reason, radius, found, _calls = result

    return has_coverage and reason != OVERRIDE_REASON and found is not None and found > BORDERLINE_SHARE * radius


def write_results(towns, results):
    RESULTS_PATH.parent.mkdir(parents=True, exist_ok=True)

    with RESULTS_PATH.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(
            ["rank", "town", "population", PROPERTY, "reason", "radius_m", "panorama_distance_m", "borderline", "calls"]
        )

        for town, result in zip(towns, results):
            has_coverage, reason, radius, found, calls = result
            writer.writerow(
                [
                    town["populationRank"],
                    town["name"],
                    town["population"],
                    has_coverage,
                    reason,
                    radius,
                    "" if found is None else round(found),
                    is_borderline(result),
                    calls,
                ]
            )


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("KAZAKHSTAN GEOGUESSR TOWN COVERAGE")

    data = json.loads(TOWNS_PATH.read_text(encoding="utf-8"))
    towns = data["towns"]

    points = coverage.load_road_points()
    client = coverage.MetadataClient(coverage.read_api_key(), coverage.CACHE_PATH, CountryFilter(coverage.load_outline()))
    panoramas = np.array(client.official_panoramas()).reshape(-1, 2)

    print(f"Towns: {len(towns):,}")
    print(f"Road points: {len(points[0]):,}")
    print(f"Cached lookups: {len(client.cache):,} ({len(panoramas):,} official panoramas in Kazakhstan)")

    started = time.perf_counter()

    try:
        print_heading("CHECKING")

        with ThreadPoolExecutor(WORKERS) as executor:
            results = list(executor.map(lambda town: check_town(town, client, panoramas, points), towns))
    finally:
        client.close()

    results = apply_overrides(towns, results)

    covered = sum(result[0] for result in results)
    all_covered = covered == len(towns)

    for town, (has_coverage, *_rest) in zip(towns, results):
        if all_covered:
            town.pop(PROPERTY, None)
        else:
            town[PROPERTY] = has_coverage

    TOWNS_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    write_results(towns, results)

    missing = [town["name"] for town, result in zip(towns, results) if not result[0]]
    borderline = [
        (town, result) for town, result in zip(towns, results) if is_borderline(result)
    ]

    print(f"{covered:,} of {len(towns):,} towns with coverage")

    if all_covered:
        print(f"All towns covered: '{PROPERTY}' left out (filter hidden)")
    else:
        more = f" ... and {len(missing) - 40:,} more (see results CSV)" if len(missing) > 40 else ""
        print(f"Without coverage: {', '.join(missing[:40])}{more}")

    if borderline:
        print(f"\nBorderline ({len(borderline)}, panorama beyond {BORDERLINE_SHARE:.0%} of the radius):")

        for town, (_covered, _reason, radius, found, _calls) in borderline:
            print(f"  {town['name']} (pop. {town['population']:,}): {found:,.0f} m of {radius:,} m")

    print_heading("PROCESSING SUMMARY")

    print(f"Towns with coverage: {covered:,} of {len(towns):,}")
    print(f"Borderline: {len(borderline):,}")
    print(f"API calls: {client.calls:,} (cache hits: {client.cache_hits:,})")
    print(f"Time: {time.perf_counter() - started:,.1f} s")
    print(f"Wrote {TOWNS_PATH.relative_to(ROOT)}")
    print(f"Results: {RESULTS_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
