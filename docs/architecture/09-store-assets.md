# 09. The work folder and asset storage

Everything private lives in `work/`. Git ignores the whole folder and `reels init` creates it.

## Layout

```text
work/
  projects/<slug>/     one reel
    brief.md           goal and decisions
    data/              reel.json, motion.json
    film/              scenes, animation, music
    assets/            images used only by this reel
    video/             source footage
    out/               finished films and previews
  assets/              files shared by all reels
    manifest.json      list with licenses and sums
    brand/ fonts/ music/ photos/ video/ copy/
  analytics/           events.jsonl
```

All paths are defined in `src/reelskit/project/workspace.py`. A film page links files from the repository root,
e.g. `/work/assets/fonts/brand.ttf`.

`reels init <slug> --projects-root <folder>` creates a project in another folder. The motion engine reads only files inside the folder
where `reels` runs, so for a folder outside of it the message after `init` names the folder to open the terminal in.

## Manifest

```json
{
  "version": 1,
  "assets": [
    {
      "id": "font-ofl-sans",
      "kind": "font",
      "path": "fonts/ofl-sans.ttf",
      "sha256": "<64 hex characters>",
      "license": "SIL Open Font License 1.1",
      "source": "https://fonts.google.com/...",
      "tags": ["captions"]
    }
  ]
}
```

| Field | Rule |
|---|---|
| `id` | unique; `scan` adds the file type or a number when two files share a name, and never changes an id you already have |
| `kind` | `brand`, `font`, `music`, `photo`, `video` or `copy` |
| `path` | relative, without `..` or a drive |
| `sha256` | sum of the file, compared on every check |
| `license` | required for `font`, `music`, `photo` and `video` |
| `source` | where the file comes from |

## Adding a file

1. Put the file in the folder of its kind.
2. Run `reels assets scan` to build the entries with their sums.
3. Fill in `license` and `source`.
4. Run `reels assets verify` or `reels ci`.

## Protection

- Absolute paths, drives and `..` are rejected by `safe_relative_path`.
- A changed file shows up as a SHA-256 mismatch.
- `reels ci` fails when anything from `work/` is tracked by git.
- Git does not back up `work/`. Make your own backup.

## Licenses

- Fonts: prefer the OFL. System fonts such as Arial and Calibri have a Microsoft license and must not reach the repository.
- Music and photos: you need the right to publish on the platforms. "Free to download" is not enough.
- Client material: only with the client's consent and without personal data in the manifest.
