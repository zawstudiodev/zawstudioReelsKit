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

The package works in any folder. It holds the sample project, the animation library and the skills. Three commands give the first film:

```sh
uv tool install "reelskit[motion]"
reels setup films
reels render work/projects/first-film
```

Run the last one in a new terminal in the folder `films`. [uv](https://docs.astral.sh/uv/getting-started/installation/) downloads Python 3.14 when the computer does not have it.

| Way | Install | Update | Remove |
|---|---|---|---|
| uv | `uv tool install "reelskit[motion]"` | `uv tool upgrade reelskit` | `uv tool uninstall reelskit` |
| [pipx](https://pipx.pypa.io/stable/) | `pipx install "reelskit[motion]"` | `pipx upgrade reelskit` | `pipx uninstall reelskit` |
| pip in a virtual environment | `python -m pip install "reelskit[motion]"` | the same with `--upgrade` | `python -m pip uninstall reelskit` |
| one run without an installation | `uvx reelskit profiles` | | |

- pipx and pip need Python 3.14 that is already installed.
- Removing the package leaves your folder with `work/` as it is. Chromium stays in the cache of Playwright.
- A message about a missing part names the command for the way that you used.
- Only `reels ci` and `reels list --examples` need a clone, and both say so.
- The address of a wheel works like the name, also before a version is on PyPI: `uv tool install "reelskit[motion] @ https://github.com/zawstudiodev/zawstudioReelsKit/releases/download/v<version>/reelskit-<version>-py3-none-any.whl"`. Releases after 0.3.0 have this file.

## Docker

The image holds the kit, Python, FFmpeg, Chromium and fonts, each in one fixed version, for x86 and ARM. A server, a CI job and your computer then render with the same programs. It is not published, so build it once. The address of a tag works for releases after 0.3.0, and `docker build --tag reelskit .` does the same in a clone:

```sh
docker build --tag reelskit "https://github.com/zawstudiodev/zawstudioReelsKit.git#v<version>"
```

Run every command in the folder that holds `work/`:

```sh
mkdir -p work
docker run --rm --user "$(id -u):$(id -g)" --volume "$PWD/work:/films/work" reelskit reels init my-film
docker run --rm --user "$(id -u):$(id -g)" --volume "$PWD/work:/films/work" reelskit reels render work/projects/my-film
```

- In PowerShell leave out `--user "$(id -u):$(id -g)"`. On Linux it makes you the owner of the films. Without it the container uses the normal user number 1000, never root.
- The container sees only the folders after `--volume`. Without one it cannot save anything and says so, so no film disappears together with the container.
- The examples of a clone need `--volume "$PWD/examples:/films/examples"`, and then `reels render examples/text-film`.
- Rendering needs no internet. Add `--network none` when a film comes from somebody else.
- `docker run --rm reelskit reels doctor` prints the version of every part.

### Fonts in the container

The container does not see the fonts that are installed on your computer. A film that asks for one of them by name gets another font and looks different.

- Keep the font file in `work/assets/fonts/` and name the file: in `font` of `film.json`, or with `@font-face` in the style of a film page. Such a film looks the same with and without the container.
- `docker run --rm reelskit fc-list : family` lists the fonts of the image. They cover Latin, Greek and Cyrillic letters, Chinese, Japanese, Thai and emoji.
- An own image can add fonts or Python packages:

```dockerfile
FROM reelskit
USER root
COPY my-fonts /usr/local/share/fonts
USER reels
```

### The same frames on two computers

One image gives the same frames on computers with the same type of processor and the same number of processor cores. The number matters because x264 shares the work among them, and that changes single pixels. Give the container the same cores everywhere, for example the first four with `--cpuset-cpus 0-3`. Between different processors, such as Intel and ARM, single pixels can differ.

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
