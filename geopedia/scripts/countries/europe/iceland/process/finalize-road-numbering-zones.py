"""
Finalize Iceland's road numbering zones for GeoPedia.

Preserves the cleaned geometry, including disconnected components,
interior holes, coastal boundaries, and unassigned territory.
"""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = (
    ROOT
    / "data/intermediate/countries/iceland/road-numbering"
    / "cleaned-road-numbering-zones.geojson"
)

OUTPUT_PATH = (
    ROOT
    / "public/data/countries/iceland/geojson"
    / "road-numbering-zones.geojson"
)

EXPECTED_ZONES = {str(zone) for zone in range(2, 10)}


def main():
    print("Finalizing Iceland road numbering zones...\n")

    with INPUT_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if data.get("type") != "FeatureCollection":
        raise ValueError("Expected a GeoJSON FeatureCollection.")

    features = data["features"]

    if len(features) != len(EXPECTED_ZONES):
        raise ValueError(
            f"Expected 8 features, found {len(features)}."
        )

    actual_zones = set()

    for feature in features:
        zone = str(feature["properties"]["zone"])
        geometry = feature["geometry"]

        if zone in actual_zones:
            raise ValueError(f"Duplicate zone: {zone}")

        actual_zones.add(zone)

        if str(feature["id"]) != zone:
            raise ValueError(f"Feature ID mismatch for zone {zone}.")

        if geometry["type"] not in {"Polygon", "MultiPolygon"}:
            raise ValueError(
                f"Unexpected geometry type for zone {zone}."
            )

        if not geometry["coordinates"]:
            raise ValueError(f"Empty geometry for zone {zone}.")

    if actual_zones != EXPECTED_ZONES:
        raise ValueError(
            f"Unexpected road numbering zones: {actual_zones}"
        )

    features.sort(
        key=lambda feature: int(feature["properties"]["zone"])
    )

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT_PATH.open("w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )

    input_size = INPUT_PATH.stat().st_size / 1_000_000
    output_size = OUTPUT_PATH.stat().st_size / 1_000_000

    print(f"Features: {len(features)}")
    print(f"Zones: {', '.join(sorted(actual_zones))}")
    print(f"Input size: {input_size:.4f} MB")
    print(f"Output size: {output_size:.4f} MB")
    print("Geometry modifications: None")
    print(f"\nOutput: {OUTPUT_PATH}")
    print("\nFinalization complete.")


if __name__ == "__main__":
    main()