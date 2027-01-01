from __future__ import annotations

import argparse
from pathlib import Path

from reelskit.cli import console
from reelskit.cli.arguments import Commands
from reelskit.film.matte import MODELS, key_matte, matte_file, model_matte, rembg_masker, usable_model
from reelskit.project import assets


def _folder_without_entry(root: Path, mask: Path) -> Path | None:
    """Return the nearest folder above the mask that has a manifest, or else the nearest folder of assets."""
    inside = [folder for folder in mask.parents if folder.is_relative_to(root)]
    listed = next((folder for folder in inside if (folder / assets.MANIFEST_NAME).is_file()), None)
    return listed or next((folder for folder in inside if folder.name == "assets"), None)


def note_matte(clip: Path, out: Path, made_with: dict[str, str], root: Path) -> str | None:
    """Write the mask into the manifest of the clip and return the path of that manifest.

    A clip without an entry has an unknown license, so the entry of its mask gets none. It goes into the nearest
    manifest above the mask, or into a new one in the folder of assets.
    """
    found = assets.find_record(root, clip.resolve())
    if found is not None:
        manifest, original = found
        folder = root.resolve() / manifest.parent
        terms, origin = original.license, original.path
    else:
        if (near := _folder_without_entry(root.resolve(), out.resolve())) is None:
            return None
        folder, manifest = near, near.relative_to(root.resolve()) / assets.MANIFEST_NAME
        terms, origin = "", clip.name
    path = out.resolve().relative_to(folder).as_posix()
    records = [record for record in assets.load_manifest(folder) if record.path != path]
    assets.save_manifest(folder, records)
    entry = assets.AssetRecord(
        "",
        "video",
        path,
        assets.sha256_file(out),
        license=terms,
        source=f"made by reels matte from {origin}",
        extra=dict(made_with),
    )
    assets.append(folder, [entry])
    return manifest.as_posix()


def _matte(args: argparse.Namespace) -> int:
    clip: Path = args.clip
    out = matte_file(clip)
    if out.exists() and not args.replace:
        raise FileExistsError(f"{out} exists, add --replace to make it again")
    if not clip.is_file():
        raise FileNotFoundError(f"there is no clip {clip}")
    if args.key is not None:
        key_matte(clip, args.key, out)
        made_with = {"method": f"chromakey {args.key}"}
    else:
        model = usable_model(args.model)
        model_matte(clip, rembg_masker(args.model), out)
        made_with = {"model": args.model, "model_license": model.license, "model_origin": model.origin}
        console.show(f"model {args.model}, license {model.license} ({model.origin})")
    console.success(f"mask saved: {out}")
    console.wrote(out)
    if (manifest := note_matte(clip, out, made_with, Path.cwd())) is None:
        console.warning(
            f"the clip is in no folder with a {assets.MANIFEST_NAME} or named assets, so the mask is not noted"
        )
    else:
        console.success(f"mask noted in {manifest}")
    return 0


def register(commands: Commands) -> None:
    parser = commands.add_parser("matte", help="make a mask video that removes the background of a clip")
    parser.add_argument("clip", type=Path, help="clip with the person")
    how = parser.add_mutually_exclusive_group(required=True)
    how.add_argument("--key", metavar="COLOR", help="color of the screen: green, blue or #rrggbb, needs only ffmpeg")
    models = ", ".join(name for name, model in MODELS.items() if model.commercial)
    how.add_argument("--model", help=f"model of rembg, downloaded on the first use: {models}")
    parser.add_argument("--replace", action="store_true", help="make the mask again")
    parser.set_defaults(handler=_matte)
