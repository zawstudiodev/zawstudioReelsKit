"""Unpacks a package from ``reels pack``. It can come from anybody, so every path and sum is checked first."""

from __future__ import annotations

import json
import shutil
import tempfile
import zipfile
import zlib
from collections import deque
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from reelskit.delivery.output import replacing
from reelskit.project.assets import (
    MANIFEST_NAME,
    AssetRecord,
    load_manifest,
    save_manifest,
    sha256_file,
    with_unique_ids,
)
from reelskit.project.package import VERSION, Index, PackedFile, Summed, path_problems
from reelskit.schema import SpecError, build

LARGEST_LIST = 50 * 10**6
_METHODS = frozenset({zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED})


@dataclass(frozen=True, slots=True)
class Package:
    """An open package whose list, paths and sums are correct."""

    archive: zipfile.ZipFile
    index: Index


@dataclass(frozen=True, slots=True)
class Plan:
    """What happens to every file. ``manifests`` hold the entries of this computer together with the packed ones."""

    new: tuple[str, ...]
    same: tuple[str, ...]
    changed: tuple[str, ...]
    manifests: Mapping[str, Sequence[AssetRecord]]


def _index(archive: zipfile.ZipFile) -> Index:
    names = archive.namelist()
    if names.count(MANIFEST_NAME) != 1 or archive.getinfo(MANIFEST_NAME).file_size > LARGEST_LIST:
        raise zipfile.BadZipFile("no list of files")
    try:
        raw = json.loads(archive.read(MANIFEST_NAME))
    except ValueError as error:
        raise SpecError([f"{MANIFEST_NAME}: invalid JSON: {error}"]) from None
    version = raw.get("version") if isinstance(raw, dict) else None
    if isinstance(version, int) and version > VERSION:
        raise ValueError("the package was made by a newer version of the kit, update reelskit first")
    return build(Index, raw, MANIFEST_NAME)


def _is_intact(archive: zipfile.ZipFile, file: PackedFile) -> bool:
    entry = archive.getinfo(file.path)
    if entry.compress_type not in _METHODS or entry.file_size != file.bytes:
        return False
    with archive.open(entry) as content:
        read = Summed(content)
        deque(read.blocks(), maxlen=0)
    return read.sha256 == file.sha256


def _check(archive: zipfile.ZipFile, index: Index) -> None:
    """Refuse a package before anything is written. Its files must be exactly the ones in its list."""
    paths = [file.path for file in index.files]
    if problems := path_problems(index.project, [*paths, *index.left_out]):
        raise SpecError([f"the package is refused, {problem}" for problem in problems])
    names = [entry.filename for entry in archive.infolist() if not entry.is_dir()]
    if sorted(names) != sorted([MANIFEST_NAME, *paths]):
        raise ValueError("the package is refused, its files are not the ones in its list")
    if broken := [file.path for file in index.files if not _is_intact(archive, file)]:
        raise SpecError([f"the package is refused, {path}: SHA-256 does not match its list" for path in broken])


def _shown(problem: str) -> str:
    """Replace the characters that can change a terminal, because a package can hold any text."""
    return "".join(char if char.isprintable() else "?" for char in problem)


@contextmanager
def opened(file: Path) -> Iterator[Package]:
    """Open a package and check all of it. Nothing of it is written before."""
    if not file.is_file():
        raise FileNotFoundError(f"no such file: {file}")
    try:
        with zipfile.ZipFile(file) as archive:
            index = _index(archive)
            _check(archive, index)
            yield Package(archive, index)
    except SpecError as error:
        raise SpecError(list(map(_shown, error.problems))) from None
    except zipfile.BadZipFile, zlib.error, EOFError:
        raise ValueError(f"cannot read {file}: it is damaged or not a package from `reels pack`") from None


def _packed_records(package: Package, path: str) -> list[AssetRecord]:
    """Read the entries of the packed files. An entry of any other file could change what this computer knows."""
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / MANIFEST_NAME).write_bytes(package.archive.read(path))
        records = load_manifest(Path(folder))
    packed = {file.path for file in package.index.files}
    return [record for record in records if f"{path.removesuffix(MANIFEST_NAME)}{record.path}" in packed]


def _merged(present: Sequence[AssetRecord], packed: Sequence[AssetRecord]) -> list[AssetRecord]:
    """Add the packed entries. An entry of this computer stays when it describes the same file and has a license."""
    known = {record.path: record for record in present}
    added = {
        record.path: record
        for record in packed
        if (own := known.get(record.path)) is None
        or own.sha256 != record.sha256
        or (record.license.strip() and not own.license.strip())
    }
    return with_unique_ids([*(record for record in present if record.path not in added), *added.values()])


def plan(package: Package, target: Path) -> Plan:
    """Compare the package with the files that are already in the folder, without a change."""
    groups: dict[str, list[str]] = {"new": [], "same": [], "changed": []}
    manifests: dict[str, Sequence[AssetRecord]] = {}
    for file in package.index.files:
        place = target / file.path
        shared = not file.path.startswith(f"{package.index.project}/")
        if place.is_dir():
            raise ValueError(f"{file.path} cannot be unpacked, there is a folder with this name")
        if shared and place.name == MANIFEST_NAME:
            present = load_manifest(place.parent)
            merged = _merged(present, _packed_records(package, file.path))
            if merged != present:
                manifests[file.path] = merged
        else:
            state = "new" if not place.exists() else "same" if sha256_file(place) == file.sha256 else "changed"
            groups[state].append(file.path)
    return Plan(tuple(groups["new"]), tuple(groups["same"]), tuple(groups["changed"]), manifests)


def _require_space(package: Package, paths: Sequence[str], target: Path) -> None:
    sizes = {file.path: file.bytes for file in package.index.files}
    folder = next(parent for parent in (target, *target.parents) if parent.is_dir())
    if sum(map(sizes.__getitem__, paths)) > shutil.disk_usage(folder).free:
        raise OSError(f"{target.resolve()} is on a disk with too little free space for this package")


def extract(package: Package, steps: Plan, target: Path) -> None:
    """Write the new and the changed files. Each one appears under its name only when it is complete."""
    paths = (*steps.new, *steps.changed)
    _require_space(package, paths, target)
    for path in paths:
        with (
            replacing(target / path) as unfinished,
            package.archive.open(path) as source,
            unfinished.open("wb") as file,
        ):
            shutil.copyfileobj(source, file)
    for path, records in steps.manifests.items():
        save_manifest((target / path).parent, list(records))
