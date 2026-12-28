"""Moves a project with the assets that its film uses to another computer, as one ZIP file."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import unicodedata
import zipfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from itertools import chain
from pathlib import Path, PurePosixPath

from reelskit.delivery.freshness import project_files
from reelskit.project import origin, workspace
from reelskit.project.assets import (
    MANIFEST_NAME,
    AssetRecord,
    find_record,
    load_manifest,
    merge_records,
    safe_relative_path,
    sha256_file,
)
from reelskit.project.licenses import read_license
from reelskit.project.status import FILE_NAME as STATUS_FILE
from reelskit.project.used_assets import CODE_TYPES, linked_files, used_assets
from reelskit.schema import SpecError
from reelskit.standards import PACK_MAX_BYTES, PACK_MAX_FILES, PACK_MAX_INDEX_BYTES

INDEX = "pack.json"
FORMAT = 1
SUFFIX = ".reelpack.zip"
FILM_FILES = ("film.json", "motion.json", "reel.json")
FONT_TYPES = frozenset({".otf", ".ttf", ".woff", ".woff2"})
_SECRET_TYPES = frozenset({".env", ".key", ".pem", ".p12", ".pfx"})
_LEFTOVER_TYPES = frozenset({".bak", ".log", ".orig", ".swp", ".tmp"})
_SECRET_NAME = re.compile(r"(^|[-_. ])(cookies?|secrets?|credentials?|passwords?|token)([-_. ]|$)", re.IGNORECASE)
_SECRET_NAME_TYPES = frozenset({"", ".ini", ".json", ".toml", ".txt", ".yaml", ".yml"})
_THEME_USE = re.compile(r"""--brand-|["']brand\.""")
_RESERVED = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)
_FORBIDDEN = re.compile(r'[\x00-\x1f<>:"|?*\\]')
_SHA = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True, slots=True)
class Item:
    """A file of a pack. ``content`` replaces the bytes of the source, when the copy must differ."""

    path: str
    source: Path
    size: int
    sha256: str
    content: bytes | None = None


@dataclass(frozen=True, slots=True)
class Plan:
    project: str
    items: tuple[Item, ...]
    manifests: dict[str, list[dict[str, object]]]
    left_out: tuple[tuple[str, str], ...]
    warnings: tuple[str, ...]

    @property
    def size(self) -> int:
        return sum(item.size for item in self.items)


@dataclass(frozen=True, slots=True)
class Pack:
    """The checked index of a pack."""

    project: str
    files: dict[str, tuple[int, str]]
    manifests: dict[str, list[AssetRecord]]


def _private(file: Path) -> str:
    """Say why a file never goes into a pack, or return ""."""
    name, kind = file.name.lower(), file.suffix.lower()
    if name == workspace.EVENTS.name:
        return "the event log"
    if kind in _SECRET_TYPES or (kind in _SECRET_NAME_TYPES and _SECRET_NAME.search(file.stem)):
        return "it can hold a password or a key"
    if kind in _LEFTOVER_TYPES or name.endswith("~"):
        return "a temporary file or a backup"
    return ""


def _film_files(project: Path, root: Path) -> list[Path]:
    """Return the files that the film uses, from its film files and from the names in its code."""
    own = list(project_files(project))
    films = [project / "data" / name for name in FILM_FILES if (project / "data" / name).is_file()]
    used = [root / file for film in films for file in used_assets(film, root).files]
    return [*used, *sorted(linked_files([path for path in own if path.suffix.lower() in CODE_TYPES], root))]


def _uses_theme(files: Sequence[Path]) -> bool:
    return any(
        _THEME_USE.search(path.read_text(encoding="utf-8", errors="replace"))
        for path in files
        if path.suffix.lower() in CODE_TYPES and path.name != MANIFEST_NAME and path.is_file()
    )


def _license_warning(path: str, record: AssetRecord | None) -> str:
    font = PurePosixPath(path).suffix.lower() in FONT_TYPES
    note = " A desktop or web font often may not be passed on." if font else ""
    if record is None or not record.license.strip():
        return f"{path}: no license is noted, check that you may give this file to another person.{note}"
    if read_license(record.license).known:
        return ""
    return f"{path}: check that the license '{record.license.strip()}' lets you give this file to another person.{note}"


def _item(path: str, source: Path) -> Item:
    if source.suffix.lower() == ".png":
        content = source.read_bytes()
        if content.startswith(origin.PNG_SIGNATURE) and (origin.png_texts(source) or b"eXIf" in content):
            content = origin.without_texts(content)
            return Item(path, source, len(content), hashlib.sha256(content).hexdigest(), content)
    return Item(path, source, source.stat().st_size, sha256_file(source))


def _shared_entry(record: AssetRecord, item: Item) -> dict[str, object]:
    extra = {name: value for name, value in record.extra.items() if name not in origin.PRIVATE_FIELDS}
    sha = item.sha256 if record.sha256 == sha256_file(item.source) else record.sha256
    return replace(record, sha256=sha, extra=extra).to_dict()


def plan(project: Path, root: Path, output: Path | None = None) -> Plan:
    """List what a pack of the project would hold. ``output`` is the results folder, when it is set."""
    root = root.resolve()
    project = (root / project).resolve()
    if project.parent != (root / workspace.PROJECTS).resolve() or not (project / "data").is_dir():
        raise ValueError(f"{project.name} cannot be packed, only a project in {workspace.PROJECTS.as_posix()} can")
    own = [file for file in project_files(project) if file != project / STATUS_FILE]
    results = (root / output / project.name).resolve() if output else None
    used = _film_files(project, root)
    if (root / workspace.THEME).is_file() and _uses_theme([*own, *used]):
        used.append(root / workspace.THEME)
    chosen: dict[str, Path] = {}
    left_out: dict[str, str] = {}
    for file in chain(own, used):
        file = Path(file)
        if results and file.resolve().is_relative_to(results):
            continue
        if not file.is_relative_to(root):
            left_out[file.as_posix()] = "it is outside this folder"
            continue
        path = file.relative_to(root).as_posix()
        if file.name == MANIFEST_NAME:
            continue
        if Path(os.path.abspath(file)) != file.resolve():
            left_out[path] = "it is a link or lies behind one"
        elif reason := _private(file):
            left_out[path] = reason
        elif not file.is_file():
            left_out[path] = "it cannot be read"
        elif not (file.is_relative_to(project) or file.is_relative_to(root / workspace.ASSETS)):
            left_out[path] = f"it is not in this project or in {workspace.ASSETS.as_posix()}"
        else:
            chosen[path] = file
    items = tuple(_item(path, file) for path, file in sorted(chosen.items()))
    manifests: dict[str, list[dict[str, object]]] = {}
    warnings: list[str] = []
    for item in items:
        found = find_record(root, item.source)
        if found:
            manifests.setdefault(found[0].as_posix(), []).append(_shared_entry(found[1], item))
        shared = not item.source.is_relative_to(project) and item.source != root / workspace.THEME
        if found or shared or item.source.suffix.lower() in FONT_TYPES:
            warnings += filter(None, [_license_warning(item.path, found[1] if found else None)])
    return Plan(
        project.relative_to(root).as_posix(), items, manifests, tuple(sorted(left_out.items())), tuple(warnings)
    )


def write(planned: Plan, target: Path) -> None:
    """Write the ZIP file. A failed write leaves no file."""
    index = {
        "format": FORMAT,
        "project": planned.project,
        "files": [{"path": item.path, "size": item.size, "sha256": item.sha256} for item in planned.items],
        "manifests": [{"path": path, "assets": assets} for path, assets in sorted(planned.manifests.items())],
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    unfinished = target.with_name(f".{target.name}.part")
    try:
        with zipfile.ZipFile(unfinished, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(INDEX, json.dumps(index, ensure_ascii=False, indent=2))
            for item in planned.items:
                if item.content is None:
                    archive.write(item.source, item.path)
                else:
                    archive.writestr(item.path, item.content)
        unfinished.replace(target)
    finally:
        unfinished.unlink(missing_ok=True)


def _bad(why: str) -> ValueError:
    return ValueError(f"the pack is not safe or is damaged, so nothing was unpacked. {why}")


def _checked_path(value: object, project: str) -> str:
    """Accept only a plain path below the project of the pack or below the assets folder."""
    if not isinstance(value, str):
        raise _bad("a path is not a text")
    parts = value.split("/")
    for part in parts:
        if (
            not part
            or part.startswith(".")
            or part.endswith((".", " "))
            or _FORBIDDEN.search(part)
            or _RESERVED.fullmatch(part)
        ):
            raise _bad(f"the path {value!r} is not allowed")
    if not value.startswith((f"{project}/", f"{workspace.ASSETS.as_posix()}/")):
        raise _bad(f"the path {value!r} leads out of the project and the assets")
    return value


def _key(path: str) -> str:
    return unicodedata.normalize("NFC", path).casefold()


def _read_index(archive: zipfile.ZipFile) -> Pack:
    try:
        info = archive.getinfo(INDEX)
    except KeyError:
        raise _bad(f"there is no {INDEX}") from None
    if info.file_size > PACK_MAX_INDEX_BYTES:
        raise _bad(f"{INDEX} is too big")
    index = json.loads(archive.read(info).decode("utf-8"))
    if not isinstance(index, dict) or index.get("format") != FORMAT:
        raise _bad("this version cannot read its format")
    project = index["project"]
    home = f"{workspace.PROJECTS.as_posix()}/"
    if not isinstance(project, str) or not project.startswith(home) or "/" in project[len(home) :]:
        raise _bad("the project is not in work/projects")
    _checked_path(f"{project}/x", project)
    files: dict[str, tuple[int, str]] = {}
    seen: set[str] = set()
    for entry in index["files"]:
        path = _checked_path(entry["path"], project)
        size, sha = entry["size"], entry["sha256"]
        if PurePosixPath(path).name.lower() == MANIFEST_NAME or _key(path) in seen:
            raise _bad(f"the path {path!r} is there twice or is a manifest")
        if type(size) is not int or size < 0 or not isinstance(sha, str) or not _SHA.fullmatch(sha):
            raise _bad(f"the entry of {path!r} is wrong")
        seen.add(_key(path))
        files[path] = size, sha
    if len(files) > PACK_MAX_FILES or sum(size for size, _ in files.values()) > PACK_MAX_BYTES:
        raise _bad("it holds more files or bytes than a pack can")
    if any(_key(str(parent)) in seen for path in files for parent in PurePosixPath(path).parents):
        raise _bad("a file is also a folder")
    manifests: dict[str, list[AssetRecord]] = {}
    for manifest in index["manifests"]:
        path = _checked_path(manifest["path"], project)
        if PurePosixPath(path).name != MANIFEST_NAME:
            raise _bad(f"{path!r} is not a manifest")
        records = [AssetRecord.from_dict(item) for item in manifest["assets"]]
        for record in records:
            safe_relative_path(record.path)
        manifests[path] = records
    return Pack(project, files, manifests)


def read(file: Path) -> Pack:
    """Check the whole pack before anything is written."""
    try:
        with zipfile.ZipFile(file) as archive:
            pack = _read_index(archive)
            members = [info for info in archive.infolist() if info.filename != INDEX]
            if sorted(info.filename for info in members) != sorted(pack.files):
                raise _bad("its files do not match its list")
            for info in members:
                if stat.S_ISLNK(info.external_attr >> 16):
                    raise _bad(f"{info.filename!r} is a link")
                if info.file_size != pack.files[info.filename][0]:
                    raise _bad(f"{info.filename!r} has another size than listed")
    except zipfile.BadZipFile as error:
        raise _bad(f"not a ZIP file ({error})") from None
    except (KeyError, TypeError, UnicodeError, json.JSONDecodeError, RecursionError, SpecError) as error:
        raise _bad(f"{INDEX} cannot be read ({type(error).__name__})") from None
    return pack


def _target(root: Path, path: str) -> Path:
    """Return the place of a file. A link must not lead it out of the project or the assets folder."""
    parts = PurePosixPath(path).parts
    anchor = root.joinpath(*parts[: 3 if path.startswith(f"{workspace.PROJECTS.as_posix()}/") else 2])
    target = root.joinpath(*parts)
    if target.is_symlink() or not target.parent.resolve().is_relative_to(anchor.resolve()):
        raise _bad(f"a link leads {path!r} to another place")
    if target.is_dir() or any(parent.is_file() for parent in target.parents if parent.is_relative_to(root)):
        raise _bad(f"{path!r} is a folder here, or one of its folders is a file")
    return target


def differing(pack: Pack, root: Path) -> list[str]:
    """Return the files that are already here with other content."""
    places = {path: _target(root, path) for path in chain(pack.files, pack.manifests)}
    return [
        path for path, (_, sha) in pack.files.items() if places[path].is_file() and sha256_file(places[path]) != sha
    ]


def _copy_checked(archive: zipfile.ZipFile, path: str, expected: tuple[int, str], target: Path) -> None:
    size, sha = expected
    digest, left = hashlib.sha256(), size
    with archive.open(path) as source, target.open("wb") as copy:
        while chunk := source.read(1 << 20):
            left -= len(chunk)
            if left < 0:
                raise _bad(f"{path!r} is bigger than listed")
            digest.update(chunk)
            copy.write(chunk)
    if left or digest.hexdigest() != sha:
        raise _bad(f"the content of {path!r} does not match its checksum")


def _merged(root: Path, manifest: str, incoming: list[AssetRecord], replaced: set[str]) -> None:
    folder = (root / manifest).parent
    prefix = folder.relative_to(root).as_posix()
    merge_records(folder, incoming, {record.path for record in incoming if f"{prefix}/{record.path}" in replaced})


def unpack(file: Path, pack: Pack, root: Path, replaced: Sequence[str]) -> list[str]:
    """Write the files that are new and the ``replaced`` ones, and return them.

    Every file is checked in a temporary folder first, so a damaged pack changes nothing.
    """
    root = root.resolve()
    work = root / workspace.WORK
    work.mkdir(exist_ok=True)
    staging = work / ".unpack"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir()
    try:
        with zipfile.ZipFile(file) as archive:
            for number, (path, expected) in enumerate(pack.files.items()):
                _copy_checked(archive, path, expected, staging / str(number))
        for manifest in pack.manifests:
            if _target(root, manifest).exists():
                load_manifest((root / manifest).parent)
        written = []
        for number, path in enumerate(pack.files):
            target = _target(root, path)
            if target.exists() and path not in replaced:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            (staging / str(number)).replace(target)
            written.append(path)
        for manifest, records in pack.manifests.items():
            _merged(root, manifest, records, set(replaced))
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return written


def code_files(pack: Pack) -> Iterator[str]:
    """Return the files that run when the film is rendered."""
    return (path for path in pack.files if PurePosixPath(path).suffix.lower() in {".py", ".js", ".mjs", ".html"})
