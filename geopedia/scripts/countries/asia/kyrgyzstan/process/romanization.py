"""
Romanize Kyrgyz place names into plain English spelling, and split the
unit type off Kyrgyz unit names.

English labels are a letter-by-letter transliteration of the Kyrgyz
Cyrillic name, using only the letters A-Z, so they match the Kyrgyz on
signs (Ysyk-Kol, Ozgon, Suluktu) rather than the Russian-based English
forms (Issyk-Kul, Uzgen, Sulukta):

    - ө -> o and ү -> u lose their marks (Таш-Көмүр -> Tash-Komur).
    - ң -> ng (Тоң -> Tong, Чоң-Алай -> Chong-Alay), but n before г and к
      (Көк-Жаңгак -> Kok-Jangak).
    - ж -> j (Жалал-Абад -> Jalal-Abad), х -> kh, ц -> ts, ч -> ch,
      ш -> sh, щ -> shch, ю -> yu, я -> ya, ё -> yo, й -> y, ы -> y.
    - ь and ъ are dropped (Октябрь -> Oktyabr).

Words keep the spacing and hyphens of the Kyrgyz name, and each word is
capitalised: Тогуз-торо -> Toguz-Toro, Биринчи май -> Birinchi May.

Unit names in OSM end in a type word, which labels leave out:

    Аксы району      -> Аксы / Aksy (district)
    Каракол шаары    -> Каракол / Karakol (city)
    Баткен облусу    -> Баткен / Batken (region)

Names with no type word return no kind, so they can be given an override.
"""

import re


LETTERS = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "yo",
    "ж": "j", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "ң": "ng", "о": "o", "ө": "o", "п": "p", "р": "r", "с": "s",
    "т": "t", "у": "u", "ү": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ъ": "", "ы": "y", "ь": "",
    "э": "e", "ю": "yu", "я": "ya",
}

# Type words at the end of OSM unit names, and the kind of unit they mark.
UNIT_TYPES = [
    (" району", "district"),
    (" шаары", "city"),
    (" облусу", "region"),
]

CYRILLIC_WORD = re.compile(r"[А-Яа-яЁёҢңӨөҮү]+")


def romanize_word(word):
    """Romanize one word and capitalise it."""
    lower = word.lower()
    letters = []

    for index, letter in enumerate(lower):
        following = lower[index + 1: index + 2]

        if letter == "ң" and following in ("г", "к"):
            letters.append("n")
        else:
            letters.append(LETTERS.get(letter, letter))

    text = "".join(letters)

    return text[:1].upper() + text[1:]


def romanize_place(place):
    """English label for a Kyrgyz place name."""
    text = CYRILLIC_WORD.sub(lambda match: romanize_word(match.group(0)), place)

    if not text.isascii():
        raise ValueError(f"Letters left after romanizing: {place} -> {text}")

    return text


def split_unit(name):
    """Return (place, "district" | "city" | "region" | None) for an OSM unit name."""
    clean = " ".join(name.split())
    lower = clean.lower()

    for suffix, kind in UNIT_TYPES:
        if lower.endswith(suffix):
            return clean[: -len(suffix)], kind

    return clean, None
