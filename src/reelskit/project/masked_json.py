"""Hides words in a caption file on its way to the page of an animated film."""

from __future__ import annotations

import json
from typing import Any

from reelskit.project.captions import Caption, Word
from reelskit.project.mask import MaskFile, apply


def _text(value: Any) -> str:
    text = value.get("text") if isinstance(value, dict) else None
    return text if isinstance(text, str) else ""


def _caption(item: Any) -> Caption:
    """Read only the texts, because a page can use a file with other fields or with wrong times."""
    words = item.get("words") if isinstance(item, dict) else None
    return Caption(0, 0, _text(item), tuple(Word(_text(word), 0) for word in words) if isinstance(words, list) else ())


def _hidden(item: Any, caption: Caption) -> Any:
    """Return an item with the texts of a hidden caption. Its other fields stay."""
    others = {name: value for name, value in item.items() if name != "words"}
    pairs = zip(item["words"], caption.words, strict=True) if caption.words else ()
    words = [word | {"text": hidden.text} for word, hidden in pairs]
    return others | {"text": caption.text} | ({"words": words} if words else {})


def masked_json(rules: MaskFile, content: bytes) -> bytes | None:
    """Return a caption file with hidden words, or None when the content is something else."""
    try:
        document = json.loads(content.decode("utf-8-sig"))
    except ValueError:
        return None
    items = document.get("captions") if isinstance(document, dict) else None
    if not isinstance(items, list):
        return None
    before = list(map(_caption, items))
    pairs = zip(items, before, apply(rules, before).captions, strict=True)
    shown = [item if caption is hidden else _hidden(item, hidden) for item, caption, hidden in pairs]
    return json.dumps(document | {"captions": shown}, ensure_ascii=False).encode()
