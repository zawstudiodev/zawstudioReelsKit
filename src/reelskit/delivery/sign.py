"""Adds Content Credentials (C2PA) to a finished film with the external ``c2patool``."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from reelskit.work_folder import work_folder

ALGORITHMS = ("es256", "es384", "es512", "ps256", "ps384", "ps512", "ed25519")
SOURCE_TYPES = "http://cv.iptc.org/newscodes/digitalsourcetype/"
AI_SOURCE = f"{SOURCE_TYPES}compositeWithTrainedAlgorithmicMedia"
MIXED_SOURCE = f"{SOURCE_TYPES}composite"
TIMEOUT_S = 300
MISSING = "c2patool is not installed, get it from https://github.com/contentauth/c2pa-rs and put it on PATH"


def find_tool() -> str:
    if tool := shutil.which("c2patool"):
        return tool
    raise RuntimeError(MISSING)


def manifest(certificate: Path, key: Path, algorithm: str, with_ai: bool) -> dict[str, object]:
    """Name the certificate and the key by path, so that the key itself is never copied."""
    action = {"action": "c2pa.created", "digitalSourceType": AI_SOURCE if with_ai else MIXED_SOURCE}
    return {
        "alg": algorithm,
        "private_key": str(key.resolve()),
        "sign_cert": str(certificate.resolve()),
        "claim_generator_info": [{"name": "reels"}],
        "assertions": [{"label": "c2pa.actions", "data": {"actions": [action]}}],
    }


def signed_name(film: Path) -> Path:
    return film.with_name(f"{film.stem}.signed{film.suffix}")


def sign(tool: str, film: Path, certificate: Path, key: Path, algorithm: str, with_ai: bool, folder: Path) -> Path:
    """Write a signed copy next to the film. ``folder`` must not hold the key, and no output replaces a file."""
    for name, file in (("film", film), ("certificate", certificate), ("key", key)):
        if not file.is_file():
            raise FileNotFoundError(f"missing {name} file: {file}")
    for name, file in (("certificate", certificate), ("key", key)):
        if file.resolve().is_relative_to(folder.resolve()):
            raise ValueError(f"keep the {name} outside of {folder}, so that it is not shared with the project")
    target = signed_name(film)
    if target.exists():
        raise ValueError(f"{target} exists, delete or rename it first")
    with work_folder("reels-sign-") as temporary:
        description = temporary / "manifest.json"
        description.write_text(json.dumps(manifest(certificate, key, algorithm, with_ai)), encoding="utf-8")
        command = [tool, str(film.resolve()), "--manifest", str(description), "--output", str(target.resolve())]
        result = subprocess.run(command, capture_output=True, timeout=TIMEOUT_S, check=False)
    if result.returncode or not target.is_file():
        reason = result.stderr.decode(errors="replace").strip()[-400:]
        raise RuntimeError(f"c2patool did not sign the film: {reason or f'code {result.returncode}'}")
    return target
