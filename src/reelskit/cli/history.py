"""Adds the steps of a film to the event log. A log that cannot be written never fails the command."""

from __future__ import annotations

from pathlib import Path

from reelskit.cli import console
from reelskit.integrations.events import Event, EventLog
from reelskit.project import workspace
from reelskit.project.results import project_name
from reelskit.project.scaffold import path_from_run_folder


def record(name: str, project: Path | None = None, **properties: str | int | float | bool) -> None:
    """Record a step of a project, or of the shared files when there is no project.

    Only a folder with ``work/`` keeps a log, so no command creates that folder for the log alone.
    """
    if not (Path.cwd() / workspace.WORK).is_dir():
        return
    if project is not None:
        properties = {"folder": path_from_run_folder(project), **properties}
    event = Event(name, "" if project is None else project_name(project), properties)
    try:
        EventLog(Path.cwd() / workspace.EVENTS).append(event)
    except OSError as error:
        console.warning(f"the step is not in the log: cannot write {workspace.EVENTS}: {error.strerror}")


def project_of(file: Path) -> Path | None:
    """Return the project that a finished film belongs to, when its path says it."""
    parts = Path.cwd() / file
    projects = workspace.PROJECTS.name
    for folder in parts.parents:
        if folder.parent.name == projects and folder.parent.parent.name == workspace.WORK.name:
            return folder
    return None
