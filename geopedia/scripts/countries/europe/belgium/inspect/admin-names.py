"""
Inspect Belgian administrative names, codes, and official languages.

Usage:
    python scripts/countries/europe/belgium/inspect/admin-names.py
"""

from collections import Counter, defaultdict
from pathlib import Path

import ijson


ROOT = Path(__file__).resolve().parents[5]

RAW_DIR = ROOT / "data/raw/countries/belgium"


def load_properties(level):
    path = RAW_DIR / f"georef-belgium-{level}.geojson"

    with path.open("rb") as file:
        return list(
            ijson.items(
                file,
                "features.item.properties",
                use_float=True,
            )
        )


def value(properties, key):
    raw = properties.get(key)

    if isinstance(raw, list):
        return " / ".join(str(item) for item in raw)

    return str(raw) if raw is not None else ""


def main():
    datasets = [
        ("region", "reg"),
        ("province", "prov"),
        ("arrondissement", "arr"),
    ]

    for level, prefix in datasets:
        records = load_properties(level)

        print(f"\n{level.upper()}S")
        print("-" * 70)

        for props in sorted(
            records,
            key=lambda p: value(p, f"{prefix}_code"),
        ):
            print(
                f"{value(props, f'{prefix}_code')} | "
                f"{value(props, 'reg_code')} | "
                f"{value(props, f'{prefix}_name_nl')} | "
                f"{value(props, f'{prefix}_name_fr')} | "
                f"{value(props, f'{prefix}_name_de')}"
            )

    municipalities = load_properties("municipality")

    languages = defaultdict(list)

    french_names = defaultdict(list)

    region_counts = Counter()

    province_counts = Counter()

    arrondissement_counts = Counter()

    for props in municipalities:
        language = value(props, "mun_off_language")

        languages[language].append(props)

        french_names[
            value(props, "mun_name_fr")
        ].append(props)

        region_counts[value(props, "reg_code")] += 1

        province_counts[value(props, "prov_code")] += 1

        arrondissement_counts[value(props, "arr_code")] += 1

    print("\nOFFICIAL MUNICIPALITY LANGUAGES")
    print("-" * 70)

    for language, records in sorted(languages.items()):
        print(f"\n{language}: {len(records)} municipalities")

        # Show all smaller language groups, but only
        # three examples from the larger groups.
        samples = records if len(records) <= 25 else records[:3]

        for props in samples:
            print(
                f"  {value(props, 'mun_code')} | "
                f"{value(props, 'reg_code')} | "
                f"{value(props, 'mun_name_nl')} | "
                f"{value(props, 'mun_name_fr')} | "
                f"{value(props, 'mun_name_de')}"
            )

    print("\nDUPLICATE FRENCH MUNICIPALITY NAMES")
    print("-" * 70)

    for name, records in sorted(french_names.items()):
        if len(records) <= 1:
            continue

        print(f"\n{name}")

        for props in records:
            print(
                f"  {value(props, 'mun_code')} | "
                f"{value(props, 'mun_name_nl')} | "
                f"{value(props, 'mun_name_fr')} | "
                f"{value(props, 'mun_name_de')}"
            )

    print("\nMUNICIPALITIES BY REGION")
    print("-" * 70)

    for code, count in sorted(region_counts.items()):
        print(f"  {code}: {count}")

    print("\nMUNICIPALITIES BY PROVINCE")
    print("-" * 70)

    for code, count in sorted(province_counts.items()):
        print(f"  {code or '(Brussels)'}: {count}")

    print("\nPARENT COVERAGE")
    print("-" * 70)

    print(f"  Regions represented: {len(region_counts)}")
    print(f"  Provinces represented: {len(province_counts)}")
    print(
        f"  Arrondissements represented: "
        f"{len(arrondissement_counts)}"
    )


if __name__ == "__main__":
    main()