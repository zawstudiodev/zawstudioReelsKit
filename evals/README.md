# Sample tasks of the skills

A skill is text. These tasks show whether a change of it makes agents better or worse.

```text
evals/<skill>/<task>/task.json    the prompt and the facts that must be true
evals/<skill>/<task>/files/       the input files, copied to the empty folder of a run
```

`python scripts/eval_skills.py` only prints how many times the agent would be called. It runs nothing and costs nothing.

```sh
python scripts/eval_skills.py reel-hook-writer --cost-per-run 0.20
python scripts/eval_skills.py reel-hook-writer --agent "claude -p" --cost-per-run 0.20
```

Every task runs several times (`--runs`, 3 by default) with the skill and without it, and each line shows both pass rates.
A run passes when all its facts are true. The command shows the number of calls and the cost, then asks before it starts.
The kit knows no price of a model, so the cost is calculated only from `--cost-per-run`. With `--agent` this option
is required, so no run starts before its cost is shown. Give `0` for a model that costs nothing.

A paid model runs only by hand. No test and no workflow starts it.

The agent runs in an empty temporary folder that holds the input files and, with the skill, a copy in `.agents/skills/`
and `.claude/skills/`. Skills of your user settings are still loaded, so turn them off for a clean comparison. The agent
gets your permissions, so give it a command that cannot publish or send anything. Facts about saved files need a command
that is allowed to write in that folder.

## Facts

| `kind` | True when |
|---|---|
| `exists` | `file` is there |
| `contains` | `file` has `text`, upper and lower case count as the same |
| `matches`, `not_matches` | `file` has, or has not, a part that fits the regular expression `text` |
| `no_new_numbers` | every number in `file` stands in the prompt or in an input file; numbers of lists do not count |
| `reels_check` | `reels check` passes on the project folder `file` |

`file` is `answer.md`, what the agent printed, when it is left out. To check that a command was used, look for it with
`contains`. To check a result that you made by hand, without a model:

```sh
python scripts/eval_skills.py reel-brief --task no-invented-facts --check path/to/folder
```

Facts find only what code can see. A person still reads the answers and judges the taste.
