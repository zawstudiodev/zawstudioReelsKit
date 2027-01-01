# 12. Python environment

The project runs on **Python 3.13, 3.14 and 3.15**. CI tests 3.13 and 3.15 on Linux, Windows and macOS, and 3.14 on Linux. The core has no external dependencies.
The `speech` extra does not install on 3.15 yet, because one of its dependencies (`onnxruntime`) has no build for it.

| Item | Value |
|---|---|
| Layout | `src/reelskit`, installed in editable mode |
| Build | hatchling |
| Development tools (`dev` extra) | `ruff>=0.15`, `mypy>=1.19` |
| Animation and sound (`motion` extra) | `numpy`, `scipy`, `playwright` |
| Syntax colors of [`reels code`](02-pipeline.md#code-that-types-and-changes) (`code` extra) | `pygments` |
| Second [scene detector](02-pipeline.md#scenes-of-your-recordings) (`scenes` extra) | `scenedetect` |
| Captions from a recording (`speech` extra) | `faster-whisper` |
| [Following a person](16-clips.md#follow-a-person-in-a-wide-clip) (`reframe` extra) | `opencv-python-headless` |
| [Removing a background](16-clips.md#remove-the-background) with a model (`matte` extra) | `rembg`, `onnxruntime` |
| Lint and format | `ruff check .`, `ruff format --check .` |
| Types | `mypy` in strict mode for `src` and `tests` |
| All checks | `reels ci` |

## Setup (Windows PowerShell)

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev,motion]"
reels ci
```

If `py -3.14` does not work, install Python 3.14, e.g. with `uv python install 3.14`, and use the full path to `python.exe`.

## ffmpeg

Rendering and loudness need `ffmpeg` in PATH. Check it with `ffmpeg -version`. Unit tests do not need it.
A build with the `whisper` filter can also find the words of a recording, see [Captions from a recording](02-pipeline.md#captions-from-a-recording). `reels doctor` says if yours has it.

## Rules

- Code must run on Python 3.13: no syntax or library calls that need a newer version. Ruff and mypy check against 3.13.
- Justify every new core dependency in the pull request. Prefer the standard library.

## Installing missing parts

`reels doctor` marks every optional part as `ready` or `missing` and says what a missing part would allow.
`reels doctor --fix` offers to install what the kit knows how to install:

| Part | Command |
|---|---|
| ffmpeg | `winget install --exact --id Gyan.FFmpeg`, `brew install ffmpeg-full` with `brew link`, or `sudo apt-get install ffmpeg` |
| Chromium | `python -m playwright install chromium`, when the `playwright` package is installed |

Every command is printed first and runs only after you answer `y`. There is no option that answers for you, so with
`--json`, `--quiet` or without a terminal nothing is installed. A failed command stops the steps of that part and is
reported; the kit runs nothing else to repair or undo it. Python and Python packages are only named, never installed.
On Linux a build of ffmpeg cannot gain filters, so for a missing optional filter the kit offers nothing.
