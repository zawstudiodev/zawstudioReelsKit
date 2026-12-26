"""The letters of languages, to say which of them a font can write.

The letters are the main ones of each language in Unicode CLDR 49 (https://cldr.unicode.org), checked on 2026-12-26.
"""

from __future__ import annotations

from reelskit.film.font import Font

_LATIN = "abcdefghijklmnopqrstuvwxyz"
_CYRILLIC = "абвгдежзиклмнопрстуфхцчш"
POLISH = "Polish"
_LETTERS = {
    "English": _LATIN,
    POLISH: f"{_LATIN}ąćęłńóśźż",
    "Bulgarian": f"{_CYRILLIC}йщъьюя",
    "Croatian": f"{_LATIN}čćđšž",
    "Czech": f"{_LATIN}áčďéěíňóřšťúůýž",
    "Danish": f"{_LATIN}æøå",
    "Dutch": f"{_LATIN}áäéëíïóöúü",
    "Estonian": f"{_LATIN}šžõäöü",
    "Finnish": f"{_LATIN}šžåäö",
    "French": f"{_LATIN}àâæçéèêëîïôœùûüÿ",
    "German": f"{_LATIN}äöüß",
    "Greek": "αάβγδεέζηήθιίϊΐκλμνξοόπρσςτυύϋΰφχψωώ",
    "Hungarian": f"{_LATIN}áéíóöőúüű",
    "Italian": f"{_LATIN}àéèìòù",
    "Latvian": f"{_LATIN}āčēģīķļņšūž",
    "Lithuanian": f"{_LATIN}ąčęėįšųūž",
    "Norwegian": f"{_LATIN}àéóòôæøå",
    "Portuguese": f"{_LATIN}áàâãçéêíóôõú",
    "Romanian": f"{_LATIN}ăâîșț",
    "Russian": f"{_CYRILLIC}ёйщъыьэюя",
    "Serbian": f"{_CYRILLIC}ђјљњћџ",
    "Slovak": f"{_LATIN}áäčďéíĺľňóôŕšťúýž",
    "Slovenian": f"{_LATIN}čšž",
    "Spanish": f"{_LATIN}áéíñóúü",
    "Swedish": f"{_LATIN}àéåäö",
    "Turkish": f"{_LATIN}çğıİöşü",
    "Ukrainian": f"{_CYRILLIC}ґєіїйщьюяʼ",
    "Vietnamese": f"{_LATIN}àảãáạăằẳẵắặâầẩẫấậđèẻẽéẹêềểễếệìỉĩíịòỏõóọôồổỗốộơờởỡớợùủũúụưừửữứựỳỷỹýỵ",
}
LANGUAGES = tuple(_LETTERS)


def letters(language: str) -> str:
    """Return the small and the capital letters of a language."""
    small = _LETTERS[language]
    capitals = "".join(char.upper() for char in small if len(char.upper()) == 1)
    return "".join(dict.fromkeys(small + capitals))


def missing_letters(font: Font) -> dict[str, list[str]]:
    """Return the letters of every language that the font does not have.

    A letter that has to be put together from parts counts as missing, because its accent is often in a wrong place.
    """
    return {language: [letter for letter in letters(language) if not font.glyph(ord(letter))] for language in LANGUAGES}
