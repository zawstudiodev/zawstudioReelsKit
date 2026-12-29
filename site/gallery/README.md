# Add a film to the gallery

The gallery is [gallery.html](../gallery.html). Your film stays with you: the repository holds only a small preview and a short entry.

1. Make a silent preview, at most 300 000 bytes:

   ```sh
   ffmpeg -i film.mp4 -an -vf "fps=8,scale=270:-2" -c:v libwebp_anim -loop 0 -quality 55 site/gallery/previews/my-film.webp
   ```

2. Write `site/gallery/my-film.json`:

   ```json
   {
     "title": "My film",
     "author": "Your name or nickname",
     "engine": "motion",
     "length_s": 12,
     "source": "https://example.com/my-film",
     "preview": "my-film.webp",
     "consent": true,
     "licenses": {
       "music": "none",
       "fonts": "Archivo Black, SIL Open Font License 1.1",
       "pictures": "my own photos, CC BY 4.0"
     }
   }
   ```

   `engine` is `ffmpeg`, `motion` or `remotion`. `consent: true` says that you made the film or have the right to show it,
   and that you agree to show its preview here. Name the license of all music, fonts and pictures, or write `none`.
3. Run `python scripts/gallery.py` in the installed project. It checks every entry and writes `site/gallery.html`.
4. Open a pull request with the three files.
