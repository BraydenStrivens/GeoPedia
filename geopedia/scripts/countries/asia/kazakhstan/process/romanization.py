"""
Romanize Kazakh place names into plain English spelling, and split the
unit type off Kazakh unit names.

English labels use the conventional English spelling of Kazakh place names
(Shymkent, Karagandy, Oskemen, Taldykorgan), which is what English
Wikipedia and the GeoGuessr map mostly show. It is a letter-by-letter
transliteration from Kazakh Cyrillic, using only the letters A-Z:

    - The Kazakh-only letters lose their marks: ә -> a, ғ -> g, қ -> k,
      ң -> n, ө -> o, ұ -> u, ү -> u, һ -> h, і -> i.
    - ж -> zh, х -> kh, ц -> ts, ч -> ch, ш -> sh, щ -> shch, ю -> yu,
      я -> ya, ё -> yo, й -> y, ы -> y, у -> u, е and э -> e.
    - ь and ъ are dropped.
    - Russian adjective endings in a few Russian-origin names follow the
      Russia quizzes: -ое -> -oye (Глубокое -> Glubokoye), -ый -> -y
      (Рудный -> Rudny).

Names with an established English form that the letters don't give
(Байқоңыр -> Baikonur) come from overrides in the process script.

Unit names in OSM end in a type word, which labels leave out:

    Талас ауданы                    -> Талас / Talas (district)
    Ақтөбе Қ.Ә.                     -> Ақтөбе / Aktobe (city)
    Орал қалалық әкімдігі           -> Орал / Oral (city)
    Тараз қаласының әкімшілігі      -> Тараз / Taraz (city)

Names with no type word raise an error, so they can be given an override.
"""

import re


LETTERS = {
    "а": "a", "ә": "a", "б": "b", "в": "v", "г": "g", "ғ": "g", "д": "d",
    "е": "e", "ё": "yo", "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k",
    "қ": "k", "л": "l", "м": "m", "н": "n", "ң": "n", "о": "o", "ө": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ұ": "u", "ү": "u",
    "ф": "f", "х": "kh", "һ": "h", "ц": "ts", "ч": "ch", "ш": "sh",
    "щ": "shch", "ъ": "", "ы": "y", "і": "i", "ь": "", "э": "e", "ю": "yu",
    "я": "ya",
}

# Type words at the end of OSM unit names, and the kind of unit they mark.
# Longer suffixes come first so "қалалық әкімшілігі" is not read as a
# shorter one.
UNIT_TYPES = [
    (" қаласының әкімшілігі", "city"),
    (" қалалық әкімшілігі", "city"),
    (" қалалық әкімдігі", "city"),
    (" қ.ә.", "city"),
    (" қаласы", "city"),
    (" ауданы", "district"),
    (" облысы", "region"),
]


def romanize_word(word):
    """Romanize one word, keeping the capitalisation of its first letter."""
    lower = word.lower()
    text = "".join(LETTERS.get(letter, letter) for letter in lower)

    # Russian-origin adjective names: Глубокое -> Glubokoye, Рудный -> Rudny.
    text = re.sub(r"oe$", "oye", text)
    text = re.sub(r"yy$", "y", text)

    if word[:1].isupper():
        text = text[:1].upper() + text[1:]

    return text


def romanize(text):
    """Romanize a phrase word by word, keeping hyphens and spaces."""
    return re.sub(
        r"[А-Яа-яЁёӘәҒғҚқҢңӨөҰұҮүҺһІі]+",
        lambda match: romanize_word(match.group(0)),
        text,
    )


def title_case(text):
    return re.sub(
        r"(^|[\s\-(])([a-z])",
        lambda match: match.group(1) + match.group(2).upper(),
        text,
    )


def romanize_place(place):
    """English label for a Kazakh place name."""
    return title_case(romanize(place))


def split_unit(name):
    """Return (place in Kazakh, "city" | "district" | "region"), or raise ValueError."""
    clean = " ".join(name.split())
    lower = clean.lower()

    for suffix, kind in UNIT_TYPES:
        if lower.endswith(suffix):
            return clean[: -len(suffix)], kind

    raise ValueError(f"No unit type in name: {name}")
