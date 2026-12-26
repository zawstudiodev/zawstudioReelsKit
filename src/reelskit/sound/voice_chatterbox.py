"""Speech with Chatterbox, an optional package. It uses only the voice that comes with the model.

The package can also copy the voice of a recording. The kit has no way to give it one.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import Any

from reelskit.sound.voice_model import Line, Speaker, Speech

LONGEST_S = 39.0


def _stay_offline() -> None:
    """Keep the package from loading two files for Chinese, which `reels voice` does not offer, from the internet."""
    os.environ["HF_HUB_OFFLINE"] = "1"
    absent: dict[str, Any] = {"spacy_pkuseg": None}
    sys.modules.update(absent)
    logging.getLogger("chatterbox").setLevel(logging.ERROR)


def load(folder: Path) -> Speaker:
    """Return the function that speaks."""
    _stay_offline()
    import torch
    from chatterbox.mtl_tts import ChatterboxMultilingualTTS

    model = ChatterboxMultilingualTTS.from_local(folder, "cuda" if torch.cuda.is_available() else "cpu")

    def speak(line: Line) -> Speech:
        torch.manual_seed(line.seed)
        samples = model.generate(line.text, language_id=line.language).squeeze(0).numpy()
        if len(samples) / model.sr > LONGEST_S:
            raise ValueError(f"chatterbox stops after {LONGEST_S:g} s of speech, divide the text into more scenes")
        return Speech(samples, int(model.sr))

    return speak
