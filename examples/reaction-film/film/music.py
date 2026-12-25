import json
from pathlib import Path

import numpy as np

from reelskit.motion.timeline import load_sequence
from reelskit.sound import mix, synth

DATA = Path(__file__).parents[1] / "data"
TIMELINE = load_sequence(DATA / "timeline.json")
SHOT = json.loads((DATA / "shot.json").read_text(encoding="utf-8"))
START = TIMELINE.parts["shot"].start
STEP = 0.2
WAITING = (57, 64, 60, 64, 62, 64, 60, 64)
HAPPY = (72, 76, 79, 84)


def _tune() -> mix.Bus:
    music = mix.Bus(TIMELINE.end)
    basket = START + SHOT["basket"]
    for step in range(round(TIMELINE.end / STEP) - 2):
        at = step * STEP
        notes = HAPPY if at > basket else WAITING
        music.add(synth.pluck(notes[step % len(notes)]), at, 0.45)
        if step % 4 == 0:
            music.add(synth.fm_bass(48 if at > basket else 45, 0.3), at, 0.25)
    return music


def _shot(rng: np.random.Generator) -> mix.Bus:
    sounds = mix.Bus(TIMELINE.end)
    for at, gain in ((SHOT["bounce"], 0.8), *zip(SHOT["floor"], (0.8, 0.45, 0.25), strict=True)):
        sounds.add(synth.kick(0.25, 0.2), START + at, gain)
    sounds.add(synth.boom(0.6, 90, 190), START + SHOT["trampoline"], 0.6)
    for at in SHOT["rim"]:
        sounds.add(synth.bell(80, 0.5, 0.12), START + at, 0.7)
    sounds.add(synth.whoosh(rng, 0.35, 0.5), START + SHOT["basket"], 0.6)
    for number, note in enumerate(HAPPY):
        sounds.add(synth.bell(note + 12), START + SHOT["basket"] + 0.15 + number * 0.09, 0.35)
    return sounds


def compose() -> synth.Audio:
    rng = np.random.default_rng(7)
    music, sounds = _tune(), _shot(rng)
    room = mix.reverb(music.data * 0.08 + sounds.data * 0.1, rng, 1.2)[: len(music.data)]
    return mix.master(music.data + sounds.data + room)
