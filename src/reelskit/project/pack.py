"""Packs a project and the shared files that it uses into one ZIP file for another computer."""

from __future__ import annotations

import hashlib
import json
import os
import re
import unicodedata
import zipfile
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from reelskit import __version__
from reelskit.delivery.freshness import project_files
from reelskit.delivery.output import replacing
from reelskit.integrations.tokens import MIN_TOKEN_LENGTH
from reelskit.project.assets import FILE_TYPES, MANIFEST_NAME, AssetRecord, find_record, load_manifest
from reelskit.project.credits import LICENSE_OPTIONAL, NO_LICENSE
from reelskit.project.licenses import read_license
from reelskit.project.package import VERSION, Index, PackedFile, Summed, path_problem, path_problems
from reelskit.project.used_assets import CODE_TYPES, MEDIA_TYPES, linked_files
from reelskit.project.workspace import ASSETS
from reelskit.schema import SpecError

PRIVATE_FIELDS = frozenset({"prompt"})
SECRET_TYPES = frozenset({".cookies", ".env", ".key", ".p12", ".pem", ".pfx"})
SECRET_NAMES = frozenset({"cookies.txt", "id_ed25519", "id_rsa"})
_TOKEN_VARIABLE = re.compile(r"REELS_\w+_TOKEN", re.IGNORECASE)
_TEMPORARY = re.compile(r"\.(bak\d*|part|swp|temp|tmp)$|~$", re.IGNORECASE)
_TEXT_TYPES = CODE_TYPES | {".csv", ".md", ".srt", ".txt", ".vtt"}
_COMPRESSED = FILE_TYPES[("video",)] | {".aac", ".jpeg", ".jpg", ".m4a", ".mp3", ".ogg", ".png", ".webp", ".woff2"}


@dataclass(frozen=True, slots=True)
class Contents:
    """What a package will hold. ``manifests`` are the asset manifests, reduced to what another person may see."""

    project: str
    files: Mapping[str, Path]
    records: Mapping[str, AssetRecord]
    manifests: Mapping[str, bytes]
    left_out: tuple[str, ...]
    skipped: tuple[str, ...]

    def license(self, path: str) -> str:
        record = self.records.get(path)
        return "" if record is None or record.license.strip().lower() in NO_LICENSE else record.license.strip()


def _composed(path: str) -> str:
    """Return one form of letters such as "ż". macOS can save a letter and a mark, which other systems do not find."""
    return unicodedata.normalize("NFC", path)


def _name(file: Path, root: Path) -> str:
    return _composed((file.relative_to(root) if file.is_relative_to(root) else file).as_posix())


def _stays_here(file: Path) -> bool:
    """Tell whether a file holds a secret or is an old or unfinished copy."""
    is_secret = file.suffix.lower() in SECRET_TYPES or file.name.lower() in SECRET_NAMES
    return is_secret or _TEMPORARY.search(file.name) is not None


def _refuse_tokens(files: Mapping[str, Path]) -> None:
    """Refuse a text that holds a token from the environment. The message names only its variable."""
    values = {name: value.strip().encode() for name, value in os.environ.items() if _TOKEN_VARIABLE.fullmatch(name)}
    tokens = {name: value for name, value in values.items() if len(value) >= MIN_TOKEN_LENGTH}
    for path, file in files.items():
        content = file.read_bytes() if tokens and file.suffix.lower() in _TEXT_TYPES else b""
        for name in (name for name, value in tokens.items() if value in content):
            raise ValueError(f"cannot pack {path}: it holds the token from {name}, remove it there")


def _refuse_paths(project: str, files: Iterable[str]) -> None:
    advice = f"Move it to {ASSETS.as_posix()} or rename it, or add --leave-out when the film does not need it"
    if problems := path_problems(project, ()):
        raise ValueError(f"cannot pack {problems[0]}")
    if problems := path_problems(project, files):
        raise SpecError([f"cannot pack {problem}. {advice}" for problem in problems])


def _without(files: dict[str, Path], left_out: Iterable[str]) -> dict[str, Path]:
    if unknown := sorted(set(left_out) - set(files)):
        raise ValueError(f'--leave-out "{unknown[0]}" is not a path from the list of files')
    return {path: file for path, file in files.items() if path not in left_out}


def _manifests(files: Mapping[str, Path], entries: Iterable[tuple[Path, AssetRecord]]) -> dict[str, bytes]:
    """Write the asset manifests with only these entries, without the fields that can hold a private text."""
    known = [path for path, file in files.items() if file.name == MANIFEST_NAME and load_manifest(file.parent)]
    found: dict[str, list[dict[str, object]]] = {path: [] for path in known}
    for manifest, record in entries:
        public = {name: value for name, value in record.extra.items() if name not in PRIVATE_FIELDS}
        entry = replace(record, path=_composed(record.path), extra=public).to_dict()
        found.setdefault(_composed(manifest.as_posix()), []).append(entry)
    return {name: _json({"version": 1, "assets": items}) for name, items in found.items()}


def _json(content: object) -> bytes:
    return (json.dumps(content, ensure_ascii=False, indent=2) + "\n").encode()


def contents(project: Path, root: Path, left_out: Iterable[str] = ()) -> Contents:
    """Find the files of a project and the shared ones that it uses. Results, old copies and secrets stay here."""
    project, root = Path(os.path.abspath(project)), Path(os.path.abspath(root))
    left_out = sorted(map(_composed, left_out))
    own = set(project_files(project))
    used = own | set(linked_files(own, root))
    skipped = {file for file in used if _stays_here(file)}
    files = _without({_name(file, root): file for file in sorted(used - skipped)}, left_out)
    _refuse_paths(_name(project, root), files)
    _refuse_tokens(files)
    found = {path: entry for path, file in files.items() if (entry := find_record(root, file))}
    manifests = _manifests(files, found.values())
    return Contents(
        project=_name(project, root),
        files={path: file for path, file in files.items() if path not in manifests},
        records={path: record for path, (_, record) in found.items()},
        manifests=manifests,
        left_out=tuple(path for path in left_out if not path_problem(path)),
        skipped=tuple(sorted(_name(file, root) for file in skipped)),
    )


def _license_note(path: str, record: AssetRecord, terms: str) -> str | None:
    if not terms:
        optional = record.kind in LICENSE_OPTIONAL
        return None if optional else f"{path} has no license, so nobody knows whether you may pass it on"
    known = read_license(terms)
    if not known.known:
        example = "desktop fonts" if record.kind == "font" else "stock music and stock pictures"
        return (
            f'read the license "{known.name}", licenses for {example} often forbid you to pass on the file itself. '
            f"If this one does, add --leave-out {path}"
        )
    if not known.commercial_use:
        return f"{path}: {known.name} does not let you pass it on for commercial use, such as work for a client"
    return None


def rights_notes(found: Contents) -> list[str]:
    """Name the files that perhaps must not be passed on. It is help and not legal advice."""
    media = [path for path, file in found.files.items() if file.suffix.lower() in MEDIA_TYPES]
    unknown = [path for path in media if path not in found.records]
    notes = [_license_note(path, found.records[path], found.license(path)) for path in media if path in found.records]
    if unknown:
        notes.append(f"no manifest knows these files: {', '.join(unknown)}. Pack them only when you may pass them on")
    return [note for note in notes if note]


def _add(archive: zipfile.ZipFile, path: str, file: Path, terms: str) -> PackedFile:
    """Copy one file. Its sum is counted on the way, so it always belongs to the packed bytes."""
    entry = zipfile.ZipInfo.from_file(file, path, strict_timestamps=False)
    entry.compress_type = zipfile.ZIP_STORED if file.suffix.lower() in _COMPRESSED else zipfile.ZIP_DEFLATED
    with file.open("rb") as source, archive.open(entry, "w", force_zip64=True) as target:
        content = Summed(source)
        target.writelines(content.blocks())
    return PackedFile(path, content.size, content.sha256, terms)


def write(found: Contents, out: Path) -> Index:
    """Write the package and return its list of files."""
    with replacing(out) as unfinished, zipfile.ZipFile(unfinished, "w", zipfile.ZIP_DEFLATED) as archive:
        packed = [_add(archive, path, file, found.license(path)) for path, file in found.files.items()]
        for path, content in found.manifests.items():
            archive.writestr(path, content)
            packed.append(PackedFile(path, len(content), hashlib.sha256(content).hexdigest()))
        index = Index(VERSION, __version__, found.project, tuple(packed), found.left_out)
        archive.writestr(MANIFEST_NAME, _json(asdict(index)))
    return index
