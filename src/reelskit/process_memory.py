"""Memory of this process and everything it started, with the standard library only."""

from __future__ import annotations

import ctypes
import mmap
import os
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path


def tree_bytes(processes: Iterable[tuple[int, int, int]], root: int) -> int:
    """Return the bytes of ``root`` and its descendants. ``processes`` holds (process, parent, bytes)."""
    children: dict[int, list[int]] = {}
    sizes: dict[int, int] = {}
    for process, parent, size in processes:
        children.setdefault(parent, []).append(process)
        sizes[process] = size
    total, waiting, seen = 0, [root], set[int]()
    while waiting:
        process = waiting.pop()
        if process not in seen:
            seen.add(process)
            total += sizes.get(process, 0)
            waiting += children.get(process, [])
    return total


def used_bytes() -> int:
    """Return the memory in use now, or 0 when the system does not tell. Shared pages count in every process."""
    try:
        if sys.platform == "win32":
            return _windows()
        if sys.platform == "linux":
            return tree_bytes(_linux(), os.getpid())
        return tree_bytes(_ps(), os.getpid())
    except (OSError, ValueError, subprocess.SubprocessError) as _:
        return 0


def _linux() -> Iterable[tuple[int, int, int]]:
    page = mmap.PAGESIZE
    for folder in Path("/proc").glob("[0-9]*"):
        try:
            fields = (folder / "stat").read_text(encoding="utf-8", errors="replace").rpartition(")")[2].split()
            yield int(folder.name), int(fields[1]), int(fields[21]) * page
        except (OSError, ValueError, IndexError) as _:
            continue


def _ps() -> Iterable[tuple[int, int, int]]:
    command = ["ps", "-axo", "pid=,ppid=,rss="]
    listing = subprocess.run(command, capture_output=True, text=True, check=True, timeout=10).stdout
    for line in listing.splitlines():
        process, parent, kilobytes = map(int, line.split())
        yield process, parent, kilobytes * 1024


if sys.platform == "win32":
    import ctypes.wintypes

    class _Entry(ctypes.Structure):
        _fields_ = [
            ("size", ctypes.wintypes.DWORD),
            ("usage", ctypes.wintypes.DWORD),
            ("process", ctypes.wintypes.DWORD),
            ("heap", ctypes.c_size_t),
            ("module", ctypes.wintypes.DWORD),
            ("threads", ctypes.wintypes.DWORD),
            ("parent", ctypes.wintypes.DWORD),
            ("priority", ctypes.wintypes.LONG),
            ("flags", ctypes.wintypes.DWORD),
            ("name", ctypes.c_char * 260),
        ]

    class _Counters(ctypes.Structure):
        _fields_ = [
            ("size", ctypes.wintypes.DWORD),
            ("faults", ctypes.wintypes.DWORD),
            ("peak_working_set", ctypes.c_size_t),
            ("working_set", ctypes.c_size_t),
            ("rest", ctypes.c_size_t * 6),
        ]

    def _windows() -> int:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateToolhelp32Snapshot.restype = ctypes.wintypes.HANDLE
        kernel.OpenProcess.restype = ctypes.wintypes.HANDLE
        kernel.CloseHandle.argtypes = [ctypes.wintypes.HANDLE]
        kernel.Process32First.argtypes = [ctypes.wintypes.HANDLE, ctypes.c_void_p]
        kernel.Process32Next.argtypes = [ctypes.wintypes.HANDLE, ctypes.c_void_p]
        kernel.K32GetProcessMemoryInfo.argtypes = [ctypes.wintypes.HANDLE, ctypes.c_void_p, ctypes.wintypes.DWORD]
        snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
        entry = _Entry(size=ctypes.sizeof(_Entry))
        found: list[tuple[int, int]] = []
        more = kernel.Process32First(snapshot, ctypes.byref(entry))
        while more:
            found.append((entry.process, entry.parent))
            more = kernel.Process32Next(snapshot, ctypes.byref(entry))
        kernel.CloseHandle(snapshot)

        def size(process: int) -> int:
            handle = kernel.OpenProcess(0x1000, False, process)
            if not handle:
                return 0
            counters = _Counters(size=ctypes.sizeof(_Counters))
            read = kernel.K32GetProcessMemoryInfo(handle, ctypes.byref(counters), counters.size)
            kernel.CloseHandle(handle)
            return int(counters.working_set) if read else 0

        tree = _descendants(found, os.getpid())
        return sum(map(size, tree))

    def _descendants(found: list[tuple[int, int]], root: int) -> set[int]:
        tree, grown = {root}, True
        while grown:
            new = {process for process, parent in found if parent in tree} - tree
            tree |= new
            grown = bool(new)
        return tree
