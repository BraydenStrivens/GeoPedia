"""
Add licence plate region codes to Russia's federal subjects.

Every federal subject has one or more 2-digit region codes, shown on the
right of its licence plates (77, 97 and 99 for Moscow). Each subject gets
a plate_codes array for the multiple-answer plate code quiz, in which
every code is its own question.

Busier subjects also have 3-digit codes, which are always a 1, 2, 5, 7 or
9 in front of one of the subject's own 2-digit codes (777 is Moscow, 102
is Bashkortostan), so only the 2-digit codes are used.

Source: Wikipedia, "Vehicle registration plates of Russia" (fetched
2026-12-17). Left out:
    - 80, 81, 82, 84, 85, 88: codes of autonomous okrugs that merged into
      Zabaykalsky, Perm, Kamchatka and Krasnoyarsk Krais and Irkutsk
      Oblast; most are now used in occupied Ukraine.
    - 20 (Chechnya) and 91 (Kaliningrad): old codes no longer issued.
    - 92 (Sevastopol) and 94 (Baikonur): not part of the 83 subjects.

The geometry is the subjects' geometry, unchanged.

Input:
    public/data/countries/russia/geojson/subjects.geojson

Output:
    public/data/countries/russia/geojson/plate-codes.geojson

Usage:
    python scripts/countries/europe/russia/process/plate-codes.py
"""

import json
import sys

from pathlib import Path


ROOT = Path(__file__).resolve().parents[5]

SUBJECTS_PATH = ROOT / "public/data/countries/russia/geojson/subjects.geojson"
OUTPUT_PATH = ROOT / "public/data/countries/russia/geojson/plate-codes.geojson"

SUBJECT_COUNT = 83
CODE_COUNT = 89

PLATE_CODES = {
    "Adygea": ["01"],
    "Bashkortostan": ["02"],
    "Buryatia": ["03"],
    "Altai Republic": ["04"],
    "Dagestan": ["05"],
    "Ingushetia": ["06"],
    "Kabardino-Balkaria": ["07"],
    "Kalmykia": ["08"],
    "Karachay-Cherkessia": ["09"],
    "Karelia": ["10"],
    "Komi Republic": ["11"],
    "Mari El": ["12"],
    "Mordovia": ["13"],
    "Sakha (Yakutia)": ["14"],
    "North Ossetia–Alania": ["15"],
    "Tatarstan": ["16"],
    "Tuva": ["17"],
    "Udmurtia": ["18"],
    "Khakassia": ["19"],
    "Chechnya": ["95"],
    "Chuvashia": ["21"],
    "Altai Krai": ["22"],
    "Krasnodar Krai": ["23", "93"],
    "Krasnoyarsk Krai": ["24"],
    "Primorsky Krai": ["25"],
    "Stavropol Krai": ["26"],
    "Khabarovsk Krai": ["27"],
    "Amur Oblast": ["28"],
    "Arkhangelsk Oblast": ["29"],
    "Astrakhan Oblast": ["30"],
    "Belgorod Oblast": ["31"],
    "Bryansk Oblast": ["32"],
    "Vladimir Oblast": ["33"],
    "Volgograd Oblast": ["34"],
    "Vologda Oblast": ["35"],
    "Voronezh Oblast": ["36"],
    "Ivanovo Oblast": ["37"],
    "Irkutsk Oblast": ["38"],
    "Kaliningrad Oblast": ["39"],
    "Kaluga Oblast": ["40"],
    "Kamchatka Krai": ["41"],
    "Kemerovo Oblast": ["42"],
    "Kirov Oblast": ["43"],
    "Kostroma Oblast": ["44"],
    "Kurgan Oblast": ["45"],
    "Kursk Oblast": ["46"],
    "Leningrad Oblast": ["47"],
    "Lipetsk Oblast": ["48"],
    "Magadan Oblast": ["49"],
    "Moscow Oblast": ["50", "90"],
    "Murmansk Oblast": ["51"],
    "Nizhny Novgorod Oblast": ["52"],
    "Novgorod Oblast": ["53"],
    "Novosibirsk Oblast": ["54"],
    "Omsk Oblast": ["55"],
    "Orenburg Oblast": ["56"],
    "Oryol Oblast": ["57"],
    "Penza Oblast": ["58"],
    "Perm Krai": ["59"],
    "Pskov Oblast": ["60"],
    "Rostov Oblast": ["61"],
    "Ryazan Oblast": ["62"],
    "Samara Oblast": ["63"],
    "Saratov Oblast": ["64"],
    "Sakhalin Oblast": ["65"],
    "Sverdlovsk Oblast": ["66", "96"],
    "Smolensk Oblast": ["67"],
    "Tambov Oblast": ["68"],
    "Tver Oblast": ["69"],
    "Tomsk Oblast": ["70"],
    "Tula Oblast": ["71"],
    "Tyumen Oblast": ["72"],
    "Ulyanovsk Oblast": ["73"],
    "Chelyabinsk Oblast": ["74"],
    "Zabaykalsky Krai": ["75"],
    "Yaroslavl Oblast": ["76"],
    "Moscow": ["77", "97", "99"],
    "Saint Petersburg": ["78", "98"],
    "Jewish Autonomous Oblast": ["79"],
    "Nenets Autonomous Okrug": ["83"],
    "Khanty-Mansi Autonomous Okrug": ["86"],
    "Chukotka Autonomous Okrug": ["87"],
    "Yamalo-Nenets Autonomous Okrug": ["89"],
}


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("RUSSIA LICENCE PLATE CODES")

    features = json.loads(SUBJECTS_PATH.read_text(encoding="utf-8"))["features"]
    names = [feature["properties"]["name"] for feature in features]

    if len(names) != SUBJECT_COUNT:
        raise ValueError(f"Expected {SUBJECT_COUNT} subjects, found {len(names)}.")

    if set(PLATE_CODES) != set(names):
        raise ValueError(
            f"Subjects without codes: {sorted(set(names) - set(PLATE_CODES))}; "
            f"unknown subjects: {sorted(set(PLATE_CODES) - set(names))}"
        )

    codes = [code for values in PLATE_CODES.values() for code in values]

    if len(codes) != CODE_COUNT or len(set(codes)) != CODE_COUNT:
        raise ValueError(f"Expected {CODE_COUNT} unique codes, found {len(set(codes))} of {len(codes)}.")

    for code in codes:
        if len(code) != 2 or not code.isdigit():
            raise ValueError(f"Invalid code {code!r}")

    output = []

    for feature in features:
        properties = feature["properties"]

        output.append({
            "type": "Feature",
            "id": properties["name"],
            "properties": {
                "name": properties["name"],
                "name_ru": properties["name_ru"],
                "federal_district": properties["federal_district"],
                "plate_codes": PLATE_CODES[properties["name"]],
            },
            "geometry": feature["geometry"],
        })

    OUTPUT_PATH.write_text(
        json.dumps(
            {"type": "FeatureCollection", "features": output},
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        ),
        encoding="utf-8",
    )

    print_heading("PROCESSING SUMMARY")

    print(f"Exported: {OUTPUT_PATH.name}")
    print(f"  Features: {len(output)}")
    print(f"  Codes: {len(codes)}")
    print(f"  Subjects with several codes: "
          f"{sum(1 for values in PLATE_CODES.values() if len(values) > 1)}")
    print(f"  File size: {OUTPUT_PATH.stat().st_size / 1_000_000:.4f} MB")
    print("Geometry: the subjects' geometry, unchanged.")


if __name__ == "__main__":
    main()
