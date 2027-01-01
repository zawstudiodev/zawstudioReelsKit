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
  <a href="#examples">Examples</a> ·
  <a href="#commands">Commands</a> ·
  <a href="#contributing">Contributing</a>
</p>

## What works

- Animated films from HTML, SVG and WebGL, with motion blur and video clips
- Text films with several texts, video clips and captions
- 24 to 60 fps in 720p, 1080p and 4K, with a recommendation for your content
- Original music and sound effects, or your own voice with music that goes down while you speak
- Captions from SRT, WebVTT and ASS, with tools to move and join them
- One look of your brand for all films
- Checks of loudness, captions, margins, flashing, loops and black or frozen parts
- Sheets of frames, sharp covers and short GIF or WebP previews
- A review page on which your client writes notes
- Saved versions of a film, and credits with licenses
- Optional rendering of [HyperFrames](docs/architecture/03-providers.md#hyperframes-optional-tested) projects
- 22 [agent skills](docs/skills.md) for Codex and Claude Code
- JSON output of every command, signed webhooks and a local event log

Nothing is ever published for you. Your projects and films stay in the private `work/` folder, which git ignores.

## Install

You need Python 3.13, 3.14 or 3.15, and ffmpeg. The commands below install 3.14; with another of these versions, use its number instead. Captions from a recording (`speech` extra) do not install on 3.15 yet. Download `zawstudioReelsKit.zip` from the [latest release](https://github.com/zawstudiodev/zawstudioReelsKit/releases/latest) and unzip it, open a terminal in its folder and run the commands for your system.

### Windows

Use Command Prompt. After the first two commands, close it and open it again in the same folder.

```bat
winget install Python.Python.3.14
winget install Gyan.FFmpeg

py -3.14 -m venv .venv
.venv\Scripts\activate
python -m pip install -e ".[motion]"
playwright install chromium
reels doctor
```

With [Scoop](https://scoop.sh) you need no clone and no bucket. This one command installs `reels` with Python and ffmpeg:

```powershell
scoop install https://raw.githubusercontent.com/zawstudiodev/zawstudioReelsKit/master/packaging/scoop/zawstudio-reels.json
```

Animated films, such as the sample film of `reels init`, also need Chromium. Scoop prints the command for it after the install. `scoop uninstall zawstudio-reels` removes the program and leaves your `work/` folder.

### macOS

Uses [Homebrew](https://brew.sh). The plain `ffmpeg` formula cannot draw text, so the kit needs `ffmpeg-full`.

```sh
brew install python@3.14 ffmpeg-full
brew link --overwrite --force ffmpeg-full

python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[motion]"
playwright install chromium
reels doctor
```

### Linux

For Ubuntu 26.04 or newer. On other systems, install Python 3.13 or newer and ffmpeg with your package manager.

```sh
sudo apt update
sudo apt install python3.14-venv ffmpeg

python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[motion]"
playwright install --with-deps chromium
reels doctor
```

### Check that it works

`reels doctor` names every missing part with the command that installs it. It should end with `ready engines: ffmpeg, motion`. This renders the sample animation to `work/sample.mp4`:

```sh
reels render templates/project --quality draft --out work/sample.mp4
```

In every new terminal, run the `activate` line again before you use `reels`.

### Your first film

A new project already has a short sample film, so you can render it at once:

```sh
reels init summer-in-gdansk
reels render work/projects/summer-in-gdansk
```

Then fill in `brief.md`, change the animation in `film/` and run `reels check work/projects/summer-in-gdansk` before the next render.

### Docker

The `Dockerfile` puts FFmpeg, Chromium and the kit in fixed versions into one image, so you install nothing else. See [Docker image](docs/architecture/15-docker.md).

```bash
docker build -t zawstudio-reels .
docker run --rm --shm-size=1g -v "$PWD/work:/reels/work" zawstudio-reels reels render examples/animated-film
```

### GitHub Action

A repository with film projects can check them in each pull request with the [GitHub Action](docs/architecture/16-github-action.md).

## Examples

Finished films show how scenes, sound and settings work together: a text film, an animated film with its own music and a logo that draws itself. Each renders with one command and is free to reuse. See [examples](examples/README.md).

```sh
reels render examples/animated-film
```

## Commands

| Command | What it does |
|---|---|
| `reels setup [folder]` | prepares a folder with `work/` and the agent skills, for an installed package without a clone |
| `reels stock search <text>`, `reels stock add <id>` | finds free photos and videos on Pexels and adds them with author and license |
| `reels plugins` | shows installed plugins, which run code and stay off until you turn them on |
| `reels doctor` | checks what your computer needs to render films, `--fix` offers to install it after a yes |
| `reels init <name>` | creates a new project with a sample film in `work/projects/` |
| `reels copy <old> <new>` | starts a new project from another one, without its renders and results |
| `reels rename <old> <new>` | renames the folder of a project and the paths in `data/` and `film/` that point to it |
| `reels search <text>` | finds a text in the captions, scripts and post texts of all your projects |
| `reels init <name> --ask` | also asks six short questions and writes `brief.md` from the answers |
| `reels init --from-script script.md` | creates a text film with one scene per heading or paragraph of the script |
| `reels init --from-photos FOLDER` | creates a slideshow of the pictures of a folder, in the order of their names |
| `reels init <name> --template quote` | starts from a template: `reels templates` lists them |
| `reels list` | lists your projects with the last render, the last check and the size |
| `reels status NAME approved` | records that a film is a draft, in review, approved or published |
| `reels status NAME --publish-on 2027-01-15` | plans the publishing date of a film |
| `reels calendar` | saves the publishing dates and statuses as `work/calendar.ics` for your calendar app |
| `reels check <project>` | checks the settings, the safe margins and the places that apps cover |
| `reels check --all` | checks every project, one line for each, for example after an update |
| `reels check <project> --deep` | also opens an animated film and measures where its texts are |
| `reels lint <project>` | finds code in an animated film, such as `Math.random()`, that can give another picture in a render |
| `reels verify <project>` | draws frames of an animated film twice, in two browsers and orders, and compares them |
| `reels hook <project>` | reviews the first 3 seconds of a rendered film: first text, cuts, movement and sound |
| `reels export <project> --timeline otio` | cuts the finished film into scenes and sounds for a video editor |
| `reels kit <project>` | collects the film, cover, captions, texts, credits and a checklist for one post |
| `reels recommend <project>` | suggests fps and size, with reasons |
| `reels profiles` | lists the content, size, quality and platform choices |
| `reels config set <key> <value>` | checks and saves a default in `reels.toml`, such as `quality draft` |
| `reels theme show` | shows the colors, fonts and other values of your brand |
| `reels theme export <file>` | saves the theme to a file for another folder or computer |
| `reels theme import <file>` | saves the colors and fonts of your brand for all films |
| `reels blocks list` | shows ready scenes of animated films, `reels blocks add <name> <project>` copies one |
| `reels shots <project>` | finds the shots of a storyboard that your assets do not have |
| `reels captions <project> file.srt` | imports captions from SRT, WebVTT or ASS and checks their timing |
| `reels captions <project> --export srt` | saves the captions as SRT, WebVTT, ASS or plain text (`--export ass`, `--export txt`) |
| `reels beats <project>` | finds the beats of the music, so that scenes change on them |
| `reels frames <project>` | saves a sheet of frames to review before the render |
| `reels watch <project>` | checks the project and refreshes that sheet after each saved change |
| `reels frames <project> --every 1s` | saves one frame for every second, with its time in the name |
| `reels frames <project> --interface tiktok` | shows the film under a neutral interface of the app, with the post text |
| `reels render <project>` | renders the film to MP4 |
| `reels render <project> --from 4 --to 8` | renders only a part of the film to a separate preview file |
| `reels render <project> --open` | renders the film and opens it with the default video player |
| `reels cover <project> --at 2.5` | saves one sharp frame as a cover image |
| `reels cover <project> --suggest` | shows sharp, bright moments for the cover with their times |
| `reels preview-image <project>` | saves a short GIF, WebP or APNG of the film |
| `reels wave <project>` | saves a picture of the sound with the scene changes |
| `reels loudness <file>` | measures the loudness and the peaks of a finished film |
| `reels flashing <file>` | searches a finished film for dangerous flashing |
| `reels loop <file>` | checks if a film loops smoothly |
| `reels versions <project>` | lists the saved versions of a film and restores one with `--restore` |
| `reels review <project>` | saves a page with the film for the notes of your client |
| `reels notes <project>` | shows the notes that came back |
| `reels prompter <project>` | shows the script as a teleprompter while you record |
| `reels credits <project>` | writes the credits and licenses of the files in a film |
| `reels openings <project>` | renders the first 3 seconds with each opening in `data/openings.json`, to compare hooks |
| `reels todo <project>` | lists what a project still misses before it can be published, and changes nothing |
| `reels series` | plans films with a shared look and keeps them alike |
| `reels preview` | shows one film in the browser while you change it, only on this computer |
| `reels skills list` | lists the agent skills and where each is installed |
| `reels skills sync --agent claude-code` | copies the skills for Claude Code (other [agents](docs/architecture/04-agents.md) read them directly); `--detect` finds the installed ones |
| `reels assets add <file> --license <name>` | adds one shared file with its license |
| `reels assets scan` | records shared files from `work/assets/` |
| `reels assets verify` | finds missing or changed shared files |
| `reels assets report` | finds equal, similar and unused shared files |
| `reels assets note ID --origin ai-generated --tool <name>` | notes how a shared file was made, so that `reels check` reminds you of the AI label |
| `reels assets remove ID` | deletes a shared file that no film uses, and its entry |
| `reels fonts add "Inter"` | downloads an open font with its license |
| `reels fonts check <project>` | finds characters that the font of a film does not have |
| `reels pack PROJECT` | puts a project and the assets its film uses into one file for another computer |
| `reels share-local PROJECT --lan` | shows the newest film on a phone in the same network |
| `reels render <project> --language en` | makes one film in several languages |
| `reels describe <project>` | makes a second version of a film with audio description |
| `reels import figma <link>` | turns a Figma frame, or a frame saved as SVG, into an animated film with layers |
| `reels spell <project>` | finds spelling and typing mistakes in texts, captions and the post text |
| `reels qr TEXT --out FILE` | makes a QR code without an online service, or an ending scene with it |
| `reels sign FILM --cert FILE --key FILE` | adds Content Credentials (C2PA) with your own certificate, needs `c2patool` |
| `reels voice <project> --voice-model FOLDER` | reads `data/script.json` aloud with a local speech model, one WAV per scene |
| `reels mask <project>` | lists the moments where `data/mask.json` hides words in captions, scene texts and sound |
| `reels audiogram RECORDING <project> --font FILE` | a film of a sound recording with a moving waveform and captions |
| `reels phone FILE` | warns when a phone speaker will lose sound: only low tones, or channels that cancel |
| `reels voice-clean FILE` | reduces the noise of a voice recording and keeps the original |
| `reels results import FILE` | reads the views that a platform exported; `reels results` shows them next to facts about each film |
| `reels unpack FILE` | restores a pack and checks every path and checksum first |
| `reels approve <project>` | records your approval or rejection of a film in the local log |
| `reels events` | shows the latest local events, of one project with `--project` |
| `reels webhook serve` | starts the local webhook receiver |
| `reels ci` | runs all project checks |
| `reels version` | shows the version |

`<project>` is a folder, for example `work/projects/summer-in-gdansk`. You can choose the output yourself:

```sh
reels render work/projects/summer-in-gdansk --fps 60 --size 4k --quality master
```

Add `--help` to any command to see its options, `--json` to get one JSON object for scripts and agents, or `--quiet` to see only warnings and errors. For everything else, see the [documentation](docs/architecture/README.md).

### Export for platforms

`reels export` makes a folder with the film, cover, captions and post text for every platform. It uploads nothing.

```sh
reels export examples/text-film --platform instagram,tiktok,x
```

More in [files for several platforms](docs/architecture/02-pipeline.md#files-for-several-platforms).

### Many films from a table

`reels batch` renders one film for each row of a CSV file. The film needs [parameters](docs/architecture/02-pipeline.md#parameters): run `reels init offers`, and add this line after `"page"` in `work/projects/offers/data/motion.json`:

```json
  "params": {"name": {"type": "text", "default": "Offer"}},
```

Save this table as `offers.csv`:

```text
file,name
jacket,Winter jacket
scarf,Wool scarf
```

```sh
reels batch work/projects/offers offers.csv
```

The page of the film reads the value as `film.params.name`. The sample page does not show it, so both films look the same until your page uses it.

### Scenes of your recordings

`reels footage` finds the scenes in the videos of `video/` and grades them. These commands make a project with a sample recording:

```sh
reels init trip
reels render examples/text-film --out work/projects/trip/video/recording.mp4
reels footage work/projects/trip
```

### Cut your recordings

`reels cut` joins the parts that `data/cuts.json` names to one clip, `video/cut-01.mp4`. In the project from the section above, save this as `work/projects/trip/data/cuts.json`:

```json
{"cuts": [{"file": "video/recording.mp4", "from": 0, "to": 2}, {"file": "video/recording.mp4", "from": 6, "to": 10}]}
```

```sh
reels cut work/projects/trip
```

### Sound effects

`reels sfx` lists, plays and saves the built-in effects. Saving one needs the `motion` extra.

```sh
reels sfx list
reels sfx add whoosh work/projects/trip
```

### Help in your editor

`reels schema` prints the JSON Schema of a data file, so your editor can complete and check its fields.

```sh
reels schema film.json
```

### Your own defaults

`reels config` shows your defaults from [`reels.toml`](docs/architecture/13-render-settings.md#your-own-defaults) and where each value comes from.

```sh
reels config
```

### Leftover folders

`reels clean` lists the temporary folders that stopped commands left behind. It deletes them only with `--yes`.

```sh
reels clean
```

### Completion with Tab

`reels completion` prints a script for bash, zsh, fish or PowerShell. For bash:

```sh
reels completion bash > ~/.reels-completion.bash
source ~/.reels-completion.bash
```

The other shells are in [completion with Tab](docs/architecture/02-pipeline.md#completion-with-tab).

## Contributing

Ideas, bug reports and pull requests are welcome.

1. Fork the repository and create a branch.
2. Make your change and run `reels ci`.
3. Open a pull request. Every commit becomes your line in **What's Changed**, so write one clear sentence in each.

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
