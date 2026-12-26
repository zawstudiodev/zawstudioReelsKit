"""Loads the speech model that reads a script aloud. The text stays on this computer."""

from __future__ import annotations

import wave
from pathlib import Path
from typing import Any

from reelskit.delivery.output import replacing
from reelskit.sound import voice_chatterbox, voice_kokoro
from reelskit.sound.voice_model import MODELS, Speaker, require

LOADERS = {"kokoro": voice_kokoro.load, "chatterbox": voice_chatterbox.load}


def speaker(name: str) -> Speaker:
    return LOADERS[name](require(MODELS[name]))


def save_wav(path: Path, samples: Any, rate: int) -> None:
    """Write mono sound with 16 bits, which every player and editor opens."""
    import numpy as np

    whole = np.rint(np.clip(np.nan_to_num(samples), -1.0, 1.0) * 32767).astype("<i2")
    with replacing(path) as unfinished, wave.open(str(unfinished), "wb") as file:
        file.setparams((1, 2, rate, 0, "NONE", ""))
        file.writeframes(whole.tobytes())


def read_wav(path: Path) -> tuple[Any, int]:
    """Read a file that ``save_wav`` wrote."""
    import numpy as np

    with wave.open(str(path), "rb") as file:
        if (file.getnchannels(), file.getsampwidth()) != (1, 2):
            raise ValueError(f"{path} is not a mono file with 16 bits")
        return np.frombuffer(file.readframes(file.getnframes()), "<i2").astype(np.float32) / 32767, file.getframerate()


def for_score(path: Path) -> Any:
    """Return a saved voice as mono samples for the ``compose()`` function of an animated film."""
    from scipy.signal import resample_poly

    from reelskit.sound.synth import SR

    samples, rate = read_wav(path)
    return resample_poly(samples, SR, rate)
