from __future__ import annotations

import threading


class Board:
    """The facts that the page shows. A page that waits for news gets every change at once."""

    def __init__(self) -> None:
        self._facts: dict[str, object] = {}
        self._number = 0
        self._changed = threading.Condition()

    def tell(self, **facts: object) -> None:
        with self._changed:
            if self._facts | facts != self._facts:
                self._facts |= facts
                self._number += 1
                self._changed.notify_all()

    def read(self, seen: int = 0, limit_s: float = 0) -> dict[str, object]:
        """Return the facts when they differ from the ones that the reader has seen, or after the limit."""
        with self._changed:
            self._changed.wait_for(lambda: self._number != seen, limit_s)
            return self._facts | {"number": self._number}
