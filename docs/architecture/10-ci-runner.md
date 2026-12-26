# 10. CI Runner

`reels ci` runs the same checks on your computer and in GitHub Actions. The code is in `src/reelskit/ci.py`.

## Checks

| Name | What it verifies | Passes when |
|---|---|---|
| `python` | interpreter version | 3.14 or newer |
| `tests` | `unittest discover -s tests` | exit code 0 |
| `compile` | `compileall` for `src` and `tests` | no syntax errors |
| `skills` | headers in `.agents/skills` | the name matches the folder and a description exists |
| `projects` | the same as `reels check`, for `work/projects/*` and `examples/*` | format, fps, length, margins and the film file follow the rules |
| `assets` | manifest and SHA-256 in `work/assets` and `examples/assets` | no problems |
| `privacy` | `git ls-files work` | nothing from `work/` is tracked |

Every check returns `CheckResult(name, ok, message)`. The command exits with `1` when any check fails.

## Locally

```sh
reels ci
reels ci --skip-tests
```

## GitHub Actions

| Workflow | When | What it does |
|---|---|---|
| `ci.yml` | push to `master`, pull request | `ruff`, `mypy` for three systems, `actionlint` and `zizmor`; unit tests with coverage, `reels ci` and a CLI smoke test on Linux, Windows and macOS; builds the package, installs it on the three systems with pip, uv, uvx and pipx, and uses the commands in an empty folder with `scripts/try_package.py` |
| `live-tests.yml` | render code changes, every Monday, by hand | real renders with ffmpeg and Chromium, then checks of the picture, sound, loudness and webhook receiver; a first film from the installed package after `reels setup` on a clean system |
| `docker.yml` | changes of the Docker image, with the live tests on all three systems, before a release, by hand | builds the [image](#docker-image) for x86 and ARM next to planted private files and searches it for them; renders both examples as a normal user without a network on two computers for each processor and compares the frames |
| `installer-e2e.yml` | README, package or template changes, every Monday, by hand | unpacks the release archive on a clean system and runs the commands copied from the README |
| `security.yml` | push to `master`, pull request, every Monday | searches the git history for secrets, checks dependencies for known vulnerabilities, runs CodeQL when the repository is public |
| `review.yml` | pull request | checks the rules from `CONTRIBUTING.md` and keeps one comment with the result |
| `labeler.yml` | pull request | adds labels by branch name and changed files, using `.github/labeler.yml` |
| `retry.yml` | after a failed run | restarts jobs that never got a machine from GitHub, up to three times |
| `release.yml` | tag `v*` | see below |
| `pages.yml` | started by hand | deploys the static page |

`CI passed` is the only check that a branch rule has to require. It fails when any job of `ci.yml` fails.

GitHub reads `labeler.yml`, `retry.yml`, schedules and manual runs from `master` only, so changes to them start working after the merge.

### Live tests

They are in `tests/live_*.py`, and the normal test run does not pick them up. They need ffmpeg and Chromium:

```sh
python -m unittest discover -s tests -p "live_*.py"
```

Set `REELS_LIVE_OUTPUT` to a folder to keep the films. When a live test fails in GitHub Actions, its films are available for three days as an artifact of the run.

Pull requests run them on Linux. Add the `full-ci` label to run them on all three systems.

GitHub Actions splits them between two machines for each system. `python scripts/live_tests.py --part 1/2` runs every second test, and without `--part` it runs all of them. When one part comes close to its limit of 30 minutes, add a part in `live-tests.yml`: the list `part` and the number after the slash.

### Release

A tag starts these steps, and each one has to pass before the next:

1. The tag matches `pyproject.toml`, `src/reelskit/__init__.py` and a section in `CHANGELOG.md`, nothing is left in `changelog/` or under `[Unreleased]`, and its commit is on `master`.
2. CI, the live tests and the installer test pass on every system.
3. The packages, `zawstudioReelsKit.zip` and `SHA256SUMS.txt` are built once and published. `scripts/release_notes.py` writes What's Changed: one line for every pull request merged since the previous release, with its author and number.

In a public repository the files also get a signed proof of origin, which `gh attestation verify` checks. Pull requests that change the release files run the build without publishing.

### PyPI

The last job of `release.yml` uploads the same wheel and source archive to PyPI as `reelskit`. It runs only for a tag, after the release is published, and only when the
repository variable `PUBLISH_TO_PYPI` is `true`. Without the variable, a release works as before.

The job signs in with [Trusted Publishing](https://docs.pypi.org/trusted-publishers/), so no token is stored: GitHub proves with a short-lived identity which repository, workflow and environment
started the upload. The [action of PyPI](https://docs.pypi.org/attestations/producing-attestations/) then signs both files and uploads this proof of origin with them (both pages checked on 2026-12-26).

The owner prepares it once:

1. Create the environment `pypi` in the settings of the repository, best with a person who has to approve each upload.
2. On PyPI, add a [pending publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) for the project `reelskit` with the owner and the name of this repository, the workflow `release.yml` and the environment `pypi`. It does not reserve the name before the first upload.
3. Set the variable `PUBLISH_TO_PYPI` to `true` and push the tag of the next release.

When the upload fails, run only this job again. The release on GitHub stays as it is.

### Docker image

[`Dockerfile`](../../Dockerfile) builds the image, and nothing publishes it. [How to use it](12-python-environment.md#docker) is a separate page. Every version has one place:

| Part | Fixed by |
|---|---|
| Python and the system | the SHA-256 of the base image in the first line of `Dockerfile` |
| FFmpeg, libraries and fonts | the archive of Debian from the day that the base image names, [snapshot.debian.org](https://snapshot.debian.org/) |
| numpy, scipy and Playwright | `docker/requirements.txt` with the SHA-256 of every file |
| Chromium | the version of Playwright |
| hatchling, which builds the package | `docker/build.txt` with the SHA-256 of every file |

Dependabot proposes a new base image and new versions in both files. After a change of the `motion` extra, write the files again with uv:

```sh
uv pip compile pyproject.toml --extra motion --python-version 3.14 --universal --generate-hashes --no-header --no-annotate --output-file docker/requirements.txt
echo "hatchling>=1.27" | uv pip compile - --python-version 3.14 --universal --generate-hashes --no-header --no-annotate --output-file docker/build.txt
```

Docker gets only the files that `.dockerignore` allows. A new file that the package needs has to be added there.

### Rules for workflows

- Python 3.14 everywhere.
- Workflows can only read the repository. A job that needs more asks for it by name.
- No secrets in workflow files.
- Actions are pinned to a full commit SHA with the version in a comment. Dependabot proposes updates every week, a week after a release at the earliest.
- `pull_request_target` and `workflow_run` never check out or run code from a pull request.

### Cost

GitHub Actions is free for public repositories. In a private one every job is rounded up to a full minute and paid from the monthly allowance, and macOS costs about ten times more per minute than Linux ([prices](https://docs.github.com/en/billing/reference/actions-runner-pricing), checked on 2026-12-22). This is why pull requests run the live tests on Linux only and the installer test only when its files change.

## Adding a check

1. Write a function in `src/reelskit/ci.py` that returns `CheckResult`.
2. Add it to `run()`.
3. Test it in `tests/test_ci.py`.
4. Add a row here.
