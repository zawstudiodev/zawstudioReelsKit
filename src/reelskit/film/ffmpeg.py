from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import replace
from itertools import accumulate
from pathlib import Path

from reelskit import progress
from reelskit.delivery.encoding import video_arguments, video_filter
from reelskit.delivery.output import replacing
from reelskit.delivery.profiles import QUALITIES, SIZES, Quality, Size
from reelskit.delivery.timing import Span
from reelskit.delivery.video_input import sound_input
from reelskit.film import animation, background, clips, images, progress_bar, proxy, transitions
from reelskit.film.captions import BASELINE, CaptionScene, caption_layers, with_captions
from reelskit.film.clip_fill import image_file
from reelskit.film.clips import Part
from reelskit.film.ducking import VOICE_LUFS, film_sound
from reelskit.film.font import readable_font
from reelskit.film.layout import line_widths
from reelskit.film.scene import Scene, Waveform
from reelskit.film.soundtrack import SoundReport, Track, mix, tone
from reelskit.film.spec import Audio, FilmSpec
from reelskit.film.tracks import film_mix
from reelskit.project import mask as masking
from reelskit.project import theme, watermark
from reelskit.project.watermark import Watermark
from reelskit.standards import DEFAULT_LINE_HEIGHT
from reelskit.work_folder import work_folder

BOX_WORK = 2
LOGO_FILE = "logo.png"
WAVE_SOUND = "wave-sound"
WATERMARK_FILE = "watermark.png"
GRAPH_FILE = "graph.txt"
MAX_GRAPH_LENGTH = 30_000 if os.name == "nt" else 120_000


def _color(value: str) -> str:
    return "0x" + value.removeprefix("#")


def _wave_sound(spec: FilmSpec) -> Audio:
    sound = spec.voice or spec.audio
    assert sound is not None
    return sound


def _waveform(spec: FilmSpec, look: Waveform) -> tuple[str, str]:
    """Return the chain that draws the moving line and the filter that lays it over the picture."""
    width, height = spec.size
    wave_width = width * 4 // 5
    drawn = (
        f"amovie={WAVE_SOUND},atrim=start={_wave_sound(spec).start_s:g},asetpts=PTS-STARTPTS,"
        f"apad=whole_dur={spec.duration_s:g},atrim=duration={spec.duration_s:g},aformat=channel_layouts=mono,"
        f"showwaves=s={wave_width}x{look.height}:mode=cline:rate={spec.fps}:scale=sqrt:draw=full:colors={_color(look.color)},"
        "format=rgba[wave]"
    )
    top = (height - look.height) // 2 if look.y is None else look.y
    return drawn, f"[wave]overlay=x={(width - wave_width) // 2}:y={top}:eof_action=repeat:format=rgb"


def _line_file(scene_index: int, line_index: int, end: int | None = None) -> str:
    part = "" if end is None else f"_{end}"
    return f"scene{scene_index}_line{line_index}{part}.txt"


def _logo_sources(spec: FilmSpec) -> list[str]:
    logos = [(index, scene.logo) for index, scene in enumerate(spec.scenes) if scene.logo is not None]
    if not logos:
        return []
    if spec.logo is None:
        raise ValueError("scenes use a logo, but the film has no logo file")
    outputs = "".join(f"[src{index}]" for index in range(len(logos)))
    scaled = [f"[src{k}]scale={logo.w}:-1,format=rgba[lg{index}]" for k, (index, logo) in enumerate(logos)]
    return [f"[0:v]split={len(logos)}{outputs}", *scaled]


def _visible(scene: Scene, fps: int, hold: int | None = None) -> str:
    frames = scene.frames(fps)
    return f"gte(n\\,{frames.start})*lt(n\\,{max(frames.stop, hold or 0)})"


def _scene_layers(spec: FilmSpec, letters: bool = True, chosen: Mapping[int, int | None] | None = None) -> list[str]:
    """Return the drawing filters in paint order, without their input and output labels.

    ``chosen`` limits them to the scenes of one canvas, each with the frame up to which a transition holds it.
    """
    layers: list[str] = []
    for index, scene in enumerate(spec.scenes):
        if chosen is not None and index not in chosen:
            continue
        hold = chosen[index] if chosen is not None else None
        enable = _visible(scene, spec.fps, hold)
        if isinstance(scene, CaptionScene):
            files = [_line_file(index, line_index) for line_index in range(len(scene.lines))]
            layers += caption_layers(scene, spec.fonts[scene.font or spec.font], files, enable, spec.size, letters)
            continue
        for box in scene.boxes:
            layers.append(
                f"drawbox=x={box.x}:y={box.y}:w={box.w}:h={box.h}:color={_color(box.color)}:t=fill:enable={enable}"
            )
        if scene.logo is not None:
            layers.append(f"[lg{index}]overlay=x={scene.logo.x}:y={scene.logo.y}:enable={enable}:format=rgb")
        layers += images.layers(index, scene, spec.fps, hold)
        layers += _text_layers(spec, index, scene, letters, hold)
    return layers


def _text_layers(spec: FilmSpec, index: int, scene: Scene, drawn: bool = True, hold: int | None = None) -> list[str]:
    """Draw the plates of all texts of a scene before their letters, so no plate covers the letters of another line."""
    plates: list[str] = []
    letters: list[str] = []
    line_index = 0
    for block in scene.blocks:
        tops = block.line_tops
        font_file = block.font or spec.font
        typed = animation.is_typed(block)
        widths = line_widths(block, readable_font(Path(font_file))) if typed else []
        shown = animation.pieces(block, spec.fps, hold)
        for number, (line, y, pieces) in enumerate(zip(block.lines, tops, shown, strict=True)):
            drawtext = f"drawtext=fontfile={spec.fonts[font_file]}"
            x = f":x={block.drawn_left(spec.size)}"
            start = _typed_left(block, line, widths[number], spec.size[0]) if typed else x
            lowered = y_align = ""
            if typed or block.plate is not None:
                lowered, y_align = f"+{round(block.size * BASELINE)}", ":y_align=baseline"
            fade = animation.alpha(block, spec.fps)
            if block.plate is not None and line.strip():
                color = f"{_color(block.plate.color)}@0"
                box = f"{x}:y={y}:y_align=font{_plate(block, number)}"
                enable = f"{fade}:enable={_visible(block, spec.fps, hold)}"
                text = f"{drawtext}:textfile={_line_file(index, line_index)}:expansion=none:fontsize={block.size}"
                plates.append(f"{text}:fontcolor={color}{box}{enable}")
            look = f"fontcolor={_color(block.color)}{_effects(block)}{start}"
            for piece in pieces:
                top = animation.top(block, spec.fps, y, piece.size)
                name = _line_file(index, line_index, piece.end)
                placed = f"y={top}{lowered}{y_align}{fade}"
                letters.append(
                    f"{drawtext}:textfile={name}:expansion=none:fontsize={piece.size}:{look}:{placed}:enable={piece.enable}"
                )
            line_index += 1
    return plates + letters if drawn else plates


def _typed_left(block: Scene, line: str, width: float, frame_width: int) -> str:
    """Return the place of a line while it is typed: the edge where its writing starts does not move."""
    left = block.left(width, frame_width)
    if animation.typed_from_right(line):
        return f":x={round(left + width)}-text_w"
    return f":x={round(left)}"


def _effects(block: Scene) -> str:
    options = ""
    if outline := block.outline:
        options += f":borderw={outline.width}:bordercolor={_color(outline.color)}@{outline.opacity:g}"
    if shadow := block.shadow:
        options += f":shadowx={shadow.x}:shadowy={shadow.y}:shadowcolor={_color(shadow.color)}@{shadow.opacity:g}"
    return options


def _plate(block: Scene, number: int) -> str:
    """Return the box of one line. It ends where the box of the next line starts, so two boxes never add up."""
    assert block.plate is not None
    lines, tops, padding = block.lines, block.line_tops, block.plate.padding
    above = 0 if number > 0 and lines[number - 1].strip() else padding
    below, height = padding, round(block.size * DEFAULT_LINE_HEIGHT)
    if number + 1 < len(lines) and lines[number + 1].strip():
        below, height = 0, tops[number + 1] - tops[number]
    color = f"{_color(block.plate.color)}@{block.plate.opacity:g}"
    return f":box=1:boxcolor={color}:boxborderw={above}|{padding}|{below}|{padding}:boxh={height}"


def _picture_inputs(spec: FilmSpec, mark: Watermark | None) -> int:
    return (spec.logo is not None) + (mark is not None)


def _mark_chains(spec: FilmSpec, mark: Watermark, source: str) -> tuple[str, str]:
    """Return the chain that prepares the watermark and the filter that lays it over the finished scenes."""
    spot = watermark.place(mark, spec.ratio, spec.size)
    (side, x), (end, y) = spot.horizontal, spot.vertical
    left = str(x) if side == "left" else f"W-w-{x}"
    top = str(y) if end == "top" else f"H-h-{y}"
    shade = f"scale={spot.width}:-1,format=rgba,colorchannelmixer=aa={mark.opacity:g}"
    return f"[{source}]{shade}[mark]", f"[mark]overlay=x={left}:y={top}:format=rgb"


def _backgrounds(
    spec: FilmSpec, parts: Sequence[Part], chosen: Mapping[int, int | None] | None, canvas: int
) -> tuple[list[str], list[str]]:
    """Return the chains of the backgrounds of one canvas and the filters that paint them, below everything else."""
    looks: list[tuple[int, str | background.Background, str]] = []
    total = range(round(spec.duration_s * spec.fps))
    if isinstance(spec.background, background.Background):
        looks.append((background.FILM, spec.background, "gte(n\\,0)"))
    for index, scene in enumerate(spec.scenes):
        if scene.background is not None and (chosen is None or index in chosen):
            hold = chosen[index] if chosen is not None else None
            looks.append((index, scene.background, _visible(scene, spec.fps, hold)))
    chains: list[str] = []
    layers: list[str] = []
    videos = {part.behind: number for number, part in enumerate(parts) if part.behind is not None}
    for index, look, enable in looks:
        label = f"back{canvas}_{index + 1}"
        if isinstance(look, background.Background):
            if look.clip is not None:
                label = f"clip{videos[index]}" + (f"_{canvas}" if index == background.FILM and canvas else "")
            else:
                frames = total if index == background.FILM else spec.scenes[index].frames(spec.fps)
                chains.append(f"{background.source(look, index, spec.size, spec.fps, frames)}[{label}]")
        layers += background.layers(look, label, enable)
    return chains, layers


def _chained(source: str, layers: Sequence[str], name: str) -> tuple[list[str], str]:
    """Run the layers one after another from ``source`` and return the chains with the label of the last one."""
    labels = [source, *(f"{name}{number}" for number in range(1, len(layers) + 1))]
    return [f"[{labels[number]}]{layer}[{labels[number + 1]}]" for number, layer in enumerate(layers)], labels[-1]


def _canvases(spec: FilmSpec, parts: Sequence[Part], canvas: str, letters: bool) -> tuple[list[str], str, list[str]]:
    """Return the chains that draw the scenes, the label of their picture and the drawing filters of the captions."""
    changes = transitions.cuts(spec.scenes, spec.fps)
    painted = [layer for part, layer in zip(parts, clips.layers(parts), strict=True) if part.behind is None]
    if not changes:
        chains, behind = _backgrounds(spec, parts, None, 0)
        return [f"{canvas}[v0]", *chains], "v0", [*behind, *painted, *_scene_layers(spec, letters)]
    scenes = {index: scene for index, scene in enumerate(spec.scenes) if not isinstance(scene, CaptionScene)}
    on_top = {index: None for index in range(len(spec.scenes)) if index not in scenes}
    clipped = [index for index, scene in enumerate(spec.scenes) if scene.clip]
    overlays = dict(zip(clipped, painted, strict=False))
    found, ends = [], []
    for number in range(len(changes) + 1):
        chosen = {
            index: transitions.held_until(scene, changes, spec.fps)
            for index, scene in scenes.items()
            if transitions.part_of(scene, changes, spec.fps) == number
        }
        videos = [
            overlays[index].replace("eof_action=pass", "eof_action=repeat") if hold else overlays[index]
            for index, hold in chosen.items()
            if index in overlays
        ]
        start = f"c{number}"
        sources, behind = _backgrounds(spec, parts, chosen, number)
        chains, end = _chained(start, [*behind, *videos, *_scene_layers(spec, letters, chosen)], f"s{number}v")
        found += [f"{canvas}[{start}]", *sources, *chains]
        ends.append(end)
    for index, part in enumerate(parts):
        if part.behind == background.FILM:
            copies = "".join(f"[clip{index}_{number}]" for number in range(1, len(changes) + 1))
            found.insert(0, f"[clip{index}]split={len(changes) + 1}[clip{index}_0]{copies}")
            found = [chain.replace(f"][clip{index}]overlay", f"][clip{index}_0]overlay") for chain in found]
    mixes, picture = transitions.chains(changes, ends, spec.fps)
    mixed = f"[{picture}]format=rgb24[mixed]"
    return [*found, *mixes, mixed], "mixed", _scene_layers(spec, letters, on_top)


def _picture(
    spec: FilmSpec, finish: str, parts: Sequence[Part], mark: Watermark | None, letters: bool = True
) -> list[str]:
    """Draw in RGB, because the drawing filters of ffmpeg convert hex colors to YUV with BT.601, not BT.709.

    The clips come first, so the texts of every scene stay on top. Captions, progress and watermark are drawn over
    the transitions, so they never move with a scene.
    """
    width, height = spec.size
    color = spec.background if isinstance(spec.background, str) else background.CLEAR
    canvas = f"color=c={_color(color)}:s={width}x{height}:r={spec.fps}:d={spec.duration_s:g},format=rgb24"
    parts = clips.scaled(parts, spec) if parts else ()
    drawn, picture, layers = _canvases(spec, parts, canvas, letters)
    videos = clips.chains(parts, _picture_inputs(spec, mark), spec.size, spec.fps)
    sources = _logo_sources(spec)
    for index, scene in enumerate(spec.scenes):
        sources += images.chains(index, scene.images)
    if spec.progress is not None:
        steps, drawing = progress_bar.layers(
            spec.progress,
            [scene for scene in spec.scenes if not isinstance(scene, CaptionScene)],
            spec.size,
            spec.fps,
            spec.duration_s,
            spec.fonts[spec.font],
        )
        sources, layers = [*sources, *steps], [*layers, *drawing]
    if spec.waveform is not None:
        source, layer = _waveform(spec, spec.waveform)
        sources, layers = [*sources, source], [*layers, layer]
    if mark is not None:
        source, layer = _mark_chains(spec, mark, f"{int(spec.logo is not None)}:v")
        sources, layers = [*sources, source], [*layers, layer]
    chain, last = _chained(picture, layers, "v")
    return [*sources, *videos, *drawn, *chain, f"[{last}]{finish}[vout]"]


def build_filter_graph(
    spec: FilmSpec,
    track: Track | None = None,
    parts: Sequence[Part] = (),
    mark: Watermark | None = None,
    depth: int = 8,
) -> str:
    if track is None:
        sound = tone(spec.duration_s, spec.lufs)
    else:
        sound = [f"[{_picture_inputs(spec, mark) + len(parts)}:a:0]{track.filters}[aout]"]
    finish = f"{video_filter(*spec.size, depth=depth)},{progress.FRAME_FILTER}"
    return ";".join([*_picture(spec, finish, parts, mark), *sound])


def _start_command(spec: FilmSpec, parts: Sequence[Part], mark: Watermark | None) -> list[str]:
    command = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    if spec.logo is not None:
        command += ["-framerate", str(spec.fps), "-loop", "1", "-i", LOGO_FILE]
    if mark is not None:
        command += ["-framerate", str(spec.fps), "-loop", "1", "-i", WATERMARK_FILE]
    return command + clips.inputs(parts)


def build_command(
    spec: FilmSpec,
    out: Path,
    size: Size = SIZES["1080p"],
    quality: Quality = QUALITIES["standard"],
    span: Span | None = None,
    track: Track | None = None,
    parts: Sequence[Part] = (),
    mark: Watermark | None = None,
) -> list[str]:
    """Build the render command. A span is cut after the filters, so its sound is as loud as in the whole film.

    The film gets no metadata of its clips, because a cut clip would pass on its mark and a phone the place of a video.
    """
    spec = spec.scaled(size.scale)
    command = _start_command(spec, parts, mark)
    if track is not None:
        command += sound_input(track.file)
    command += [
        "-filter_complex",
        build_filter_graph(spec, track, parts, mark, quality.depth),
        "-map",
        "[vout]",
        "-map",
        "[aout]",
    ]
    command += video_arguments(spec.fps, size, quality)
    command += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000"]
    command += ["-ss", f"{span.start:.6f}", "-t", f"{span.duration:.6f}"] if span else ["-t", f"{spec.duration_s:g}"]
    return [*command, "-map_metadata", "-1", "-movflags", "+faststart", str(out)]


def build_still_command(
    spec: FilmSpec, frame: Span, out: Path, size: Size, parts: Sequence[Part] = (), mark: Watermark | None = None
) -> list[str]:
    spec = spec.scaled(size.scale)
    graph = ";".join(_picture(spec, "format=rgb24", parts, mark))
    command = [*_start_command(spec, parts, mark), "-filter_complex", graph, "-map", "[vout]"]
    return [*command, "-ss", f"{frame.start:.6f}", "-frames:v", "1", "-update", "1", str(out)]


def build_stills_command(
    spec: FilmSpec,
    frames: list[int],
    folder: Path,
    parts: Sequence[Part] = (),
    mark: Watermark | None = None,
    letters: bool = True,
) -> list[str]:
    """Build one command for all frames, because each start of ffmpeg draws the film from its beginning."""
    chosen = "+".join(f"eq(n\\,{frame})" for frame in frames)
    graph = ";".join(_picture(spec, f"select={chosen},format=rgb24", parts, mark, letters))
    command = [
        *_start_command(spec, parts, mark),
        "-filter_complex",
        graph,
        "-map",
        "[vout]",
        "-fps_mode",
        "passthrough",
    ]
    return [*command, "-frames:v", str(len(frames)), str(folder).replace("%", "%%") + "/%06d.png"]


def _save_picture(source: Path, out: Path, name: str) -> None:
    """Save a logo or fill image as PNG. ffmpeg would repeat a damaged file for ever and cannot repeat a GIF at all."""
    shutil.copyfile(source, out.with_suffix(""))
    command = ["ffmpeg", "-loglevel", "error", "-i", out.stem, "-frames:v", "1", out.name]
    result = subprocess.run(command, cwd=out.parent, stdin=subprocess.DEVNULL, capture_output=True, check=False)
    if result.returncode != 0 or not out.is_file():
        raise ValueError(f"cannot read the {name} {source.name}, save it as PNG")


def _lines(spec: FilmSpec, block: Scene) -> Iterator[tuple[str, list[animation.Piece]]]:
    return zip(block.lines, animation.pieces(block, spec.fps), strict=True)


def _collect_inputs(spec: FilmSpec, root: Path, folder: Path, parts: Sequence[Part]) -> None:
    """Copy inputs under plain names, because ffmpeg filters cannot take Windows drive paths."""
    for source, name in spec.fonts.items():
        shutil.copyfile(root / source, folder / name)
    if spec.logo is not None:
        _save_picture(root / spec.logo, folder / LOGO_FILE, "logo")
    if mark := theme.load(root).watermark:
        _save_picture(root / mark.file, folder / WATERMARK_FILE, "watermark")
    for number, clip in enumerate(scene.clip for scene in spec.scenes if scene.clip):
        if clip.fill_image is not None:
            _save_picture(root / clip.fill_image, folder / image_file(number), "fill image")
    for number, look in spec.backgrounds.items():
        if look.picture is not None:
            _save_picture(root / look.picture, folder / background.picture_name(number), "background picture")
    for scene_index, scene in enumerate(spec.scenes):
        for number, image in enumerate(scene.images):
            _save_picture(root / image.file, folder / images.copy_name(scene_index, number), "picture")
        drawn = ((block, line, found) for block in scene.blocks for line, found in _lines(spec, block))
        for line_index, (_, line, pieces) in enumerate(drawn):
            (folder / _line_file(scene_index, line_index)).write_text(line, encoding="utf-8")
            for end in (piece.end for piece in pieces if piece.end is not None):
                (folder / _line_file(scene_index, line_index, end)).write_text(line[:end], encoding="utf-8")
    if spec.waveform is not None:
        shutil.copyfile(root / _wave_sound(spec).file, folder / WAVE_SOUND)
    clips.save_moves(parts, folder)
    clips.save_luts(parts, root, folder)


@contextmanager
def soundtrack(spec: FilmSpec, root: Path, parts: Sequence[Part]) -> Iterator[Track | None]:
    """Yield the sound of the film with its hidden words muted or bleeped."""
    with _mixed(spec, root, parts) as track:
        yield _censored(track, spec.mask) if track and spec.mask and spec.mask.moments else track


def _censored(track: Track, mask: masking.Mask) -> Track:
    """Mask the sound of the film. The sounds that ``--stems`` saves are only muted, so no bleep is added twice."""
    muted = masking.sound_filters(replace(mask, sound="mute"))
    sources = tuple(replace(item, filters=f"{item.filters},{muted}") for item in track.sources or (track,))
    return replace(track, filters=f"{track.filters},{masking.sound_filters(mask)}", sources=sources)


@contextmanager
def _mixed(spec: FilmSpec, root: Path, parts: Sequence[Part]) -> Iterator[Track | None]:
    """Yield the own sound of the film mixed with the sound of the clips. A film without both gets the plain tone."""
    if spec.tracks:
        with work_folder("reels-tracks-") as folder:
            videos = clips.sound_tracks(parts, spec.fps, VOICE_LUFS, folder)
            yield film_mix(spec, root, videos, folder)
        return
    with film_sound(spec, root) as own, work_folder("reels-sound-") as folder:
        if videos := clips.sound_tracks(parts, spec.fps, spec.lufs, folder):
            tracks = [own, *videos] if own else videos
            yield mix(tracks, spec.duration_s, spec.expected_lufs, folder / "mix.wav")
        else:
            yield own


def _work(spec: FilmSpec, frames: range) -> list[float]:
    """Add up the work of the frames. A box as large as the picture takes about twice as long as the rest of a frame."""
    picture = spec.size[0] * spec.size[1]
    drawn = ((scene.frames(spec.fps), scene.boxes) for scene in spec.scenes if scene.boxes)
    boxes = [(shown, sum(box.w * box.h for box in found) / picture) for shown, found in drawn]
    shares = (sum(share for shown, share in boxes if frame in shown) for frame in frames)
    return list(accumulate((1 + BOX_WORK * share for share in shares), initial=0.0))


def _read_parts(spec: FilmSpec, root: Path, light: bool = False) -> list[Part]:
    """``light`` is for previews, which read light copies of large clips."""
    parts = clips.read_parts(spec, root)
    return clips.steadied(proxy.lightened(parts, root) if light else parts, root, spec.fps)


def render(
    spec: FilmSpec,
    root: Path,
    out: Path,
    size: Size,
    quality: Quality,
    span: Span | None = None,
    on_sound: SoundReport | None = None,
) -> Path:
    spec = with_captions(spec, root)
    parts = _read_parts(spec, root, light=span is not None or quality.name == "draft")
    with soundtrack(spec, root, parts) as track, replacing(out) as target:
        if on_sound is not None:
            on_sound(track)
        frames = span.frames if span else range(round(spec.duration_s * spec.fps))
        progress.start("frames", len(frames), work=_work(spec, frames).__getitem__)
        mark = theme.load(root).watermark
        command = build_command(spec, target, size, quality, span, track, parts, mark)
        _run(spec, root, command, target, parts, frames.start)
    return out.resolve()


def still(spec: FilmSpec, root: Path, frame: Span, out: Path, size: Size) -> Path:
    """Save one frame of the film as PNG, without video compression."""
    spec = with_captions(spec, root)
    parts = _read_parts(spec, root)
    command = build_still_command(spec, frame, out.resolve(), size, parts, theme.load(root).watermark)
    return _run(spec, root, command, out.resolve(), parts)


def _with_graph_file(command: list[str], folder: Path) -> list[str]:
    """Move a long filter graph to a file, because a system limits the length of a command. It needs ffmpeg 7."""
    index = command.index("-filter_complex")
    before, graph, after = command[:index], command[index + 1], command[index + 2 :]
    if len(graph) <= MAX_GRAPH_LENGTH:
        return command
    (folder / GRAPH_FILE).write_text(graph, encoding="utf-8")
    return [*before, "-/filter_complex", GRAPH_FILE, *after]


def stills(
    spec: FilmSpec, root: Path, frames: list[int], folder: Path, letters: bool = True, light: bool = False
) -> list[Path]:
    """Save chosen frames, sorted and without duplicates, as PNG files of the layout size.

    Without ``letters`` the frames show only what lies behind the texts, with their plates and caption boxes.
    """
    spec, folder = with_captions(spec, root), folder.resolve()
    parts = _read_parts(spec, root, light)
    command = build_stills_command(spec, frames, folder, parts, theme.load(root).watermark, letters)
    _run(spec, root, command, folder, parts)
    return sorted(folder.glob("*.png"))


def _run(
    spec: FilmSpec, root: Path, command: list[str], out: Path, parts: Sequence[Part], first_frame: int = 0
) -> Path:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg was not found in PATH")
    out.parent.mkdir(parents=True, exist_ok=True)
    counted = progress.read_frames(first=first_frame)
    with work_folder("reels-render-") as folder, counted as output:
        _collect_inputs(spec, root, folder, parts)
        result = subprocess.run(
            _with_graph_file(command, folder),
            cwd=folder,
            stdout=output,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {result.stderr[-600:]}")
    return out
