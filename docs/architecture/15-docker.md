# Docker image

The `Dockerfile` in the main folder of the repository builds an image with Python 3.14, FFmpeg, Chromium and the kit with the `motion` extra, for x86 and ARM computers. The image is not published, so you build it yourself from a clone of the repository.

```bash
docker build -t zawstudio-reels .
docker run --rm zawstudio-reels reels doctor
```

## Render a film

Mount your `work/` folder at `/reels/work`. It is the only folder that keeps files after the container stops.

```bash
mkdir -p work
docker run --rm --shm-size=1g -v "$PWD/work:/reels/work" zawstudio-reels reels render examples/animated-film
```

The film is then in `work/results/animated-film/`. The `reels.toml` of the image sends the results of every project to `work/results/<name of the project>/`. Your own projects work the same way: `reels render work/projects/my-film`.

The container runs as the user `reels` with the number 1000, not as root. On Linux, when your user has another number, add `--user "$(id -u):$(id -g)"`, so the container can write to your folder and the files are yours. In PowerShell write `${PWD}` instead of `$PWD`.

## Fonts

The container does not see the fonts of your computer. It has only DejaVu and the fonts that Chromium needs. Put your fonts in `work/assets/fonts/` with their license in `work/assets/manifest.json`, and name them in `film.json` or in the CSS of the film. A film that names a font of your system looks different in the container, or stops with a message.

## Versions

| Part | Where the version is fixed |
|---|---|
| Python and Debian | the tag and digest after `FROM` |
| FFmpeg, system libraries and fonts | the date in `DEBIAN_SNAPSHOT`, a day of [snapshot.debian.org](https://snapshot.debian.org) |
| Python packages | `docker/requirements.txt` |
| Chromium | the version of `playwright` in that file |

`reels doctor` in the container prints the versions of Python, the packages, FFmpeg and Chromium. To update, change the values above together and build again.

## Same frames on two computers

Build or copy one image, and use computers with the same processor type. The video encoder takes its number of threads from the number of processors, so give both containers the same processors, for example `--cpuset-cpus=0-3`. To move an image without a registry, use `docker save` and `docker load`.

What this gives depends on the engine of the film. It was measured on 2026-12-31 on one x86 computer, with two containers of one image:

| Film | Engine | Result |
|---|---|---|
| `examples/text-film` | `ffmpeg` | all 300 frames identical with `--cpuset-cpus=0-3`; another number of processors gives other frames |
| `examples/animated-film`, draft | `motion` | **frames are not identical**: a small part of the Chromium captures differs by a few pixels on each run, also with `--workers 1` |

So an animated film looks the same, but a checksum of its frames does not prove anything.

The text film was also compared between two computers, in [a run of 2026-12-31](https://github.com/zawstudiodev/zawstudioReelsKit/actions/runs/53043796030) on GitHub runners, which loaded the same image with `--cpuset-cpus=0-3`:

| Runners | Processors of the two computers | Frames of the text film |
|---|---|---|
| ARM | both Neoverse-N2 | all 300 identical |
| x86 | AMD EPYC 9V74 and AMD EPYC 7763 | different |

Animated films were not compared between two computers.

The workflow [`docker.yml`](../../.github/workflows/docker.yml) builds the image on x86 and ARM runners, looks for private files and tokens, renders two films from `examples/`, and compares the frames of the text film on a second runner. Different frames fail the workflow when both runners have the same processor model. With two models it only warns.

## What is in the image

`.dockerignore` lets only the source, the templates, the examples and the files of the build into the image. `work/`, tokens, cookies and your videos stay outside. Never pass a token with `ENV` or `ARG` in the `Dockerfile`; give it to `docker run` with `-e` when a command needs it.
