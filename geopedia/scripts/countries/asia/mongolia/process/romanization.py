"""
Romanize Mongolian Cyrillic place names into plain English spelling, and
split the unit type off OSM unit names.

English labels use the conventional English spelling of Mongolian place
names (Ulaanbaatar, Khovsgol, Omnogovi, Govi-Altai, Jargalant), which is
what English Wikipedia and the GeoGuessr map mostly show. It is a
letter-by-letter transliteration using only the letters A-Z:

    - ө -> o and ү -> u lose their marks (Хөвсгөл -> Khovsgol).
    - х -> kh, ж -> j, ц -> ts, ч -> ch, ш -> sh, щ -> shch.
    - й -> i and ь -> i, as in the usual English forms: Хэнтий -> Khentii,
      Говь -> Govi, Манлай -> Manlai.
    - е -> ye, ё -> yo, ю -> yu, я -> ya, э -> e, ы -> y; ъ is dropped.

Words keep the spacing and hyphens of the Mongolian name, and each word is
capitalised: Их тамир -> Ikh Tamir, Говь-Алтай -> Govi-Altai.

Sum and district names in OSM end in a type word, which labels leave out:

    Даланзадгад сум     -> Даланзадгад / Dalanzadgad
    Хан-Уул дүүрэг      -> Хан-Уул / Khan-Uul
"""

import re


LETTERS = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "ye", "ё": "yo",
    "ж": "j", "з": "z", "и": "i", "й": "i", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "ө": "o", "п": "p", "р": "r", "с": "s", "т": "t",
    "у": "u", "ү": "u", "ф": "f", "х": "kh", "ц": "ts", "ч": "ch",
    "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "i", "э": "e",
    "ю": "yu", "я": "ya",
}

# Type words at the end of OSM unit names, and the kind of unit they mark.
UNIT_TYPES = [
    (" сум", "sum"),
    (" дүүрэг", "district"),
]

CYRILLIC_WORD = re.compile(r"[А-Яа-яЁёӨөҮү]+")


def romanize_word(word):
    """Romanize one word and capitalise it."""
    text = "".join(LETTERS.get(letter, letter) for letter in word.lower())

    return text[:1].upper() + text[1:]


def romanize_place(place):
    """English label for a Mongolian place name."""
    text = CYRILLIC_WORD.sub(lambda match: romanize_word(match.group(0)), place)

    if not text.isascii():
        raise ValueError(f"Letters left after romanizing: {place} -> {text}")

    return text


def split_unit(name):
    """Return (place, "sum" | "district" | None) for an OSM unit name."""
    clean = " ".join(name.split())
    lower = clean.lower()

    for suffix, kind in UNIT_TYPES:
        if lower.endswith(suffix):
            return clean[: -len(suffix)], kind

    return clean, None
