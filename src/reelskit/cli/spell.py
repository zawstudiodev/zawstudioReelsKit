from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.cli.checks import name_access
from reelskit.delivery.settings import engine_file, read_json
from reelskit.film.spec import load_spec as load_film
from reelskit.motion import spec as motion
from reelskit.motion.camera import MotionError
from reelskit.motion.page_texts import read_texts
from reelskit.motion.render import survey
from reelskit.project.proofread import Mistake, not_reported, proofread
from reelskit.project.spelling import OWN_WORDS, Speller, language_problems, open_dictionaries, read_own_words
from reelskit.project.texts import Passage, page_passages, project_texts
from reelskit.schema import SpecError


def _message(mistake: Mistake) -> str:
    found, place = mistake.finding, f"in {mistake.file.as_posix()}, {mistake.part.place}"
    first = found.suggestions[0] if found.suggestions else ""
    match found.kind:
        case "word":
            words = " or ".join(f'"{word}"' for word in found.suggestions)
            return f'unknown word {place}: "{found.text}"{f", did you mean {words}?" if words else ""}'
        case "space":
            return f'double space {place}: "{found.text}", write "{first}"'
        case "repeated":
            return f'repeated word {place}: "{found.text}", write "{first}"'
        case "quotes":
            return f"wrong quotation marks {place}: {found.text}, write {' or '.join(found.suggestions)}"
    return f"quotation mark without a pair {place}: {found.text}, add the other mark or delete this one"


def _values(mistake: Mistake) -> dict[str, object]:
    return {
        "kind": mistake.finding.kind,
        "file": mistake.file.as_posix(),
        "place": mistake.part.place,
        "at_s": mistake.part.start_s,
        "text": mistake.finding.text,
        "suggestions": mistake.finding.suggestions,
    }


def _languages(project: Path, chosen: list[str] | None) -> list[str]:
    """Return the languages of the command or of the project, each one only once."""
    source = "--language" if chosen else "reel.json: languages"
    languages = chosen or read_json(project / "data" / "reel.json").get("languages", [])
    if problems := language_problems(languages, source):
        raise SpecError(problems)
    return list(dict.fromkeys(languages))


def _page_texts(project: Path, spec: motion.MotionSpec) -> list[Passage]:
    name_access(spec)
    found = survey(spec, Path.cwd(), lambda camera: read_texts(spec, camera))
    if found.unread:
        print("Note: the texts in the iframe or the shadow root of the film page are not checked, read them yourself.")
    if not found.texts:
        print("Note: the film page has no text that the browser can read, read a canvas or a picture yourself.")
    return page_passages(project, Path(spec.page), list(found.texts))


def _find_texts(project: Path) -> tuple[list[Passage], list[Passage], list[str]]:
    """Return the texts of the files, those of the film page, and the reason when a browser cannot show the page."""
    engine = engine_file(project)
    texts = project_texts(project, engine)
    if engine is None or engine.name == "film.json":
        if engine and (page := load_film(engine).composition):
            print(f"Note: the texts of the composition are not checked, read them yourself in {page}.")
        return texts, [], []
    try:
        return texts, _page_texts(project, motion.load_spec(engine)), []
    except MotionError as error:
        return texts, [], [f"the texts on the film page were not checked: {error}"]


def _spell(args: argparse.Namespace) -> int:
    project, root = args.project_dir, Path.cwd()
    if not project.is_dir():
        raise FileNotFoundError(f"no such project: {project}")
    languages, own = _languages(project, args.language), read_own_words(root)
    dictionaries, problems = open_dictionaries(languages, root)
    texts, page, blocked = _find_texts(project)
    if not texts and not page and not blocked:
        raise FileNotFoundError(
            f"no texts to check in {project}: the project needs a film, data/captions.json or publish.md"
        )
    speller = Speller(languages, dictionaries, own)
    found = proofread(texts, speller, own)
    found += not_reported(proofread(page, speller, own), found)
    count = sum(len(passage.parts) for passage in (*texts, *page))
    console.provide(languages=languages, texts=count, findings=[_values(mistake) for mistake in found])
    if not languages:
        console.warning('the spelling was not checked: add --language pl en, or "languages": ["pl", "en"] to reel.json')
    code = console.report(
        [*map(_message, found), *problems, *blocked],
        f"no mistakes found, texts checked: {count}" + (f", languages: {', '.join(languages)}" if languages else ""),
    )
    if any(mistake.finding.kind == "word" for mistake in found):
        print(f"Note: write names and special words that are right in {OWN_WORDS.as_posix()}, one in each line.")
    return code


def register(commands: Commands) -> None:
    command = commands.add_parser(
        "spell", help="check the spelling, spaces, repeated words and quotation marks of all texts, without a change"
    )
    command.add_argument("project_dir", type=Path)
    command.add_argument(
        "--language", nargs="+", metavar="CODE", help='such as pl en-GB, default: "languages" in reel.json'
    )
    command.set_defaults(handler=_spell)
