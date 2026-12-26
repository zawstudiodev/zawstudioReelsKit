"""The speech models that can read a script aloud on this computer. Only ``download`` uses the network."""

from __future__ import annotations

import hashlib
import importlib.util
import os
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from reelskit import download as downloads
from reelskit.motion.render import packages_fix
from reelskit.sound.words import SpokenWord

DEFAULT = "kokoro"
_KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1"
_CHATTERBOX = "https://huggingface.co/ResembleAI/chatterbox/resolve/5bb1f6ee58e50c3b8d408bc82a6d3740c2db6e18"
_CACHES = {"win32": ("LOCALAPPDATA", "AppData/Local"), "darwin": ("XDG_CACHE_HOME", "Library/Caches")}
_USUAL_CACHE = ("XDG_CACHE_HOME", ".cache")


@dataclass(frozen=True, slots=True)
class Line:
    """What the voice says and how. The same line always gives the same words, and with one ``seed`` the same take."""

    text: str
    language: str
    model: str
    voice: str
    speed: float = 1.0
    seed: int = 0


@dataclass(frozen=True, slots=True)
class Speech:
    """Mono samples from -1 to 1. ``words`` is None when the model does not tell when it says each word."""

    samples: Any
    rate: int
    words: list[SpokenWord] | None = None


type Speaker = Callable[[Line], Speech]


@dataclass(frozen=True, slots=True)
class ModelFile:
    """A published file. Its checksum is fixed, so the name of a model always stands for the same voices."""

    address: str
    size: int
    sha256: str

    @property
    def name(self) -> str:
        return self.address.rpartition("/")[2]


@dataclass(frozen=True, slots=True)
class VoiceModel:
    """A model with its voices by language. The first voice of a language is the usual one."""

    name: str
    title: str
    license: str
    extra: str
    packages: Mapping[str, str]
    voices: Mapping[str, tuple[str, ...]]
    files: tuple[ModelFile, ...]
    has_speed: bool = True
    has_words: bool = True

    @property
    def megabytes(self) -> int:
        return round(sum(file.size for file in self.files) / 1e6)

    @property
    def site(self) -> str:
        return self.files[0].address.rpartition("/")[0]


MODELS = {
    model.name: model
    for model in (
        VoiceModel(
            name="kokoro",
            title="Kokoro-82M",
            license="Apache-2.0",
            extra="voice",
            packages={"kokoro_onnx": "kokoro-onnx"},
            voices={
                "en": (
                    *("af_heart", "af_alloy", "af_aoede", "af_bella", "af_jessica", "af_kore", "af_nicole", "af_nova"),
                    *("af_river", "af_sarah", "af_sky", "am_adam", "am_echo", "am_eric", "am_fenrir", "am_liam"),
                    *("am_michael", "am_onyx", "am_puck", "am_santa", "bf_alice", "bf_emma", "bf_isabella", "bf_lily"),
                    *("bm_daniel", "bm_fable", "bm_george", "bm_lewis"),
                ),
                "es": ("ef_dora", "em_alex", "em_santa"),
                "fr": ("ff_siwis",),
                "hi": ("hf_alpha", "hf_beta", "hm_omega", "hm_psi"),
                "it": ("if_sara", "im_nicola"),
                "pt": ("pf_dora", "pm_alex", "pm_santa"),
            },
            files=(
                ModelFile(
                    f"{_KOKORO}/kokoro-v1.0.onnx",
                    325505369,
                    "beb0d1848dee9a49da392cc3df26958d46cfa35d321edf434f52949153f0df3a",
                ),
                ModelFile(
                    f"{_KOKORO}/voices-v1.0.bin",
                    28214398,
                    "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
                ),
            ),
        ),
        VoiceModel(
            name="chatterbox",
            title="Chatterbox Multilingual",
            license="MIT",
            extra="voice-chatterbox",
            packages={"chatterbox": "chatterbox-tts"},
            voices=dict.fromkeys(
                (
                    *("ar", "da", "de", "el", "en", "es", "fi", "fr", "hi"),
                    *("it", "ms", "nl", "no", "pl", "pt", "sv", "sw", "tr"),
                ),
                ("default",),
            ),
            files=(
                ModelFile(
                    f"{_CHATTERBOX}/ve.pt",
                    5698626,
                    "4b16d836bc598509860f6fa068165a8bb5e9ac84f05582dfcf278a5a372879f1",
                ),
                ModelFile(
                    f"{_CHATTERBOX}/t3_mtl23ls_v2.safetensors",
                    2143989752,
                    "b1237586127ce98e7800a68e49938eb5092846862aabcb6e17b2fda7889a6c75",
                ),
                ModelFile(
                    f"{_CHATTERBOX}/s3gen.pt",
                    1057165844,
                    "9b9ff07e60b20c136e2b1b3d7563a24604e8d2c4c267888d1ee929dd0151d2a3",
                ),
                ModelFile(
                    f"{_CHATTERBOX}/grapheme_mtl_merged_expanded_v1.json",
                    69989,
                    "69632f47220a788a52ce2661d096453c5655e9bf25289d89a8d832c46ee07dbf",
                ),
                ModelFile(
                    f"{_CHATTERBOX}/conds.pt",
                    107374,
                    "6552d70568833628ba019c6b03459e77fe71ca197d5c560cef9411bee9d87f4e",
                ),
            ),
            has_speed=False,
            has_words=False,
        ),
    )
}


def folder_of(model: VoiceModel) -> Path:
    """Return the place of a model in the folder of the system for files that can be downloaded again."""
    variable, usual = _CACHES.get(sys.platform, _USUAL_CACHE)
    cache = Path(os.environ.get(variable) or Path.home() / usual)
    return cache / "zawstudioReelsKit" / "voices" / model.name


def missing_packages(model: VoiceModel) -> list[str]:
    return [name for module, name in model.packages.items() if importlib.util.find_spec(module) is None]


def missing_files(model: VoiceModel) -> list[ModelFile]:
    """Return the files that are not on this computer yet. ``download`` has compared the checksum of the others."""
    folder = folder_of(model)
    paths = [(file, folder / file.name) for file in model.files]
    return [file for file, path in paths if not path.is_file() or path.stat().st_size != file.size]


def require_packages(model: VoiceModel) -> None:
    if missing := missing_packages(model):
        raise RuntimeError(f"missing packages: {', '.join(missing)}. Run: {packages_fix(model.extra)}")


def require(model: VoiceModel) -> Path:
    """Return the folder of a model that is ready to speak."""
    require_packages(model)
    if missing_files(model):
        raise FileNotFoundError(
            f"the voice model {model.name} is not on this computer yet, reels voice can download it"
        )
    return folder_of(model)


def download(model: VoiceModel, file: ModelFile) -> None:
    """Load one file. It gets its place only when its checksum is the published one."""
    unchecked = folder_of(model) / "unchecked" / file.name
    try:
        downloads.save(file.address, unchecked, file.size)
        with unchecked.open("rb") as content:
            checksum = hashlib.file_digest(content, "sha256").hexdigest()
        if checksum != file.sha256:
            raise RuntimeError(
                f"{file.name} is not the published file of the voice model {model.name}, so it was deleted"
            )
        unchecked.replace(folder_of(model) / file.name)
    finally:
        unchecked.unlink(missing_ok=True)
        unchecked.parent.rmdir()
