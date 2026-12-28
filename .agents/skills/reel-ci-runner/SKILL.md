---
name: reel-ci-runner
description: >-
  Runs and fixes the project's CI checks (tests, bytecode, skills, projects, assets, privacy, Python version) locally with
  `reels ci` and in GitHub Actions. Use when the user asks about CI, the build, tests or a red pipeline, or wants a new check.
---

# CI Runner

`reels ci` runs the same checks as `.github/workflows/ci.yml`. Details: `docs/architecture/10-ci-runner.md`.

## Steps

1. Run `reels ci` in the repository root.
2. When something fails, read the `[FAIL]` line and fix the cause. Never disable a check.
3. Use `reels ci --skip-tests` for quick iterations and the full run before a commit.
4. Also run `ruff check .`, `ruff format --check .` and `mypy`, because the workflow does.
5. Report which checks passed, which failed and what happens next.

## Rules

- The exit code is 0 only when every check passes. GitHub Actions relies on it.
- New check: a function in `src/reelskit/ci.py` that returns `CheckResult`, a test in `tests/test_ci.py` and a row in the docs.
- Never write secrets into workflows. Tokens come from `REELS_<NAME>_TOKEN` in the environment.
- The project needs Python 3.13 or newer. If `reels ci` shows another version, use the project `.venv`.
