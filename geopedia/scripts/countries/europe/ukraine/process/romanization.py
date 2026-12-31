"""
Romanize Ukrainian place names with Ukraine's official transliteration
(Cabinet of Ministers Resolution No. 55 of 27 January 2010), the system
used on Ukrainian road signs and in passports:

    - г -> h, ґ -> g, х -> kh, ж -> zh, ц -> ts, ч -> ch, ш -> sh,
      щ -> shch, и -> y, і -> i.
    - є, ї, й, ю, я are ye, yi, y, yu, ya at the start of a word and
      ie, i, i, iu, ia elsewhere (Єнакієве -> Yenakiieve,
      Яготин -> Yahotyn, Мар'їнка -> Marinka).
    - зг -> zgh, to tell it apart from ж (Згурівка -> Zghurivka).
    - ь and the apostrophe are dropped (Кам'янець -> Kamianets).

Each word, and each part of a hyphenated word, is capitalised:
Кам'янець-Подільський -> Kamianets-Podilskyi.

Unit names in OSM end in a type word, which labels leave out:

    Бучанський район                -> Бучанський / Buchanskyi (raion)
    Прилуцька міська громада         -> Прилуцька / Prylutska (hromada)
"""

import re


LETTERS = {
    "а": "a", "б": "b", "в": "v", "г": "h", "ґ": "g", "д": "d", "е": "e",
    "є": "ie", "ж": "zh", "з": "z", "и": "y", "і": "i", "ї": "i", "й": "i",
    "к": "k", "л": "l", "м": "m", "н": "n", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "shch", "ь": "", "ю": "iu", "я": "ia",
}

# Spellings of є, ї, й, ю, я at the start of a word.
INITIAL_LETTERS = {"є": "ye", "ї": "yi", "й": "y", "ю": "yu", "я": "ya"}

APOSTROPHES = "'’ʼ`"

# A word: Ukrainian letters, with apostrophes inside it.
CYRILLIC_WORD = re.compile(rf"[А-ЩЬЮЯЄІЇҐа-щьюяєіїґ][А-ЩЬЮЯЄІЇҐа-щьюяєіїґ{APOSTROPHES}]*")

# Type words at the end of OSM unit names, and the kind of unit they mark.
UNIT_TYPES = [
    (" міська громада", "hromada"),
    (" селищна громада", "hromada"),
    (" сільська громада", "hromada"),
    (" район", "raion"),
    (" область", "oblast"),
]


def romanize_word(word):
    """Romanize one word (no spaces or hyphens) and capitalise it."""
    lower = "".join(letter for letter in word.lower() if letter not in APOSTROPHES)
    letters = []

    for index, letter in enumerate(lower):
        if index == 0 and letter in INITIAL_LETTERS:
            letters.append(INITIAL_LETTERS[letter])
        elif letter == "г" and index > 0 and lower[index - 1] == "з":
            letters.append("gh")
        else:
            letters.append(LETTERS.get(letter, letter))

    text = "".join(letters)

    return text[:1].upper() + text[1:]


def romanize_place(place):
    """English label for a Ukrainian place name."""
    text = CYRILLIC_WORD.sub(lambda match: romanize_word(match.group(0)), place)

    if not text.isascii():
        raise ValueError(f"Letters left after romanizing: {place} -> {text}")

    return text


def split_unit(name):
    """Return (place, "hromada" | "raion" | "oblast" | None) for an OSM unit name."""
    clean = " ".join(name.split())
    lower = clean.lower()

    for suffix, kind in UNIT_TYPES:
        if lower.endswith(suffix):
            return clean[: -len(suffix)], kind

    return clean, None


if __name__ == "__main__":
    import sys

    sys.stdout.reconfigure(encoding="utf-8")

    # Examples from the resolution and common names.
    EXAMPLES = {
        "Алушта": "Alushta", "Згорани": "Zghorany", "Єнакієве": "Yenakiieve",
        "Гайсин": "Haisyn", "Ґорґани": "Gorgany", "Короп'є": "Koropie",
        "Їжакевич": "Yizhakevych", "Кадиївка": "Kadyivka", "Йосипівка": "Yosypivka",
        "Стрий": "Stryi", "Олексій": "Oleksii", "Юрій": "Yurii", "Корюківка": "Koriukivka",
        "Яготин": "Yahotyn", "Ічня": "Ichnia", "Розгон": "Rozghon", "Знам'янка": "Znamianka",
        "Біла Церква": "Bila Tserkva", "Київ": "Kyiv", "Запоріжжя": "Zaporizhzhia",
        "Кам’янець-Подільський": "Kamianets-Podilskyi", "Харків": "Kharkiv",
    }

    for source, expected in EXAMPLES.items():
        result = romanize_place(source)
        status = "ok" if result == expected else "MISMATCH"
        print(f"  {status:8} {source} -> {result} (expected {expected})")

        if result != expected:
            raise ValueError(f"{source}: {result} != {expected}")
