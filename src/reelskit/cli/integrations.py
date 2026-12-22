from __future__ import annotations

import argparse
import contextlib
import json
from pathlib import Path
from typing import Any

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.integrations.events import Event, EventLog
from reelskit.integrations.tokens import load_token
from reelskit.integrations.webhooks import make_server
from reelskit.project import workspace


def _events(args: argparse.Namespace) -> int:
    records = EventLog(Path.cwd() / workspace.EVENTS).read()[-args.last :]
    for record in records:
        print(json.dumps(record, ensure_ascii=False))
    if not records:
        print("No events.")
    return 0


def _serve(args: argparse.Namespace) -> int:
    token = load_token("webhook")
    log = EventLog(Path.cwd() / workspace.EVENTS)

    def on_event(event: dict[str, Any]) -> None:
        data = event["data"]
        project = data.get("project", "unknown") if isinstance(data, dict) else "unknown"
        log.append(Event("webhook_received", str(project), {"type": event["type"]}))

    with make_server(args.host, args.port, token.value.encode(), on_event) as server:
        console.success(f"listening on http://{args.host}:{args.port} (Ctrl+C to stop)")
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()
    return 0


def register(commands: Commands) -> None:
    events = commands.add_parser("events", help="show the latest analytics events")
    events.add_argument("--last", type=int, default=20)
    events.set_defaults(handler=_events)

    webhook = commands.add_parser("webhook", help="webhooks").add_subparsers(dest="action", required=True)
    serve = webhook.add_parser("serve", help="receive webhooks locally (token in REELS_WEBHOOK_TOKEN)")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8765)
    serve.set_defaults(handler=_serve)
