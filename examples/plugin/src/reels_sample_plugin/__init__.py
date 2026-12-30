from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any


class BriefCheck:
    api_version = 1

    def check(self, project: Path) -> list[str]:
        return [] if (project / "brief.md").is_file() else ["brief.md is missing"]


class Hello:
    api_version = 1

    def register(self, commands: Any) -> None:
        command = commands.add_parser("hello", help="sample command of a plugin")
        command.set_defaults(handler=self._run)

    def _run(self, _: argparse.Namespace) -> int:
        print("hello from the sample plugin")
        return 0


brief = BriefCheck()
hello = Hello()
