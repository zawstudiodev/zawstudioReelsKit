# 04. Agents

Skills have one source: `.agents/skills/<name>/SKILL.md`.

| Agent | How it reads skills | What you do |
|---|---|---|
| Codex | directly from `.agents/skills/` | nothing |
| Claude Code | copies in `.claude/skills/` | `reels skills sync --agent claude-code` |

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
- The body holds steps, rules and examples, without personal data of clients.

## Copies for Claude Code

`TARGETS` in `src/reelskit/agents/sync.py` maps an agent to its folder. The value `None` means the agent reads the source directly.
Copies are in `.gitignore`, so only the source reaches the repository. The command refuses to copy when a skill has a broken header.

## Rules for agents

[AGENTS.md](../../AGENTS.md) holds the full list. The most important ones: no publishing without consent, no invented facts, and the user's own language in conversation.
