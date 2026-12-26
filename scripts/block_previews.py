"""Draw the preview picture of every ready scene with its sample texts."""

from __future__ import annotations

import contextlib
import tempfile
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

from reelskit.motion.access import PROJECT_FILE
from reelskit.motion.camera import Camera
from reelskit.motion.server import serve
from reelskit.motion.spec import MotionSpec
from reelskit.project import blocks

ROOT = Path(__file__).resolve().parents[1]
SCALE = 0.25
PAGE = """<!doctype html>
<main id="stage"></main>
<script type="importmap">{ "imports": { "motion": "/@reelskit/motion.js" } }</script>
<script type="module" src="film.js"></script>
"""


def script(scenes: Sequence[blocks.Scene]) -> str:
    """Return a film script with the lines that ``reels blocks add`` prints."""
    imports = "\n".join(scene.import_line for scene in scenes)
    calls = "\n".join(scene.code for scene in scenes)
    film = f"createFilm({{ duration: {scenes[-1].end}, scenes: [\n{calls}\n], ready: document.fonts.ready }});"
    return f"import {{ createFilm }} from 'motion';\n{imports}\n{film}\n"


@contextlib.contextmanager
def film_page(chosen: Sequence[blocks.Block]) -> Iterator[Any]:
    """Open a film of the blocks in a new folder, far from the theme and the films of this computer."""
    from playwright.sync_api import sync_playwright

    scenes = blocks.scenes(chosen)
    with tempfile.TemporaryDirectory() as folder, contextlib.chdir(folder):
        root = Path(folder)
        files = {"index.html": PAGE, "film.js": script(scenes), PROJECT_FILE.as_posix(): "{}"}
        (root / PROJECT_FILE).parent.mkdir()
        for name, content in files.items():
            (root / name).write_text(content, encoding="utf-8")
        blocks.copy(chosen, root)
        spec = MotionSpec("index.html", scenes[-1].end)
        with serve(root, spec) as address, sync_playwright() as playwright:
            camera = Camera(playwright, f"{address}/{spec.page}", spec, SCALE)
            yield camera
            camera.close()


def draw(chosen: Sequence[blocks.Block]) -> dict[str, bytes]:
    """Return a PNG picture of each block at the moment that its details name."""
    with film_page(chosen) as camera:
        return {
            scene.block.name: camera.photograph(scene.start + scene.block.picture_at) for scene in blocks.scenes(chosen)
        }


if __name__ == "__main__":
    pictures = draw(blocks.catalogue())
    for block in blocks.catalogue():
        block.preview.write_bytes(pictures[block.name])
        print(f"saved {block.preview.relative_to(ROOT).as_posix()}")
