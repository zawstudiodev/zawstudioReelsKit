"""The ``spell`` command: spelling and typing mistakes of a project, before the render."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.project import spelling


def _spell(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    texts = spelling.texts_of(project, args.language)
    if not texts:
        raise FileNotFoundError(f"found no texts to check in {project}")
    found = [finding for text in texts for finding in spelling.typing_findings(text)]
    program = spelling.find_hunspell()
    known = spelling.known_words(Path.cwd() / spelling.WORD_LIST)
    checked: list[str] = []
    if program is None:
        console.warning("words were not checked, because the program hunspell is not installed")
    for language in sorted({text.language for text in texts}) if program else []:
        name = spelling.HUNSPELL_NAMES.get(language, language)
        try:
            entries = [text for text in texts if text.language == language]
            found += spelling.dictionary_findings(entries, known, program or "", name)
            checked.append(language)
        except RuntimeError as error:
            console.warning(str(error))
    console.provide(findings=[asdict(finding) for finding in found], words_checked_in=checked)
    for finding in found:
        print(f"[WARN] {finding}")
    languages = f", words checked in: {', '.join(checked)}" if checked else ""
    summary = f"{len(texts)} texts, {len(found)} findings{languages}. Nothing was changed."
    if found:
        print(summary)
        return 1
    console.success(summary)
    return 0


def register(commands: Commands) -> None:
    command = commands.add_parser("spell", help="find spelling and typing mistakes in the texts of a project")
    command.add_argument("project_dir", type=Path)
    command.add_argument("--language", help="language of files that do not name one, such as pl or en")
    command.set_defaults(handler=_spell)
