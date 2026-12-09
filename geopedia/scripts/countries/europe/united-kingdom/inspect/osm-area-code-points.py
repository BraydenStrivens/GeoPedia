"""
Inspect the geographic reliability of UK OSM telephone observations.

Evaluates repeated telephone numbers, neighborhood agreement,
same-code clustering, potential filtering thresholds, and
the locations of rare area code observations.

Does not modify the original intermediate GeoJSON files.

Inputs:
    data/intermediate/countries/united-kingdom/area-codes/
        osm-phone-points.geojson
        osm-settlements.geojson

Outputs:
    data/intermediate/countries/united-kingdom/area-codes/
        osm-spatial-inspection-report.txt

Usage:
    python scripts/countries/europe/united-kingdom/inspect/osm-area-code-points.py
"""

from collections import Counter, defaultdict
from pathlib import Path
import json
import time

import numpy as np
from pyproj import Transformer
from scipy.spatial import cKDTree


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = (
    ROOT
    / "data/intermediate/countries/united-kingdom"
    / "area-codes"
)

PHONE_PATH = DATA_DIR / "osm-phone-points.geojson"

SETTLEMENT_PATH = DATA_DIR / "osm-settlements.geojson"

REPORT_PATH = DATA_DIR / "osm-spatial-inspection-report.txt"

DISPERSION_THRESHOLDS_KM = (
    1, 5, 10, 25, 50, 100
)

BASELINE_MAX_SPREAD_KM = 50

NEIGHBOR_COUNTS = (5, 10, 20)

AGREEMENT_THRESHOLDS = (
    0.2, 0.4, 0.6, 0.8, 1.0
)

DISTANCE_THRESHOLDS_KM = (
    0.1, 0.5, 1, 2, 5, 10, 25, 50
)

RARE_CODE_THRESHOLD = 10

SETTLEMENT_TYPES = {
    "city",
    "town",
    "village",
    "hamlet",
    "suburb",
}

TRANSFORMER = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:3035",
    always_xy=True,
)


def read_features(path):
    """Read a GeoJSON FeatureCollection."""

    with path.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if data.get("type") != "FeatureCollection":
        raise ValueError(
            f"Expected FeatureCollection: {path}"
        )

    return data["features"]


def project_coordinates(features):
    """Project point coordinates into metres."""

    coordinates = np.asarray(
        [
            feature["geometry"]["coordinates"]
            for feature in features
        ],
        dtype=np.float64,
    )

    if not np.isfinite(coordinates).all():
        raise ValueError("Non-finite coordinates found")

    x, y = TRANSFORMER.transform(
        coordinates[:, 0],
        coordinates[:, 1],
    )

    projected = np.column_stack((x, y))

    if not np.isfinite(projected).all():
        raise ValueError(
            "Non-finite projected coordinates found"
        )

    return projected


def write_heading(file, heading):
    """Write a report section heading."""

    print("\n" + "=" * 75, file=file)
    print(heading, file=file)
    print("=" * 75, file=file)


def write_percentiles(file, title, values):
    """Report the distribution of finite numeric values."""

    values = np.asarray(values)

    finite = values[np.isfinite(values)]

    print(f"\n{title}", file=file)

    print(
        f"  Finite values: {len(finite):,}",
        file=file,
    )

    print(
        f"  Infinite values: "
        f"{len(values) - len(finite):,}",
        file=file,
    )

    if not len(finite):
        return

    for percentile in (
        0, 10, 25, 50, 75, 90, 95, 99, 100
    ):
        value = np.percentile(
            finite,
            percentile,
        )

        print(
            f"  P{percentile:03d}: {value:.4f}",
            file=file,
        )


def group_phone_numbers(features):
    """Group observations by normalized telephone number."""

    groups = defaultdict(list)

    for index, feature in enumerate(features):
        properties = feature["properties"]

        number = properties["phone"]

        groups[number].append(index)

    return groups


def inspect_duplicates(
    file,
    features,
    coordinates,
    groups,
):
    """
    Inspect repeated numbers and select baseline observations.

    Dispersion is measured using the diagonal of the
    projected bounding box.

    Numbers exceeding the baseline dispersion threshold
    are excluded from subsequent neighborhood analysis.

    Other repeated numbers are represented by the actual
    observation closest to their mean location.
    """

    write_heading(
        file,
        "REPEATED TELEPHONE NUMBER ANALYSIS",
    )

    repeated = {
        number: indices
        for number, indices in groups.items()
        if len(indices) > 1
    }

    print(
        f"Unique numbers: {len(groups):,}",
        file=file,
    )

    print(
        f"Repeated numbers: {len(repeated):,}",
        file=file,
    )

    spreads = {}

    for number, indices in repeated.items():
        points = coordinates[indices]

        extent = (
            points.max(axis=0)
            - points.min(axis=0)
        )

        spreads[number] = (
            np.linalg.norm(extent) / 1000
        )

    print(
        "\nCumulative dispersion thresholds:",
        file=file,
    )

    for threshold in DISPERSION_THRESHOLDS_KM:
        affected = [
            number
            for number, spread in spreads.items()
            if spread > threshold
        ]

        observations = sum(
            len(groups[number])
            for number in affected
        )

        print(
            f"  > {threshold:3d} km: "
            f"{len(affected):,} numbers, "
            f"{observations:,} observations",
            file=file,
        )

    write_percentiles(
        file,
        "Repeated number dispersion (km)",
        list(spreads.values()),
    )

    selected = []

    excluded_counts = Counter()

    consolidated_counts = Counter()

    excluded_numbers = 0

    for number, indices in groups.items():
        codes = {
            features[index]["properties"]["area_code"]
            for index in indices
        }

        if len(codes) != 1:
            raise ValueError(
                "A telephone number has multiple area codes"
            )

        code = next(iter(codes))

        if (
            spreads.get(number, 0)
            > BASELINE_MAX_SPREAD_KM
        ):
            excluded_numbers += 1

            excluded_counts[code] += len(indices)

            continue

        if len(indices) == 1:
            selected.append(indices[0])

            continue

        points = coordinates[indices]

        center = points.mean(axis=0)

        distances = np.linalg.norm(
            points - center,
            axis=1,
        )

        representative = indices[
            int(np.argmin(distances))
        ]

        selected.append(representative)

        consolidated_counts[code] += (
            len(indices) - 1
        )

    selected = np.asarray(
        sorted(selected),
        dtype=np.int64,
    )

    print(
        "\nExperimental baseline:",
        file=file,
    )

    print(
        f"  Maximum repeated-number spread: "
        f"{BASELINE_MAX_SPREAD_KM} km",
        file=file,
    )

    print(
        f"  Dispersed numbers excluded: "
        f"{excluded_numbers:,}",
        file=file,
    )

    print(
        f"  Dispersed observations excluded: "
        f"{sum(excluded_counts.values()):,}",
        file=file,
    )

    print(
        f"  Duplicate observations consolidated: "
        f"{sum(consolidated_counts.values()):,}",
        file=file,
    )

    print(
        f"  Baseline observations: {len(selected):,}",
        file=file,
    )

    return selected


def calculate_neighborhoods(coordinates, codes):
    """Calculate agreement among independent numbers."""

    tree = cKDTree(coordinates)

    max_neighbors = max(NEIGHBOR_COUNTS)

    if len(coordinates) <= max_neighbors:
        raise ValueError(
            "Insufficient observations for neighborhood analysis"
        )

    distances, indices = tree.query(
        coordinates,
        k=max_neighbors + 1,
        workers=-1,
    )

    # Explicitly remove the queried observation.
    # Do not assume it is always the first result,
    # because multiple numbers may share coordinates.
    own_indices = np.arange(len(coordinates))

    neighbor_indices = np.empty(
        (len(coordinates), max_neighbors),
        dtype=np.int64,
    )

    neighbor_distances = np.empty(
        (len(coordinates), max_neighbors),
        dtype=np.float64,
    )

    for index in own_indices:
        mask = indices[index] != index

        neighbor_indices[index] = (
            indices[index][mask][:max_neighbors]
        )

        neighbor_distances[index] = (
            distances[index][mask][:max_neighbors]
        )

    same_code = (
        codes[neighbor_indices]
        == codes[:, None]
    )

    agreements = {}

    for count in NEIGHBOR_COUNTS:
        agreements[count] = (
            same_code[:, :count].mean(axis=1)
        )

    return (
        neighbor_indices,
        neighbor_distances,
        agreements,
    )


def inspect_neighborhoods(
    file,
    agreements,
    neighbor_distances,
):
    """Report neighborhood agreement distributions."""

    write_heading(
        file,
        "NEIGHBORHOOD AGREEMENT",
    )

    for count in NEIGHBOR_COUNTS:
        values = agreements[count]

        print(
            f"\nNearest {count} independent numbers:",
            file=file,
        )

        for threshold in AGREEMENT_THRESHOLDS:
            retained = np.count_nonzero(
                values >= threshold
            )

            print(
                f"  Agreement >= {threshold:.0%}: "
                f"{retained:,} "
                f"({retained / len(values):.2%})",
                file=file,
            )

        zero_count = np.count_nonzero(
            values == 0
        )

        print(
            f"  Zero agreement: {zero_count:,} "
            f"({zero_count / len(values):.2%})",
            file=file,
        )

        write_percentiles(
            file,
            f"Distance to neighbor {count} (km)",
            neighbor_distances[:, count - 1] / 1000,
        )


def calculate_same_code_distances(
    coordinates,
    codes,
):
    """Find the nearest independent same-code observation."""

    distances = np.full(
        len(coordinates),
        np.inf,
    )

    groups = defaultdict(list)

    for index, code in enumerate(codes):
        groups[code].append(index)

    for code, indices in groups.items():
        if len(indices) < 2:
            continue

        points = coordinates[indices]

        tree = cKDTree(points)

        local_distances, _ = tree.query(
            points,
            k=2,
            workers=-1,
        )

        distances[indices] = (
            local_distances[:, 1]
        )

    return distances


def calculate_other_code_distances(
    coordinates,
    codes,
    neighbor_indices,
    neighbor_distances,
):
    """Find the nearest observation with a different code."""

    different = (
        codes[neighbor_indices]
        != codes[:, None]
    )

    distances = np.min(
        np.where(
            different,
            neighbor_distances,
            np.inf,
        ),
        axis=1,
    )

    # If all nearby observations share the same code,
    # search a tree containing only competing codes.
    unresolved = np.flatnonzero(
        ~np.isfinite(distances)
    )

    for code in np.unique(codes[unresolved]):
        target_indices = unresolved[
            codes[unresolved] == code
        ]

        competing_points = coordinates[
            codes != code
        ]

        if not len(competing_points):
            continue

        tree = cKDTree(competing_points)

        result, _ = tree.query(
            coordinates[target_indices],
            k=1,
            workers=-1,
        )

        distances[target_indices] = result

    return distances


def inspect_distances(
    file,
    same_distances,
    other_distances,
):
    """Inspect same-code and competing-code distances."""

    write_heading(
        file,
        "SAME-CODE AND COMPETING-CODE DISTANCES",
    )

    write_percentiles(
        file,
        "Nearest same-code observation (km)",
        same_distances / 1000,
    )

    write_percentiles(
        file,
        "Nearest different-code observation (km)",
        other_distances / 1000,
    )

    print(
        "\nSame-code distance thresholds:",
        file=file,
    )

    for threshold in DISTANCE_THRESHOLDS_KM:
        count = np.count_nonzero(
            same_distances <= threshold * 1000
        )

        print(
            f"  Within {threshold:5g} km: "
            f"{count:,} "
            f"({count / len(same_distances):.2%})",
            file=file,
        )

    print(
        "\nRelative proximity:",
        file=file,
    )

    for ratio in (1, 2, 5, 10):
        count = np.count_nonzero(
            same_distances
            > other_distances * ratio
        )

        print(
            f"  Same-code distance > "
            f"{ratio}x competing-code distance: "
            f"{count:,}",
            file=file,
        )


def inspect_filter_configurations(
    file,
    codes,
    agreements,
    same_distances,
    other_distances,
):
    """
    Evaluate potential filters without removing observations.

    All configurations operate independently on the same
    baseline observations.
    """

    write_heading(
        file,
        "EXPERIMENTAL FILTER CONFIGURATIONS",
    )

    baseline_counts = Counter(codes)

    configurations = {}

    for count in NEIGHBOR_COUNTS:
        for threshold in (0.4, 0.6, 0.8):
            name = (
                f"K{count} agreement >= "
                f"{threshold:.0%}"
            )

            configurations[name] = (
                agreements[count] >= threshold
            )

    # Combined rules preserve observations with nearby
    # independent same-code support.
    for support_km in (0.5, 1, 2, 5):
        name = (
            "K10 agreement >= 60% OR "
            f"same-code distance <= {support_km:g} km"
        )

        configurations[name] = (
            (agreements[10] >= 0.6)
            | (same_distances <= support_km * 1000)
        )

    # Relative-distance rules adapt to local data density.
    for ratio in (1, 2, 5):
        name = (
            "K10 agreement >= 60% OR "
            f"same-code distance <= {ratio}x "
            "competing-code distance"
        )

        configurations[name] = (
            (agreements[10] >= 0.6)
            | (
                np.isfinite(same_distances)
                & (
                    same_distances
                    <= other_distances * ratio
                )
            )
        )

    # Combine absolute and relative support.
    configurations[
        "Combined conservative filter"
    ] = (
        (agreements[10] >= 0.4)
        | (same_distances <= 1000)
        | (
            np.isfinite(same_distances)
            & (
                same_distances
                <= other_distances * 2
            )
            & (same_distances <= 10_000)
        )
    )

    results = {}

    for name, mask in configurations.items():
        retained_counts = Counter(codes[mask])

        results[name] = retained_counts

        lost_codes = sorted(
            set(baseline_counts)
            - set(retained_counts)
        )

        retained = int(mask.sum())

        removed = len(codes) - retained

        heavily_reduced = [
            code
            for code, count in baseline_counts.items()
            if retained_counts[code] < count * 0.5
        ]

        print(f"\n{name}", file=file)

        print(
            f"  Retained: {retained:,} "
            f"({retained / len(codes):.2%})",
            file=file,
        )

        print(
            f"  Removed: {removed:,}",
            file=file,
        )

        print(
            f"  Retained codes: "
            f"{len(retained_counts):,}",
            file=file,
        )

        print(
            f"  Lost codes: {len(lost_codes):,}",
            file=file,
        )

        print(
            f"  Codes losing over 50% of observations: "
            f"{len(heavily_reduced):,}",
            file=file,
        )

        if lost_codes:
            print(
                "  Lost: " + ", ".join(lost_codes),
                file=file,
            )

    return results


def inspect_rare_codes(
    file,
    features,
    coordinates,
    codes,
    agreements,
    same_distances,
    other_distances,
    settlement_features,
    settlement_coordinates,
    raw_unique_counts,
):
    """Report individual observations for sparse codes."""

    write_heading(
        file,
        "RARE AREA CODE OBSERVATIONS",
    )

    settlement_tree = cKDTree(
        settlement_coordinates
    )

    baseline_counts = Counter(codes)

    rare_codes = sorted(
        (
            code
            for code in raw_unique_counts
            if (
                raw_unique_counts[code]
                < RARE_CODE_THRESHOLD
                or baseline_counts[code]
                < RARE_CODE_THRESHOLD
            )
        ),
        key=lambda code: (
            baseline_counts[code],
            code,
        ),
    )

    print(
        f"Rare codes: {len(rare_codes):,}",
        file=file,
    )

    for code in rare_codes:
        indices = np.flatnonzero(
            codes == code
        )

        print(
            f"\n{code}: "
            f"{raw_unique_counts[code]} raw unique numbers, "
            f"{len(indices)} baseline observations",
            file=file,
        )

        if not len(indices):
            print(
                "  No baseline observations remain.",
                file=file,
            )

            continue

        distances, settlement_indices = (
            settlement_tree.query(
                coordinates[indices],
                k=1,
            )
        )

        for position, index in enumerate(indices):
            feature = features[index]

            properties = feature["properties"]

            lon, lat = (
                feature["geometry"]["coordinates"]
            )

            settlement = settlement_features[
                settlement_indices[position]
            ]["properties"]

            name = properties.get(
                "name",
                "(unnamed establishment)",
            )

            print(
                f"  {name}",
                file=file,
            )

            print(
                f"    Coordinates: "
                f"{lon:.6f}, {lat:.6f}",
                file=file,
            )

            print(
                f"    Nearest settlement: "
                f"{settlement['name']} "
                f"({settlement['place']}), "
                f"{distances[position] / 1000:.3f} km",
                file=file,
            )

            print(
                f"    Agreement: "
                f"K5={agreements[5][index]:.0%}, "
                f"K10={agreements[10][index]:.0%}, "
                f"K20={agreements[20][index]:.0%}",
                file=file,
            )

            print(
                f"    Nearest same code: "
                f"{same_distances[index] / 1000:.3f} km",
                file=file,
            )

            print(
                f"    Nearest different code: "
                f"{other_distances[index] / 1000:.3f} km",
                file=file,
            )


def write_code_retention(
    file,
    raw_counts,
    raw_unique_counts,
    baseline_counts,
    filter_results,
):
    """Report per-code retention for every configuration."""

    write_heading(
        file,
        "PER-CODE FILTER RETENTION",
    )

    configuration_names = list(filter_results)

    print(
        "\nConfiguration identifiers:",
        file=file,
    )

    for index, name in enumerate(
        configuration_names,
        start=1,
    ):
        print(
            f"  F{index:02d}: {name}",
            file=file,
        )

    columns = [
        "Code",
        "Raw",
        "Unique",
        "Baseline",
    ]

    columns.extend(
        f"F{index:02d}"
        for index in range(
            1,
            len(configuration_names) + 1,
        )
    )

    print(
        "\n" + "\t".join(columns),
        file=file,
    )

    for code in sorted(raw_counts):
        values = [
            code,
            str(raw_counts[code]),
            str(raw_unique_counts[code]),
            str(baseline_counts[code]),
        ]

        values.extend(
            str(filter_results[name][code])
            for name in configuration_names
        )

        print(
            "\t".join(values),
            file=file,
        )


def main():
    start_time = time.perf_counter()

    print("UNITED KINGDOM OSM SPATIAL INSPECTION")

    print("\nLoading telephone observations...")

    raw_features = read_features(PHONE_PATH)

    raw_coordinates = project_coordinates(
        raw_features
    )

    raw_counts = Counter(
        feature["properties"]["area_code"]
        for feature in raw_features
    )

    groups = group_phone_numbers(raw_features)

    raw_unique_counts = Counter(
        raw_features[indices[0]]["properties"]["area_code"]
        for indices in groups.values()
    )

    print(
        f"  Observations: {len(raw_features):,}"
    )

    print(
        f"  Unique numbers: {len(groups):,}"
    )

    print(
        f"  Area codes: {len(raw_counts):,}"
    )

    print("\nLoading settlement observations...")

    settlement_features = [
        feature
        for feature in read_features(SETTLEMENT_PATH)
        if (
            feature["properties"]["place"]
            in SETTLEMENT_TYPES
        )
    ]

    settlement_coordinates = project_coordinates(
        settlement_features
    )

    print(
        f"  Named settlements retained: "
        f"{len(settlement_features):,}"
    )

    with REPORT_PATH.open(
        "w",
        encoding="utf-8",
    ) as file:

        print(
            "UNITED KINGDOM OSM SPATIAL INSPECTION",
            file=file,
        )

        print(
            f"Raw observations: {len(raw_features):,}",
            file=file,
        )

        print(
            f"Raw unique numbers: {len(groups):,}",
            file=file,
        )

        print(
            f"Raw area codes: {len(raw_counts):,}",
            file=file,
        )

        print("\nInspecting repeated numbers...")

        selected = inspect_duplicates(
            file,
            raw_features,
            raw_coordinates,
            groups,
        )

        features = [
            raw_features[index]
            for index in selected
        ]

        coordinates = raw_coordinates[selected]

        codes = np.asarray([
            feature["properties"]["area_code"]
            for feature in features
        ])

        baseline_counts = Counter(codes)

        lost_codes = sorted(
            set(raw_counts) - set(baseline_counts)
        )

        print(
            f"  Baseline observations: "
            f"{len(features):,}"
        )

        print(
            f"  Baseline area codes: "
            f"{len(baseline_counts):,}"
        )

        print(
            f"  Codes lost during duplicate analysis: "
            f"{lost_codes or 'None'}"
        )

        print(
            f"\nBaseline area codes: "
            f"{len(baseline_counts):,}",
            file=file,
        )

        print(
            f"Codes lost during duplicate analysis: "
            f"{lost_codes or 'None'}",
            file=file,
        )

        print("\nCalculating neighborhood agreement...")

        (
            neighbor_indices,
            neighbor_distances,
            agreements,
        ) = calculate_neighborhoods(
            coordinates,
            codes,
        )

        inspect_neighborhoods(
            file,
            agreements,
            neighbor_distances,
        )

        print("\nCalculating same-code distances...")

        same_distances = (
            calculate_same_code_distances(
                coordinates,
                codes,
            )
        )

        print("\nCalculating competing-code distances...")

        other_distances = (
            calculate_other_code_distances(
                coordinates,
                codes,
                neighbor_indices,
                neighbor_distances,
            )
        )

        inspect_distances(
            file,
            same_distances,
            other_distances,
        )

        print("\nEvaluating filtering configurations...")

        filter_results = (
            inspect_filter_configurations(
                file,
                codes,
                agreements,
                same_distances,
                other_distances,
            )
        )

        print("\nInspecting rare area codes...")

        inspect_rare_codes(
            file,
            features,
            coordinates,
            codes,
            agreements,
            same_distances,
            other_distances,
            settlement_features,
            settlement_coordinates,
            raw_unique_counts,
        )

        print("\nWriting per-code retention statistics...")

        write_code_retention(
            file,
            raw_counts,
            raw_unique_counts,
            baseline_counts,
            filter_results,
        )

        elapsed = time.perf_counter() - start_time

        print(
            f"\nProcessing time: {elapsed:.2f} seconds",
            file=file,
        )

    print("\n" + "=" * 65)

    print("SPATIAL INSPECTION COMPLETE")

    print("=" * 65)

    print(
        f"  Raw observations: {len(raw_features):,}"
    )

    print(
        f"  Baseline observations: {len(features):,}"
    )

    print(
        f"  Baseline area codes: {len(baseline_counts):,}"
    )

    print(
        f"  Filter configurations: {len(filter_results):,}"
    )

    print(
        f"  Processing time: {elapsed:.2f} seconds"
    )

    print("\nReport:")

    print(f"  {REPORT_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()