"""Stable codes for the messages of every command, for programs that read the output of ``--json``.

A message is recognised by its text, so the code that writes it does not know its code. Many messages also hold a text
of the user or of another program: a caption, the name of an element, a path or an error. That text must not choose the
code, so a pattern holds as many own words of its message as it can, and ``_order`` says which pattern is tried first. A
pattern with a group named ``file`` also names a path that the command wrote.
"""

from __future__ import annotations

import re

GENERAL = "other"
_FILE = r"(\S+\.json: )?"
_FIELD = r"\S+\.json: (\w+( (item )?\d+)*: )*"
_KIND = r"(text|a (whole )?number|true or false|an object|a list( of [\w ]+)?)"
_CAPTION = rf"{_FILE}captions? \d+( to \d+)? \([^()]+\): "
CATALOGUE = (
    ("command.stopped", r"^stopped by the user$"),
    ("command.crashed", r"^unexpected error: \w+: .*$"),
    ("command.help", r"^usage: reels[^\n:]* \[-h\]"),
    ("argument.missing", r"^the following arguments are required: \S+(, \S+)*$"),
    ("argument.unknown", r"^unrecognized arguments: .+$"),
    ("argument.invalid", r"^(argument \S+|ambiguous option): .+$"),
    ("argument.no_effect", r"^--(provider|workers) works only with "),
    ("program.missing", r"^\w+ was not found in PATH"),
    ("program.failed", r"^((ffmpeg|ffprobe|hyperframes) failed(: |$)|(.*\n)?\[[^\]\n]+ @ (0x)?[0-9a-f]+\] ).*$"),
    ("page.not_ready", r"^(the film page did not start: )?window\.film\.ready did not finish .+$"),
    ("page.not_started", r"^the film page did not start: .*$"),
    ("page.not_loaded", r"^cannot load .+ \(status \d+\)(: .*)?$"),
    ("page.failed", r"^the film page failed at \S+ s: .*$"),
    ("page.slow", r"^the film page needs more than "),
    ("page.not_captured", r"^the browser cannot capture \S+ s of the film: .*$"),
    ("score.failed", r"^([A-Za-z]:)?[^:\n]+\.(?i:py)(, line \d+)?: \w+: .*$"),
    ("score.no_compose", r"\.(?i:py) has no compose\(\) function$"),
    ("score.no_sound", r"^compose\(\) in .+ returns (nothing, |no usable sound: ).+$"),
    ("score.type", rf"^{_FILE}score must be a Python file with a compose\(\) function, not .+$"),
    (
        "name.unknown",
        rf"^{_FILE}unknown (content|platform|quality|resolution|size|provider|agent) '.*'\. Available: .+$",
    ),
    ("file.missing", r"((^missing file|^the file does not exist): |: missing file )"),
    ("file.system_error", r"^\[(Errno|WinError) \d+\] .*$"),
    ("file.removed", r"^removed: "),
    ("json.encoding", r"^\S+\.json: is not saved as UTF-8, "),
    ("json.syntax", r"^\S+\.json: invalid JSON: "),
    ("json.unknown_field", rf"^{_FIELD}unknown fields?:? .+$"),
    ("json.missing_field", rf"^{_FIELD}missing fields?:? [\w, ]+$"),
    ("json.wrong_type", rf"^{_FIELD}\w+( item \d+)* must (be {_KIND}|have \d+ values)$"),
    ("json.not_object", r"^\S+\.json: must hold a JSON object$"),
    ("project.created", r"^project created: (?P<file>[^\n]+)"),
    ("project.next_steps", r"^It already has a short sample film\. Next steps:"),
    ("project.exists", r"^project already exists: "),
    ("project.missing", r"^no such project: "),
    ("project.slug", r"^a slug may contain only "),
    ("project.valid", r"^configuration and margins are valid$"),
    ("setting.format", rf"^{_FILE}format must be 9:16$"),
    ("setting.fps", rf"^{_FILE}fps must be (one of: [\w, ]+|greater than 0)$"),
    (
        "setting.duration",
        rf"^{_FILE}(duration_s|duration|film length) must be (a number )?(from \d+ to \d+( seconds)?|greater than 0)$",
    ),
    (
        "setting.layout_size",
        rf"^{_FILE}(width and height|size is the layout and) must be 1080 x 1920, choose the output with --size$",
    ),
    ("setting.loudness", rf"^{_FILE}audio_lufs must be from \S+ to \S+, not \S+$"),
    ("setting.motion_blur", rf"^{_FILE}(samples must be 1 or more|shutter must be from 0 to 1)$"),
    ("margin.left", r": left edge at \S+ px, minimum is \d+ px$"),
    ("margin.right", r": right edge at \S+ px, maximum is \d+ px$"),
    ("margin.top", r": top edge at \S+ px, [\w ]+ covers? everything above \d+ px$"),
    ("margin.bottom", r": bottom edge at \S+ px, [\w ]+ covers? everything below \d+ px$"),
    ("element.size", r": (y and height must be set together|(width|height) cannot be negative)$"),
    ("film.missing", r"^(no film to render yet: |no motion\.json or film\.json in )"),
    ("film.two_files", r"(^|, so )motion\.json is rendered( and film\.json is not: |\.$)"),
    ("film.length_differs", r"^different film lengths: "),
    ("film.no_scenes", rf"^{_FILE}scenes is empty, add at least one scene$"),
    ("film.color", rf"^({_FIELD}invalid (box )?|{_FILE}invalid background )color: .*$"),
    ("composition.missing", rf"^{_FILE}(missing composition: |the provider '\w+' needs a composition, )"),
    ("composition.provider", rf"^{_FILE}composition needs the provider '\w+', not '.*'$"),
    ("composition.unused_fields", rf"^{_FILE}[\w, ]+: not used with a composition, put them in its HTML file$"),
    ("composition.length", r"^the composition ends at "),
    ("composition.no_picture", r"^the composition has no picture at "),
    ("scene.time", rf"^({_FIELD})?scene '.*': start must be lower than end$"),
    ("scene.after_film", rf"^{_FILE}scene \d+ ends after the film \("),
    ("scene.empty", rf"^({_FIELD})?scene text cannot be empty$"),
    ("scene.text_size", rf"^{_FILE}(\w+ \d+|captions): size is -?\d+, it must be from "),
    ("scene.text_height", rf"^{_FILE}scene \d+: the text is \d+ px high, more than the frame"),
    ("scene.text_position", rf"^{_FILE}(\w+ \d+|captions): y is -?\d+, it must be from "),
    ("scene.fade", rf"^{_FILE}scene \d+: fade_s is \S+, it must be from "),
    (
        "scene.box",
        rf"^({_FILE}a box in scene \d+ leaves the frame|({_FIELD})?a box needs a positive width and height)$",
    ),
    ("scene.overlap", rf"^{_FILE}the texts of scenes \d+ and \d+ overlap "),
    ("font.missing", rf"^{_FILE}missing font file: "),
    ("font.characters", rf"^{_FILE}(scene \d+: )?characters missing in "),
    ("font.not_checked", r", so (its characters|the characters of the captions) were not checked$"),
    (
        "logo.missing",
        rf"^{_FILE}(missing logo file: |(scenes use|scene \d+ shows) a logo, but the film has no logo file)",
    ),
    ("logo.size", rf"^{_FILE}scene \d+: logo w is "),
    ("logo.outside", rf"^{_FILE}the logo in scene \d+ leaves the frame: "),
    ("logo.unreadable", r"^cannot read the logo "),
    ("audio.missing", rf"^{_FILE}missing audio file: "),
    ("audio.license", r" has no license in an asset manifest, run `reels assets scan` and fill in its license$"),
    ("audio.volume", rf"^{_FILE}(audio: )?volume must be above 0 and at most 1$"),
    ("audio.time", rf"^({_FILE}(audio: )?start_s, fade_in_s and fade_out_s cannot be negative$|audio starts at )"),
    ("audio.fades", rf"^{_FILE}audio: the fades are longer than the film$"),
    ("audio.unreadable", r"^cannot read (any sound from|the length of) "),
    ("audio.silent", r"^the chosen part of .+ is silent$"),
    ("footage.skipped", r" is left out of the recommendation: "),
    ("footage.unusable", r"^no clip can be used, "),
    ("footage.not_analysed", r"^[\w ]+ not found in PATH, so the footage cannot be analysed"),
    ("footage.few_frames", r": saved as \d+ fps, but shows about \d+ new frames/s\.?$"),
    ("footage.soft_crop", r": a full-screen vertical crop is enlarged \S+ times and looks soft\.?$"),
    ("recommend.reason", r"^\d+ fps: "),
    ("recommend.choose", r"^To choose yourself: "),
    ("platform.width", r"^\w+ is \d+ px wide, the limit for "),
    ("platform.bitrate", r"^\w+ peaks at \d+ Mbps, the limit for "),
    ("output.folder", r"^cannot save to .+, it is a folder: "),
    ("output.file_type", r"^(--out must end with [^'\n]+, not '.*'|cannot save a cover as '.*', choose a .+ file)$"),
    ("output.locked", r"^cannot replace "),
    ("output.full_render", r"^a preview cannot replace the full render "),
    (
        "moment.outside",
        r"^(cannot show \S+ to \S+ s, choose a range from |\S+ s is outside the film, choose a moment from )",
    ),
    ("moment.short", r"^\S+ to \S+ s is shorter than one frame$"),
    ("render.preview", r"^file size and loudness are checked only for the whole film"),
    ("render.done", r"^rendered: (?P<file>[^\n]+)"),
    ("render.file_size", r"^file size .+ MB \("),
    ("frames.motion_only", r"^reels frames works only with motion\.json"),
    ("file.saved", r"^saved .+?: (?P<file>[^\n]+)"),
    ("loudness.measured", r"^loudness .+ LUFS \(target "),
    ("loudness.silent", r"^the sound track is silent: "),
    ("loudness.no_sound", r"^the file has no sound track: "),
    ("loudness.no_result", r"^ffmpeg printed no loudnorm result"),
    ("captions.imported", r"^\d+ captions imported to (?P<file>[^\n]+)"),
    ("captions.valid", r"^\d+ captions have correct times$"),
    ("captions.encoding", r" was read as \S+\. Check the special characters\.$"),
    ("captions.not_imported", r", import an SRT file first: "),
    ("captions.other_saved", r" holds other captions, add --replace to overwrite them$"),
    ("captions.no_captions", r"^the file has no captions$"),
    (
        "captions.no_time",
        r"^caption \d+, (at the start of the file|after \S+): (cannot read the time|text without a time): '.*'$",
    ),
    ("captions.no_empty_line", rf"^{_CAPTION}an empty line is missing before the next caption$"),
    ("captions.no_text", rf"^{_CAPTION}has no text$"),
    ("captions.before_film", rf"^{_CAPTION}starts before the film$"),
    ("captions.after_film", rf"^{_CAPTION}ends after the film, which lasts \S+$"),
    ("captions.reversed", rf"^{_CAPTION}ends before it starts$"),
    ("captions.overlap", rf"^{_CAPTION}overlaps caption \d+, \S+ is its end$"),
    ("captions.too_fast", rf"^{_CAPTION}\d+ characters in \S+ s, readers need \S+ s$"),
    ("assets.valid", r"^assets: \d+ entries match the manifest$"),
    ("assets.scanned", r"^saved \d+ entries\. "),
    ("assets.moved", r"^moved: "),
    ("assets.entry_removed", r"^removed the old entry of "),
    ("assets.not_found", r"^the scan did not find "),
    ("assets.wrong_folder", r"^skipped .+, move it to "),
    ("assets.no_entry", r"^(1 file has|\d+ files have) no entry, "),
    ("assets.path", r"^(.*: )?asset path is not allowed: .*$"),
    ("assets.duplicate", r": duplicate id$"),
    ("assets.kind", r": unknown kind '.*'$"),
    ("assets.license", r": missing license \(required for .*\)$"),
    ("assets.changed", r": SHA-256 does not match the manifest \(was the file changed\?\)$"),
    ("skills.valid", r"^\d+ skills$"),
    ("skills.copied", r"^copied: (?P<file>[^\n]+)"),
    ("skills.not_needed", r"^\w+ reads \.agents/skills directly, "),
    ("skills.no_repository", r" needs a clone of the repository, "),
    ("skills.no_folder", r"^missing folder "),
    ("skills.header", r": the (file must start with a --- header|header is not closed with ---)$"),
    ("skills.name", r": name must match the folder$"),
    ("skills.no_description", r": missing description$"),
    ("skills.damaged_record", r" is damaged, delete it and sync again: "),
    ("skills.own_folder", r" was not created by a sync, rename or remove it first$"),
    ("events.damaged", r", line \d+: not a complete event, skipped$"),
    ("webhook.listening", r"^listening on http://"),
    ("token.missing", r"^missing token\. "),
    ("token.short", r"^the token in \w+ is too short "),
    ("provider.unavailable", r"^provider \w+ is not available on this computer: "),
    ("chromium.missing", r"^Chromium is not installed\. "),
    ("chromium.broken", r"^Chromium is installed but does not start\. Run: playwright install [^\n]+(\n.*)?$"),
    ("packages.missing", r"^missing packages: "),
    ("doctor.python", r"^python: "),
    ("doctor.ffmpeg", r"^ffmpeg: "),
    ("doctor.work_folder", r"^work folder: "),
    ("doctor.packages", r"^packages: "),
    ("doctor.chromium", r"^chromium: "),
    ("doctor.hyperframes", r"^hyperframes: "),
    ("doctor.engines", r"^ready engines: "),
    ("ci.result", r"^CI: "),
    ("ci.check", r"^(tests|compile|skills|projects|assets|privacy): "),
    ("output.table", r"^[^\n]+\n-+(  -+)*(\n|$)"),
)


def _order(entry: tuple[str, str]) -> int:
    """Try patterns of a whole text first, then those of its end, then those of its start.

    The first kind has ``^`` and ``$``: the message may quote any text, but starts with its own words. The second kind
    has ``$``: a name from the user comes first, for example ``title: duplicate id``. It can also be ``removed`` or
    ``usage``, so these patterns come before the ones that know only how a message starts.
    """
    _, pattern = entry
    if not pattern.endswith("$"):
        return 2
    return 0 if pattern.startswith("^") else 1


_PATTERNS = [(code, re.compile(pattern, re.DOTALL)) for code, pattern in sorted(CATALOGUE, key=_order)]


def identify(text: str) -> tuple[str, str | None]:
    """Return the code of a message and the path that it names as written."""
    for code, pattern in _PATTERNS:
        if found := pattern.search(text):
            return code, found.groupdict().get("file")
    return GENERAL, None
