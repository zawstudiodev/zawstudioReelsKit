# Sample tasks for skills

A skill is a text, so a small change can make it worse without any error. The tasks here show it: an agent does the same small task with the skill and without it, and a script checks what the agent left behind.

**Nothing here starts by itself.** No workflow and no test calls a real agent. You start a run by hand, you see the cost first, and only `y` starts it.

## Run the tasks

List the tasks of a skill. This is free:

```bash
python scripts/skill_evals.py reel-captions
```

Start them with your own agent. Everything after `--` is its command:

```bash
python scripts/skill_evals.py reel-captions --price 0.40 -- <command of your agent>
```

The command must work without a person: it reads the task from its standard input, works in the current folder and ends when it is done. The current folder is a new, temporary one, so write the full path of every file in the command. Your agent's documentation says how to start it this way. `--price` is what one run costs you at most. The script does not know the prices of any provider, so you give this number, and it multiplies it:

```text
Skill:   reel-captions, tasks: automatic-captions, too-fast, new-cut
Runs:    18, each task 3 x with skill and 3 x without skill
Cost:    up to 7.20 = 18 x 0.40, your price for one run
Time:    up to 180 minutes, 10 for each run
Start? [y/N]
```

| Option | Meaning |
|---|---|
| `--price` | what one run costs at most, needed to start an agent; `0` for an agent on your own computer |
| `--runs 3` | runs of each task, because an agent does not answer the same way twice |
| `--task <name>` | only this task, can be repeated |
| `--no-baseline` | leave out the runs without the skill, for half the cost |
| `--minutes 10` | time limit of one run; an agent that needs longer is ended and gets no facts |
| `--agent <name>` | the folder where this agent looks for skills, the same names as in `reels skills sync` |
| `--skills <folder>` | another version of the skills, for example from an older commit |
| `--out <folder>` | place of the results, `work/evals` by default |

### Before you start

- **The agent works with your rights on this computer.** The temporary folder is not a lock. Set the limits of the agent for files, programs, network and money first.
- The script removes every variable that starts with `REELS_`, so the agent does not get your access tokens or webhook addresses of the kit.
- Skills that you installed for your whole user account also help in the runs without the skill. Turn them off, or the difference looks too small.
- Stop with Ctrl+C at any time. You keep the results of the finished runs. When the agent itself fails, for example without a login, the script stops at once.

## Read the result

The table shows how many runs made every fact true, and the share of true facts:

| task | with skill | without skill |
|---|---|---|
| new-cut | 3 of 3 runs, 100% of facts | 0 of 3 runs, 60% of facts |

These numbers are an example of the format, not a measurement.

- **Better with the skill:** the skill helps.
- **The same in both columns:** the agent can do it alone, or the task is too easy. Write a harder task or shorten the skill.
- **Lower than before your change:** the list `Not true with the skill` names the facts and what the script found. Compare with the old version: `--skills <folder>`.

Facts do not measure taste. Read the files too: `work/evals/<skill>/<time>/eval-<task>/<with_skill or without_skill>/run-<number>/` has the folder `outputs`, the words of the agent in `agent.txt`, its `reels` commands in `commands.txt`, `grading.json` and `timing.json`. `benchmark.json` sums up all runs. The names follow the guide [Evaluating skill output quality](https://agentskills.io/skill-creation/evaluating-skills) of Agent Skills (checked 2026-12-26). The number of tokens is missing, because every agent reports it in its own way.

## Write a task

```text
evals/<skill>/
  evals.json        the tasks
  files/            files that the agent gets
  answers/<task>/   an example answer, with its commands in commands.txt
```

```json
{
  "id": "new-cut",
  "prompt": "I cut off the first 2.5 seconds of my recording in another program. Now the saved captions in work/projects/mug come too late. Please repair them.",
  "expected_output": "All captions are 2.5 s earlier, moved with the command of the kit and not typed again.",
  "files": { "work/projects/mug/data/captions.json": "evals/reel-captions/files/captions.json" },
  "facts": [
    { "text": "the first caption starts at 0.5 s", "find": "\"start\":\\s*0\\.5\\b", "in": "work/projects/mug/data/captions.json" }
  ]
}
```

`files` maps the place in the folder of the agent to a file of this repository. A fact has a `text` for people and one of these kinds:

| Kind | True when |
|---|---|
| `exists` | the file is there and not empty |
| `same` | the file is as the agent got it |
| `find` with `in` | the pattern is in the file |
| `miss` with `in` | the file is there and the pattern is not in it |
| `count` with `in`, `from`, `to` | the pattern is in the file this many times |
| `numbers`, `also` | every number of the file is in the task or its files, or in the list `also`; times such as `0:03` and the numbers of a list do not count |
| `used` | the agent ran a `reels` command that starts with this pattern |
| `unused` | it ran no such command |
| `passes`, `without` | this `reels` command ends without a problem, and without the text in `without` |

Patterns are [regular expressions of Python](https://docs.python.org/3/library/re.html). `^` and `$` match at every line.

1. Write the prompt as a real person would. Do not name the skill or its commands, otherwise the task tests the prompt.
2. Choose tasks where an agent without the skill goes wrong: a messy file, a missing fact, a wish that breaks a rule.
3. Check what the skill promises. A fact that is true in every run says nothing.
4. Accept every good answer. Do not ask for one exact sentence when the skill leaves the words open.
5. Add an example answer. The tests check that it solves the task and that an untouched folder does not.
6. Use invented names and your own files. No data of clients, no material of others. The picture `ridge.png` was drawn by a script for its task, and the author, source and license next to it are invented.

The tasks are outside of the folders of the skills on purpose: `reels skills sync` copies those folders to the agent, and it must not see the answers.
