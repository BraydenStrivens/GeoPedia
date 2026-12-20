"""
Inspect telephone observations extracted from Russia's OSM PBF.

Russian numbers have 10 national digits: a 3-digit ABC area code and a
7-digit subscriber number, written after the country code +7 or the trunk
prefix 8. Local formats with longer city codes still start with the ABC
code ("(3452) 12-34-56" is Tyumen, ABC 345), so the area code is always
the first three national digits.

Not geographic, and dropped:
    9xx         mobile numbers
    80x         toll-free and service numbers
    6xx, 7xx    Kazakhstan (+7)
    336         Baikonur (Kazakhstan)
    365, 869    Crimea and Sevastopol (not included)

Reports the number formats, the observations per area code, unknown
3-digit codes, and the subject each code is mostly found in, which checks
the AREA_CODES table below.

Inputs:
    data/intermediate/countries/russia/area-codes/raw-phone-observations.csv
    public/data/countries/russia/geojson/subjects.geojson

Usage:
    python scripts/countries/europe/russia/inspect/phone-observations.py
"""

import csv
import json
import re
import sys

from collections import Counter, defaultdict
from pathlib import Path

import shapely

from shapely.geometry import shape


ROOT = Path(__file__).resolve().parents[5]

INPUT_PATH = ROOT / "data/intermediate/countries/russia/area-codes/raw-phone-observations.csv"
SUBJECTS_PATH = ROOT / "public/data/countries/russia/geojson/subjects.geojson"

# Geographic ABC codes (Rossvyaz numbering plan) and where they are used.
AREA_CODES = {
    "301": "Buryatia",
    "302": "Zabaykalsky Krai",
    "341": "Udmurtia",
    "342": "Perm Krai",
    "343": "Sverdlovsk Oblast",
    "345": "Tyumen Oblast",
    "346": "Khanty-Mansi Autonomous Okrug",
    "347": "Bashkortostan",
    "349": "Yamalo-Nenets Autonomous Okrug",
    "351": "Chelyabinsk Oblast",
    "352": "Kurgan Oblast",
    "353": "Orenburg Oblast",
    "381": "Omsk Oblast",
    "382": "Tomsk Oblast",
    "383": "Novosibirsk Oblast",
    "384": "Kemerovo Oblast",
    "385": "Altai Krai",
    "388": "Altai Republic",
    "390": "Khakassia",
    "391": "Krasnoyarsk Krai",
    "394": "Tuva",
    "395": "Irkutsk Oblast",
    "401": "Kaliningrad Oblast",
    "411": "Sakha (Yakutia)",
    "413": "Magadan Oblast",
    "415": "Kamchatka Krai",
    "416": "Amur Oblast",
    "421": "Khabarovsk Krai",
    "423": "Primorsky Krai",
    "424": "Sakhalin Oblast",
    "426": "Jewish Autonomous Oblast",
    "427": "Chukotka Autonomous Okrug",
    "471": "Kursk Oblast",
    "472": "Belgorod Oblast",
    "473": "Voronezh Oblast",
    "474": "Lipetsk Oblast",
    "475": "Tambov Oblast",
    "481": "Smolensk Oblast",
    "482": "Tver Oblast",
    "483": "Bryansk Oblast",
    "484": "Kaluga Oblast",
    "485": "Yaroslavl Oblast",
    "486": "Oryol Oblast",
    "487": "Tula Oblast",
    "491": "Ryazan Oblast",
    "492": "Vladimir Oblast",
    "493": "Ivanovo Oblast",
    "494": "Kostroma Oblast",
    "495": "Moscow",
    "496": "Moscow Oblast",
    "498": "Moscow Oblast",
    "499": "Moscow",
    "811": "Pskov Oblast",
    "812": "Saint Petersburg",
    "813": "Leningrad Oblast",
    "814": "Karelia",
    "815": "Murmansk Oblast",
    "816": "Novgorod Oblast",
    "817": "Vologda Oblast",
    "818": "Arkhangelsk Oblast",
    "820": "Vologda Oblast",
    "821": "Komi Republic",
    "831": "Nizhny Novgorod Oblast",
    "833": "Kirov Oblast",
    "834": "Mordovia",
    "835": "Chuvashia",
    "836": "Mari El",
    "841": "Penza Oblast",
    "842": "Ulyanovsk Oblast",
    "843": "Tatarstan",
    "844": "Volgograd Oblast",
    "845": "Saratov Oblast",
    "846": "Samara Oblast",
    "847": "Kalmykia",
    "848": "Samara Oblast",
    "851": "Astrakhan Oblast",
    "855": "Tatarstan",
    "861": "Krasnodar Krai",
    "862": "Krasnodar Krai",
    "863": "Rostov Oblast",
    "865": "Stavropol Krai",
    "866": "Kabardino-Balkaria",
    "867": "North Ossetia–Alania",
    "871": "Chechnya",
    "872": "Dagestan",
    "873": "Ingushetia",
    "877": "Adygea",
    "878": "Karachay-Cherkessia",
    "879": "Stavropol Krai",
}

SUBSCRIBER_DIGITS = 7
NATIONAL_DIGITS = 10

# Separators between several numbers in one tag.
SPLIT_PATTERN = re.compile(r"[;,]|\s/\s")

MAX_LISTED = 40


def print_heading(title):
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


def iter_numbers(row):
    for part in SPLIT_PATTERN.split(row["value"]):
        part = part.strip()

        if part:
            yield part


def normalize_number(raw):
    """Return (10 national digits, None) or (None, reason)."""
    # Drop extensions ("доб. 123", "ext 5").
    raw = re.split(r"(?i)доб|ext|\bx\b", raw)[0]

    digits = re.sub(r"\D", "", raw)

    if raw.strip().startswith("+"):
        if not digits.startswith("7"):
            return None, "foreign"

        digits = digits[1:]
    elif len(digits) == NATIONAL_DIGITS + 1 and digits[0] in "78":
        digits = digits[1:]

    if len(digits) != NATIONAL_DIGITS:
        return None, f"length {len(digits)}"

    return digits, None


def match_area_code(number):
    """Return (code, None) or (None, reason) for a 10-digit national number."""
    code = number[:3]

    if code in AREA_CODES:
        return code, None

    if code[0] == "9":
        return None, "mobile"

    if code.startswith("80"):
        return None, "toll-free / service"

    if code[0] in "67" or code == "336":
        return None, "Kazakhstan"

    if code in ("365", "869"):
        return None, "Crimea"

    return None, "unknown"


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    print_heading("RUSSIA PHONE OBSERVATIONS")

    subjects = json.loads(SUBJECTS_PATH.read_text(encoding="utf-8"))["features"]
    subject_names = [feature["properties"]["name"] for feature in subjects]
    tree = shapely.STRtree([shape(feature["geometry"]) for feature in subjects])

    rows = 0
    reasons = Counter()
    codes = Counter()
    unknown = Counter()
    code_subjects = defaultdict(Counter)

    with INPUT_PATH.open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            rows += 1

            longitude = float(row["longitude"])

            if longitude < 0:
                longitude += 360

            point = shapely.Point(longitude, float(row["latitude"]))

            for raw in iter_numbers(row):
                number, reason = normalize_number(raw)

                if number is None:
                    reasons[reason if not reason.startswith("length") else "bad length"] += 1
                    continue

                code, reason = match_area_code(number)

                if code is None:
                    reasons[reason] += 1

                    if reason == "unknown":
                        unknown[number[:3]] += 1

                    continue

                reasons["valid"] += 1
                codes[code] += 1

                hits = tree.query(point, predicate="within")
                subject = subject_names[int(hits[0])] if len(hits) else "(outside)"
                code_subjects[code][subject] += 1

    print(f"Rows: {rows:,}")

    print_heading("NUMBER CLASSIFICATION")

    for reason, count in reasons.most_common():
        print(f"  {reason:<25} {count:>10,}")

    print_heading("UNKNOWN 3-DIGIT CODES")

    for code, count in unknown.most_common(MAX_LISTED):
        print(f"  {code}: {count:,}")

    print_heading("AREA CODES")

    mismatches = []

    for code in sorted(AREA_CODES):
        counter = code_subjects[code]
        total = sum(counter.values())

        if not total:
            print(f"  {code} {AREA_CODES[code]:<32} no observations")
            mismatches.append(code)
            continue

        subject, count = counter.most_common(1)[0]
        flag = "" if subject == AREA_CODES[code] else "   <-- expected " + AREA_CODES[code]

        if flag:
            mismatches.append(code)

        print(f"  {code} {total:>7,}  {count / total * 100:5.1f}% {subject}{flag}")

    print_heading("INSPECTION SUMMARY")

    print(f"Valid observations: {reasons['valid']:,}")
    print(f"Area codes in table: {len(AREA_CODES)}")
    print(f"Area codes observed: {sum(1 for code in AREA_CODES if codes[code])}")
    print(f"Codes not mostly in their expected subject: {mismatches or 'none'}")


if __name__ == "__main__":
    main()
