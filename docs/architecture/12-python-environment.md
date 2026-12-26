# 12. Python environment

The project requires **Python 3.14**. The core has no external dependencies.

| Item | Value |
|---|---|
| Layout | `src/reelskit`, installed in editable mode |
| Build | hatchling |
| Development tools (`dev` extra) | `ruff>=0.15`, `mypy>=1.19` |
| Animation and sound (`motion` extra) | `numpy`, `scipy`, `playwright` |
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

### Install a missing part

`reels doctor` names every missing part and the command that installs it. `reels doctor --fix` runs these commands for you:

| Part | Windows | macOS | Linux |
|---|---|---|---|
| ffmpeg | `winget` | Homebrew | `apt` |
| numpy, scipy, playwright | `pip` | `pip` | `pip` |
| Chromium | Playwright | Playwright | Playwright, which also asks `apt` for the libraries |

- Every command is shown before it runs and waits for `y`. Any other answer skips the part. The installer can still ask its own questions, for example about a license or your password.
- The packages and Chromium go to the Python that runs `reels`. An environment without `pip`, such as one made by `uv`, uses `uv pip`.
- When a command fails, the message gives its exit code, and no other command starts. Installations that were finished before it stay.
- Without `winget`, Homebrew or `apt`, the message says so and ffmpeg is not installed.
- After a new ffmpeg on Windows, an open terminal may not find it. Then open a new one and run `reels doctor` again.
- `--yes` runs the commands without a question, for scripts. It also answers the questions of `apt` and accepts the agreements of `winget`, with options that you see in the shown command. With `--json`, where nobody can answer, `--fix` needs it.

HyperFrames and Python itself are never installed. `reels doctor` only shows their commands.

### Optional filters

The kit works without these filters. `reels doctor` shows a row for each of them with `ready` or `missing`:

| Filter | What it allows |
|---|---|
| `vidstabdetect` | steady shaky clips |
| `zscale` | HDR clips and clips with wide colors |
| `libvmaf` | measure how much the encoder changed the picture |
| `libplacebo` | more detail in the highlights of HDR clips; it needs a graphics driver with Vulkan, so the check converts one small picture |
| `whisper` | captions from a recording without a Python package |

A full build has all five: `Gyan.FFmpeg` for Windows ([libraries](https://www.gyan.dev/ffmpeg/builds/), checked on 2026-12-26) and `ffmpeg-full` from Homebrew for macOS and Linux ([formula](https://github.com/Homebrew/homebrew-core/blob/HEAD/Formula/f/ffmpeg-full.rb), checked on 2026-12-26).
`--fix` does not replace a working ffmpeg only to get an optional filter. Run the shown command yourself when you want one.

## Rules

- Do not lower the Python version in `pyproject.toml` or the workflows.
- Justify every new core dependency in the pull request. Prefer the standard library.
