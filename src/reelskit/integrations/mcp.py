"""A local MCP server over standard input and output. It opens no network port and reaches only ``work/``."""

from __future__ import annotations

import base64
import json
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, BinaryIO

from reelskit import __version__
from reelskit.project.workspace import PROJECTS, WORK

PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")
TIMEOUT = 900
TEXT_LIMIT = 100_000
PICTURE_WIDTH = 1600
PICTURE_LIMIT = 4_000_000

Content = list[dict[str, Any]]
Run = Callable[[list[str]], tuple[int, str]]


def inside_work(value: object) -> Path:
    """Return the real path of a file or folder in ``work/``. Links that lead outside are refused."""
    if not isinstance(value, str) or not value or "\0" in value:
        raise ValueError("give a path as text")
    path = Path(value).resolve()
    if not path.is_relative_to(WORK.resolve()):
        raise ValueError(f"{value}: only paths in work/ are allowed")
    if not path.exists():
        raise ValueError(f"{value}: there is no such file or folder")
    return path


def project(value: object) -> Path:
    """Take a project by its folder name or by its path."""
    if isinstance(value, str) and value == Path(value).name and value not in ("", ".", ".."):
        value = str(PROJECTS / value)
    return inside_work(value)


def run_reels(arguments: list[str]) -> tuple[int, str]:
    """Run one command of the kit in its own process, so that nothing it prints reaches the protocol."""
    command = [sys.executable, "-m", "reelskit", *arguments, "--json"]
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, check=False, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return 1, f"the command did not finish in {TIMEOUT} seconds"
    out = done.stdout.decode("utf-8", "replace")
    return done.returncode, out or done.stderr.decode("utf-8", "replace")


def _text(text: str) -> dict[str, Any]:
    if len(text) > TEXT_LIMIT:
        text = text[:TEXT_LIMIT] + "\n[cut]"
    return {"type": "text", "text": text}


def picture(path: Path) -> dict[str, Any]:
    """Return a picture as content, made small enough for a client."""
    command = ["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"scale='min({PICTURE_WIDTH},iw)':-2"]
    command += ["-frames:v", "1", "-f", "image2pipe", "-c:v", "mjpeg", "-q:v", "4", "-"]
    try:
        data = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True, check=True).stdout
        kind = "image/jpeg"
    except (OSError, subprocess.CalledProcessError) as _:
        data, kind = path.read_bytes(), "image/png"
    if len(data) > PICTURE_LIMIT:
        return _text(f"the picture is too large to show, open {path}")
    return {"type": "image", "data": base64.b64encode(data).decode("ascii"), "mimeType": kind}


def _command(run: Run, arguments: list[str]) -> tuple[Content, bool]:
    code, out = run(arguments)
    return [_text(out)], code != 0


def _list_projects(run: Run, args: dict[str, Any]) -> tuple[Content, bool]:
    return _command(run, ["list"])


def _check(run: Run, args: dict[str, Any]) -> tuple[Content, bool]:
    return _command(run, ["check", str(project(args.get("project")))])


def _recommend(run: Run, args: dict[str, Any]) -> tuple[Content, bool]:
    return _command(run, ["recommend", str(project(args.get("project")))])


def _loudness(run: Run, args: dict[str, Any]) -> tuple[Content, bool]:
    return _command(run, ["loudness", str(inside_work(args.get("file")))])


def _captions(run: Run, args: dict[str, Any]) -> tuple[Content, bool]:
    path = inside_work(args.get("file"))
    if path.suffix.lower() not in (".json", ".srt", ".vtt", ".ass") or not path.is_file():
        raise ValueError("captions are a .json, .srt, .vtt or .ass file")
    return [_text(path.read_text(encoding="utf-8-sig", errors="replace"))], False


def _frames(run: Run, args: dict[str, Any]) -> tuple[Content, bool]:
    command = ["frames", str(project(args.get("project")))]
    if seconds := args.get("seconds"):
        if not isinstance(seconds, list) or not all(type(item) in (int, float) and item >= 0 for item in seconds):
            raise ValueError("seconds is a list of numbers from 0")
        command += ["--at", *(str(float(item)) for item in seconds)]
    code, out = run(command)
    content = [_text(out)]
    if code == 0:
        for name in json.loads(out).get("files", []):
            if str(name).lower().endswith(".png"):
                content.append(picture(Path(name)))
    return content, code != 0


@dataclass(frozen=True, slots=True)
class Tool:
    description: str
    call: Callable[[Run, dict[str, Any]], tuple[Content, bool]]
    inputs: dict[str, Any] = field(default_factory=dict)
    required: tuple[str, ...] = ()
    writes: bool = False

    def describe(self, name: str) -> dict[str, Any]:
        schema = {"type": "object", "properties": self.inputs, "required": list(self.required)}
        hints = {"readOnlyHint": not self.writes, "destructiveHint": False, "openWorldHint": False}
        return {"name": name, "description": self.description, "inputSchema": schema, "annotations": hints}


_PROJECT = {"project": {"type": "string", "description": "project name in work/projects, or a path in work/"}}


def _file(description: str) -> dict[str, Any]:
    return {"file": {"type": "string", "description": description}}


TOOLS = {
    "list_projects": Tool("List the projects with their last render and check.", _list_projects),
    "check_project": Tool(
        "Check the configuration and safe margins of a project.", _check, _PROJECT, ("project",), True
    ),
    "recommend": Tool("Recommend fps and size for a project, with reasons.", _recommend, _PROJECT, ("project",)),
    "loudness": Tool("Measure loudness and peaks of a finished file.", _loudness, _file("a file in work/"), ("file",)),
    "read_captions": Tool("Read a captions file.", _captions, _file("captions file in work/"), ("file",)),
    "review_frames": Tool(
        "Draw a review sheet of the film and return it as a picture. It writes out/frames.png and can take minutes.",
        _frames,
        _PROJECT | {"seconds": {"type": "array", "items": {"type": "number"}, "description": "exact moments"}},
        ("project",),
        writes=True,
    ),
}


class _Fault(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code


def _result(method: str, params: dict[str, Any], run: Run) -> dict[str, Any]:
    if method == "initialize":
        asked = params.get("protocolVersion")
        version = asked if asked in PROTOCOLS else PROTOCOLS[0]
        info = {"name": "reels", "version": __version__}
        return {"protocolVersion": version, "capabilities": {"tools": {}}, "serverInfo": info}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [tool.describe(name) for name, tool in TOOLS.items()]}
    if method != "tools/call":
        raise _Fault(-32601, f"unknown method {method}")
    name, args = params.get("name"), params.get("arguments") or {}
    if not isinstance(name, str) or name not in TOOLS or not isinstance(args, dict):
        raise _Fault(-32602, "unknown tool or arguments that are not an object")
    try:
        content, failed = TOOLS[name].call(run, args)
    except (OSError, ValueError) as error:
        content, failed = [_text(str(error))], True
    return {"content": content, "isError": failed}


def handle(line: bytes, run: Run = run_reels) -> dict[str, Any] | None:
    """Answer one line of JSON-RPC. A notification gets no answer."""
    number: object = None
    try:
        try:
            message = json.loads(line)
        except (ValueError, RecursionError):
            raise _Fault(-32700, "the line is not JSON") from None
        if not isinstance(message, dict) or not isinstance(message.get("method"), str):
            raise _Fault(-32600, "not a request")
        if "id" not in message:
            return None
        number = message["id"]
        params = message.get("params") or {}
        if not isinstance(params, dict):
            raise _Fault(-32602, "params must be an object")
        return {"jsonrpc": "2.0", "id": number, "result": _result(message["method"], params, run)}
    except _Fault as fault:
        return {"jsonrpc": "2.0", "id": number, "error": {"code": fault.code, "message": str(fault)}}


def serve(source: BinaryIO, target: BinaryIO, run: Run = run_reels) -> None:
    """Answer requests until the client closes the input."""
    for line in source:
        if line.strip() and (reply := handle(line, run)) is not None:
            target.write(json.dumps(reply).encode("ascii") + b"\n")
            target.flush()
