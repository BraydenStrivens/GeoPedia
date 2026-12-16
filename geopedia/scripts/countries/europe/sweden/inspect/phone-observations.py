"""
Inspect Sweden's extracted OSM telephone observations.

Swedish numbers are dialled with a trunk 0, followed by an area code
(riktnummer) of 1-3 digits and the subscriber number. The national
significant number (without the 0) has 7-9 digits. Area codes are
prefix-free, so a number's area code is the one code it starts with.
Codes are stored without the trunk 0 ("8" Stockholm, "910" Skellefteå).

Mobile (07x) and other non-geographic ranges (010, 020, 0900, ...) are
classified and rejected.

Normalizes common formats (+46, 0046, "+46 (0)8", spaces, dashes), keeps
observations inside Sweden, and reports how each area code is spread
over the counties.

Area codes: Swedish Wikipedia "Lista över svenska riktnummer"
(revision 58862450, January 2026), which follows PTS's numbering plan.

Inputs:
    data/intermediate/countries/sweden/area-codes/
        raw-phone-observations.csv

    public/data/countries/sweden/geojson/
        counties.geojson

Usage:
    python scripts/countries/europe/sweden/inspect/phone-observations.py
"""

import csv
import json
import re
import sys

from collections import Counter, defaultdict
from pathlib import Path

from pyproj import Transformer
from shapely import STRtree
from shapely.geometry import Point, shape
from shapely.ops import transform, unary_union
from shapely.prepared import prep


ROOT = Path(__file__).resolve().parents[5]

DATA_DIR = ROOT / "data/intermediate/countries/sweden/area-codes"

INPUT_PATH = DATA_DIR / "raw-phone-observations.csv"

COUNTIES_PATH = ROOT / "public/data/countries/sweden/geojson/counties.geojson"

EXPECTED_AREA_CODE_COUNT = 264

MIN_NATIONAL_LENGTH = 7
MAX_NATIONAL_LENGTH = 9

NUMBER_SEPARATOR = re.compile(r"[;,/\n|]+")
ALLOWED_CHARACTERS = re.compile(r"^[+\d\s().\-]+$")

# Observations on bridges and quays can sit just outside the simplified coastline.
BOUNDARY_BUFFER_M = 1000

TO_METRIC = Transformer.from_crs("EPSG:4326", "EPSG:3035", always_xy=True)

# Non-geographic prefixes (without the trunk 0), checked longest first.
NON_GEOGRAPHIC_PREFIXES = {
    "7": "mobile_or_service",
    "10": "geographically_independent",
    "20": "freephone",
    "378": "telematics",
    "900": "premium",
    "939": "premium",
    "944": "premium",
    "969": "payphone",
    "99": "mass_call",
}

FIRST_DIGIT_COLORS = {
    "1": "#4C72B0",
    "2": "#DD8452",
    "3": "#55A868",
    "4": "#C44E52",
    "5": "#8172B3",
    "6": "#937860",
    "8": "#DA8BC3",
    "9": "#CCB974",
}

AREA_CODES = {
    "11": "Norrköping",
    "120": "Åtvidaberg",
    "121": "Söderköping",
    "122": "Finspång",
    "123": "Valdemarsvik",
    "125": "Vikbolandet",
    "13": "Linköping",
    "140": "Tranås",
    "141": "Motala",
    "142": "Mjölby–Skänninge–Boxholm",
    "143": "Vadstena",
    "144": "Ödeshög",
    "150": "Katrineholm",
    "151": "Vingåker",
    "152": "Strängnäs",
    "155": "Nyköping–Oxelösund",
    "156": "Trosa–Vagnhärad",
    "157": "Flen–Malmköping",
    "158": "Gnesta",
    "159": "Mariefred",
    "16": "Eskilstuna–Torshälla",
    "171": "Enköping",
    "173": "Öregrund–Östhammar",
    "174": "Alunda",
    "175": "Hallstavik–Rimbo",
    "176": "Norrtälje",
    "18": "Uppsala",
    "19": "Örebro–Kumla",
    "21": "Västerås",
    "220": "Hallstahammar–Surahammar",
    "221": "Köping",
    "222": "Skinnskatteberg",
    "223": "Fagersta–Norberg",
    "224": "Sala–Heby",
    "225": "Hedemora–Säter",
    "226": "Avesta–Krylbo",
    "227": "Kungsör",
    "23": "Falun",
    "240": "Ludvika–Smedjebacken",
    "241": "Gagnef–Floda",
    "243": "Borlänge",
    "246": "Svärdsjö–Enviken",
    "247": "Leksand–Insjön",
    "248": "Rättvik",
    "250": "Mora–Orsa",
    "251": "Älvdalen",
    "253": "Idre–Särna",
    "258": "Furudal",
    "26": "Gävle–Sandviken",
    "270": "Söderhamn",
    "271": "Alfta–Edsbyn",
    "278": "Bollnäs",
    "280": "Malung",
    "281": "Vansbro",
    "290": "Hofors–Storvik",
    "291": "Hedesunda–Österfärnebo",
    "292": "Tärnsjö–Östervåla",
    "293": "Tierp–Söderfors",
    "294": "Karlholmsbruk–Skärplinge",
    "295": "Örbyhus–Dannemora",
    "297": "Ockelbo–Hamrånge",
    "300": "Kungsbacka",
    "301": "Hindås",
    "302": "Lerum",
    "303": "Kungälv",
    "304": "Orust–Tjörn",
    "31": "Göteborg",
    "320": "Kinna",
    "321": "Ulricehamn",
    "322": "Alingsås–Vårgårda",
    "325": "Svenljunga–Tranemo",
    "33": "Borås",
    "340": "Varberg",
    "345": "Hyltebruk–Torup",
    "346": "Falkenberg",
    "35": "Halmstad",
    "36": "Jönköping–Huskvarna",
    "370": "Värnamo",
    "371": "Gislaved–Anderstorp",
    "372": "Ljungby",
    "380": "Nässjö",
    "381": "Eksjö",
    "382": "Sävsjö",
    "383": "Vetlanda",
    "390": "Gränna",
    "392": "Mullsjö",
    "393": "Vaggeryd",
    "40": "Malmö",
    "410": "Trelleborg",
    "411": "Ystad",
    "413": "Eslöv–Höör",
    "414": "Simrishamn",
    "415": "Hörby",
    "416": "Sjöbo",
    "417": "Tomelilla",
    "418": "Landskrona–Svalöv",
    "42": "Helsingborg–Höganäs",
    "430": "Laholm",
    "431": "Ängelholm–Båstad",
    "433": "Markaryd–Strömsnäsbruk",
    "435": "Klippan–Perstorp",
    "44": "Kristianstad",
    "451": "Hässleholm",
    "454": "Karlshamn–Olofström",
    "455": "Karlskrona",
    "456": "Sölvesborg–Bromölla",
    "457": "Ronneby",
    "459": "Ryd",
    "46": "Lund",
    "470": "Växjö",
    "471": "Emmaboda",
    "472": "Alvesta–Rydaholm",
    "474": "Åseda–Lenhovda",
    "476": "Älmhult",
    "477": "Tingsryd",
    "478": "Lessebo",
    "479": "Osby",
    "480": "Kalmar",
    "481": "Nybro",
    "485": "Öland",
    "486": "Torsås",
    "490": "Västervik",
    "491": "Oskarshamn–Högsby",
    "492": "Vimmerby",
    "493": "Gamleby",
    "494": "Kisa",
    "495": "Hultsfred–Virserum",
    "496": "Mariannelund",
    "498": "Gotland",
    "499": "Mönsterås",
    "500": "Skövde",
    "501": "Mariestad",
    "502": "Tidaholm",
    "503": "Hjo",
    "504": "Tibro",
    "505": "Karlsborg",
    "506": "Töreboda–Hova",
    "510": "Lidköping",
    "511": "Skara–Götene",
    "512": "Vara–Nossebro",
    "513": "Herrljunga",
    "514": "Grästorp",
    "515": "Falköping",
    "520": "Trollhättan",
    "521": "Vänersborg",
    "522": "Uddevalla",
    "523": "Lysekil",
    "524": "Munkedal",
    "525": "Grebbestad",
    "526": "Strömstad",
    "528": "Färgelanda",
    "530": "Mellerud",
    "531": "Bengtsfors",
    "532": "Åmål",
    "533": "Säffle",
    "534": "Ed",
    "54": "Karlstad",
    "550": "Kristinehamn",
    "551": "Gullspång",
    "552": "Deje",
    "553": "Molkom",
    "554": "Kil",
    "555": "Grums",
    "560": "Torsby",
    "563": "Hagfors–Munkfors",
    "564": "Sysslebäck",
    "565": "Sunne",
    "570": "Arvika",
    "571": "Charlottenberg–Åmotfors",
    "573": "Årjäng",
    "580": "Kopparberg",
    "581": "Lindesberg",
    "582": "Hallsberg",
    "583": "Askersund",
    "584": "Laxå",
    "585": "Fjugesta–Svartå",
    "586": "Karlskoga–Degerfors",
    "587": "Nora",
    "589": "Arboga",
    "590": "Filipstad",
    "591": "Hällefors–Grythyttan",
    "60": "Sundsvall–Timrå",
    "611": "Härnösand",
    "612": "Kramfors",
    "613": "Ullånger",
    "620": "Sollefteå",
    "621": "Junsele",
    "622": "Näsåker",
    "623": "Ramsele",
    "624": "Backe",
    "63": "Östersund",
    "640": "Krokom",
    "642": "Lit",
    "643": "Hallen–Oviken",
    "644": "Hammerdal",
    "645": "Föllinge",
    "647": "Åre–Järpen",
    "650": "Hudiksvall",
    "651": "Ljusdal",
    "652": "Bergsjö",
    "653": "Delsbo",
    "657": "Los",
    "660": "Örnsköldsvik",
    "661": "Bredbyn",
    "662": "Björna",
    "663": "Husum",
    "670": "Strömsund",
    "671": "Hoting",
    "672": "Gäddede",
    "680": "Sveg",
    "682": "Rätan",
    "684": "Hede–Funäsdalen",
    "687": "Svenstavik",
    "690": "Ånge",
    "691": "Torpshammar",
    "692": "Liden",
    "693": "Bräcke–Gällö",
    "695": "Stugun",
    "696": "Hammarstrand",
    "8": "Stockholm",
    "90": "Umeå",
    "910": "Skellefteå",
    "911": "Piteå",
    "912": "Byske",
    "913": "Lövånger",
    "914": "Burträsk",
    "915": "Bastuträsk",
    "916": "Jörn",
    "918": "Norsjö",
    "920": "Luleå",
    "921": "Boden",
    "922": "Haparanda",
    "923": "Kalix",
    "924": "Råneå",
    "925": "Lakaträsk",
    "926": "Överkalix",
    "927": "Övertorneå",
    "928": "Harads",
    "929": "Älvsbyn",
    "930": "Nordmaling",
    "932": "Bjurholm",
    "933": "Vindeln",
    "934": "Robertsfors",
    "935": "Vännäs",
    "940": "Vilhelmina",
    "941": "Åsele",
    "942": "Dorotea",
    "943": "Fredrika",
    "950": "Lycksele",
    "951": "Storuman",
    "952": "Sorsele",
    "953": "Malå",
    "954": "Tärnaby",
    "960": "Arvidsjaur",
    "961": "Arjeplog",
    "970": "Gällivare",
    "971": "Jokkmokk",
    "973": "Porjus",
    "975": "Hakkas",
    "976": "Vuollerim",
    "977": "Korpilombolo",
    "978": "Pajala",
    "980": "Kiruna",
    "981": "Vittangi",
}


def print_heading(title):
    print()
    print("=" * 70)
    print(title)
    print("=" * 70)


def validate_area_codes():
    if len(AREA_CODES) != EXPECTED_AREA_CODE_COUNT:
        raise ValueError(
            f"Expected {EXPECTED_AREA_CODE_COUNT} area codes, "
            f"found {len(AREA_CODES)}."
        )

    for code in AREA_CODES:
        for other in AREA_CODES:
            if code != other and other.startswith(code):
                raise ValueError(f"Area codes are not prefix-free: {code}, {other}")

        # A non-geographic prefix may extend an area code (0900 premium
        # vs 090 Umeå, whose subscriber numbers never start with 0), but
        # an area code may not sit inside a non-geographic range.
        for prefix in NON_GEOGRAPHIC_PREFIXES:
            if code.startswith(prefix):
                raise ValueError(
                    f"Area code {code} is inside non-geographic prefix {prefix}."
                )


def normalize_number(raw_number):
    """Return (national significant number without the 0, format) or (None, reason)."""
    value = raw_number.strip()

    if not value:
        return None, "empty"

    if not ALLOWED_CHARACTERS.fullmatch(value):
        return None, "unsupported_characters"

    # "+46 (0)8 ..." keeps the trunk 0 in parentheses.
    value = re.sub(r"\(\s*0\s*\)", "", value)

    compact = re.sub(r"[\s().\-]", "", value)

    if compact.startswith("+46"):
        national = compact[3:]
        number_format = "international_plus46"
    elif compact.startswith("0046"):
        national = compact[4:]
        number_format = "international_0046"
    elif compact.startswith("+") or compact.startswith("00"):
        return None, "other_international"
    elif compact.startswith("0"):
        national = compact[1:]
        number_format = "domestic"
    elif compact.startswith("46") and len(compact) >= 9 + 2:
        national = compact[2:]
        number_format = "missing_plus46"
    else:
        return None, "missing_trunk_prefix"

    if not national.isdigit():
        return None, "invalid_digits"

    # "+46 08 ..." with the trunk 0 kept.
    if national.startswith("0"):
        national = national[1:]

    if not MIN_NATIONAL_LENGTH <= len(national) <= MAX_NATIONAL_LENGTH:
        return None, f"length_{len(national)}"

    return national, number_format


def match_area_code(number):
    """Return (area code, None) or (None, rejection reason)."""
    # Non-geographic prefixes first, as 0900 extends Umeå's 090.
    for length in (3, 2, 1):
        prefix = number[:length]

        if prefix in NON_GEOGRAPHIC_PREFIXES:
            return None, f"non_geographic_{NON_GEOGRAPHIC_PREFIXES[prefix]}"

    for length in (1, 2, 3):
        prefix = number[:length]

        if prefix in AREA_CODES:
            return prefix, None

    return None, "unknown_prefix"


def load_counties():
    data = json.loads(COUNTIES_PATH.read_text(encoding="utf-8"))

    counties = [
        {
            "name": feature["properties"]["name"],
            "geometry": transform(TO_METRIC.transform, shape(feature["geometry"])),
        }
        for feature in data["features"]
    ]

    national = unary_union([county["geometry"] for county in counties])

    return counties, national


def iter_numbers(row):
    for value in NUMBER_SEPARATOR.split(row["value"]):
        value = value.strip()

        if value:
            yield value


def main():
    sys.stdout.reconfigure(encoding="utf-8")

    validate_area_codes()

    print_heading("SWEDEN TELEPHONE OBSERVATIONS")

    print(f"Area codes: {len(AREA_CODES)}")

    counties, national = load_counties()

    boundary = prep(national.buffer(BOUNDARY_BUFFER_M))

    county_tree = STRtree([county["geometry"] for county in counties])

    statistics = Counter()
    formats = Counter()
    unknown_prefixes = Counter()
    observations = Counter()
    numbers = defaultdict(set)
    county_counts = defaultdict(Counter)

    with INPUT_PATH.open("r", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            statistics["raw_rows"] += 1

            x, y = TO_METRIC.transform(
                float(row["longitude"]),
                float(row["latitude"]),
            )

            point = Point(x, y)

            if not boundary.contains(point):
                statistics["outside_sweden"] += 1
                continue

            county_indices = county_tree.query(point, predicate="intersects")

            county = (
                counties[int(county_indices[0])]["name"]
                if len(county_indices)
                else "(coast buffer)"
            )

            for raw_number in iter_numbers(row):
                statistics["number_candidates"] += 1

                number, result = normalize_number(raw_number)

                if number is None:
                    statistics[result] += 1
                    continue

                formats[result] += 1

                code, reason = match_area_code(number)

                if code is None:
                    statistics[reason] += 1

                    if reason == "unknown_prefix":
                        unknown_prefixes[number[:3]] += 1

                    continue

                statistics["valid"] += 1

                observations[code] += 1
                numbers[code].add(number)
                county_counts[code][county] += 1

    print_heading("VALIDATION")

    for key, count in statistics.most_common():
        print(f"  {key:<40} {count:>8,}")

    print("\nNumber formats:")

    for key, count in formats.most_common():
        print(f"  {key:<40} {count:>8,}")

    print("\nMost common unknown 3-digit prefixes:")

    for prefix, count in unknown_prefixes.most_common(15):
        print(f"  0{prefix:<8} {count:>6,}")

    print_heading("AREA CODE COVERAGE")

    missing = sorted(set(AREA_CODES) - set(observations), key=lambda code: code.ljust(3, "0"))

    print(f"Represented area codes: {len(observations)}/{len(AREA_CODES)}")
    print(f"Missing area codes: {len(missing)}")

    for code in missing:
        print(f"  0{code} {AREA_CODES[code]}")

    print("\nArea codes by observations (code, name, observations, numbers, main county share):")

    for code in sorted(AREA_CODES, key=lambda code: observations[code]):
        if not observations[code]:
            continue

        county, count = county_counts[code].most_common(1)[0]

        print(
            f"  0{code:<4} {AREA_CODES[code]:<28} {observations[code]:>7,} "
            f"{len(numbers[code]):>7,}  {county} {count / observations[code] * 100:.1f}%"
        )

    print_heading("FIRST-DIGIT TOTALS")

    first_digits = Counter()

    for code, count in observations.items():
        first_digits[code[0]] += count

    for digit, count in sorted(first_digits.items()):
        print(f"  0{digit}: {count:,}")

    print("\nInspection complete.")


if __name__ == "__main__":
    main()
