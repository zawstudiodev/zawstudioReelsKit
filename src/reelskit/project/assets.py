from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Any

KINDS = frozenset({"brand", "font", "music", "photo", "video", "copy"})
LICENSE_REQUIRED = frozenset({"font", "music", "photo", "video"})
FOLDERS = {"font": "fonts", "photo": "photos"}
MANIFEST_NAME = "manifest.json"


@dataclass(frozen=True, slots=True)
class AssetRecord:
    id: str
    kind: str
    path: str
    sha256: str
    license: str = ""
    source: str = ""
    tags: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AssetRecord:
        try:
            return cls(
                id=str(data["id"]),
                kind=str(data["kind"]),
                path=str(data["path"]),
                sha256=str(data["sha256"]),
                license=str(data.get("license", "")),
                source=str(data.get("source", "")),
                tags=tuple(data.get("tags", ())),
            )
        except KeyError as error:
            raise ValueError(f"manifest entry is missing the field {error}") from None


def safe_relative_path(value: str) -> PurePosixPath:
    """Reject absolute paths, drives and ``..``."""
    path = PurePosixPath(value.replace("\\", "/"))
    if path.is_absolute() or any(part in {"..", ""} for part in path.parts) or ":" in value:
        raise ValueError(f"asset path is not allowed: {value}")
    return path


def sha256_file(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def load_manifest(root: Path) -> list[AssetRecord]:
    path = root / MANIFEST_NAME
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [AssetRecord.from_dict(item) for item in data.get("assets", [])]


def save_manifest(root: Path, records: list[AssetRecord]) -> None:
    payload = {"version": 1, "assets": [asdict(record) | {"tags": list(record.tags)} for record in records]}
    (root / MANIFEST_NAME).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def verify(root: Path, records: list[AssetRecord], require_files: bool = True) -> list[str]:
    """List manifest problems. Binaries stay local, so clean clones pass ``require_files=False``."""
    problems: list[str] = []
    seen: set[str] = set()
    for record in records:
        label = record.id
        if record.id in seen:
            problems.append(f"{label}: duplicate id")
        seen.add(record.id)
        if record.kind not in KINDS:
            problems.append(f"{label}: unknown kind '{record.kind}'")
        if record.kind in LICENSE_REQUIRED and not record.license.strip():
            problems.append(f"{label}: missing license (required for {record.kind})")
        try:
            relative = safe_relative_path(record.path)
        except ValueError as error:
            problems.append(f"{label}: {error}")
            continue
        file_path = root / Path(*relative.parts)
        if not file_path.is_file():
            if require_files:
                problems.append(f"{label}: missing file {record.path}")
            continue
        if sha256_file(file_path) != record.sha256:
            problems.append(f"{label}: SHA-256 does not match the manifest (was the file changed?)")
    return problems


def scan(root: Path) -> list[AssetRecord]:
    """Build records for files on disk, keeping the metadata already in the manifest."""
    known = {record.path: record for record in load_manifest(root)}
    records: list[AssetRecord] = []
    for kind in sorted(KINDS):
        folder = root / FOLDERS.get(kind, kind)
        if not folder.is_dir():
            continue
        for file_path in sorted(p for p in folder.rglob("*") if p.is_file() and p.name != ".gitkeep"):
            relative = file_path.relative_to(root).as_posix()
            draft = AssetRecord(f"{kind}-{file_path.stem.lower().replace(' ', '-')}", kind, relative, "")
            records.append(replace(known.get(relative, draft), sha256=sha256_file(file_path)))
    return records
