"""Downloads a font family with an open license from the public repository of Google Fonts.

https://github.com/google/fonts has one folder for each family. The folder above it says which license the family has.
``METADATA.pb`` in it names the author and the files.
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Iterator
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import NamedTuple
from urllib.parse import quote

from reelskit import download
from reelskit.film.font import FontError
from reelskit.film.font_details import FontDetails, read_details
from reelskit.project.assets import AssetRecord, load_manifest, put_records, safe_relative_path, sha256_file

SITE = "https://raw.githubusercontent.com/google/fonts/main"
PAGES = "https://github.com/google/fonts/tree/main"
SEARCH = "https://fonts.google.com"
MAX_FONT_BYTES = 64 * download.MEGABYTE
FONT_TYPES = frozenset({".otf", ".ttf"})
_LINE = re.compile(r'\s*(?:(?P<key>\w+)\s*(?:(?P<open>\{)|:\s*(?P<value>"(?:[^"\\]|\\.)*"|\S+))|(?P<close>\}))\s*')
_ESCAPE = re.compile(rb"\\([0-7]{3}|.)")


class OpenLicense(NamedTuple):
    name: str
    file: str


LICENSES = {
    "ofl": OpenLicense("SIL Open Font License 1.1", "OFL.txt"),
    "apache": OpenLicense("Apache License 2.0", "LICENSE.txt"),
    "ufl": OpenLicense("Ubuntu Font Licence 1.0", "UFL.txt"),
}


@dataclass(frozen=True, slots=True)
class Family:
    """A family in the repository. ``folder`` starts with the folder of its license, such as ``ofl/inter``."""

    name: str
    author: str
    folder: str
    upright: tuple[str, ...]
    italic: tuple[str, ...]

    @property
    def license(self) -> OpenLicense:
        return LICENSES[self.folder.partition("/")[0]]

    @property
    def page(self) -> str:
        return f"{PAGES}/{self.folder}"


class SavedFont(NamedTuple):
    record: AssetRecord
    details: FontDetails


def _byte(escape: re.Match[bytes]) -> bytes:
    code = escape[1]
    return bytes([int(code, 8) & 0xFF]) if len(code) > 1 else code


def _plain(value: str) -> str:
    """Return a value without its quotes. A letter outside of English can be written as the numbers of its bytes."""
    return _ESCAPE.sub(_byte, value.removeprefix('"').removesuffix('"').encode()).decode("utf-8", "replace")


def _fields(text: str) -> Iterator[tuple[str, str]]:
    """Read ``key: value`` pairs. The name of a value in a block starts with the block, as in ``fonts.weight``."""
    blocks: list[str] = []
    for line in text.splitlines():
        found = _LINE.fullmatch(line)
        if found is None:
            continue
        if found["close"]:
            del blocks[-1:]
        elif found["open"]:
            blocks.append(found["key"])
        else:
            yield ".".join([*blocks, found["key"]]), _plain(found["value"])


def _file_name(name: str) -> str:
    """Refuse a name that leads to another folder, because it comes from the internet."""
    path = safe_relative_path(name)
    if len(path.parts) != 1 or path.suffix.lower() not in FONT_TYPES:
        raise ValueError(f"the list of font files has a name that is not allowed: {name}")
    return name


def read_family(text: str, folder: str) -> Family:
    fields = list(_fields(text))
    single = dict(fields)
    styles = [value for key, value in fields if key == "fonts.style"]
    files = [_file_name(value) for key, value in fields if key == "fonts.filename"]
    if not files or len(files) != len(styles):
        raise ValueError(f"the list of font files in {PAGES}/{folder} cannot be read")
    upright = tuple(name for name, style in zip(files, styles, strict=True) if style != "italic")
    italic = tuple(name for name in files if name not in upright)
    return Family(single.get("name", folder), single.get("designer", ""), folder, upright, italic)


def find(name: str) -> Family:
    """Look for a family by its name. Its folder has only the small letters and the digits of the name."""
    short = re.sub(r"[^a-z0-9]", "", name.lower())
    for license_folder in LICENSES if short else ():
        folder = f"{license_folder}/{short}"
        try:
            return read_family(download.read(f"{SITE}/{folder}/METADATA.pb").decode("utf-8", "replace"), folder)
        except download.DownloadError as error:
            if error.status != HTTPStatus.NOT_FOUND:
                raise
    raise ValueError(f"no open font has the name '{name}', look for its exact name on {SEARCH}")


def _fetch(family: Family, files: tuple[str, ...], folder: Path) -> dict[str, FontDetails]:
    """Download the license text first, so that no font is ever there without it."""
    download.save(f"{SITE}/{family.folder}/{family.license.file}", folder / family.license.file, download.MEGABYTE)
    details = {}
    for name in files:
        download.save(f"{SITE}/{family.folder}/{quote(name)}", folder / name, MAX_FONT_BYTES)
        try:
            details[name] = read_details(folder / name)
        except FontError as error:
            raise ValueError(f"the downloaded file {name} {error}, so nothing was saved") from None
    return details


def _changed(new: Path, old: Path) -> list[str]:
    """Name the files in the old folder that would get other content."""
    return [
        path.name
        for path in sorted(new.iterdir())
        if (old / path.name).is_file() and sha256_file(old / path.name) != sha256_file(path)
    ]


def _record(family: Family, details: FontDetails, file: Path, assets: Path) -> AssetRecord:
    license_text = file.with_name(family.license.file).relative_to(assets).as_posix()
    return AssetRecord(
        id="",
        kind="font",
        path=file.relative_to(assets).as_posix(),
        sha256=sha256_file(file),
        license=family.license.name,
        source=family.page,
        extra={
            "title": family.name,
            "author": family.author,
            "version": details.version,
            "license_file": license_text,
        },
    )


def add(family: Family, assets: Path, *, italic: bool = False, overwrite: bool = False) -> list[SavedFont]:
    """Save the fonts and the license text in a folder of their own, and write their entries in the manifest."""
    load_manifest(assets)
    folder = assets / "fonts" / family.folder.partition("/")[2]
    files = family.upright + (family.italic if italic or not family.upright else ())
    folder.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".download-", dir=folder.parent) as temporary:
        details = _fetch(family, files, Path(temporary))
        changed = _changed(Path(temporary), folder)
        if changed and not overwrite:
            raise FileExistsError(f"{folder.name}/ holds other content in {', '.join(changed)}, add --replace")
        folder.mkdir(exist_ok=True)
        for path in Path(temporary).iterdir():
            path.replace(folder / path.name)
    records = put_records(assets, [_record(family, details[name], folder / name, assets) for name in files])
    return [SavedFont(record, details[name]) for record, name in zip(records, files, strict=True)]
