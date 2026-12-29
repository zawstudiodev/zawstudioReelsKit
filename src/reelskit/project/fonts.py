"""Open fonts from the Google Fonts repository, kept in the assets folder with their license."""

from __future__ import annotations

import hashlib
import re
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote

from reelskit.film.font import Font, FontError, font_version, load_font
from reelskit.project import assets
from reelskit.work_folder import work_folder

REPOSITORY = "https://raw.githubusercontent.com/google/fonts/main"
LICENSES = {
    "ofl": ("OFL.txt", "SIL Open Font License 1.1"),
    "apache": ("LICENSE.txt", "Apache License 2.0"),
    "ufl": ("UFL.txt", "Ubuntu Font License 1.0"),
}
MAX_DOWNLOAD_BYTES = 40 * 1024 * 1024
TIMEOUT_S = 60
_NAME = re.compile(r"[A-Za-z0-9]+(?: [A-Za-z0-9]+)*")
_FILE = re.compile(r'^\s*filename:\s*"([^"/\\]+\.(?:ttf|otf))"', re.MULTILINE)

_LATIN = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_CYRILLIC = "абвгдежзийклмнопрстуфхцчшщъыьэюяАБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"
POLISH = "ąćęłńóśźżĄĆĘŁŃÓŚŹŻ"
LANGUAGES = {
    "English": _LATIN,
    "German": _LATIN + "äöüßÄÖÜ",
    "French": _LATIN + "àâæçéèêëîïôœùûüÿÀÂÆÇÉÈÊËÎÏÔŒÙÛÜŸ",
    "Spanish": _LATIN + "áéíñóúü¿¡ÁÉÍÑÓÚÜ",
    "Czech": _LATIN + "áčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ",
    "Ukrainian": "абвгґдеєжзиіїйклмнопрстуфхцчшщьюяАБВГҐДЕЄЖЗИІЇЙКЛМНОПРСТУФХЦЧШЩЬЮЯ",
    "Russian": _CYRILLIC + "ёЁ",
    "Greek": "αβγδεζηθικλμνξοπρστυφχψωΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩάέήίόύώ",
    "Hebrew": "אבגדהוזחטיךכלםמןנסעףפץצקרשת",
    "Arabic": "ابتثجحخدذرزسشصضطظعغفقكلمنهويءآأؤإئةى",
    "Hindi": "अआइईउऊएऐओऔकखगघचछजझटठडढणतथदधनपफबभमयरलवशषसहािीुूेैोौंः्",
}

type Fetch = Callable[[str], bytes | None]


class AddedFont(NamedTuple):
    folder: Path
    records: list[assets.AssetRecord]
    polish_missing: list[str]
    languages: list[str]


def download(url: str) -> bytes | None:
    """Return the content of an HTTPS address, or None when there is nothing at it."""
    request = urllib.request.Request(url, headers={"User-Agent": "reels"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as answer:
            data: bytes = answer.read(MAX_DOWNLOAD_BYTES + 1)
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise RuntimeError(f"the download of {url} failed with status {error.code}") from None
    except urllib.error.URLError as error:
        raise RuntimeError(f"the download of {url} failed: {error.reason}") from None
    if len(data) > MAX_DOWNLOAD_BYTES:
        raise RuntimeError(f"{url} is larger than {MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB")
    return data


def _required(fetch: Fetch, url: str) -> bytes:
    data = fetch(url)
    if data is None:
        raise RuntimeError(f"{url} is missing, so nothing was added")
    return data


def _family(fetch: Fetch, slug: str) -> tuple[str, str]:
    for kind in LICENSES:
        address = f"{REPOSITORY}/{kind}/{slug}"
        described = fetch(f"{address}/METADATA.pb")
        if described is not None:
            return address, described.decode("utf-8", errors="replace")
    raise ValueError("Google Fonts has no open family with this name, check it on https://fonts.google.com")


def plain_name(file: str) -> str:
    """Return a file name without the brackets that list the axes of a variable font."""
    path = Path(file)
    return re.sub(r"[^A-Za-z0-9]+", "-", path.stem).strip("-") + path.suffix.lower()


def coverage(fonts: Sequence[Font]) -> tuple[list[str], list[str]]:
    """Return the Polish letters and the languages that every one of the files can draw."""
    missing = [char for char in POLISH if any(font.missing(char) for font in fonts)]
    covered = [name for name, letters in LANGUAGES.items() if not any(font.missing(letters) for font in fonts)]
    if not missing and "English" in covered:
        covered.insert(1, "Polish")
    return missing, covered


def add(root: Path, name: str, fetch: Fetch = download) -> AddedFont:
    """Download a family with its license into ``fonts/<family>`` of the assets folder and write its entries."""
    name = " ".join(name.split())
    if not _NAME.fullmatch(name):
        raise ValueError("a font name has only letters, digits and spaces, such as Inter or Noto Sans")
    slug = name.replace(" ", "").lower()
    folder = root / assets.FOLDERS["font"] / slug
    if folder.exists():
        raise ValueError(f"{folder.name} is already in the fonts folder, so nothing was added")
    address, described = _family(fetch, slug)
    license_file, license_name = LICENSES[address.rsplit("/", 2)[1]]
    files = list(dict.fromkeys(_FILE.findall(described)))
    if not files:
        raise RuntimeError(f"Google Fonts lists no font file for {name}, so nothing was added")
    found = {plain_name(file): f"{address}/{quote(file)}" for file in files}
    found[license_file] = f"{address}/{license_file}"
    content = {file: _required(fetch, url) for file, url in found.items()}
    folder.parent.mkdir(parents=True, exist_ok=True)
    with work_folder(parent=folder.parent) as temporary:
        staged = temporary / slug
        staged.mkdir()
        for file, data in content.items():
            (staged / file).write_bytes(data)
        fonts, entries = [], []
        for file, data in content.items():
            extra = {}
            if file != license_file:
                try:
                    fonts.append(load_font(staged / file))
                except FontError as error:
                    raise RuntimeError(f"the downloaded {file} {error}, so nothing was added") from None
                if version := font_version(staged / file):
                    extra["version"] = version
            path = (folder / file).relative_to(root).as_posix()
            sha = hashlib.sha256(data).hexdigest()
            entries.append(assets.AssetRecord("", "font", path, sha, license_name, found[file], extra=extra))
        staged.rename(folder)
    records = assets.append(root, entries)
    missing, covered = coverage(fonts)
    return AddedFont(folder, records, missing, covered)
