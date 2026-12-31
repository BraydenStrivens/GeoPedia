"""
Mark which features of Russia's quizzes have GeoGuessr (official Google
Street View) coverage.

For every production GeoJSON in LAYERS, each feature gets
"geoguessr": true/false, which turns on the GeoGuessr Only toggle in its
quizzes. A feature has coverage when an official Google panorama lies inside
it. Panoramas are found by asking the Street View metadata endpoint about road
points inside the feature (from extract-road-points.py):

    - up to SAMPLE_SIZE points per feature, spread over the feature on a
      grid, major roads first
    - checking stops at the first official panorama inside the feature
    - only panoramas credited to Google count; user photospheres do not
    - panoramas within BORDER_M of the country's outer boundary are ignored,
      since they may belong to a road in the neighbouring country

Every answer is cached (shared with town-coverage.py), and every official
panorama found counts for any feature it falls in. Layers are checked
smallest features first, so larger layers (subjects, code zones) are
mostly settled from the cache. Re-running costs nothing for points already
asked about.

When every feature of a layer has coverage the property is left out, so the
toggle stays hidden for that quiz.

Run this after the processing scripts, which rewrite the GeoJSON without the
property. Every GeoJSON in the folder must be listed in LAYERS.

The API key is read from STREET_VIEW_STATIC_KEY in .env.local.

The metadata client, border filter and sampling here are also used by
town-coverage.py.

Inputs:
    public/data/countries/russia/geojson/*.geojson
    data/intermediate/countries/russia/geoguessr/road-points.npz

Outputs:
    public/data/countries/russia/geojson/*.geojson  ("geoguessr" property)
    data/intermediate/countries/russia/geoguessr/metadata-cache.jsonl
    data/intermediate/countries/russia/geoguessr/results/<layer>.csv
    data/intermediate/countries/russia/geoguessr/previews/<layer>.png

Usage:
    python scripts/countries/europe/russia/geoguessr-coverage/geojson-coverage.py
"""

import csv
import json
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

from concurrent.futures import ThreadPoolExecutor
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
from shapely.geometry import shape
from shapely.geometry.polygon import orient


ROOT = Path(__file__).resolve().parents[5]

GEOJSON_DIR = ROOT / "public/data/countries/russia/geojson"
OUTPUT_DIR = ROOT / "data/intermediate/countries/russia/geoguessr"
POINTS_PATH = OUTPUT_DIR / "road-points.npz"
CACHE_PATH = OUTPUT_DIR / "metadata-cache.jsonl"

# The country outline, for the border filter.
OUTLINE_PATH = GEOJSON_DIR / "subjects.geojson"

# Checking order: smallest features first, so their panoramas settle the
# larger layers from the cache.
LAYERS = [
    "districts",
    "area-codes",
    "subjects",
    "plate-codes",
    "area-codes-2-digit",
    "federal-districts",
    "area-codes-1-digit",
]

ENV_PATH = ROOT / ".env.local"
ENV_KEY = "STREET_VIEW_STATIC_KEY"

METADATA_URL = "https://maps.googleapis.com/maps/api/streetview/metadata"

# Metadata search radius around each road point. 10 m missed panoramas on
# wide roads in testing; 50 m found them.
RADIUS_M = 50

# Panoramas this close to the country's outer boundary are ignored (see
# BorderFilter). Coastal panoramas this close are lost too, which only matters
# for a feature with no other coverage.
BORDER_M = 100

SAMPLE_SIZE = 150  # Russia: Siberian districts are huge and coverage follows a few sparse routes
WORKERS = 16
RETRIES = 5

PROPERTY = "geoguessr"


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def read_api_key():
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        name, _, value = line.partition("=")

        if name.strip() == ENV_KEY:
            return value.strip().strip("'\"")

    raise ValueError(f"{ENV_KEY} not found in {ENV_PATH.name}")


class BorderFilter:
    """
    Rejects panoramas within BORDER_M of the country's outer boundary.

    Where a border follows a road, a panorama on the neighbouring country's
    side can land a few metres inside the OSM boundary (Luhansk Oblast had
    one from a Russian road, 16 m in), so it must not count.

    Russia spans 170 degrees of longitude, so one projection would distort
    distances far from its centre. The boundary is cut into short pieces, and
    a panorama is measured only against the pieces near it, in a projection
    centred on the panorama.
    """

    PIECE_VERTICES = 64

    def __init__(self, outline):
        pieces = []

        for line in shapely.get_parts(outline.boundary):
            coords = shapely.get_coordinates(line)

            for start in range(0, len(coords) - 1, self.PIECE_VERTICES):
                pieces.append(shapely.LineString(coords[start : start + self.PIECE_VERTICES + 1]))

        self.pieces = np.array(pieces, dtype=object)
        self.tree = shapely.STRtree(self.pieces)

    def allows(self, lon, lat):
        # A box safely larger than BORDER_M in degrees, then the exact check.
        dlat = 2 * BORDER_M / 110_540
        dlon = 2 * BORDER_M / (111_320 * max(np.cos(np.radians(lat)), 0.01))
        near = self.tree.query(shapely.box(lon - dlon, lat - dlat, lon + dlon, lat + dlat))

        if len(near) == 0:
            return True

        transformer = Transformer.from_crs(
            "EPSG:4326", f"+proj=aeqd +lat_0={lat} +lon_0={lon} +units=m", always_xy=True
        )
        origin = shapely.Point(0, 0)

        for piece in self.pieces[near]:
            coords = shapely.get_coordinates(piece)
            x, y = transformer.transform(coords[:, 0], coords[:, 1])

            if shapely.LineString(np.column_stack([x, y])).distance(origin) <= BORDER_M:
                return False

        return True


class MetadataClient:
    """Street View metadata lookups, cached in a JSON lines file."""

    def __init__(self, api_key, cache_path, border_filter):
        self.api_key = api_key
        self.cache_path = cache_path
        self.border_filter = border_filter
        self.lock = threading.Lock()
        self.cache = {}
        self.calls = 0
        self.cache_hits = 0

        if cache_path.exists():
            for line in cache_path.read_text(encoding="utf-8").splitlines():
                if line:
                    entry = json.loads(line)
                    self.cache[entry["key"]] = entry

        self.file = cache_path.open("a", encoding="utf-8")

    def close(self):
        self.file.close()

    def counts(self, entry):
        """Whether a cached answer is an official panorama away from the border."""

        return entry["official"] and self.border_filter.allows(entry["lng"], entry["lat"])

    def official_panoramas(self):
        with self.lock:
            entries = list(self.cache.values())

        return [(entry["lng"], entry["lat"]) for entry in entries if self.counts(entry)]

    def border_panoramas(self):
        with self.lock:
            entries = list(self.cache.values())

        return sum(entry["official"] and not self.counts(entry) for entry in entries)

    def lookup(self, lon, lat, radius=RADIUS_M):
        # Keys without a radius are RADIUS_M lookups (older cache entries).
        key = f"{lat:.6f},{lon:.6f}" if radius == RADIUS_M else f"{lat:.6f},{lon:.6f},r{radius}"

        with self.lock:
            if key in self.cache:
                self.cache_hits += 1
                return self.cache[key]

        data = self.request(lat, lon, radius)

        entry = {
            "key": key,
            "status": data["status"],
            "official": data["status"] == "OK" and "Google" in data.get("copyright", ""),
            "lat": data.get("location", {}).get("lat"),
            "lng": data.get("location", {}).get("lng"),
            "date": data.get("date"),
        }

        with self.lock:
            self.calls += 1
            self.cache[key] = entry
            self.file.write(json.dumps(entry) + "\n")
            self.file.flush()

        return entry

    def request(self, lat, lon, radius):
        params = urllib.parse.urlencode(
            {"location": f"{lat:.6f},{lon:.6f}", "radius": radius, "source": "outdoor", "key": self.api_key}
        )

        for attempt in range(RETRIES):
            try:
                with urllib.request.urlopen(f"{METADATA_URL}?{params}", timeout=30) as response:
                    data = json.load(response)
            except (urllib.error.URLError, TimeoutError) as error:
                # The URL holds the key, so only the reason is reported.
                reason = getattr(error, "reason", error)
                print(f"  Request failed ({reason}), retrying")
                time.sleep(2**attempt)
                continue

            status = data.get("status")

            if status in ("OK", "ZERO_RESULTS", "NOT_FOUND"):
                return data

            if status == "REQUEST_DENIED":
                raise RuntimeError(f"Request denied: {data.get('error_message', '')}")

            print(f"  Status {status}, retrying")
            time.sleep(2**attempt)

        raise RuntimeError(f"No answer after {RETRIES} attempts for {lat:.6f},{lon:.6f}")


def feature_label(feature):
    properties = feature["properties"]

    return str(properties.get("name") or feature.get("id"))


def sample_indices(candidates, classes, lons, lats, geometry, seed):
    """Up to SAMPLE_SIZE candidates spread over the feature, major roads first."""

    rng = np.random.default_rng(seed)
    candidates = rng.permutation(candidates)
    candidates = candidates[np.argsort(classes[candidates], kind="stable")]

    minx, miny, maxx, maxy = geometry.bounds
    cell = max(np.sqrt((maxx - minx) * (maxy - miny) / SAMPLE_SIZE), 1e-6)

    cells = set()
    chosen = []
    rest = []

    for index in candidates:
        key = (int((lons[index] - minx) // cell), int((lats[index] - miny) // cell))

        if key in cells:
            rest.append(index)
        else:
            cells.add(key)
            chosen.append(index)

        if len(chosen) >= SAMPLE_SIZE:
            break

    chosen += rest[: SAMPLE_SIZE - len(chosen)]

    return chosen[:SAMPLE_SIZE]


def check_feature(feature, geometry, points, client, panorama_tree):
    lons, lats, classes, point_tree = points

    shapely.prepare(geometry)

    found = panorama_tree.query(geometry, predicate="contains")

    if len(found):
        return True, "cached panorama", 0, 0

    candidates = point_tree.query(geometry, predicate="contains")

    if len(candidates) == 0:
        return False, "no roads", 0, 0

    seed = zlib.crc32(feature_label(feature).encode("utf-8"))
    sample = sample_indices(candidates, classes, lons, lats, geometry, seed)

    for checked, index in enumerate(sample, start=1):
        entry = client.lookup(float(lons[index]), float(lats[index]))

        if client.counts(entry) and geometry.contains(shapely.Point(entry["lng"], entry["lat"])):
            return True, "found", checked, len(candidates)

    return False, "not found", len(sample), len(candidates)


def polygon_to_patch(polygon):
    polygon = orient(polygon, sign=1.0)

    vertices = []
    codes = []

    for ring in (polygon.exterior, *polygon.interiors):
        coordinates = list(ring.coords)

        vertices.extend(coordinates)
        codes.extend([MplPath.MOVETO] + [MplPath.LINETO] * (len(coordinates) - 2) + [MplPath.CLOSEPOLY])

    return PathPatch(MplPath(vertices, codes))


def generate_preview(geometries, results, panoramas, title, path):
    fig, ax = plt.subplots(figsize=(20, 14), dpi=150)

    patches = []
    colors = []

    for geometry, (covered, *_rest) in zip(geometries, results):
        for polygon in shapely.get_parts(geometry):
            if polygon.geom_type == "Polygon":
                patches.append(polygon_to_patch(polygon))
                colors.append("#4caf50" if covered else "#d0d0d0")

    ax.add_collection(
        PatchCollection(
            patches,
            facecolors=colors,
            edgecolors="#333333",
            linewidths=0.3 if len(geometries) < 500 else 0.1,
        )
    )

    if len(panoramas):
        ax.scatter(panoramas[:, 0], panoramas[:, 1], s=0.5, color="#1565c0", zorder=3, linewidths=0)

    ax.autoscale()
    mean_lat = np.mean([geometry.centroid.y for geometry in geometries])
    ax.set_aspect(1 / np.cos(np.radians(mean_lat)))
    ax.axis("off")

    covered = sum(result[0] for result in results)
    ax.set_title(
        f"{title}\n{covered:,} of {len(results):,} with coverage (green) | "
        f"blue: official panoramas found",
        fontsize=16,
    )

    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def write_geojson(path, collection):
    path.write_text(
        json.dumps(collection, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
        encoding="utf-8",
    )


def check_layer(path, points, client, output_dir):
    collection = json.loads(path.read_text(encoding="utf-8"))
    features = collection["features"]
    geometries = [shape(feature["geometry"]) for feature in features]

    panoramas = np.array(client.official_panoramas()).reshape(-1, 2)
    panorama_tree = shapely.STRtree(shapely.points(panoramas) if len(panoramas) else [])

    calls_before = client.calls
    started = time.perf_counter()

    with ThreadPoolExecutor(WORKERS) as executor:
        results = list(
            executor.map(
                lambda pair: check_feature(pair[0], pair[1], points, client, panorama_tree),
                zip(features, geometries),
            )
        )

    covered = sum(result[0] for result in results)
    all_covered = covered == len(features)

    for feature, (has_coverage, *_rest) in zip(features, results):
        if all_covered:
            feature["properties"].pop(PROPERTY, None)
        else:
            feature["properties"][PROPERTY] = has_coverage

    write_geojson(path, collection)

    with (output_dir / "results" / f"{path.stem}.csv").open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["feature", PROPERTY, "reason", "points_checked", "road_points"])

        for feature, (has_coverage, reason, checked, road_points) in zip(features, results):
            writer.writerow([feature_label(feature), has_coverage, reason, checked, road_points])

    all_panoramas = np.array(client.official_panoramas()).reshape(-1, 2)
    generate_preview(
        geometries, results, all_panoramas, path.stem, output_dir / "previews" / f"{path.stem}.png"
    )

    reasons = {}

    for _covered, reason, *_rest in results:
        reasons[reason] = reasons.get(reason, 0) + 1

    print(f"\n{path.name}: {covered:,} of {len(features):,} with coverage")
    print(f"  {', '.join(f'{reason}: {count:,}' for reason, count in sorted(reasons.items()))}")
    print(f"  API calls: {client.calls - calls_before:,} in {time.perf_counter() - started:,.1f} s")

    if all_covered:
        print(f"  All features covered: '{PROPERTY}' left out (toggle hidden)")
    else:
        missing = [feature_label(feature) for feature, result in zip(features, results) if not result[0]]
        shown = ", ".join(missing[:40])
        more = f" ... and {len(missing) - 40:,} more (see results CSV)" if len(missing) > 40 else ""
        print(f"  Without coverage: {shown}{more}")

    return covered, len(features)


def load_outline():
    features = json.loads(OUTLINE_PATH.read_text(encoding="utf-8"))["features"]

    return shapely.union_all([shape(feature["geometry"]) for feature in features])


def load_road_points():
    data = np.load(POINTS_PATH)
    lons, lats, classes = data["lon"], data["lat"], data["cls"]

    return lons, lats, classes, shapely.STRtree(shapely.points(lons, lats))


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    (OUTPUT_DIR / "results").mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / "previews").mkdir(parents=True, exist_ok=True)

    print_heading("RUSSIA GEOGUESSR COVERAGE")

    found = {path.stem for path in GEOJSON_DIR.glob("*.geojson")}

    if found != set(LAYERS):
        raise ValueError(
            f"GeoJSONs do not match LAYERS. Not listed: {sorted(found - set(LAYERS))}, "
            f"missing: {sorted(set(LAYERS) - found)}"
        )

    points = load_road_points()
    print(f"Road points: {len(points[0]):,}")
    print(f"Layers: {', '.join(LAYERS)}")

    client = MetadataClient(read_api_key(), CACHE_PATH, BorderFilter(load_outline()))
    print(f"Cached lookups: {len(client.cache):,}")

    started = time.perf_counter()

    try:
        print_heading("CHECKING")

        summary = [
            (layer, *check_layer(GEOJSON_DIR / f"{layer}.geojson", points, client, OUTPUT_DIR))
            for layer in LAYERS
        ]
    finally:
        client.close()

    print_heading("PROCESSING SUMMARY")

    for name, covered, total in summary:
        print(f"  {name:28} {covered:>6,} of {total:>6,} with coverage")

    print(f"API calls: {client.calls:,} (cache hits: {client.cache_hits:,})")
    print(f"Official panoramas known: {len(client.official_panoramas()):,}")
    print(f"Ignored within {BORDER_M} m of the country border: {client.border_panoramas():,}")
    print(f"Time: {time.perf_counter() - started:,.1f} s")


if __name__ == "__main__":
    main()
