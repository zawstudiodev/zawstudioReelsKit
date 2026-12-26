from __future__ import annotations

import threading
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from reelskit.preview.films import Film, Media


class Studio:
    """Makes the media of the newest film in the background, one at a time.

    Media of a film that has changed again in the meantime are thrown away, so the page never plays an old draft.
    """

    def __init__(self, folder: Path, publish: Callable[[int, Media], None]) -> None:
        self._folder = folder
        self._publish = publish
        self._order: tuple[int, Film] | None = None
        self._closed = False
        self._changed = threading.Condition()
        self._media: dict[int, Media] = {}
        self._worker = threading.Thread(target=self._work, daemon=True)
        self._worker.start()

    def order(self, number: int, film: Film) -> None:
        with self._changed:
            self._order = number, film
            self._changed.notify_all()

    def file(self, number: int) -> Path | None:
        media = self._media.get(number)
        return media.file if media else None

    def close(self) -> None:
        """Wait for the film in work, because its program would go on without the folder of the preview."""
        with self._changed:
            self._closed = True
            self._changed.notify_all()
        self._worker.join()

    def _next(self) -> tuple[int, Film] | None:
        with self._changed:
            self._changed.wait_for(lambda: self._closed or self._order is not None)
            order, self._order = self._order, None
            return None if self._closed else order

    def _work(self) -> None:
        while (order := self._next()) is not None:
            number, film = order
            try:
                media = film.make_media(self._folder / f"media-{number}")
            except (OSError, RuntimeError, ValueError) as error:
                media = Media(note=str(error))
            if self._order is None:
                old, self._media = self._media, {number: media}
                self._publish(number, media)
                self._delete(*old.values())
            else:
                self._delete(media)

    def _delete(self, *unused: Media) -> None:
        for file in (media.file for media in unused):
            if file is not None and file.parent == self._folder:
                with suppress(OSError):
                    file.unlink()
