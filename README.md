<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
    <img src="docs/assets/logo-light.svg" alt="ZAWStudio" width="120">
  </picture>
</p>

<h1 align="center">ZAWStudio Reels Kit</h1>

<p align="center">
  Make vertical 9:16 reels with an AI agent, from the first idea to a finished MP4.<br>
  Free, open source and running on your own computer.
</p>

<p align="center">
  <a href="https://github.com/zawstudiodev/zawstudioReelsKit/releases/latest"><b>Download</b></a> ·
  <a href="#what-works">What works</a> ·
  <a href="#install">Install</a> ·
  <a href="#commands">Commands</a> ·
  <a href="#contributing">Contributing</a>
</p>

## What works

- Animated films from HTML, SVG and WebGL, with motion blur
- Simple text films with fades and a soundtrack
- 24 to 60 fps in 720p, 1080p and 4K, with a recommendation for your content
- Original music and sound effects, mastered to −14 LUFS
- Safe margin and loudness checks
- 15 [agent skills](docs/skills.md) for Codex and Claude Code
- Signed webhooks and a local event log

**Planned**

- HyperFrames render engine
- Automatic check of caption timing

Nothing is ever published for you. Your projects and films stay in the private `work/` folder, which git ignores.

## Install

You need Python 3.14 and ffmpeg. Download `zawstudioReelsKit.zip` from the [latest release](https://github.com/zawstudiodev/zawstudioReelsKit/releases/latest) and unzip it, open a terminal in its folder and run the commands for your system.

### Windows

Use Command Prompt. After the first two commands, close it and open it again in the same folder.

```bat
winget install Python.Python.3.14
winget install Gyan.FFmpeg

py -3.14 -m venv .venv
.venv\Scripts\activate
python -m pip install -e ".[motion]"
playwright install chromium
```

### macOS

Uses [Homebrew](https://brew.sh). The plain `ffmpeg` formula cannot draw text, so the kit needs `ffmpeg-full`.

```sh
brew install python@3.14 ffmpeg-full
brew link --overwrite --force ffmpeg-full

python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[motion]"
playwright install chromium
```

### Linux

For Ubuntu 26.04 or newer. On other systems, install Python 3.14 and ffmpeg with your package manager.

```sh
sudo apt update
sudo apt install python3.14-venv ffmpeg

python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[motion]"
playwright install --with-deps chromium
```

### Check that it works

This renders the sample animation to `work/sample.mp4`:

```sh
reels render templates/project --quality draft --out work/sample.mp4
```

In every new terminal, run the `activate` line again before you use `reels`.

## Commands

| Command | What it does |
|---|---|
| `reels init <name>` | creates a new project in `work/projects/` |
| `reels check <project>` | checks the settings and safe margins |
| `reels recommend <project>` | suggests fps and size, with reasons |
| `reels profiles` | lists the content, size, quality and platform choices |
| `reels frames <project>` | saves a sheet of frames to review before the render |
| `reels render <project>` | renders the film to MP4 |
| `reels loudness <file>` | measures the loudness of a finished film |
| `reels skills list` | lists the agent skills |
| `reels skills sync --agent claude-code` | copies the skills for Claude Code (Codex reads them directly) |
| `reels assets scan` | records shared files from `work/assets/` |
| `reels assets verify` | finds missing or changed shared files |
| `reels events` | shows the latest local events |
| `reels webhook serve` | starts the local webhook receiver |
| `reels ci` | runs all project checks |
| `reels version` | shows the version |

`<project>` is a folder, for example `work/projects/summer-in-gdansk`. You can choose the output yourself:

```sh
reels render work/projects/summer-in-gdansk --fps 60 --size 4k --quality master
```

Add `--help` to any command to see its options. For everything else, see the [documentation](docs/architecture/README.md).

## Contributing

Ideas, bug reports and pull requests are welcome.

1. Fork the repository and create a branch.
2. Make your change and run `reels ci`.
3. Open a pull request. Its title becomes your line in **What's Changed**, so write one clear sentence.

The full guide is in [CONTRIBUTING.md](CONTRIBUTING.md). The code is available under the [MIT license](LICENSE). The ZAWStudio name and logo are not part of that license.

---

<p align="center">
  <a href="https://zawstudio.dev">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.svg">
      <img src="docs/assets/logo-light.svg" alt="ZAWStudio" width="56">
    </picture>
  </a>
  <br>
  <a href="https://zawstudio.dev"><b>zawstudio.dev</b></a>
</p>
