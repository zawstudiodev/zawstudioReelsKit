# 11. Security and privacy

The project handles footage, client data and tokens. The rule is simple: what does not have to be stored is not stored.

## Threats and protection

| Threat | Protection | Where |
|---|---|---|
| leaked token | environment variables only, redacted messages | `integrations/tokens.py` |
| personal data in events | sensitive keys are rejected | `integrations/events.py` |
| forged webhook | HMAC-SHA256 with constant-time comparison | `integrations/webhooks.py` |
| replayed webhook | 300 s time window, each signature is accepted once until the receiver restarts | `integrations/webhooks.py` |
| oversized body | 64 KiB limit | `integrations/webhooks.py` |
| incomplete or very slow request | 5 s limit for the whole request | `integrations/webhooks.py` |
| receiver exposed to the network | loopback only | `integrations/webhooks.py` |
| film page that reads private files | only its project, `work/assets/` and the folders in `allow_folders` are open | `motion/access.py` |
| path traversal in assets | relative paths without `..` | `project/assets.py` |
| publishing private projects | `work/` is outside git, `privacy` check in `reels ci` | `.gitignore`, `ci.py` |
| committed recordings or secrets | ignored `out/`, `*.mp4`, `*.wav`, `cookies.txt`, `.env` | `.gitignore` |
| unwanted publishing | no publishing code, consent required by the skills | `AGENTS.md` |

## What a film page can read

A page of the `motion` engine can come from somebody else, for example as a template. During a render the file server gives it only:

- **its project:** the nearest folder above the page that has `data/motion.json`,
- **`work/assets/`**, the files shared by all films,
- **the folders in `allow_folders`** of `motion.json`, as paths from the folder where you run `reels`,
- **the animation library** at `/@reelskit/`.

```json
{ "page": "work/projects/my-film/film/index.html", "duration": 12, "allow_folders": ["work/brand/fonts"] }
```

Every other address gets the status 403, whether a file is there or not. The render stops and says what to do:

```text
[FAIL] the film page did not start: cannot load work/brand/logo.svg (status 403): it is outside the project and work/assets/, so copy it there or name its folder in allow_folders of motion.json
```

- **Links** are followed before the check, so a link inside the project cannot open a file outside of it. The project and `work/assets/` can be links themselves.
- **Names that start with a dot** stay closed in every folder, for example `.env` and `.git`. Only `.cache` is open, the folder reserved for files that the kit makes for the page.
- **Paths** with `..` are refused, and on Windows also a backslash, a drive, `file::$DATA`, a dot or a space at the end of a name and names such as `NUL`.
- **Folders** are never listed. The address of a folder gets 404, so a page asks for `intro/index.html` and not for `intro/`.
- **`allow_folders`** cannot open the main folder, `work` or `work/projects` as a whole, or a folder that is reached through a link to the outside. `reels check` reports such an entry.
  `reels check` and every render, review sheet and cover name them before the first frame: `The film page may also read: work/brand/fonts`.

Read `allow_folders` before you render a project from somebody else, because its author wrote that list too.
HyperFrames compositions are served by HyperFrames, so these rules do not apply to them.

## Rules for contributors

- Never commit recordings, films, `cookies.txt`, `.env`, tokens, keys or client data.
- Run `git status` and `reels ci` before a commit.
- Report security problems as described in [SECURITY.md](../../SECURITY.md).

## User privacy

- No telemetry. Events stay on the local disk.
- An agent does not send data to external services without consent.
- Email addresses, phone numbers and client data do not reach the repository or the logs.

## Limits

- A webhook signature does not replace TLS. External access needs a proxy.
- The receiver forgets used signatures when it stops. After a restart, a captured request can be repeated once while its time is still inside the 300 s window.
- Other processes of the same user can read environment variables. Use a secret manager on a shared computer.
- `score.py` is Python code and can read every file of yours. Render only projects you trust.
- A film page can still open addresses on the internet, so it could send out a file that it may read.
