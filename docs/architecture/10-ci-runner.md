# 10. CI Runner

`reels ci` runs the same checks on your computer and in GitHub Actions. The code is in `src/reelskit/ci.py`.

## Checks

| Name | What it verifies | Passes when |
|---|---|---|
| `python` | interpreter version | 3.14 or newer |
| `tests` | `unittest discover -s tests` | exit code 0 |
| `compile` | `compileall` for `src` and `tests` | no syntax errors |
| `skills` | headers in `.agents/skills` | the name matches the folder and a description exists |
| `projects` | `data/reel.json` in `work/projects/*` | format, fps, length and margins follow the rules |
| `assets` | manifest and SHA-256 in `work/assets` | no problems |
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
| `ci.yml` | push to `master`, pull request | `ruff`, `mypy`, `reels ci`, CLI smoke test on Linux, Windows and macOS |
| `release.yml` | tag `v*` | `reels ci`, builds the packages and `zawstudioReelsKit.zip`, creates the release with a What's Changed list from pull request titles |
| `pages.yml` | started by hand | deploys the static page |

- Python 3.14 everywhere.
- Workflows can only read the repository. The release job can write contents and the page job can deploy to Pages.
- No secrets in workflow files.
- Actions are pinned to major versions, and Dependabot proposes updates every week.

## Adding a check

1. Write a function in `src/reelskit/ci.py` that returns `CheckResult`.
2. Add it to `run()`.
3. Test it in `tests/test_ci.py`.
4. Add a row here.
