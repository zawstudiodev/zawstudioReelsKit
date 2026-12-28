from __future__ import annotations

import argparse
import contextlib
import json
from pathlib import Path
from typing import Any

from reelskit.cli import console, history
from reelskit.cli.arguments import Commands, port, positive
from reelskit.integrations.events import Event, EventLog
from reelskit.integrations.tokens import load_token
from reelskit.integrations.webhooks import LOOPBACK, make_server
from reelskit.project import status, workspace
from reelskit.project.results import project_name

LAST_EVENTS = 20
NOTE_LIMIT = 200


def _events(args: argparse.Namespace) -> int:
    log = EventLog(Path.cwd() / workspace.EVENTS)
    checked = log.read_checked()
    for number in checked.damaged_lines:
        console.warning(f"{workspace.EVENTS.as_posix()}, line {number}: not a complete event, skipped")
    records = checked.records
    if args.project is not None:
        records = [record for record in records if record.get("project") == args.project]
    limit = args.last or (len(records) if args.project else LAST_EVENTS)
    records = records[-limit:] if limit else []
    lines = [json.dumps(record, ensure_ascii=False) for record in records]
    console.show("\n".join(lines) or "No events.", events=records)
    return 0


def _approve(args: argparse.Namespace) -> int:
    project: Path = args.project_dir
    if not (project / "data").is_dir():
        raise FileNotFoundError(f"no such project: {project}")
    note = " ".join((args.note or "").split())
    if len(note) > NOTE_LIMIT:
        raise ValueError(f"the note is too long, it can have {NOTE_LIMIT} characters")
    decision = "rejected" if args.reject else "approved"
    status.save_status(project, "draft" if args.reject else "approved")
    history.record(f"project_{decision}", project, **({"note": note} if note else {}))
    console.success(f"recorded: {project_name(project)} is {decision}. Nothing was published")
    return 0


def _serve(args: argparse.Namespace) -> int:
    token = load_token("webhook")
    log = EventLog(Path.cwd() / workspace.EVENTS)

    def on_event(event: dict[str, Any]) -> None:
        data = event["data"]
        project = data.get("project", "unknown") if isinstance(data, dict) else "unknown"
        log.append(Event("webhook_received", str(project), {"type": event["type"]}))

    with make_server(args.host, args.port, token.value.encode(), on_event) as server:
        host = f"[{args.host}]" if ":" in args.host else args.host
        console.success(f"listening on http://{host}:{server.server_address[1]} (Ctrl+C to stop)")
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()
    return 0


def register(commands: Commands) -> None:
    events = commands.add_parser("events", help="show the latest analytics events")
    events.add_argument("--last", type=positive, help="number of events (default: 20, with --project all of them)")
    events.add_argument("--project", metavar="NAME", help="show only the events of this project")
    events.set_defaults(handler=_events)

    approve = commands.add_parser(
        "approve", help="approve or reject a film, sets its status and records it in the local event log"
    )
    approve.add_argument("project_dir", type=Path)
    approve.add_argument("--note", metavar="TEXT", help="a short reason, it is saved in the log")
    approve.add_argument("--reject", action="store_true", help="record that the film was rejected")
    approve.set_defaults(handler=_approve)

    webhook = commands.add_parser("webhook", help="webhooks").add_subparsers(dest="action", required=True)
    serve = webhook.add_parser("serve", help="receive webhooks locally (token in REELS_WEBHOOK_TOKEN)")
    serve.add_argument("--host", default="127.0.0.1", choices=tuple(LOOPBACK), help="loopback address to listen on")
    serve.add_argument("--port", type=port, default=8765)
    serve.set_defaults(handler=_serve)
