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
| `id` | unique; `scan` adds the file type or a number when two files share a name, and never changes an id you already have, also when the file moves |
| `kind` | `brand`, `font`, `music`, `photo`, `video` or `copy` |
| `path` | relative, without `..` or a drive |
| `sha256` | sum of the file, compared on every check |
| `license` | required for `font`, `music`, `photo` and `video` |
| `source` | where the file comes from |

## Adding a file

1. Put the file in the folder of its kind.
2. Run `reels assets scan` to build the entries with their sums. It reads only the six folders above. A file anywhere
   else, such as `pictures/a.png` or `loose.png`, gets no entry, and a `[WARN]` line says where to move it.
3. Fill in `license` and `source`.
4. Run `reels assets verify` or `reels ci`.

## Renaming, replacing and deleting files

`reels assets scan` recognizes a file by its content first and by its path second. It prints every change of an old entry.

| What you did | What happens to the entry |
|---|---|
| renamed or moved a file | keeps its id, license, source and tags; `moved: music/song.mp3 -> music/theme.mp3` |
| moved it to the folder of another kind | the same, and `kind` follows the folder |
| copied a file | stays with the original; the copy gets a new, empty entry |
| renamed a file and put another one at the old path | goes to the new name; the other file gets a new, empty entry |
| changed a file at the same path | stays, with a new sum |
| deleted a file | a license, source or tags: stays, with a `[WARN]`; none of them: `removed: photos/old.png` |
| replaced a file with another one from the manifest | removed, with a `[WARN]` that prints its license, source and tags |

An entry that you filled in stays because the file can be somewhere else: files are often not copied to another computer together with the manifest.
`reels ci` accepts such an entry, and `reels assets verify` reports the missing file until you put it back or delete the entry.

## Finding duplicate and unused files

`reels assets report` lists files that take space for nothing. It only reads files and deletes nothing.
You decide what to delete, because a film that is packed, in another folder or on another computer can still use a file.

| List | What is in it |
|---|---|
| Equal files | files with the same SHA-256 sum, with the projects that use each one |
| Pictures that look the same | the same picture in another size or format, also a transparent logo and its copy on a white or black background. Compare them yourself |
| Maybe used | files of which only the name, a part of it or the folder is written somewhere, so code can build the path, e.g. `` `photos/day-${number}.jpg` `` |
| Not used | files that nothing names, the largest first, with their total size. Look at a file before you delete it |

Each list shows 20 lines, `--all` shows everything. The report covers `work/assets/` and the `assets/` folder of every project.
Texts, licenses, code and data are not listed, such as `.txt`, `.md`, `.pdf`, `.srt`, `.css`, `.js` and `.json`. Hidden files and `node_modules` are skipped.

A file counts as used when a text file in `work/` or `examples/` holds its path. These types are searched:

- pages, style sheets and drawings: `.html`, `.htm`, `.xhtml`, `.css`, `.svg`, `.gltf`
- scripts: `.js`, `.mjs`, `.cjs`, `.py`, `.sh`, `.ps1`, `.bat`, `.cmd`
- data: `.json`, `.csv`, `.tsv`, `.txt`, `.xml`, `.yaml`, `.yml`, `.toml`

The path can count from the repository root, from the file itself or from the film page of the project. `%20`, `?v=1`, `\` and capital letters make no difference.
For projects in another folder add `--projects-root <folder>`, the same option as in `reels init`.

- A name in a comment counts as use. A name in `brief.md`, in the manifest of the assets or in a `.txt` file next to them does not.
- A folder counts with a slash, such as `photos/` or `ASSETS / "photos"`, in a call that joins a path, such as `os.path.join(ASSETS, "photos", name)`,
  and next to its parent folder, such as `"assets", "photos"`. The folder `work/assets/` alone says nothing about a single file.
- These files look unused, although code can use them: a name without its ending when no folder is written (`` `${name}.jpg` ``),
  a folder that is written as a single word (`folder = "photos"`), a name that code changes (`"day-NN.jpg".replace("NN", number)`)
  and a name that is written only in a type that is not searched, such as `.ts`.
- A `[WARN]` names each file that is not saved as UTF-8, because special letters in it cannot be read.
- Links to other folders are not followed. A `[WARN]` names each one, because assets that are used only behind it look unused.
- SVG and HEIC pictures, videos, music and fonts are compared only by their sum. ffmpeg cannot read some pictures, such as an animated WebP, and a `[WARN]` names them.
- Without ffmpeg the report works, but it has no list of pictures that look the same.

Two pictures look the same when they share 90 % of their edges (`SIMILAR_PICTURE_SHARE` in `standards.py`) in a small copy of 17 x 17 pixels.
A cropped picture and a picture that is almost empty are not found, and two shades of one color or two screens of one app can look the same.

## Protection

- Absolute paths, drives and `..` are rejected by `safe_relative_path`.
- A changed file shows up as a SHA-256 mismatch.
- `reels ci` fails when anything from `work/` is tracked by git.
- Git does not back up `work/`. Make your own backup.

## Licenses

- Fonts: prefer the OFL. System fonts such as Arial and Calibri have a Microsoft license and must not reach the repository.
- Music and photos: you need the right to publish on the platforms. "Free to download" is not enough.
- Client material: only with the client's consent and without personal data in the manifest.
