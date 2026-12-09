"""
Inspect filtered UK telephone observations against national
boundaries and identify preliminary city area codes.

Inputs:
    data/intermediate/countries/united-kingdom/area-codes/
        filtered-phone-points.geojson
        osm-settlements.geojson

    data/raw/countries/united-kingdom/geoportal/
        Countries_December_2025_Boundaries_UK_BUC_-918771479078180128.geojson

Outputs:
    Console inspection results.

Does not modify any input files.

Usage:
    python scripts/countries/europe/united-kingdom/inspect/area-code-boundaries.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import json

import numpy as np
import shapely

from pyproj import Transformer
from scipy.spatial import cKDTree
from shapely.geometry import shape
from shapely.ops import transform


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = (
    ROOT
    / "data/intermediate/countries/united-kingdom"
    / "area-codes"
)

BOUNDARY_PATH = (
    ROOT
    / "data/raw/countries/united-kingdom/geoportal"
    / "Countries_December_2025_Boundaries_UK_BUC_-918771479078180128.geojson"
)

PHONE_PATH = DATA_DIR / "filtered-phone-points.geojson"

SETTLEMENT_PATH = DATA_DIR / "osm-settlements.geojson"

TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
)


def read_features(path):
    """Read a GeoJSON FeatureCollection."""

    with path.open("r", encoding="utf-8") as file:
        return json.load(file)["features"]


def project_points(features):
    """Project GeoJSON point coordinates into metres."""

    coordinates = np.asarray([
        feature["geometry"]["coordinates"]
        for feature in features
    ])

    x, y = TRANSFORMER.transform(
        coordinates[:, 0],
        coordinates[:, 1],
    )

    return np.column_stack((x, y))


def load_boundaries():
    """Load and project constituent country boundaries."""

    countries = {}

    for feature in read_features(BOUNDARY_PATH):
        name = feature["properties"]["CTRY25NM"]

        geometry = shapely.make_valid(
            shape(feature["geometry"])
        )

        projected = transform(
            TRANSFORMER.transform,
            geometry,
        )

        countries[name] = shapely.make_valid(
            projected
        )

    return countries


def inspect_containment(
    features,
    coordinates,
    countries,
):
    """Inspect national and constituent country containment."""

    print("\nBOUNDARY CONTAINMENT")
    print("=" * 65)

    boundary = shapely.union_all(
        list(countries.values())
    )

    shapely.prepare(boundary)

    points = shapely.points(coordinates)

    inside = shapely.covers(
        boundary,
        points,
    )

    outside_indices = np.flatnonzero(~inside)

    print(f"Total observations: {len(features):,}")

    print(
        f"Inside UK boundary: "
        f"{np.count_nonzero(inside):,}"
    )

    print(
        f"Outside UK boundary: "
        f"{len(outside_indices):,}"
    )

    print("\nConstituent country counts:")

    for name, geometry in countries.items():
        shapely.prepare(geometry)

        mask = shapely.covers(
            geometry,
            points,
        )

        codes = {
            features[index]["properties"]["area_code"]
            for index in np.flatnonzero(mask)
        }

        print(
            f"  {name}: "
            f"{np.count_nonzero(mask):,} observations, "
            f"{len(codes):,} codes"
        )

    if len(outside_indices):
        distances = shapely.distance(
            points[outside_indices],
            boundary,
        )

        print("\nOutside-boundary distance distribution:")

        for threshold in (
            10, 50, 100, 250, 500,
            1000, 5000, 10000
        ):
            count = np.count_nonzero(
                distances <= threshold
            )

            print(
                f"  Within {threshold:>6,} m: "
                f"{count:,}"
            )

        print(
            f"  Maximum distance: "
            f"{distances.max() / 1000:.3f} km"
        )

        print("\n30 most distant observations:")

        order = np.argsort(distances)[::-1][:30]

        for position in order:
            index = outside_indices[position]

            feature = features[index]

            props = feature["properties"]

            lon, lat = feature["geometry"]["coordinates"]

            print(
                f"  {props['area_code']} | "
                f"{props.get('name', '(unnamed)')} | "
                f"{lon:.6f}, {lat:.6f} | "
                f"{distances[position] / 1000:.3f} km"
            )

    all_codes = {
        feature["properties"]["area_code"]
        for feature in features
    }

    inside_counts = Counter(
        features[index]["properties"]["area_code"]
        for index in np.flatnonzero(inside)
    )

    lost_codes = sorted(
        all_codes - set(inside_counts)
    )

    print(
        f"\nCodes lost if outside points are removed: "
        f"{lost_codes or 'None'}"
    )

    print("\nCodes with fewer than 10 inside observations:")

    for code in sorted(
        all_codes,
        key=lambda code: (
            inside_counts[code],
            code,
        ),
    ):
        if inside_counts[code] < 10:
            print(
                f"  {code}: {inside_counts[code]}"
            )

    return inside, boundary


def inspect_duplicate_coordinates(
    features,
    coordinates,
):
    """Count unique projected Voronoi seed locations."""

    print("\nVORONOI SEED LOCATIONS")
    print("=" * 65)

    unique_coordinates = np.unique(
        coordinates,
        axis=0,
    )

    print(
        f"Telephone observations: {len(features):,}"
    )

    print(
        f"Unique seed coordinates: "
        f"{len(unique_coordinates):,}"
    )

    print(
        f"Redundant seed coordinates: "
        f"{len(features) - len(unique_coordinates):,}"
    )


def inspect_city_codes(
    phone_features,
    phone_coordinates,
    inside,
    boundary,
):
    """Identify preliminary area codes for OSM cities."""

    print("\nCITY AREA CODE CLASSIFICATION")
    print("=" * 65)

    cities = [
        feature
        for feature in read_features(SETTLEMENT_PATH)
        if feature["properties"]["place"] == "city"
    ]

    city_coordinates = project_points(cities)

    valid_indices = np.flatnonzero(inside)

    tree = cKDTree(
        phone_coordinates[valid_indices]
    )

    city_points = shapely.points(
        city_coordinates
    )

    city_inside = shapely.covers(
        boundary,
        city_points,
    )

    codes = np.asarray([
        phone_features[index]["properties"]["area_code"]
        for index in valid_indices
    ])

    distances, indices = tree.query(
        city_coordinates,
        k=10,
        workers=-1,
    )

    cities_by_code = defaultdict(set)

    review_count = 0

    results = []

    for index, city in enumerate(cities):
        props = city["properties"]

        name = props.get("name:en") or props["name"]

        nearest_code = codes[indices[index, 0]]

        nearest_distance = distances[index, 0]

        nearby_codes = codes[indices[index]]

        agreement = np.mean(
            nearby_codes == nearest_code
        )

        flags = []

        if not city_inside[index]:
            flags.append("outside boundary")

        if agreement < 0.6:
            flags.append("low agreement")

        if nearest_distance > 2000:
            flags.append("distant observation")

        if flags:
            review_count += 1

        if city_inside[index]:
            cities_by_code[nearest_code].add(name)

        results.append((
            name,
            nearest_code,
            nearest_distance,
            agreement,
            flags,
        ))

    for name, code, distance, agreement, flags in sorted(
        results,
        key=lambda result: result[0].casefold(),
    ):
        flag_text = (
            " | REVIEW: " + ", ".join(flags)
            if flags
            else ""
        )

        print(
            f"  {name:30} "
            f"{code:7} | "
            f"{distance / 1000:7.3f} km | "
            f"Agreement: {agreement:>4.0%}"
            f"{flag_text}"
        )

    print("\nPRELIMINARY CITY AREA CODES")
    print("=" * 65)

    for code, names in sorted(
        cities_by_code.items()
    ):
        print(
            f"  {code}: "
            + ", ".join(sorted(names))
        )

    print(f"\nOSM city observations: {len(cities):,}")

    print(
        f"City observations inside UK: "
        f"{np.count_nonzero(city_inside):,}"
    )

    print(
        f"Unique city area codes: "
        f"{len(cities_by_code):,}"
    )

    print(
        f"City observations requiring review: "
        f"{review_count:,}"
    )


def main():
    print("UNITED KINGDOM AREA CODE BOUNDARY INSPECTION")

    print("\nLoading constituent country boundaries...")

    countries = load_boundaries()

    print(
        f"  Constituent countries: {len(countries)}"
    )

    print("\nLoading filtered telephone observations...")

    features = read_features(PHONE_PATH)

    coordinates = project_points(features)

    inside, boundary = inspect_containment(
        features,
        coordinates,
        countries,
    )

    inspect_duplicate_coordinates(
        features,
        coordinates,
    )

    inspect_city_codes(
        features,
        coordinates,
        inside,
        boundary,
    )

    print("\nINSPECTION COMPLETE")


if __name__ == "__main__":
    main()