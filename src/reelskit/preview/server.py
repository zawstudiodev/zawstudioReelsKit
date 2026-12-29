"""The server of the preview page. It listens on 127.0.0.1 and answers only its own page.

It serves fixed addresses, so no request can name a file.
"""

from __future__ import annotations

import json
import secrets
import subprocess
import sys
import threading
from dataclasses import asdict
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler
from importlib.resources import files
from pathlib import Path
from typing import Any, override
from urllib.parse import parse_qs, urlsplit

from reelskit.delivery.settings import engine_file, read_json, target_platform
from reelskit.delivery.watching import Watcher
from reelskit.film.spec import FilmSpec
from reelskit.film.spec import load_spec as load_film
from reelskit.loopback import LoopbackServer
from reelskit.motion.spec import MotionSpec
from reelskit.motion.spec import load_spec as load_motion
from reelskit.preview.film_page import PreviewFilm
from reelskit.project.results import claim_results, finished_film
from reelskit.project.scaffold import run_folder
from reelskit.standards import PREVIEW_FRAME_TIMEOUT_S, PREVIEW_MAX_BODY_BYTES
from reelskit.work_folder import work_folder

ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/preview.js": ("preview.js", "text/javascript; charset=utf-8"),
    "/preview.css": ("preview.css", "text/css; charset=utf-8"),
}
SOUND_TYPES = {".mp4": "video/mp4", ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4"}


class Preview:
    """What the page shows of one project, and the files that it saves."""

    def __init__(self, project: Path) -> None:
        path = engine_file(project)
        if path is None:
            raise ValueError("the preview needs data/motion.json or data/film.json")
        self.project, self.path, self.root = project, path, run_folder(project)
        self.version = 0
        self.problem = ""
        self.film: PreviewFilm | None = None
        self._spec: Any = None
        self._temporary = contextlib.ExitStack()
        self._frames = self._temporary.enter_context(work_folder("reels-preview-"))
        self._lock = threading.Lock()

    @property
    def animated(self) -> bool:
        return self.path.name == "motion.json"

    def load(self, home: str) -> None:
        """Read the film again. A wrong file keeps the last good one and says what is wrong."""
        try:
            spec: MotionSpec | FilmSpec
            if not self.animated:
                spec = load_film(self.path)
            else:
                spec = load_motion(self.path)
                if self.film is None:
                    self.film = PreviewFilm(self.root, spec, home)
                else:
                    self.film.show(spec)
        except (OSError, ValueError) as error:
            if self._spec is None:
                raise
            self.problem = str(error)
        else:
            self._spec, self.problem = spec, ""

    def watch(self, home: str) -> None:
        watcher = Watcher(self.project, self.root)

        def follow() -> None:
            while True:
                watcher.wait()
                self.load(home)
                self.version += 1

        threading.Thread(target=follow, daemon=True).start()

    def sound(self) -> Path | None:
        """Return the finished film, or else the own sound of a text film."""
        film = finished_film(self.project)
        if film.is_file():
            return film
        audio = None if self.animated else self._spec.audio
        path = Path(audio.file) if audio else None
        return path if path and path.suffix.lower() in SOUND_TYPES and path.is_file() else None

    def state(self) -> dict[str, Any]:
        spec = self._spec
        width, height = (spec.width, spec.height) if self.animated else spec.size
        ratio = spec.ratio
        zones = target_platform(read_json(self.path.with_name("reel.json"))).zones_for(ratio)
        sound = self.sound()
        return {
            "name": self.project.resolve().name,
            "version": self.version,
            "problem": self.problem,
            "duration": spec.duration if self.animated else spec.duration_s,
            "fps": spec.fps,
            "width": width,
            "height": height,
            "zones": asdict(zones),
            "page": self.film.url if self.film else None,
            "sound": f"/sound?{sound.stat().st_mtime_ns}" if sound else None,
        }

    def frame(self, second: float, out: Path) -> Path:
        """Draw one moment with ``reels cover``, so that it looks as in the render."""
        duration = self._spec.duration if self.animated else self._spec.duration_s
        if not 0 <= second <= duration:
            raise ValueError(f"the second must be from 0 to {duration:g}")
        command = [sys.executable, "-m", "reelskit", "cover", str(self.project), "--at", f"{second:.3f}"]
        command += ["--size", "720p", "--out", str(out), "--quiet"]
        with self._lock:
            done = subprocess.run(command, capture_output=True, timeout=PREVIEW_FRAME_TIMEOUT_S, check=False)
        if done.returncode != 0 or not out.is_file():
            raise RuntimeError((done.stderr or done.stdout).decode("utf-8", "replace").strip()[-600:])
        return out

    def draft_frame(self, second: float) -> bytes:
        return self.frame(second, self._frames / "frame.png").read_bytes()

    def save_frame(self, second: float) -> str:
        out = claim_results(self.project) / f"preview-{second:.2f}.png"
        return self.frame(second, out).as_posix()

    def close(self) -> None:
        if self.film:
            self.film.close()
        self._temporary.close()


class _Handler(BaseHTTPRequestHandler):
    server: PreviewServer

    def _refused(self) -> bool:
        """Refuse another host name, which DNS rebinding would need, and another origin."""
        if self.headers.get("Host") == self.server.host and self.headers.get("Origin") in (None, self.server.address):
            return False
        self.send_error(HTTPStatus.FORBIDDEN, "another origin")
        return True

    def _send(self, content: bytes, kind: str, status: HTTPStatus = HTTPStatus.OK) -> None:
        frames = self.server.preview.film
        policy = "default-src 'self'; img-src 'self' blob:; media-src 'self' blob:; frame-ancestors 'none'"
        if frames:
            policy += f"; frame-src {frames.origin}"
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", policy)
        self.end_headers()
        self.wfile.write(content)

    def _answer(self, content: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        self._send(json.dumps(content).encode(), "application/json", status)

    def do_GET(self) -> None:
        if self._refused():
            return
        address = urlsplit(self.path)
        preview = self.server.preview
        try:
            if address.path in ASSETS:
                name, kind = ASSETS[address.path]
                content = files("reelskit.preview").joinpath("page", name).read_bytes()
                self._send(content.replace(b"{{token}}", self.server.token.encode()), kind)
            elif address.path == "/state":
                self._answer(preview.state())
            elif address.path == "/sound" and (sound := preview.sound()):
                self._send(sound.read_bytes(), SOUND_TYPES[sound.suffix.lower()])
            elif address.path == "/frame":
                second = float(parse_qs(address.query).get("t", ["0"])[0])
                self._send(preview.draft_frame(second), "image/png")
            else:
                self.send_error(HTTPStatus.NOT_FOUND)
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            self._answer({"error": str(error)}, HTTPStatus.BAD_REQUEST)

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= PREVIEW_MAX_BODY_BYTES:
            raise ValueError("the request is empty or too long")
        body = json.loads(self.rfile.read(length))
        if not isinstance(body, dict):
            raise ValueError("the request must be a JSON object")
        return body

    def do_POST(self) -> None:
        if self._refused():
            return
        token = self.headers.get("X-Reels-Token", "")
        if self.headers.get("Origin") != self.server.address or not secrets.compare_digest(token, self.server.token):
            self.send_error(HTTPStatus.FORBIDDEN, "only the preview page can write")
            return
        try:
            if self.path == "/save":
                self._answer({"saved": self.server.preview.save_frame(float(self._body()["t"]))})
            else:
                self.send_error(HTTPStatus.NOT_FOUND)
        except (OSError, LookupError, TypeError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
            self._answer({"error": str(error)}, HTTPStatus.BAD_REQUEST)

    @override
    def log_message(self, format: str, *args: object) -> None:
        return


class PreviewServer(LoopbackServer):
    daemon_threads = True

    def __init__(self, project: Path, port: int = 0) -> None:
        self.preview = Preview(project)
        super().__init__(("127.0.0.1", port), _Handler)
        self.host = f"127.0.0.1:{self.server_address[1]}"
        self.address = f"http://{self.host}"
        self.token = secrets.token_urlsafe()
        self.preview.load(self.address)

    @override
    def server_close(self) -> None:
        super().server_close()
        self.preview.close()
