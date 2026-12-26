"""Answers as in https://www.pexels.com/api/documentation/, with names and files that do not exist there."""

from __future__ import annotations

import json
from typing import Any

from stand_in_server import StandInServer

KEY = "made-up-for-tests"
SIZES = ((640, 360), (1080, 1920), (2160, 3840), (540, 960))


def photo(server: StandInServer, number: int = 7, **changes: object) -> dict[str, Any]:
    picture = f"{server.address}/photos/{number}/pexels-photo-{number}"
    values: dict[str, Any] = {
        "id": number,
        "width": 3000,
        "height": 4500,
        "url": f"https://www.pexels.com/photo/coffee-with-milk-{number}/",
        "photographer": "Ada Nowak",
        "photographer_url": "https://www.pexels.com/@ada-nowak",
        "src": {"original": f"{picture}.jpeg", "medium": f"{picture}.jpeg?h=350"},
        "alt": "Coffee with milk",
    }
    return values | changes


def video(server: StandInServer, number: int = 1234, **changes: object) -> dict[str, Any]:
    files = [
        {"file_type": "video/mp4", "width": width, "height": height, "link": f"{server.address}/files/{width}.mp4"}
        for width, height in SIZES
    ]
    stream = {"file_type": "application/x-mpegURL", "width": None, "height": None, "link": f"{server.address}/x.m3u8"}
    values: dict[str, Any] = {
        "id": number,
        "width": 2160,
        "height": 3840,
        "url": f"https://www.pexels.com/video/hot-coffee-{number}/",
        "image": f"{server.address}/previews/{number}.jpeg",
        "duration": 14,
        "user": {"id": 1, "name": "Ada Nowak", "url": "https://www.pexels.com/@ada-nowak"},
        "video_files": [stream, *files],
    }
    return values | changes


def answer(total: int, **items: object) -> bytes:
    return json.dumps({"page": 1, "per_page": 15, "total_results": total, **items}).encode()


def one(item: object) -> bytes:
    return json.dumps(item).encode()
