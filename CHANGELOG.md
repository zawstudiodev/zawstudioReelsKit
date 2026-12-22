# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow [SemVer](https://semver.org/).

## [Unreleased]

### Added
- `motion` engine: films from `data/motion.json` with HTML, SVG and WebGL animation, motion blur and up to 60 fps.
- `reels recommend`: suggests fps and size from the content type, the platform and the footage, with reasons.
- Footage analysis that finds repeated frames in clips saved as 60 fps and warns about clips too small for a full-screen crop.
- `reels render --fps --size --quality`: 24 to 60 fps, 720p, 1080p or 4K, and `draft`, `standard` or `master` quality.
- `reels profiles` lists all choices. `reels init` accepts `--content` and `--platform`.
- A note before the render when a size breaks a platform limit, and a file size check after it.
- `reel-render-settings` skill.
- `reelskit.sound`: music and effect synthesis, a limiter and mastering to −14 LUFS.
- `reels frames`: a sheet of frames for review.
- Editor skills: `reel-hook-pacing`, `reel-motion-design`, `reel-transitions-typography`, `reel-sound-design`, `reel-quality-review`.
- `reels ci` checks that nothing from the private `work/` folder is tracked by git.
- Working animation example in `templates/project/film/`.
- The package ships type information (`py.typed`). CI also checks formatting and types.
- Live tests that render real films and check their picture, sound and loudness.
- Installer test that runs the README commands on clean Windows, macOS and Linux machines.
- Workflows for security checks, contribution rules, labels and an automatic retry when GitHub has no free machine.
- Checksums in every release, and a check that the tag, package version and changelog agree.

### Changed
- The project is named `zawstudioReelsKit`.
- The README is shorter: logo, features, installation for Windows, macOS and Linux, commands and contributing.
- CI runs on Linux, Windows and macOS.
- Releases include `zawstudioReelsKit.zip` and list changes from pull request titles.
- The default frame rate is the recommended one, 30 fps for most reels, instead of 60 fps. `fps` in `motion.json` still wins.
- `fps` and `resolution` in `reel.json` accept `auto`, and new projects start with it.
- Motion blur density no longer depends on the frame rate, and still frames render faster.
- Both engines share one set of encoder settings, with a keyframe every two seconds and 48 kHz audio.
- The whole project is in English: command output, errors, documentation, skills, templates and the project page.
- The package uses a `src` layout and is split by domain: `cli`, `project`, `film`, `motion`, `sound`, `agents`, `integrations`. Import paths changed, except for `reelskit.sound`.
- `reels ci` check names are `tests`, `compile`, `skills`, `projects`, `assets` and `privacy`. Failures are labelled `[FAIL]`.
- Projects, assets and the event log share one private `work/` folder instead of `projects/`, `store-assets/` and `analytics/`.
- `reels init` creates the project in `work/projects/` with the folders `assets/`, `data/`, `film/`, `out/` and `video/`.
- `hatchling` builds the package, so `*.egg-info` no longer appears in the root folder.
- `reel-promo-film` covers the whole process with the new engine.

### Fixed
- The macOS instructions install `ffmpeg-full`, because the plain Homebrew `ffmpeg` cannot draw text.
- A film page with a script error is reported at once instead of after 30 seconds.
- `reels ci` no longer stops with an error when git is not installed.
- `reels assets scan` reads the `fonts/` and `photos/` folders and keeps the licenses and sources you entered.
- `reels ci` passes on a fresh clone when the assets exist only locally.
- Events reject `ip` only as a whole word, so `clip` and `description` are allowed.
- The webhook returns 401 for a bad signature and 400 for a bad body or `Content-Length` header.

## [0.2.0] - 2026-12-22

### Added
- `reels render`: renders `data/film.json` with the `ffmpeg` provider and measures loudness afterwards.
- `reels ci`: the CI Runner with checks for tests, bytecode, skills, projects and assets.
- `reels skills list` and `reels skills sync --agent claude-code`.
- `reels assets scan` and `reels assets verify` with a manifest.
- `reels webhook serve` with an HMAC-SHA256 signature and a 300 s time window.
- `reels events`: a local event log.
- Tokens from `REELS_<NAME>_TOKEN`, redacted in messages.
- Project page in `site/` and the `pages.yml` workflow.
- ruff and mypy configuration in `pyproject.toml`.

### Changed
- Python 3.14 is required, also in CI and releases.
- Skills moved from `skills/` to `.agents/skills/`. New skills: `reel-promo-film`, `reel-store-assets`, `reel-ci-runner`.
- The default projects folder is `projects/` instead of `reels/`, with a `--projects-root` flag.
- Architecture documentation is split into files in `docs/architecture/`.

## [0.1.0] - 2026-12-22

### Added
- The `reels` command with `init`, `check`, `loudness` and `version`.
- Checks for the 130 px margin and the project configuration (`reel.json`).
- LUFS measurement with ffmpeg (target −14 LUFS).
- Six agent skills.
- Reel project template, issue and pull request templates, CI and documentation.
