"""
Filter UK OSM telephone observations using spatial agreement.

Reuses the spatial inspection functions to ensure consistent
duplicate handling, coordinate projection, neighborhood
agreement, and same-code distance calculations.

Inputs:
    data/intermediate/countries/united-kingdom/area-codes/
        osm-phone-points.geojson

Outputs:
    data/intermediate/countries/united-kingdom/area-codes/
        filtered-phone-points.geojson
        rejected-phone-points.geojson
        osm-filtering-report.txt

Usage:
    python scripts/countries/europe/united-kingdom/process/filter-osm-area-code-points.py
"""

from collections import Counter
from pathlib import Path
import importlib.util
import json
import time

import numpy as np


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = (
    ROOT
    / "data/intermediate/countries/united-kingdom"
    / "area-codes"
)

INSPECTION_PATH = (
    Path(__file__).resolve().parents[1]
    / "inspect"
    / "osm-area-code-points.py"
)

INPUT_PATH = DATA_DIR / "osm-phone-points.geojson"

FILTERED_PATH = DATA_DIR / "filtered-phone-points.geojson"

REJECTED_PATH = DATA_DIR / "rejected-phone-points.geojson"

REPORT_PATH = DATA_DIR / "osm-filtering-report.txt"

MAX_DUPLICATE_SPREAD_KM = 50

NEIGHBOR_COUNT = 10

MIN_AGREEMENT = 0.6

MAX_DISTANCE_RATIO = 5

EXPECTED_RAW_CODES = 607

# Provisionally preserve the single Abington observation.
# Match its location as well as its code so that future
# observations are not automatically exempt from filtering.
MANUAL_EXCEPTIONS = {
    "01864": {
        "longitude": -3.694279,
        "latitude": 55.506640,
        "tolerance": 0.000001,
        "reason": "Provisional Abington observation",
    },
}


def load_inspection_module():
    """Load reusable spatial inspection functions."""

    spec = importlib.util.spec_from_file_location(
        "osm_spatial_inspection",
        INSPECTION_PATH,
    )

    if spec is None or spec.loader is None:
        raise RuntimeError(
            "Could not load spatial inspection module"
        )

    module = importlib.util.module_from_spec(spec)

    spec.loader.exec_module(module)

    module.BASELINE_MAX_SPREAD_KM = (
        MAX_DUPLICATE_SPREAD_KM
    )

    return module


def finite_or_none(value):
    """Convert a numeric value into a JSON-safe value."""

    if not np.isfinite(value):
        return None

    return float(value)


def distance_km(value):
    """Convert a distance in metres into kilometres."""

    if not np.isfinite(value):
        return None

    return round(float(value) / 1000, 6)


def create_feature(feature, **properties):
    """Copy a feature and append diagnostic properties."""

    return {
        **feature,
        "properties": {
            **feature["properties"],
            **properties,
        },
    }


def write_geojson(path, features):
    """Write a FeatureCollection using atomic replacement."""

    temporary_path = path.with_suffix(".geojson.tmp")

    with temporary_path.open(
        "w",
        encoding="utf-8",
    ) as file:

        json.dump(
            {
                "type": "FeatureCollection",
                "features": features,
            },
            file,
            ensure_ascii=False,
            allow_nan=False,
            separators=(",", ":"),
        )

    temporary_path.replace(path)


def matches_manual_exception(feature):
    """Check whether a feature matches a reviewed exception."""

    code = feature["properties"]["area_code"]

    exception = MANUAL_EXCEPTIONS.get(code)

    if exception is None:
        return False

    longitude, latitude = (
        feature["geometry"]["coordinates"]
    )

    return (
        abs(longitude - exception["longitude"])
        <= exception["tolerance"]
        and abs(latitude - exception["latitude"])
        <= exception["tolerance"]
    )


def classify_duplicate_rejections(
    features,
    coordinates,
    groups,
    selected,
):
    """Explain why observations were excluded from the baseline."""

    selected_set = set(selected.tolist())

    rejected = []

    for indices in groups.values():
        if len(indices) == 1:
            continue

        points = coordinates[indices]

        extent = (
            points.max(axis=0)
            - points.min(axis=0)
        )

        spread_km = (
            np.linalg.norm(extent) / 1000
        )

        dispersed = (
            spread_km > MAX_DUPLICATE_SPREAD_KM
        )

        reason = (
            "dispersed_phone_number"
            if dispersed
            else "duplicate_phone_number"
        )

        for index in indices:
            if index in selected_set:
                continue

            rejected.append(
                create_feature(
                    features[index],
                    filter_status="rejected",
                    filter_reason=reason,
                    duplicate_spread_km=round(
                        float(spread_km),
                        6,
                    ),
                )
            )

    return rejected


def inspect_coordinate_conflicts(
    file,
    features,
):
    """Report coordinates shared by different area codes."""

    coordinate_codes = {}

    for feature in features:
        coordinates = tuple(
            feature["geometry"]["coordinates"]
        )

        code = feature["properties"]["area_code"]

        coordinate_codes.setdefault(
            coordinates,
            Counter(),
        )[code] += 1

    conflicts = {
        coordinates: counts
        for coordinates, counts in coordinate_codes.items()
        if len(counts) > 1
    }

    print(
        "\nIDENTICAL COORDINATE CONFLICTS",
        file=file,
    )

    print("=" * 65, file=file)

    print(
        f"Conflicting coordinates: {len(conflicts):,}",
        file=file,
    )

    print(
        f"Affected observations: "
        f"{sum(sum(c.values()) for c in conflicts.values()):,}",
        file=file,
    )

    for coordinates, counts in sorted(
        conflicts.items()
    ):
        longitude, latitude = coordinates

        code_summary = ", ".join(
            f"{code}: {count}"
            for code, count in sorted(counts.items())
        )

        print(
            f"  {longitude:.7f}, {latitude:.7f}"
            f" | {code_summary}",
            file=file,
        )

    return len(conflicts)


def write_retention_report(
    file,
    raw_features,
    baseline_features,
    filtered_features,
    rejected_features,
):
    """Report observation retention for each area code."""

    raw_counts = Counter(
        feature["properties"]["area_code"]
        for feature in raw_features
    )

    baseline_counts = Counter(
        feature["properties"]["area_code"]
        for feature in baseline_features
    )

    filtered_counts = Counter(
        feature["properties"]["area_code"]
        for feature in filtered_features
    )

    rejection_reasons = Counter(
        feature["properties"]["filter_reason"]
        for feature in rejected_features
    )

    retention_reasons = Counter(
        feature["properties"]["filter_reason"]
        for feature in filtered_features
    )

    lost_codes = sorted(
        set(raw_counts) - set(filtered_counts)
    )

    print("\nFILTERING SUMMARY", file=file)
    print("=" * 65, file=file)

    print(
        f"Raw observations: {len(raw_features):,}",
        file=file,
    )

    print(
        f"Baseline observations: "
        f"{len(baseline_features):,}",
        file=file,
    )

    print(
        f"Retained observations: "
        f"{len(filtered_features):,}",
        file=file,
    )

    print(
        f"Rejected observations: "
        f"{len(rejected_features):,}",
        file=file,
    )

    print(
        f"Raw codes: {len(raw_counts):,}",
        file=file,
    )

    print(
        f"Retained codes: {len(filtered_counts):,}",
        file=file,
    )

    print(
        f"Lost codes: {lost_codes or 'None'}",
        file=file,
    )

    print("\nRetention reasons:", file=file)

    for reason, count in retention_reasons.most_common():
        print(
            f"  {reason}: {count:,}",
            file=file,
        )

    print("\nRejection reasons:", file=file)

    for reason, count in rejection_reasons.most_common():
        print(
            f"  {reason}: {count:,}",
            file=file,
        )

    print("\nPER-CODE RETENTION", file=file)
    print("=" * 65, file=file)

    print(
        "Code\tRaw\tBaseline\tRetained\t"
        "Spatially rejected\tBaseline retention",
        file=file,
    )

    for code in sorted(raw_counts):
        baseline = baseline_counts[code]
        retained = filtered_counts[code]

        retention = (
            retained / baseline
            if baseline
            else 0
        )

        print(
            f"{code}\t"
            f"{raw_counts[code]}\t"
            f"{baseline}\t"
            f"{retained}\t"
            f"{baseline - retained}\t"
            f"{retention:.2%}",
            file=file,
        )

    print("\nCODES WITH FEWER THAN 10 RETAINED POINTS", file=file)
    print("=" * 65, file=file)

    for code in sorted(
        raw_counts,
        key=lambda code: (
            filtered_counts[code],
            code,
        ),
    ):
        if filtered_counts[code] >= 10:
            continue

        print(
            f"  {code}: "
            f"{filtered_counts[code]} retained / "
            f"{baseline_counts[code]} baseline",
            file=file,
        )

    return filtered_counts, lost_codes


def main():
    start_time = time.perf_counter()

    print("UNITED KINGDOM OSM AREA CODE FILTERING")

    inspection = load_inspection_module()

    print("\nLoading telephone observations...")

    raw_features = inspection.read_features(
        INPUT_PATH
    )

    raw_coordinates = inspection.project_coordinates(
        raw_features
    )

    raw_codes = {
        feature["properties"]["area_code"]
        for feature in raw_features
    }

    if len(raw_codes) != EXPECTED_RAW_CODES:
        raise ValueError(
            f"Expected {EXPECTED_RAW_CODES} raw codes, "
            f"found {len(raw_codes)}"
        )

    groups = inspection.group_phone_numbers(
        raw_features
    )

    print(
        f"  Raw observations: {len(raw_features):,}"
    )

    print(
        f"  Unique numbers: {len(groups):,}"
    )

    with REPORT_PATH.open(
        "w",
        encoding="utf-8",
    ) as report:

        print(
            "UNITED KINGDOM OSM AREA CODE FILTERING",
            file=report,
        )

        print("\nFiltering parameters:", file=report)

        print(
            f"  Maximum duplicate spread: "
            f"{MAX_DUPLICATE_SPREAD_KM} km",
            file=report,
        )

        print(
            f"  Neighborhood size: {NEIGHBOR_COUNT}",
            file=report,
        )

        print(
            f"  Minimum agreement: {MIN_AGREEMENT:.0%}",
            file=report,
        )

        print(
            f"  Maximum distance ratio: "
            f"{MAX_DISTANCE_RATIO}",
            file=report,
        )

        print("\nConsolidating repeated numbers...")

        selected = inspection.inspect_duplicates(
            report,
            raw_features,
            raw_coordinates,
            groups,
        )

        baseline_features = [
            raw_features[index]
            for index in selected
        ]

        coordinates = raw_coordinates[selected]

        codes = np.asarray([
            feature["properties"]["area_code"]
            for feature in baseline_features
        ])

        rejected_features = (
            classify_duplicate_rejections(
                raw_features,
                raw_coordinates,
                groups,
                selected,
            )
        )

        print(
            f"  Baseline observations: "
            f"{len(baseline_features):,}"
        )

        print("\nCalculating neighborhood agreement...")

        (
            neighbor_indices,
            neighbor_distances,
            agreements,
        ) = inspection.calculate_neighborhoods(
            coordinates,
            codes,
        )

        agreement = agreements[NEIGHBOR_COUNT]

        print("\nCalculating same-code distances...")

        same_distances = (
            inspection.calculate_same_code_distances(
                coordinates,
                codes,
            )
        )

        print("\nCalculating competing-code distances...")

        other_distances = (
            inspection.calculate_other_code_distances(
                coordinates,
                codes,
                neighbor_indices,
                neighbor_distances,
            )
        )

        print("\nApplying spatial filter...")

        agreement_pass = (
            agreement >= MIN_AGREEMENT
        )

        distance_pass = (
            np.isfinite(same_distances)
            & (
                same_distances
                <= other_distances * MAX_DISTANCE_RATIO
            )
        )

        retain = agreement_pass | distance_pass

        print(
            f"  Retained before manual exceptions: "
            f"{np.count_nonzero(retain):,}"
        )

        filtered_features = []

        manual_counts = Counter()

        for index, feature in enumerate(
            baseline_features
        ):
            same_distance = same_distances[index]

            other_distance = other_distances[index]

            if other_distance > 0:
                ratio = finite_or_none(
                    same_distance / other_distance
                )

            else:
                ratio = None

            diagnostics = {
                "agreement_10": round(
                    float(agreement[index]),
                    4,
                ),
                "same_code_distance_km": distance_km(
                    same_distance
                ),
                "other_code_distance_km": distance_km(
                    other_distance
                ),
                "distance_ratio": (
                    round(ratio, 6)
                    if ratio is not None
                    else None
                ),
            }

            if retain[index]:
                if (
                    agreement_pass[index]
                    and distance_pass[index]
                ):
                    reason = "agreement_and_distance"

                elif agreement_pass[index]:
                    reason = "neighborhood_agreement"

                else:
                    reason = "relative_distance"

                filtered_features.append(
                    create_feature(
                        feature,
                        **diagnostics,
                        filter_status="retained",
                        filter_reason=reason,
                    )
                )

            elif matches_manual_exception(feature):
                code = feature["properties"]["area_code"]

                manual_counts[code] += 1

                filtered_features.append(
                    create_feature(
                        feature,
                        **diagnostics,
                        filter_status="retained",
                        filter_reason="manual_exception",
                        manual_exception_reason=(
                            MANUAL_EXCEPTIONS[code]["reason"]
                        ),
                    )
                )

            else:
                rejected_features.append(
                    create_feature(
                        feature,
                        **diagnostics,
                        filter_status="rejected",
                        filter_reason="spatial_outlier",
                    )
                )

        print(
            f"  Manual exceptions: "
            f"{sum(manual_counts.values()):,}"
        )

        print(
            "\nManual exceptions applied:",
            file=report,
        )

        for code, count in sorted(
            manual_counts.items()
        ):
            print(
                f"  {code}: {count}",
                file=report,
            )

        for code in MANUAL_EXCEPTIONS:
            if manual_counts[code] != 1:
                raise ValueError(
                    f"Expected one manual exception "
                    f"for {code}, found "
                    f"{manual_counts[code]}"
                )

        if (
            len(filtered_features)
            + len(rejected_features)
            != len(raw_features)
        ):
            raise ValueError(
                "Observation accounting mismatch"
            )

        raw_ids = {
            feature["id"]
            for feature in raw_features
        }

        filtered_ids = {
            feature["id"]
            for feature in filtered_features
        }

        rejected_ids = {
            feature["id"]
            for feature in rejected_features
        }

        if len(raw_ids) != len(raw_features):
            raise ValueError(
                "Duplicate raw feature IDs"
            )

        if filtered_ids & rejected_ids:
            raise ValueError(
                "Features present in both outputs"
            )

        if (
            filtered_ids | rejected_ids
            != raw_ids
        ):
            raise ValueError(
                "Output feature IDs do not match input"
            )

        filtered_numbers = {
            feature["properties"]["phone"]
            for feature in filtered_features
        }

        if (
            len(filtered_numbers)
            != len(filtered_features)
        ):
            raise ValueError(
                "Duplicate retained telephone numbers"
            )

        filtered_counts, lost_codes = (
            write_retention_report(
                report,
                raw_features,
                baseline_features,
                filtered_features,
                rejected_features,
            )
        )

        print("\nInspecting coordinate conflicts...")

        conflict_count = inspect_coordinate_conflicts(
            report,
            filtered_features,
        )

        if lost_codes:
            raise ValueError(
                f"Area codes lost during filtering: "
                f"{lost_codes}"
            )

        print("\nWriting filtered observations...")

        write_geojson(
            FILTERED_PATH,
            filtered_features,
        )

        print("Writing rejected observations...")

        write_geojson(
            REJECTED_PATH,
            rejected_features,
        )

        elapsed = time.perf_counter() - start_time

        print("\nOUTPUT FILES", file=report)
        print("=" * 65, file=report)

        for path in (
            FILTERED_PATH,
            REJECTED_PATH,
        ):
            print(
                f"  {path.relative_to(ROOT)}: "
                f"{path.stat().st_size / 1_000_000:.2f} MB",
                file=report,
            )

        print(
            f"\nProcessing time: {elapsed:.2f} seconds",
            file=report,
        )

    print("\n" + "=" * 65)

    print("FILTERING COMPLETE")

    print("=" * 65)

    print(
        f"  Raw observations: {len(raw_features):,}"
    )

    print(
        f"  Retained observations: "
        f"{len(filtered_features):,}"
    )

    print(
        f"  Rejected observations: "
        f"{len(rejected_features):,}"
    )

    print(
        f"  Retained area codes: "
        f"{len(filtered_counts):,}"
    )

    print(
        f"  Conflicting coordinates: "
        f"{conflict_count:,}"
    )

    print(
        f"  Processing time: {elapsed:.2f} seconds"
    )

    print("\nOutput files:")

    for path in (
        FILTERED_PATH,
        REJECTED_PATH,
        REPORT_PATH,
    ):
        print(f"  {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()