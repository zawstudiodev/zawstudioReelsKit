"""A ``reels`` process that is started before it is needed, because starting one takes longer than drawing a frame."""

from __future__ import annotations

import contextlib
import json
import subprocess
import sys
import threading

WAITING = """
import json, os, sys, tempfile
from reelskit.cli.app import main

home = os.getcwd()
os.chdir(tempfile.gettempdir())
line = sys.stdin.buffer.readline()
os.chdir(home)
sys.exit(main(json.loads(line)) if line else 0)
"""


def _start() -> subprocess.Popen[bytes]:
    pipe = subprocess.PIPE
    return subprocess.Popen([sys.executable, "-c", WAITING], stdin=pipe, stdout=pipe, stderr=pipe)


class Worker:
    """Runs one ``reels`` command at a time, each in a fresh process."""

    def __init__(self) -> None:
        self._spare: subprocess.Popen[bytes] | None = None
        self._lock = threading.Lock()

    def prepare(self) -> None:
        with self._lock:
            if self._spare is None:
                self._spare = _start()

    def run(self, arguments: list[str], timeout: float) -> subprocess.CompletedProcess[bytes]:
        with self._lock:
            process, self._spare = self._spare or _start(), None
        try:
            output, errors = process.communicate(json.dumps(arguments).encode() + b"\n", timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise
        finally:
            self.prepare()
        return subprocess.CompletedProcess(arguments, process.returncode, output, errors)

    def close(self) -> None:
        with self._lock:
            spare, self._spare = self._spare, None
        if spare:
            with contextlib.suppress(OSError):
                spare.communicate(b"")
