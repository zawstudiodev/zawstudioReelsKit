# 04. Agents

Skills have one source: `.agents/skills/<name>/SKILL.md`.

| `--agent` | How it reads skills | What you do | Official documentation, checked 2026-12-28 |
|---|---|---|---|
| `codex` | directly from `.agents/skills/` | nothing | [Codex](https://learn.chatgpt.com/docs/build-skills) |
| `claude-code` | copies in `.claude/skills/` | `reels skills sync` | [Claude Code](https://code.claude.com/docs/en/skills) |
| `cursor` | directly from `.agents/skills/` | nothing | [Cursor](https://cursor.com/docs/skills), which redirects to the [Agents Window page](https://docs.grok.com/build/agents-window/skills) |
| `gemini-cli` | directly from `.agents/skills/` | nothing | [Gemini CLI](https://geminicli.com/docs/cli/skills/), which says that Antigravity CLI replaced it on 2026-06-18 |
| `github-copilot` | directly from `.agents/skills/` | nothing | [GitHub Copilot](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills) |
| `opencode` | directly from `.agents/skills/` | nothing | [OpenCode](https://opencode.ai/docs/skills/) |
| `windsurf` (now Devin Desktop) | directly from `.agents/skills/` | nothing | [Devin](https://docs.devin.ai/desktop/cascade/skills) |

These rows follow the documentation. Loading a skill was not tried in every one of these tools. The Cursor page now lives on the documentation site of another product. Users on the Cursor forum have reported builds that did not load `.agents/skills`, so check the skills list in your Cursor settings.

`reels skills sync --detect` copies for every listed agent that has its command in `PATH` or its settings folder in your home folder. It runs none of them. `reels skills list` shows the folders that hold each skill, and marks a copy that differs from the source as old.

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

## Copies for Claude Code

A sync makes the copies match the source: skills and files that you removed from `.agents/skills` also disappear from the agent folder. It keeps a list of the files it wrote in `.reels-sync.json` and never changes or deletes anything else there. When you already have your own skill with the same name, the sync stops and tells you.

`TARGETS` in `src/reelskit/agents/sync.py` maps an agent to its folder. The value `None` means the agent reads the source directly.
Copies are in `.gitignore`, so only the source reaches the repository. The command refuses to copy when a skill has a broken header.

## Rules for agents

[AGENTS.md](../../AGENTS.md) holds the full list. The most important ones: no publishing without consent, no invented facts, and the user's own language in conversation.

## MCP server for agents without a terminal

Coding agents use the command line and the skills. A desktop application without a terminal can use `reels mcp`, a
server of the Model Context Protocol over standard input and output. It is part of the kit, needs no extra package,
runs only while the client starts it and opens no network port. Add it to the settings of the client:

```json
{ "mcpServers": { "reels": { "command": "reels", "args": ["mcp", "--folder", "<folder that holds work/>"] } } }
```

| Tool | What it does | Writes |
| --- | --- | --- |
| `list_projects` | projects with their last render and check | no |
| `check_project` | configuration and safe margins | a line in the event log |
| `recommend` | fps and size, with reasons | no |
| `loudness` | loudness and peaks of a finished file | no |
| `read_captions` | text of a captions file | no |
| `review_frames` | review sheet, returned as a picture | `out/frames.png` |

`review_frames` is marked as not read-only, so the client asks before it runs. An animated film is drawn in a browser
for it, with the network rules of the project. There is no tool that renders the whole film or publishes anything.

Every path of a tool must lead into `work/`, also after links are followed. A path outside is refused. What a tool
returns goes to the model of the client, so do not connect a client that you would not show the project to.
