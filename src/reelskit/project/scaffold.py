from __future__ import annotations

import json
import re
from pathlib import Path

from reelskit.delivery.profiles import AUTO
from reelskit.project.config import default_config

FOLDERS = ("assets", "data", "film", "out", "video")
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_BRIEF = """# Brief: {slug}

- Goal (reach / leads / portfolio):
- Length (seconds):
- Tone:
- Footage and materials you already have:
- Main idea in one sentence:
"""


def scaffold(projects_root: Path, slug: str, content: str = AUTO, platform: str = "all") -> Path:
    """Create a new reel project and return its directory."""
    if not _SLUG.match(slug):
        raise ValueError("a slug may contain only lowercase letters, digits and hyphens, e.g. `summer-in-gdansk`")
    target = projects_root / slug
    if target.exists():
        raise FileExistsError(f"project already exists: {target}")
    for folder in FOLDERS:
        (target / folder).mkdir(parents=True)
    config = json.dumps(default_config(slug, content, platform), indent=2, ensure_ascii=False) + "\n"
    (target / "data" / "reel.json").write_text(config, encoding="utf-8")
    (target / "brief.md").write_text(_BRIEF.format(slug=slug), encoding="utf-8")
    return target
