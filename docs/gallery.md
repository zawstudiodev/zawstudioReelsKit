# Add a film to the gallery

The gallery is one static page with films made with the kit. Every entry shows a still, a short moving preview, the engine, the length, the licenses and a link to the source files. The films stay with their authors. The repository keeps only the small pictures.

One entry is three files in `site/gallery/`. They have the same name, made of `a-z`, `0-9` and single hyphens:

| File | What it is | Limit |
|---|---|---|
| `my-film.json` | the description | |
| `my-film.jpg` | a still in 9:16 | 200 kB, 720 px of width |
| `my-film.webp` | a moving preview in 9:16 | 500 kB, 720 px of width |

## 1. Make the two pictures

Pick a moment that explains the film and a part of 3 to 6 seconds:

```sh
reels cover work/projects/my-film --at 2 --size 720p --out site/gallery/my-film.jpg
reels preview-image work/projects/my-film --from 0 --to 5 --format webp --width 360 --max-mb 0.45 --out site/gallery/my-film.webp
```

The preview has no sound. Look at both pictures before you go on. If the still is too large, choose a calmer moment.

## 2. Write the description

```json
{
  "title": "Every letter gets its own moment",
  "author": "ZAWStudio",
  "consent": true,
  "engine": "motion",
  "length_s": 5,
  "source": "https://github.com/zawstudiodev/zawstudioReelsKit/tree/master/examples/gsap-film",
  "alt": "The words Every letter gets its own moment on black, with a red bar and the number 27 below them.",
  "licenses": {
    "music": [],
    "fonts": [
      {
        "name": "Archivo Black",
        "license": "SIL Open Font License 1.1",
        "link": "https://github.com/google/fonts/tree/main/ofl/archivoblack"
      }
    ],
    "pictures": []
  }
}
```

| Field | Rule |
|---|---|
| `title` | at most 80 characters |
| `author` | the name to show. It can be a nickname |
| `consent` | `true` means that the author agrees to show the title, the name and the two pictures here, and that every person who can be recognized in them agrees too. Without it the entry is refused |
| `engine` | `ffmpeg`, `motion` or `hyperframes` |
| `length_s` | the length of the whole film in seconds |
| `source` | an `https://` link to the source files of the film |
| `film` | optional: an `https://` link to the whole film on the side of the author |
| `alt` | what the still shows, at most 300 characters, for people who do not see it |
| `licenses` | `music`, `fonts` and `pictures`. Each item needs a name, a license and a link to the license or to the place where it is written. An empty list means that the film uses none. Recordings and photos belong to `pictures`, a voice and other sounds belong to `music` |

`reels assets report work/projects/my-film` lists the files of the film with their licenses, when they are in the [manifest](architecture/09-store-assets.md).

## 3. Check it and open a pull request

```sh
python scripts/gallery.py check
python scripts/gallery.py build
```

`check` names everything that is missing: a license, the consent, a file, or a picture that is too large or has another shape. The tests run the same check, so a wrong entry cannot be merged. `build` also writes `site/gallery/index.html`. Open it in a browser to see your entry. Git ignores this page, because the workflow `pages.yml` builds it again each time the site is published. That is why two new films never change the same file.

To remove your film, delete its three files in a pull request or ask for it in an issue. The old files stay in the history of the repository.
