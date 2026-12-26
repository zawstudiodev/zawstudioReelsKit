# 04. Agents

Skills have one source: `.agents/skills/<name>/SKILL.md`. Most agent tools read this folder themselves, so they need no copy and nothing from you. The others get copies in a folder of their own.

| Tool and its documentation | `--agent` | Reads | What you do | Checked |
|---|---|---|---|---|
| [Codex](https://developers.openai.com/codex/skills) | `codex` | `.agents/skills/` | nothing | 2026-12-26 |
| [Cursor](https://cursor.com/docs/skills) | `cursor` | `.agents/skills/` | nothing | 2026-12-26 |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `gemini-cli` | `.agents/skills/` | trust the folder when it asks | 2026-12-26 |
| [GitHub Copilot](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills) | `github-copilot` | `.agents/skills/` | nothing | 2026-12-26 |
| [OpenCode](https://opencode.ai/docs/skills/) | `opencode` | `.agents/skills/` | nothing | 2026-12-26 |
| [Qwen Code](https://qwenlm.github.io/qwen-code-docs/en/users/features/skills/) | `qwen-code` | `.agents/skills/` | nothing | 2026-12-26 |
| [Windsurf (Devin Desktop)](https://docs.devin.ai/desktop/cascade/skills) | `windsurf` | `.agents/skills/` | nothing | 2026-12-26 |
| [Claude Code](https://code.claude.com/docs/en/skills) | `claude-code` | `.claude/skills/` | `reels skills sync --agent claude-code` | 2026-12-26 |
| [Cline](https://docs.cline.bot/customization/skills) | `cline` | `.cline/skills/` | `reels skills sync --agent cline` | 2026-12-26 |

The link for Cursor opens the documentation of Grok Build. It names `.agents/skills/` and `.cursor/skills/` for a project.

`reels skills sync --detect` finds the tools of this computer and syncs each one. A tool counts as found when its command is in `PATH` or its settings folder exists in your home folder, and the output names the sign. A settings folder can stay behind after a tool is removed. An editor extension can have neither: name such a tool with `--agent`.

`reels skills list` shows the folders that hold each skill. A copy that is no longer the same as the source has `(differs)` behind its folder, and a warning names the command that repairs it.

## Skill format

```yaml
---
name: reel-brief
description: >-
  Collects the brief before a reel is written. Use at the start of every new project.
---
```

- `name` must equal the folder name, otherwise `reels skills list` reports a problem.
- `description` says when to use the skill, because the agent chooses by it.
- A value can stand on the same line, in quotes, or in a `>` or `|` block below its name.
- The body holds steps, rules and examples, without personal data of clients.

## Copies

A sync makes the copies match the source: skills and files that you removed from `.agents/skills` also disappear from the agent folder. It keeps a list of the files it wrote in `.reels-sync.json` and never changes or deletes anything else there. When you already have your own skill with the same name, the sync stops and tells you.

`TARGETS` in `src/reelskit/agents/targets.py` holds the tools. A folder of `None` means the tool reads the source directly. To add one, read its official documentation first, prefer `.agents/skills` when the tool reads it, and write the link and the day of your check there and in the table above. A folder with copies also needs a line in `.gitignore`.
Copies are in `.gitignore`, so only the source reaches the repository. The command refuses to copy when a skill has a broken header.

## Rules for agents

[AGENTS.md](../../AGENTS.md) holds the full list. The most important ones: no publishing without consent, no invented facts, and the user's own language in conversation.
