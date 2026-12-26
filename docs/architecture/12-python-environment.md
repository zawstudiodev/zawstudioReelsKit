# 12. Python environment

The project requires **Python 3.14**. The core has no external dependencies.

| Item | Value |
|---|---|
| Name of the package | `reelskit`, with the commands `reels` and `reelskit` |
| Layout | `src/reelskit`, installed in editable mode in a clone |
| Build | hatchling |
| Development tools (`dev` extra) | `ruff>=0.15`, `mypy>=1.19` |
| Animation and sound (`motion` extra) | `numpy`, `scipy`, `playwright` |
| Lint and format | `ruff check .`, `ruff format --check .` |
| Types | `mypy` in strict mode for `src` and `tests` |
| All checks | `reels ci` |

## Install without a clone

The package works in any folder. It holds the sample project, the animation library and the skills. Three commands give the first film on every system:

```sh
uv tool install "reelskit[motion]"
reels setup films
reels render work/projects/first-film
```

Run the last one in a new terminal in the folder `films`. [uv](https://docs.astral.sh/uv/getting-started/installation/) downloads Python 3.14 when the computer does not have it.

### One command for each system

| System | Install | Update | Remove |
|---|---|---|---|
| Windows | `winget install ZAWStudio.ReelsKit` | `winget upgrade ZAWStudio.ReelsKit` | `winget uninstall ZAWStudio.ReelsKit` |
| macOS with Apple silicon | `brew install zawstudiodev/tap/reelskit` | `brew upgrade zawstudiodev/tap/reelskit` | `brew uninstall zawstudiodev/tap/reelskit` |
| Linux | `uv tool install "reelskit[motion]"` | `uv tool upgrade reelskit` | `uv tool uninstall reelskit` |

The commands for Windows and macOS also install ffmpeg, Python and the packages for animations, and `reels setup films` gets Chromium. They work after the first release that is published there.

- With [Scoop](https://scoop.sh/) on Windows: `scoop install https://github.com/zawstudiodev/zawstudioReelsKit/releases/latest/download/reelskit.json`, later `scoop update reelskit` or `scoop uninstall reelskit`.
- On a Mac with an Intel processor use uv.
- An update replaces the whole installation. When a message told you to add a Python package, run that command again after the update.

### Other ways

| Way | Install | Update | Remove |
|---|---|---|---|
| uv | `uv tool install "reelskit[motion]"` | `uv tool upgrade reelskit` | `uv tool uninstall reelskit` |
| [pipx](https://pipx.pypa.io/stable/) | `pipx install "reelskit[motion]"` | `pipx upgrade reelskit` | `pipx uninstall reelskit` |
| pip in a virtual environment | `python -m pip install "reelskit[motion]"` | the same with `--upgrade` | `python -m pip uninstall reelskit` |
| one run without an installation | `uvx reelskit profiles` | | |

- pipx and pip need Python 3.14 that is already installed.
- Removing the kit leaves your folder with `work/` as it is, whatever installed it. Chromium stays in the cache of Playwright.
- A message about a missing part names the command for the way that you used.
- Only `reels ci` and `reels list --examples` need a clone, and both say so.
- The address of a wheel works like the name, also before a version is on PyPI: `uv tool install "reelskit[motion] @ https://github.com/zawstudiodev/zawstudioReelsKit/releases/download/v<version>/reelskit-<version>-py3-none-any.whl"`. Releases after 0.3.0 have this file.

## Setup in a clone (Windows PowerShell)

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
- `uvx` runs the kit from its cache, so there `--fix` offers to install the kit as a tool instead of adding packages to the cache.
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
