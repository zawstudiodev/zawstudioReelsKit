# ZAWStudio Reels Kit

Make vertical 9:16 reels on your own computer, alone or with an AI agent: animated films from HTML, SVG and WebGL, text films,
music, captions, and checks of the finished film. Free and open source. Nothing is ever published for you.

## Your first film

Install [uv](https://docs.astral.sh/uv/getting-started/installation/). It also brings Python 3.14 when you do not have it.

```sh
uv tool install "reelskit[motion]"
reels setup films
```

`reels setup` creates the folder `films` with a first project. It then checks your computer and offers to install ffmpeg and Chromium.
Each command is shown first and runs only after your yes. Open a new terminal in the folder `films` and render:

```sh
reels render work/projects/first-film
```

The film is `work/projects/first-film/out/first-film.mp4`. Change it in `work/projects/first-film`, or start another one with `reels init <name>`.

## Other ways to install

| Way | Command |
|---|---|
| [pipx](https://pipx.pypa.io/stable/) with Python 3.14 | `pipx install "reelskit[motion]"` |
| pip in a virtual environment with Python 3.14 | `python -m pip install "reelskit[motion]"` |
| one command without an installation | `uvx reelskit profiles` |

Without `[motion]` the kit has no Python dependencies. It then renders text films and checks films, but no animations.

## With an agent

The package holds the instructions for agents, such as writing a brief, a storyboard or captions. This copies them to your folder, for example for Codex:

```sh
reels skills sync --agent codex
```

`reels skills sync --help` lists the other agents.

## More

- [All commands and examples](https://github.com/zawstudiodev/zawstudioReelsKit#readme)
- [Documentation](https://github.com/zawstudiodev/zawstudioReelsKit/tree/master/docs/architecture)
- [Questions and problems](https://github.com/zawstudiodev/zawstudioReelsKit/issues)
- [Security](https://github.com/zawstudiodev/zawstudioReelsKit/blob/master/SECURITY.md)
