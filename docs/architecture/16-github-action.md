# 16. GitHub Action for film projects

`action.yml` in the main folder checks a project that lies in your repository. It never publishes a film.

```yaml
permissions:
  contents: read
jobs:
  film:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          fetch-depth: 0
      - uses: zawstudiodev/zawstudioReelsKit@<commit SHA of the kit>
        with:
          project: films/my-film
```

Replace `<commit SHA of the kit>` with the full SHA of a commit that has `action.yml`. A release after 0.3.4 is the first that can have it.

| Input | Default | Meaning |
|---|---|---|
| `project` | required | folder of the project, relative to the repository |
| `command` | `all` | `check`, `sheet`, `draft` or `all` |
| `quality` | `draft` | `draft` or `standard` |
| `version` | empty | released version of the kit to install. Empty installs the kit at the ref of the action |

- A failed check, such as text outside the margins, fails the step and shows one error line for each problem.
- The review sheet and the draft film are files of the run, kept for 7 days.
- The summary of the run shows the checks, the length, the loudness and the numbers of the changed scenes.
  Scenes are compared in `data/film.json` or `data/timeline.json` with the base of the pull request, so check out with `fetch-depth: 0`.
- The files of the run are named after the job and the folder of the project, so one job can check several projects.
- Only Linux runners work. pip packages and Chromium are cached. ffmpeg and the fonts come from the runner's apt on each run.
- `contents: read` is all the action needs. Keep fonts and other assets of the film in the repository.
- A render runs the code of the project, such as `score.py` and the script of its page. Do not give such a job secrets.

The workflow [`action.yml`](../../.github/workflows/action.yml) of this repository runs the action on a new project
and on one with a title outside the margins, which must fail.
