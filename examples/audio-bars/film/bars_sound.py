import numpy as np
from numpy.typing import NDArray

RATE = 48000
LENGTH_S = 5
BEAT_S = 0.5


def compose() -> NDArray[np.float64]:
    """A low kick on every beat and a high tick between the beats."""
    time = np.arange(RATE * LENGTH_S) / RATE
    beat = time % BEAT_S
    kick = 0.7 * np.sin(2 * np.pi * 60 * beat) * np.exp(-beat * 14)
    off = (time + BEAT_S / 2) % BEAT_S
    tick = 0.15 * np.sin(2 * np.pi * 7000 * off) * np.exp(-off * 40)
    return np.column_stack([kick + tick, kick + tick])
