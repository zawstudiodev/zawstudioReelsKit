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
| `author` | optional, but `reels credits` needs it for a license such as CC BY |
| `title` | optional; without it `reels credits` uses the file name |

## Adding a file

1. Put the file in the folder of its kind.
2. Run `reels assets scan` to build the entries with their sums. It reads only the six folders above. A file anywhere
   else, such as `pictures/a.png` or `loose.png`, gets no entry, and a `[WARN]` line says where to move it.
3. Fill in `license` and `source`, and add `author` when the license asks for a credit.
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

## Credits of a film

`reels credits work/projects/<slug>` lists the pictures, videos, sounds and fonts that the film really uses, with their licenses from the manifest.
It prints one line for the post and a list of all files, and `--out work/projects/<slug>/out/credits.txt` also saves them.

```text
Text for the post:
Music: "Morning" by Jan Kowalski (https://example.org/morning), licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)

All files in the film:
1. "Morning" (music)
   Author: Jan Kowalski
   Source: https://example.org/morning
   License: CC BY 4.0, https://creativecommons.org/licenses/by/4.0/
```

The line names the title, author, source and license, as Creative Commons
[recommends](https://wiki.creativecommons.org/wiki/Recommended_practices_for_attribution) (checked 2026-12-25).
**The command helps you and is not legal advice.** Read the license of every file before you publish.

The command knows the licenses below in their common spellings, for example `CC BY 4.0`, `CC-BY-4.0` or the address of the license.

| License | Author needed | Commercial use | Changes | The command |
|---|---|---|---|---|
| [CC BY](https://creativecommons.org/licenses/by/4.0/) | yes | yes | yes | writes the credit |
| [CC BY-SA](https://creativecommons.org/licenses/by-sa/4.0/) | yes | yes | under the same license | writes the credit and warns |
| [CC BY-NC](https://creativecommons.org/licenses/by-nc/4.0/) | yes | no | yes | writes the credit and warns |
| [CC BY-NC-SA](https://creativecommons.org/licenses/by-nc-sa/4.0/) | yes | no | under the same license | writes the credit and warns |
| [CC BY-ND](https://creativecommons.org/licenses/by-nd/4.0/) | yes | yes | no | writes the credit and warns |
| [CC BY-NC-ND](https://creativecommons.org/licenses/by-nc-nd/4.0/) | yes | no | no | writes the credit and warns |
| [CC0](https://creativecommons.org/publicdomain/zero/1.0/), [public domain](https://creativecommons.org/publicdomain/mark/1.0/) | no | yes | yes | lists the file |
| [SIL Open Font License](https://openfontlicense.org/ofl-faq/) in a film | no | yes | yes | lists the file |
| `own work` | no | yes | yes | lists the file |
| any other text | not known | not known | not known | lists the file and asks you to read the license; names it in the post when `author` is filled in |

- **NonCommercial (NC)** always gives a warning, because the project files do not say whether a film is commercial.
- **NoDerivatives (ND) and ShareAlike (SA)** matter for music in every film: Creative Commons
  [says](https://creativecommons.org/faq/) that music in timed relation with a moving image is always an adaptation, so a changed version (checked 2026-12-25).
- **No license or a missing author** stops the command with exit code 1. The message names the file and the field to fill in. `unknown` counts as no license.
- **Files without an entry**, such as pictures in the project folder, stop the command too. When you made them all, add `--own`. Move the files of other people to `work/assets` and scan them.
- **A file replaced under the same name**, for example new music, gives a `[WARN]`: the manifest still describes the old file, so the credit may belong to another one. Correct the entry first and then scan, because a scan saves the new SHA-256 and keeps the license and the author.
- `brand` and `copy` files need no license and count as your own work.

The command reads `motion.json` or `film.json` and, for an animated film, the page with its styles, scripts, data files and `score.py`.
It looks for the names in a data file from the folder of the repository, of the data file and of the page. Names in comments do not count.
It cannot see a name that the code builds while it runs, and it does not open addresses on the internet. It prints a `[WARN]` when it notices such a name, and you add that credit by hand.
When it cannot decide, it names a file too many and never leaves one out silently. A comment that holds an odd quote, as in `27"`, or a tag such as `<img>` can therefore count, and a text on the screen that ends with `.mp4` gives a `[WARN]`.
Run it in the folder that holds `work/`, like `reels render`: when it finds none of the files that the film names, it stops with exit code 2.
Creative Commons also asks you to say when you changed the work, for example `cropped from the original`. The command cannot know this, so add it yourself.

## Protection

- Absolute paths, drives and `..` are rejected by `safe_relative_path`.
- A changed file shows up as a SHA-256 mismatch.
- `reels ci` fails when anything from `work/` is tracked by git.
- Git does not back up `work/`. Make your own backup.

## Licenses

- Fonts: prefer the OFL. System fonts such as Arial and Calibri have a Microsoft license and must not reach the repository.
- Music and photos: you need the right to publish on the platforms. "Free to download" is not enough.
- Client material: only with the client's consent and without personal data in the manifest.
