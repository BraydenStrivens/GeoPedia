"""
Romanize Russian place names and build short labels for municipal units.

Romanization follows BGN/PCGN, which GeoGuessr's map labels use (Korolyov,
Oryol, Yelets, Yeysk), with the simplifications English Wikipedia uses:

    - No apostrophes for the soft and hard signs (Tver, not Tver').
    - е is "ye" at the start of a word and after a vowel, й, ь or ъ;
      otherwise "e". ё is always "yo".
    - ь or ъ before и or о becomes "y" (Ильинский -> Ilyinsky).
    - Adjective endings -ий and -ый become "-y" (Одинцовский ->
      Odintsovsky, Красный -> Krasny), and the plural -ые becomes "-ye"
      (Набережные Челны -> Naberezhnye Chelny).

Labels leave out the unit type, which carries no distinguishing
information for almost every unit:

    Одинцовский городской округ   -> Одинцовский / Odintsovsky
    городской округ Мытищи        -> Мытищи / Mytishchi
    ЗАТО Североморск              -> Североморск / Severomorsk
    Анабарский национальный улус  -> Анабарский / Anabarsky

The type also decides whether a unit is a city (urban okrug or closed
city) or a district (raion, municipal okrug, ulus, kozhuun). The process
script uses that to tell apart a city and the district around it when both
have the same name.

Names that match no pattern raise an error, so they can be given an
override.

Usage (imported by the process script):
    split_unit("Одинцовский городской округ")
    -> ("Одинцовский", "city")
    romanize_place("Одинцовский")
    -> "Odintsovsky"
"""

import re


LETTERS = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "kh", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "shch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}

VOWELS = set("аеёиоуыэюя")

# After these, е is written "ye".
YE_AFTER = VOWELS | set("йьъ")

# (unit type, kind). Longer types come first so "муниципальный район" is
# not read as "район".
UNIT_TYPES = [
    ("муниципальный район", "district"),
    ("муниципальный округ", "district"),
    ("городской округ", "city"),
    ("район", "district"),
    ("улус", "district"),
    ("кожуун", "district"),
]

# Words that belong to the unit type, not the place ("Анабарский
# национальный улус" is the Anabarsky national ulus).
TYPE_WORDS = {"национальный"}


def romanize_word(word):
    """Romanize one word, keeping the capitalisation of its first letter."""
    output = []
    lower = word.lower()

    for index, letter in enumerate(lower):
        previous = lower[index - 1] if index else ""
        following = lower[index + 1] if index + 1 < len(lower) else ""

        if letter not in LETTERS:
            output.append(letter)
            continue

        if letter == "е" and (index == 0 or previous in YE_AFTER or not previous.isalpha()):
            value = "ye"
        elif letter in "ьъ" and following in VOWELS:
            # The soft sign before е, ё, ю, я already yields a "y" from the
            # vowel; before и and о it is written "y".
            value = "y" if following in "ио" else ""
        else:
            value = LETTERS[letter]

        output.append(value)

    text = "".join(output)

    # -ий / -ый adjective endings: "skiy" -> "sky", "nyy" -> "ny".
    text = re.sub(r"iy$", "y", text)
    text = re.sub(r"yy$", "y", text)
    # Plural -ые: "Naberezhnyye" -> "Naberezhnye".
    text = re.sub(r"yye$", "ye", text)

    if word[:1].isupper():
        text = text[:1].upper() + text[1:]

    return text


def romanize(text):
    """Romanize a phrase, word by word, keeping hyphens and spaces."""
    return re.sub(r"[А-Яа-яЁё]+", lambda match: romanize_word(match.group(0)), text)


def title_case(text):
    return re.sub(
        r"(^|[\s\-(])([a-z])",
        lambda match: match.group(1) + match.group(2).upper(),
        text,
    )


def romanize_place(place):
    """English label for a Russian place part."""
    return title_case(romanize(place))


def drop_type_words(place):
    return " ".join(word for word in place.split() if word.lower() not in TYPE_WORDS)


def split_unit(name):
    """Return (place in Russian, "city" or "district"), or raise ValueError."""
    clean = " ".join(name.split())
    lower = clean.lower()

    if lower.startswith("зато "):
        place = clean[5:]

        for prefix in ("городской округ ", "город "):
            if place.lower().startswith(prefix):
                place = place[len(prefix):]

        return place, "city"

    for pattern, kind in UNIT_TYPES:
        if lower.endswith(" " + pattern):
            return drop_type_words(clean[: -len(pattern) - 1]), kind

        if lower.startswith(pattern + " "):
            place = clean[len(pattern) + 1:]

            if place.lower().startswith("город "):
                place = place[6:]

            # "муниципальный округ Надымский район" repeats the type.
            if place.lower().endswith(" район"):
                place = place[: -len(" район")]

            return drop_type_words(place), kind

    raise ValueError(f"No unit type pattern matches {name!r}")
