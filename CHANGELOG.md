# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and versions follow [SemVer](https://semver.org/). Changes that wait for the next release are in [`changelog/`](changelog/).

## [Unreleased]

## [0.3.6] - 2027-01-01

### Added

- `reels describe` reads a description without a recording with the local voice-over when you add `--voice-model FOLDER`.
- `routeMap()` shows a map in an animated film and moves a marker along a GPX or GeoJSON route, without any network. The render waits for every map tile and stops when the credit of the map is hidden.

### Changed

- The accessibility report of the example films covers all of them except the Remotion one, and the safe area point of the accessibility review skill names its source.
- The artifact of a GitHub Action run is named `reels-<job>-<index>-<project folder>` and no longer `reels-<job>-<index>`, so one job can check two projects. Change a step that downloads it by name.
- The documentation of `--codec` says how HEVC and AV1 play in the Firefox and WebKit engines.
- The documentation of 10-bit films shows the difference of the bands on a picture and says which platforms keep HDR after upload.
- The Docker image documentation says which films give identical frames: text films do, animated films do not yet.
- `scripts/eval_skills.py` needs `--cost-per-run` together with `--agent`, so the cost of a run is always shown before it starts.
- The words of `data/mask.json` are now hidden in the texts of the scenes too, and the files of `--stems`, the film without music among them, are silent at them.
- CI installs the kit with the Homebrew formula and the Scoop manifest and removes it again, and `package_manifests.py` can write them for a trial from a local archive.
- The documentation of `share-local` says how its QR code was checked.
- The ten shader transitions are now checked in a full render at 60 fps with motion blur, with one and with three workers.
- The syntax colors of `reels code` now come from Pygments, an optional extra named `code`. Without it the code has one color; install the extra to keep the colors.
- A live test with the Rive web runtime checks that a character changes its state at the same frame in every render, with one and with three workers. Set `REELS_TEST_RIVE` to run it.
- The documentation gives new measurements of the extra time of `--quality auto`: for a short text film or a render from the cache it is longer than the render itself.
- The documentation of `--codec` says how HEVC and AV1 played in the release build of Firefox and in Chrome for Testing on one Windows computer.
- The Docker documentation records the comparison of text film frames between two computers: identical on two ARM runners with the same processor, different on x86 runners with different processors.
- The README shows the one command that installs `reels` with Scoop, and CI also tests an update and a render with Scoop and Homebrew.
- The documentation of `--transparent` says how its three forms came out when the engine of the Shotcut video editor laid them over another clip.

### Fixed

- The GitHub Action no longer fails at its cache step when a repository runs it from its own folder with `uses: ./`.
- `reels render --quality auto` measures its samples with a small rate buffer, so that a grainy film no longer reports a quality that the whole file does not reach, and composes the soundtrack of an animated film once for all samples.
- With `pipx` and similar tools, the message about a missing Chromium now names a command that works, through the Python of the kit.
- A new project keeps its JSON Schema files in `schemas/` and names them by a relative path, so VS Code completes and checks its data files without any setup. Before this, VS Code refused to load the schema from its web address.
- The warning about slow motion now shows the lowest speed that needs no invented frames: a clip of 60 fps in a film of 30 fps goes down to 0.5, not 2.
- `reels matte` writes the license of the model to `manifest.json` also when the clip has no entry there.
- A dragged edge on the preview timeline is no longer lost when the film finishes loading during the drag.
- The C2PA credentials of `reels sign` name the source of every film, so that c2patool no longer reports a film without AI material as invalid.
- Sound captions of the `minimal` style, which had the thinnest outline of the caption styles, have a stronger one, and `reels check` also warns about an animated film whose only sounds are `cue()` calls and that has no captions. A new project from a template gets this warning too, because its blocks play sounds.
- `reels check` warns about a text that is complete for less than 1 s also when the scene uses the default fade.
- A clip with `focus` or the fit `follow` keeps its proportions when its place has another shape than the video, such as a 16:9 clip in a 9:16 film. It was stretched and cut a second time.
- `reels preview` shows a saved change sooner, because it now waits less before it reads the project again and has a process ready for the next frame of a text film.
- `reels describe` also treats the voice tracks of `film.json` as speech, and no longer takes a clip with sound and no captions for silence.
- A word of Latin letters or digits inside a right-to-left caption now fills from the left in the `karaoke` style, and the documentation lists the tested scripts.
- reels init --ask asks no questions on Windows when the input is the empty device NUL, as in scripts and agent tools.
- reels import figma keeps the weight of a variable font, underline, strikethrough and vertical alignment of a text, and uses an italic font for italic text.
- `reels reframe` keeps up with a person who speeds up: smoothing no longer leaves the camera further from the face than 12 % of the window width, before the path is reduced to a few points, which can add a little. Paths that were saved before stay as they are, write them again with `--replace`.
- The picture of `reels frames --interface` shows a dot for an emoji or another character that its font cannot draw, instead of an empty box, and the command says so.
- `reels check` also warns about a film without captions when its only sounds are the ticks of `countdown()` or the audio and video of a HyperFrames or Remotion composition.
- `reels stock` prints the Pexels terms before it records them also with `--quiet --yes`, and `reels stock add` adds no file without an author and an author page.
- `reels voice-clean` no longer makes the sound of the new file 5 ms late.

## [0.3.5] - 2026-12-30

### Added

- The `reel-accessibility-review` skill lists what stops a viewer from following a film, with a limit, a source, a command and a fix for each point. The captions of the `audio-bars` example are now readable: they were black on a dark background.
- `reels check` reminds you to decide about the AI label when a film uses AI material (`reels assets note ID --origin`), `film.json` can show a visible label, and `reels sign` adds Content Credentials with your own certificate through `c2patool`. It is help and not legal advice.
- `reels audiogram <recording> <project> --font FILE` makes a film of a sound recording with a title, a moving waveform and captions. Text films have a new `waveform` field.
- `reels status NAME --publish-on DATE` plans when a film goes out, and `reels calendar` saves those dates with the statuses as an .ics file for a calendar app. Nothing is published.
- New command `reels bars` finds black bars inside the picture of a clip, and the clip field `crop` of `film.json` cuts them off.
- Own clips of a text film can loop as a boomerang: `"boomerang": 1.5` plays that much of the video forward and backward until the scene ends.
- A clip can have `focus` points that move a zoomed window over a screen recording, given in `film.json` or in a JSON click log.
- A `.cube` LUT can style one clip or all clips of a film, also in `clip()` of an animated film, and the new `reels match` command writes simple color corrections that bring one clip near to another.
- `reels matte` makes a mask video of a green screen, or with a model (`matte` extra), and `clip()` of an animated film takes it as `matte` to put a person in front of a scene.
- Draft renders, partial renders and frame sheets read light copies of clips above 1080p, and `reels proxies --clear` removes them.
- Clips have `"fit": "follow"`: a narrow frame follows a person along a path that the new `reels reframe` command finds (`reframe` extra) or that you write by hand.
- A clip of `film.json` takes `speed`, a number or the points of a ramp. The sound keeps its pitch at a constant speed and is silent during a ramp, and `reels check` warns when slow motion invents frames.
- `reels cut <project> --find-fillers` marks filler words (Polish and English lists, extendable with `data/fillers.json`) and repeated takes in `data/cuts.json`. Nothing is cut until a mark has `"remove": true`.
- The project site has a gallery of films with a short preview, engine, length and source. New entries come by pull request and are checked for licenses, consent and file size.
- A GitHub Action checks a film project in a pull request, saves its review sheet and a draft film, and writes a short summary. It needs only read rights and publishes nothing.
- Animated films have named layouts for split screen and picture in picture: `layouts()` places clips, pictures or scenes and moves between `top-bottom`, `side-by-side`, `three-rows` and `picture-in-picture`.
- `data/mask.json` hides chosen words of a text film: stars or first letter in the captions, mute or bleep in the sound, with `reels mask` to list each moment.
- `"fit": "loop"` or `"ending"` on the `music` or `audio` of `film.json` makes a track last as long as the film: it repeats whole bars, or ends with the last note of the track. `reels render` prints the joins.
- `reels openings <project>` renders the first 3 seconds of a film with each set of parameter values in `data/openings.json`, so that hooks can be compared before the whole film is rendered.
- Homebrew formula and Scoop manifest, ready for a maintainer to publish, with a script that writes them for a release. There is no winget manifest yet.
- `reels phone FILE` warns when a phone speaker will lose sound, because it is only low tones or the two channels cancel each other.
- Other installed packages can add render engines, checks and commands. A plugin runs code, so it stays off until its package is named in `REELS_PLUGINS`. `reels plugins` lists them.
- The `reel-podcast-clips` skill turns a long conversation into short clips: transcript, a table of moments, a choice by a person, cut list, reframe, captions and cover.
- `reels preview <project>` shows a film in the browser, only on this computer: play, step, safe zones, sound, reload after a saved change and saving the current frame as PNG.
- `reels rename OLD NEW` gives a project another folder name and corrects the paths in its `data/` and `film/` files. Finished films keep their old name.
- `reels search` now looks also in the scene texts, audio descriptions, briefs, post texts and alternative texts of all projects, and says where each line stands. Before, it searched only the captions.
- `reels series` plans films with a shared look: `reels init --series tips` starts the next episode with its number and the shared files, `series plan` shows the episodes, `series check` reports differences in loudness, colors, fonts and length, and `series update` offers changed shared files, never to a published film without its name.
- `reels setup [folder]` prepares a folder with `work/` and the agent skills. The package now holds the skills and also installs the command `reelskit`, ready for a release on PyPI.
- Sample tasks in `evals/` check five skills with code: `python scripts/eval_skills.py` shows the calls and the cost first and runs your agent only when you name it.
- `reels stock search` and `reels stock add` find photos and videos on Pexels, show its terms before the first use and save each file with its author, link, license and date. The key comes from `REELS_PEXELS_TOKEN`.
- `reels render --depth 10` saves a text film as 10-bit HEVC or AV1 and an 8-bit H.264 copy next to it. HDR is not supported.
- The preview page has a timeline: drag the edge of a scene, chapter or caption to change its time in the JSON file. Only the number changes, and the changes of the session can be undone.
- `reels todo <project>` lists what a project still misses before it can be published: unfinished texts, the check, the film, the cover, post texts, captions, licenses and the approval. It changes nothing.
- `reels voice` reads `data/script.json` aloud with a local speech model (Kokoro, optional extra `voice`), one WAV per scene with caption times, warns when a scene is too short and marks the files as AI-made.

## [0.3.4] - 2026-12-29

### Added

- `reels describe` proposes pauses for audio description and writes a second version of a film with your recorded descriptions, without covering speech, and their text for the post.
- Animated films can move with their own sound: `film.audio(t)` gives the level, bass, middle, high range and hits of each frame, measured before the render and saved as `audio-data.json`.
- reels bench renders a built-in film with several numbers of browsers, prints frames per second and memory, recommends a number of workers, saves JSON and compares it with an earlier result.
- reels code prepares lines of a real source file for the new code() block of animated films, which types the code, highlights lines and animates the change between two versions token by token.
- `split()` in `motion.js` keeps Arabic, Hebrew, Hindi and other joined or right-to-left text readable: it splits such text into words, sets the direction, mirrors `reveal()` and takes `lang`; right-to-left captions get their direction by themselves.
- `reels skills list` and `reels skills sync --detect` know Cursor, which reads `.agents/skills` directly.
- A `Dockerfile` builds an image with Python 3.14, FFmpeg, Chromium and the kit in fixed versions, which renders films as a normal user, and `reels doctor` prints the versions of Python, FFmpeg and the packages.
- `reels import figma` turns a Figma frame, or a frame saved as SVG, into an animated film with one element per layer and imports color and text styles to the theme.
- `reels render --encoder` encodes H.264 with the graphics card. Whole drafts use it by default when it works, previews stay on the processor, `videotoolbox` is used only when you name it, and `reels doctor` shows the working encoders.
- `reels init` adds `$schema` with the versioned address on the project page to `reel.json`, `motion.json` and `film.json` of a new project, so an editor can complete and check their fields once the page is published.
- Animated films have six kinetic type presets for variable fonts: weightWave, stretch, slam, rollingLines, maskUp and wordSwap, and fit() measures their widest state.
- `reels render --language` and `reels check --language` make and check one film in several languages from `data/texts.<language>.json` and `data/captions.<language>.json`, and `--second-language` shows the texts of two languages at once.
- reels mcp starts a local MCP server over standard input and output, so an agent without a terminal can list and check projects, read captions, measure loudness and see a review sheet, with paths limited to work/.
- Animated films can name `chapters` in `motion.json`, and `reels export` and `reels batch` accept `--no-metadata`.
- `sound.midi.read()` reads a MIDI file as notes, beats and bars with its tempo changes, and `sound.midi.play()` plays it with the instruments of the kit.
- reels fonts add downloads an open font with its license into the assets folder and reels fonts check finds characters that a film needs and its font does not have.
- `reels render` sends a signed webhook to the addresses in `work/webhooks.json` when a render finishes or fails and when its checks are done.
- `reels lint` also finds SVG animations and lazy pictures, and reads the files that a film page loads from outside its folder.
- The kit and its tests run on Python 3.13, 3.14 and 3.15. Before, it needed 3.14. Captions from a recording (the `speech` extra) do not install on 3.15 yet.
- `reels qr` makes a QR code as SVG or PNG without an online service and an ending scene with a logo, a sentence, the address and the code.
- An optional remotion provider renders a Remotion composition named in film.json with the CLI installed in the project, through the same checks as other films. It stays off until REELS_REMOTION=on, because larger companies need a paid Remotion license.
- `reels render` keeps finished parts of animated films in `work/.cache/render`, so a stopped render continues where it ended. `--no-cache` and `--cache-limit` control it.
- rive() in motion.js plays a Rive file in an animated film, with state machine inputs set at given times. The Rive runtime is copied into the project and is not part of the kit.
- reels route and the new route() block of animated films draw a GPX or GeoJSON route with a moving marker and an optional outline as SVG, without a network, with a map credit that is always shown inside the safe area.
- scene3d() in motion.js shows a glTF or GLB model in an animated film with a turntable, push-in or orbit move, and reels assets has a new kind, model, that needs a license. three.js is copied into the project and is not part of the kit.
- transition() in motion.js changes between two pictures or canvases with one of ten shader transitions written for the kit, such as zoom-blur, liquid, glitch and light-leak.
- `reels spell` finds double spaces, repeated words, wrong quotation marks and, when Hunspell is installed, unknown words in scene texts, captions and the post text.
- `reels render --part 2/5` draws one part of an animated film, and `reels join` checks the parts of several computers and makes the film from them.
- `reels captions` and `reels check` warn about an emoji character in a caption of an animated film, because every system draws it differently; a `:name:` picture looks the same everywhere.
- Film pages can use GSAP and anime.js timelines with fromTimeline(), with the library copied into the project, and reels lint leaves vendor folders out.
- An animated film can move a virtual camera over layers with depth, with the ready moves pushIn, pullBack, whipPan and orbit.

### Changed

- Frame capture by beginFrame and by HTML-in-Canvas was measured against the screenshot with scripts/capture_bench.py; the screenshot stays, for the reasons in docs/architecture/03-providers.md.
- `reels render --quality auto` draws its samples of an animated film without motion blur, so choosing the quality takes much less time.

### Fixed

- `reels share-local --port` with a number outside 0 to 65535 is refused with a message instead of a crash.
- A typed Hebrew or Arabic line of a text film starts at its right edge, and `reels check` also warns about a short reading time when a text has its own `fade_s` or `fade_out_s`.
- `reels render --transparent` also refuses a film whose background is painted by a canvas, a picture or a pseudo-element.

## [0.3.3] - 2026-12-28

### Added

- reels assets note writes how an AI tool made a file, reels assets scan reads it from PNG files, and reels credits marks the files made with AI without showing the prompt.
- Captions can mark a key word as `*word*` and add a picture from the project as `:name:`. Animated films highlight the word and show the picture, exports have no marks, and `reels captions --suggest-keywords` proposes words to mark.
- `reels captions <project> --snap-to-pauses` moves the moment at which one caption replaces another to a pause of the voice.
- Captions of an animated film can move away from elements marked data-keep-clear: give captions() a list of positions, and the render, frames and check --deep warn when none is free.
- Captions can name their speaker. Imports read WebVTT voice tags and `ANNA:` labels, WebVTT exports keep the voice tags, and `captions.json` gives each speaker a color and a side that animated and text films draw.
- `reels captions <project> --wrap` breaks long captions into two balanced lines, moves one-letter words to the next line and splits a caption that is still too long into several.
- `reels compare` finds where two films differ in picture, length, loudness or format, shows the biggest changes on one sheet and returns 1 for a difference, also against a saved reference film.
- `reels contrast` measures the contrast of every text against the real picture behind it, also over photos, clips and animated pages, and names the scene, the text and the worst moment.
- `reels cover --at` takes several moments: it saves each cover, puts them side by side as profiles show them and warns about text that the 3:4 grid cuts, small text and weak pictures. `--source` draws a cover from a separate film file.
- `chart()` animates bars, a line, a ring or a counter from a CSV file, shows its source and formats numbers for the language of the film.
- `device()` draws a phone, a tablet, a laptop or a browser window around a picture, a video or an element of an animated film, with scrolling and tap marks.
- reels doctor --fix offers to install a missing ffmpeg or Chromium. It shows each command and runs it only after a yes. The doctor also lists more optional ffmpeg filters with what each one allows.
- reels export --timeline otio saves the finished film as scenes, sounds, captions and markers in an OpenTimelineIO timeline for a video editor.
- The background of a text film can be a gradient, a picture or a clip, for the whole film or for one scene, with slow movement and dim to darken it.
- reels approve records your decision about a film and sets its status, and the event log now also has new projects, assets, captions, sheets, covers, loudness measurements and exports. reels events --project shows the whole history of a project.
- `look()` adds film grain, light leaks, halation and a vignette under the captions and the logo, and `film.fps` tells a page its frame rate.
- A film file now carries the title, author, description, language and date from `data/reel.json`, chapters from the scene names of a text film longer than a minute, and `reels info` shows them. `reels render --no-metadata` leaves all of them out.
- `reels lint <project>` names unsafe code of an animated film, such as `Date.now()` or a picture from the internet, with its file and line, and `reels check` warns about it. A render now gives the page a fixed date and seeded `Math.random()`.
- `reels results import FILE` reads the CSV export of a platform, and `reels results` shows views, watch time and shares next to the length, first text, scenes and tempo of each film.
- reels frames --interface shows a film under a neutral interface of TikTok, Instagram or YouTube, with the post text of the project.
- reels hook reviews the first three seconds of a rendered film and saves a strip of pictures with the time under each.
- `reels init <name> --ask` asks six short questions and writes `brief.md`, the platform and the wanted length from the answers. Scripts and agents pass them with `--goal`, `--viewer`, `--message`, `--length`, `--action` or `--answers answers.json`.
- List films can show their progress as a bar, segments or a counter, with `progress` in `film.json` or `progress()` in an animated film.
- `photo()` brings a photo to life with a slow zoom or pan and an optional depth picture, and warns when the picture is too small.
- New agent skill `reel-localisation` makes a second language version of a film with its captions, cover and post text, with rules for Polish.
- `reels render <project> --max-size 25MB` encodes the film again in its video format so that it fits in a size limit, and says when the limit makes the picture clearly worse.
- `reels pack` puts a project and the assets its film uses into one file, and `reels unpack` restores it on another computer after checking every path and checksum.
- `particles()` adds confetti, sparks, dust and snow to animated films, in the colors of the brand.
- reels kit collects the film, cover, captions, post text, alternative text, credits and a checklist for one post in out/kit/, and publishes nothing.
- `reels prompter <project>` shows the script as a teleprompter that scrolls in the planned time of each scene, with mirroring, keys for a remote and, with `--phone`, a page for a phone in your network.
- `reels render --quality auto` measures short samples with XPSNR, renders with the highest CRF that keeps the picture at 40 dB and prints the measured value, the weakest frame and the extra time.
- `reels blocks list` and `reels blocks add` copy ten ready scenes of animated films into a project, such as a title, a price or an ending.
- A scene of a text film can show several pictures and stickers with `images`, each with its own place, turn, time, rounded corners and shadow.
- A scene of a text film can fade its text out with fade_out_s and come in with a transition: fade, slide, wipe, zoom or push, without changing the length of the film.
- New agent skill `reel-series-planner` plans eight films around one viewer and a recording plan by place and clothes, and creates no project before you approve it.
- `reels share-local <project> --lan` shows a QR code to watch the newest film on a phone in the same network, for 15 minutes.
- `reels shots` compares the needs of a storyboard with the tags of your assets and writes a shooting plan for the missing shots.
- `reels skills sync` knows Gemini CLI, GitHub Copilot, OpenCode and Windsurf, which read `.agents/skills` without a copy, `--detect` finds the installed agents, and `reels skills list` shows where each skill is installed.
- Captions can describe sounds, such as `[upbeat music]`, with their own look and without a reading speed limit. `reels captions --suggest-sounds` lists the sounds of a film, and `reels check` warns when a film has sound but no captions.
- `surface()`, `meshGradient()` and `glow()` add glass, soft gradients without color bands and light to animated films.
- `draw()`, `morph()`, `along()` and `svgFile()` draw and morph SVG paths, with a new example of a logo that draws itself.
- `score.py` has more sounds: FM bell, soft piano, plucked string, warm bass, choir pad, a drum set with variants and a sampler of your own WAV file, plus filter sweep, chorus, soft distortion, reverse and stutter. The sound of existing films does not change.
- `reels init --template` starts a project from one of six templates or from a folder of your own, and `reels templates` lists them.
- Texts of a text film can appear and leave with `enter` and `exit`: fade, slide-up, typewriter, words, pop or none, and `reels check` warns when an animated text is complete for less than a second.
- A text of a text film can have an outline, a shadow and a plate behind it, and `reels check` warns about a text with low contrast and suggests a plate.
- `reels check` warns about a text that is too small for a phone or leaves before it can be read, and `--deep` measures the same in animated films. Mark a logo or small legal text with `fine_print` or `data-fine-print`.
- `reels render --transparent` saves an animated film without a background, as ProRes 4444, VP9 WebM or PNG frames with straight alpha, to lay it over another video.
- reels verify draws frames of an animated film in two browsers and two orders, and shows the first one that differs.
- reels render --codec saves the film as HEVC or AV1, and reels check warns when a chosen platform does not list that format. reels flashing --soften keeps the format of such a film in the copy.
- `reels voice-clean` reduces the noise of a voice recording into a new file and prints the noise level before and after.

### Removed

- The reserved event name publish_requested is gone, because no command publishes. Old logs are still read.

### Fixed

- The film server answers a request for part of a file with that part and status 206, so a `<video>` or `<audio>` in a film page can move to a chosen second, also in a big file: the render no longer stops when the browser ends a download to move in the video. A range outside the file gets status 416. A HEAD request, and a range with a number too long to read, get the whole file with status 200.
- Captions with `*key words*` and `:pictures:` show without the marks in the review page, the teleprompter, caption search, the timeline export and `reels hook`, and wrapping counts only what a viewer sees.
- `reels contrast` measures a text of a text film only while all of it is on screen, so the plate of an entering or leaving text no longer counts as a low contrast.
- A text with its own entrance or exit animation, other than the plain fade-in, gets one message about its reading time, counted while all of it is on screen, and fine print gets none.
- A transparent overlay render no longer counts as the last render of the film in `reels list`.

## [0.3.2] - 2026-12-28

### Added

- `reels assets add <file> --license <name> --source <url>` copies a file into `work/assets/` and writes its entry in the manifest.
- `reels assets remove ID` deletes a shared file that no film uses, together with its manifest entry, after a question.
- `reels audio <folder>` saves only the sound of a finished film to `out/` as WAV or M4A.
- `reels batch --platform instagram,tiktok` renders the films of a table for several platforms, each in its own folder.
- `reels batch --rows 2,5-8` renders only these rows of the table.
- A `compare(parent, before, after, options)` helper wipes from one picture to another with a moving divider and labels.
- `reels captions --export ass` saves styled subtitles for editors and `--export txt` saves the plain words, one caption on each line.
- `reels check --all` checks every project in `work/projects`, prints one line for each and fails when one of them fails.
- A clip in a film can `hold` its last picture for the given seconds at the end of its scene, for example behind a call to action.
- `reels completion --install <shell>` sets up completion with Tab: it shows the files that it will change and asks first.
- `reels config set KEY VALUE` checks a setting and saves it in `reels.toml` of the current folder, and keeps the other lines of the file.
- `reels copy OLD NEW` starts a new project from the sources of another one, without its renders, versions and results.
- A `countdown(parent, seconds, options)` helper counts down in an animated film and can play a tick sound for each number.
- `reels cover --platform NAME` makes the cover in the shape and size for a platform and warns about text that the platform covers.
- `reels cover --suggest` saves a sheet of sharp, bright frames with their times, to choose the moment of the cover.
- `reels cut` cross-fades the sound for 0.03 s at each join, so room noise has no gap there. `--cross-fade` sets the length, and 0 turns it off.
- A part in `data/cuts.json` can have its own `volume` in dB, so that recordings with different loudness fit together.
- A part in `data/cuts.json` can be turned with `rotate` and mirrored with `flip`, so a phone clip saved sideways needs no other program.
- `reels events --project NAME` shows the events of one project.
- `reels export --dry-run` lists the platforms, sizes, files, upload limits and warnings, and renders nothing.
- `reels export --out FOLDER` saves the files in the chosen folder, and asks before it replaces a file there. `--yes` skips the question.
- `reels export --stems` saves the sound stems next to the film of every platform.
- `reels export` takes `--set NAME=VALUE` and `--params FILE` as `reels render` does, and names the film and the cover after the values.
- `reels footage <folder> --out <folder>` saves the contact sheet and the cut list in the folder you choose.
- `reels frames --every 1s` saves one PNG file for every second, or another interval, with the time in its name.
- An optional `expires` date of an asset in its manifest makes `reels check` and `reels assets report` warn 30 days before the license ends and after it.
- `reels list` shows how much space each project takes, and `--sort size` puts the biggest one first.
- A `namePlate(parent, name, role, options)` helper shows a name and a role at the bottom of an animated film, in the colors of the brand theme.
- `reels render --open` opens the finished film with the default video player.
- `reels init --from-photos FOLDER` copies the pictures of a folder and creates a slideshow in the order of their names, with the license noted as missing.
- `reels check` and `reels export` warn when the post text in `publish.md` is too long, or has too many hashtags, for a platform.
- `reels status NAME draft|review|approved|published` records the status of a project. `reels list` shows it and filters by it with `--status`. It publishes nothing.
- `--quiet` works with every command and shows only warnings and errors.
- `reels render`, `reels batch` and `reels export` can show a desktop notification when they end, with `--notify`.
- `reels versions <project> --restore NUMBER` brings an earlier version back as the finished film, and first saves the current one as a version.
- `reels review` takes `--set` and `--params`, so the review page can show a variant of the film that was rendered with these values.
- `reels init --from-script script.md` creates a text film with one scene per heading or paragraph, each as long as its text takes to read.
- `reels search <text>` finds a text in the captions of all projects and shows the project, the time and the line.
- A text film scene with `"fit": true`, or `shrinkToFit()` in an animated film, makes a long text smaller until it fits, down to 40 px.
- `reels check` warns when a clip, fill image or logo of a text film is smaller than the output needs, and gives the factor.
- `target_seconds` in `reel.json` sets a wanted length, and `reels check` and `reels render` warn when the film is more than 1 second longer or shorter.
- `reels theme check` shows the contrast of the text and background colors of the brand theme and warns about the pairs that are hard to read.
- `reels theme show` prints the values of the current brand theme and `reels theme export <file>` saves it to a file that `theme import` reads.
- A `watermark` entry in the brand theme puts a picture in a corner of every text film and animated film, with its corner, size and opacity.
- `reels watch <project>` checks a project and saves its review sheet again after each saved change. It takes the options of `reels frames`, keeps the browser open between the sheets of a `motion.json` film, and ends with Ctrl+C.

### Fixed

- The README has a short section with an example for `reels export`, `batch`, `footage`, `cut`, `sfx`, `schema`, `config`, `clean` and `completion`.

## [0.3.1] - 2026-12-27

### Added

- `reels captions <project> --export srt` or `--export vtt` saves the captions of a film as a separate UTF-8 file, for platforms where viewers switch captions on. `--language pl` adds the language to the file name, and WebVTT keeps the word times.
- Animated films have five ready caption styles: `captions(stage, list, { style: 'pop', accent: '#FF3B30' })` with `minimal`, `karaoke`, `pop`, `box` or `typewriter`.
- Phone clips with a changing frame rate stay in sync to the last second, also when the sound of the phone runs on its own clock, and `reels recommend` names such clips and says what the render does with them. The sound of a video that is used as `audio`, `voice` or `music` now starts where the recording has it, so check the scene times of an old film that uses one. HDR clips in animated films get the same colors as in text films, so their bright parts look a little brighter than before.
- `reels clean` lists the temporary folders that stopped commands left behind, with their size and age, and deletes them only with `--yes`. It never deletes a folder in use, a folder without the marker of the kit, or any source, asset or film.
- `reels cut` joins the parts of your recordings that `data/cuts.json` names to one clip. Sound, picture and captions stay together, and the recordings are never changed.
- A film can take values such as a name or a price: describe them in `params` of `motion.json` or `film.json`, read `film.params.price` in the page or write `{price}` in a scene text, and render another version with `--set price=49` or `--params offer.json`. Wrong values stop the command before the render, and every version gets its own file.
- Every command that draws or checks a film accepts `--ratio 9:16`, `4:5`, `1:1` or `16:9`, so one project gives a version for every feed and player. `reels check --ratio all` finds text that does not fit one of them.
- `reels batch <project> offers.csv` renders one film for each row of a table, whose columns have the names of the `params` of the film. It checks every row before the first render, goes on after a failed film, saves a list of the results, and a second run renders only what changed.
- `reels footage` splits long recordings into scenes and saves a contact sheet with one picture and the time of each scene. It also saves the scenes as a cut list, so you only copy the ones you want.
- `reels recommend` names HDR clips and says that they will be converted, and the conversion uses `libplacebo` when the installed ffmpeg and graphics driver support it.
- `reels schema` prints a JSON Schema for each data file of a project, and `--out` saves them, so an editor completes the fields and marks wrong values. The kit ignores the field `$schema` in these files.
- `lottie(parent, file)` plays Lottie and dotLottie animations inside an animated film, sharp at 4K and with motion blur. Such files are a new kind of asset, `animation`, which needs a license.
- `reels render` warns when the voice of a text film speaks over a clip whose sound is too loud for it.
- `target_lufs` in `reel.json` sets the loudness of the film for `reels render`, `loudness` and `check`, and each of them prints the target with the place it comes from. A film file can set its own, and `audio_lufs` keeps working as its older name.
- Facebook, LinkedIn, X, Threads, Pinterest and Snapchat are platforms with their own limits and covered zones, each with an official source and the day on which it was read. `reels check` warns when a film is too long, too short or has the wrong shape for its platform.
- `reels export --platform instagram,tiktok,youtube` makes a folder for every platform with the film, the cover, the captions and the post text, and ends with one table of the results. Equal pictures are rendered only once, a smaller size is encoded from the finished film, and nothing is uploaded.
- `reels.toml` in the repository or in your user folder holds your defaults for platform, quality, workers, language and the folder of finished films, and `reels config` shows every value with its source.
- `reels cut <project> --remove-silence` finds long pauses in a talking video and takes them out of the cut list, which you can change before the next cut. `reels cut <project> --zoom-cuts` hides the jumps with a small zoom.
- `reels footage` grades every scene by its light, sharpness, shake and sound, for example `too dark` or `out of focus`, and the contact sheet starts with the best ones. The grade is technical, you still choose the content.
- CSS `@keyframes` and `element.animate()` in a film page follow the film time, with motion blur and the same frames in every render.
- Tab completes commands, options, their values and the projects of the folder in bash, zsh, fish and PowerShell. `reels completion <shell>` prints the script for it.
- `cue(1.2, 'whoosh', { strength: 0.7 })` in the page of an animated film names a sound at its time, so a moved scene moves its sound too. The built-in effects play the cues, or `compose(cues)` in `score.py` gets them, and `reels frames` and `reels wave` show them.
- `reels sfx` has 20 built-in sound effects, such as a whoosh, a click and a camera. `reels sfx add` saves them in a project with their license.
- `reels render --stems` also saves the voice, the music and the effects of a film as WAV files of the same length, and a film without its music. A `score.py` can return a dictionary with these sounds instead of one array.
- A text film plays several sounds at their own times: `tracks` in `film.json` lists each file with its start, its volume and its role (voice, music or effect), and a sound tied to a scene by name moves with it.
- A wide clip in a text film can keep its whole picture: `fill` fills the space around it with a blurred copy, a color, a gradient or a picture, and `y` sets its height in the frame.
- `reels captions --from-audio` turns a voice recording into captions with the time of every word. A speech model does this on your computer, and the recording never leaves it.
- `"stabilize": true`, or a strength from 0 to 1, takes the shake of the hand out of a clip in text films and animated films. No empty border shows, the render names the zoom, and a second render uses the saved measurement.

### Fixed

- After a render, black, frozen and silent parts of the film are found with ffmpeg 9 too. Before, the check said that there were none.
- `reels recommend` and `reels render` read each folder with recordings once. Before, linked folders in `video/` that form a circle showed the same videos many times or stopped the command from ending. Hidden files such as `._clip.mov` are ignored now.
- HLG clips from phones keep their real colors instead of too strong ones, and animated films also convert wide colors and HDR clips with missing color tags. For an animated film with a Display P3 clip this needs a full build of ffmpeg, with the filter `zscale`.
- The loop check of a film with a very low frame rate no longer stops with an ffmpeg error.
- The message about a scene that ends before it starts names the scene also when it has several `texts`.
- A `score.py` that calls `sys.exit()` stops the render with an error and its line. Before, `reels render` ended without a film and reported success.
- An SRT file with thousands of unfinished tags such as `<a` is read at once. Before, `reels captions` could need many seconds for it.
- The sound of a text film with a voice and music starts exactly with the picture. It was 5 ms late before.

## [0.3.0] - 2026-12-25

### Added

- `clip()` in `motion.js` plays a video inside an animated film. Every film frame shows the exact picture of the clip, also with slow motion, phone rotation, a variable frame rate and HDR.
- `reels assets report` lists equal files, pictures that look the same and assets that no project uses, with their sizes. It deletes nothing.
- The look of a brand has one file, `work/assets/brand/theme.json`, in the Design Tokens format: text films use names such as `brand.accent`, film pages use CSS variables such as `--brand-accent`, and `reels theme import` checks an export of a design tool. `reels check` warns about colors that are almost, but not exactly, a color of the brand.
- `reels captions` imports WebVTT and ASS files as well as SRT, also when the times have no hours. Word times from a WebVTT file are kept, and `captions()` highlights each word at its own time.
- `reels captions` changes saved captions: `--shift` and `--scale` move their times, also only `--from` a moment on, and `--merge` joins short ones. `--dry-run` shows the result, and every change keeps a backup of the old file.
- Text films show captions: add `captions` with the path of a `captions.json` to `film.json` and choose the size, color, place, font and box. `reels check` names a caption that is too wide or that the apps would cover.
- `reels credits <project>` finds the pictures, videos, sounds and fonts that a film uses, and writes a credit line for the post and a full list with their licenses. It stops when a license or its author is missing, and warns about licenses that do not allow commercial use or changes.
- Animated films have new curves in `motion.js`: `bezier()`, `steps()` and `linear()` give the same movement as in CSS, and the springs `soft`, `snappy`, `bouncy` and `heavy` settle in a known time. `docs/architecture/03-providers.md` shows all of them in one picture.
- `reels render --keep`, or `"keep_versions": true` in `reel.json`, also saves the film as `<name>-v01.mp4`, `<name>-v02.mp4` and so on, with a description of its settings and sources. `reels versions` lists them, shows which files changed since, saves notes and removes old versions after a question.
- `reels beats` finds the tempo and the beats of the music of a film and saves them to `data/beats.json`. `reels check --beats` shows how far each scene change is from a beat, and `reels beats --snap` moves the scene changes of `film.json` to the beats.
- `reels flashing <file or project>` searches a finished film for dangerous flashing by the limits of WCAG 2.2, names the moments, saves frames of them and, with `--soften`, offers a copy with weaker flashes. It is help for the author and not a medical test.
- The new skill `reel-hook-writer` writes ten opening lines of different kinds in Polish or English, compares them with the brief and prepares the first three seconds of the best three. A person chooses one, and it goes to the first row of the scene table in `brief.md`. The skill refuses numbers and quotes without a source.
- Every command accepts `--json` and prints one JSON object with its messages, the files that it wrote and its values. Each message has a stable code such as `margin.right`, so scripts and agents no longer have to read the text.
- `reels list` shows every project with its length, last render, last check and platform, and marks results that are older than the project. `reels check` now saves its result in the local event log for this list.
- `reels loop <file or folder>` tells you if a film loops smoothly, for example `picture: clear jump, sound: click at the join`, and saves a preview of up to four seconds with the join in the middle. With `"loop": true` in `reel.json` the same check runs after each full render.
- `reels loudness` also shows the true peak, the loudness range, the highest short-term loudness, and the two loudest and two quietest moments with their times. A true peak above −1.5 dB gives a warning with advice, also after `reels render`.
- A text film takes a voice and music as two files, with `voice` and `music` in `film.json`. The music goes down while the voice speaks and returns in the pauses, `duck_db` sets how much, and `reels render` prints how far the voice is above the music.
- `reels render` warns about black, frozen and silent parts of the finished film. List the ones that belong there in `allowed_parts` in `data/reel.json`, or leave the check out with `--skip-picture-check`.
- `reels preview-image` saves a short looped GIF, WebP or APNG of a film for a README, an e-mail or a pull request. It chooses the frame rate, the width and the colors so that the file stays below a size limit, and says what it reduced.
- A new skill, `reel-product-demo`, plans a demo film of an app or a website: the parts of the film with times, rules for readable screens, and a list of private data to check in screenshots and recordings.
- `reels render` shows the current stage, the finished frames, the speed and the time left in one line. A log gets one plain line for every 10 percent instead.
- `reels review <project>` saves one HTML page with the finished film, its scenes, the results of the checks and a field for notes, which you can send to a client without an account or a server. `reels notes <project>` prints the notes that come back.
- `reels check <project> --deep` finds text of an animated film that stays outside the safe area for half a second, and a render warns about it. Mark decoration with `data-decor`.
- Film pages can use `sequence()` to place named parts one after another and `stagger()` to move a group in turn, from the start, the end, the center or in a fixed random order. The score reads the same parts from `data/timeline.json`.
- `reels wave <project>` saves one picture of the sound with scene changes, captions and beats. It marks silence, peaks above -1.5 dB and hits more than 2 frames away from a scene change, and prints the same list as text.
- `reels frames` also works for text films from `film.json`. It shows every scene after its fade, in the middle and at its end, and takes `--at`, `--zones` and `--out` as for animated films.
- The scenes of a text film accept `align`, `line_height` and `place`, which keeps a text between the zones that the platform covers, and `texts` for several texts with their own size, color, position and start.
- A scene in `film.json` can show your own video behind its text with `clip`, with its sound off, quiet or full. Phone recordings with rotation, a changing frame rate or HDR are converted to the film.

### Changed

- `reels loudness` and the check after `reels render` measure with the `ebur128` filter of ffmpeg instead of `loudnorm`, which is less exact for short films. The loudness of the same file can therefore differ from the older number, usually by a few tenths, but by up to 4 LU in a short film with quiet and loud parts. Text films and HyperFrames films bring their sound to the target with the same filter, so such a film now really has the loudness that the check asks for. A sound shorter than 0.4 seconds is now called too short instead of silent.
- `reels check` measures the lines of a text film with the real font instead of estimating them from the number of characters. A film with a wide font can now fail the margin check, and one with a narrow font can now pass it.

### Security

- A film page can read only its own project, `work/assets/` and the folders named in the new `allow_folders` list of `motion.json`. A page that uses files from another folder now stops with an error that names the file and the way to fix it.
- A film page can no longer reach the internet or another local server during `reels render`, `reels frames` and `reels cover`: the command stops and names the address and the fix. A film that needs an address allows it in `motion.json` with `"allow_network": ["https://example.com"]`.
- `reels recommend` opens the clips in `video/` only as videos, so a playlist with the name of a video cannot make ffmpeg read other files.
- Every command opens sounds, films and pictures only in their own formats, so a playlist with the name of such a file cannot make ffmpeg read other files.

## [0.2.1] - 2026-12-25

### Added

- The issue menu on GitHub has a **Question** form, which replaces the link to the switched-off Discussions.

### Changed

- Every changelog entry waits in its own file in `changelog/`, so two pull requests no longer cause a conflict in `CHANGELOG.md`. `python scripts/changelog.py` prints the waiting entries, and a release moves them to `CHANGELOG.md`.
- A pull request is merged as one commit named after its title. The names of its single commits are no longer checked, and the release notes list one line for every pull request.

### Fixed

- A text film accepts music or a voice from a file that does not store its length, such as a WebM recording from a browser. Before, the render stopped with "could not convert string to float: 'N/A'".
- `reel.json`, `film.json`, `motion.json`, `captions.json`, `manifest.json` and `events.jsonl` are read normally when Windows PowerShell 5.1 or an editor saved them with a hidden UTF-8 mark (BOM), instead of `invalid JSON: Unexpected UTF-8 BOM`. A file in another encoding, such as the UTF-16 that `>` makes in PowerShell 5.1, gets a message that asks for UTF-8. The kit saves its own files without the mark.
- `reels check` and `reels captions` refuse a caption in `captions.json` that has no text or starts before the film. Before, both said that its time is correct.
- `reels captions <folder> file.srt --replace` works also when the old `captions.json` is damaged. Before, the damaged file blocked its own replacement.
- `reels skills list`, `reels skills sync` and `reels ci` find the clone from any of its subfolders, and outside a clone they say that they need one.
- The table of `film.json` fields in the pipeline documentation shows the `composition` row again.
- Ctrl+C ends every command with the warning `stopped by the user` and exit code 130 instead of a Python traceback. `reels webhook serve` still ends with exit code 0.
- `reels render .` names the film and its events after the project folder. Before, the film was saved as `out/.mp4` and the events had an empty project name.
- A damaged, half-copied, empty or locked clip in `video/` no longer stops `reels render`, `reels cover` and `reels recommend`: they warn with its name and the reason, and the other clips decide the recommendation. `reels cover --size` no longer reads the footage of a `motion.json` film.
- `reels events` shows the good events when a line of `events.jsonl` is damaged, for example by a power cut, and warns with the file and the line number. The next event starts on a new line after an unfinished one.
- A damaged `manifest.json` in the assets ends with one `[FAIL]` line that names the file, the entry and the field, and exit code 2, instead of a Python traceback. `reels ci` reports it as a failed assets check.
- An endless loop in the `seek` of a film page stops the render after 30 seconds with a message that names the moment of the film. Before, `reels render`, `reels frames` and `reels cover` waited for ever.
- The tests of the examples pass when they are started from any folder.
- Colors in text films match their hex values. Every engine now writes BT.709 colors and tags them in the file, covers of text films keep the exact hex value, and an HDR clip in a HyperFrames page no longer changes the colors of the whole film.
- `reels check` and `reels render` warn when `reel.json`, `motion.json` or `film.json` hold different film lengths, and `reels render` also compares the length set in the film page. The `duration` in `motion.json` must be from 3 to 180 seconds, as in `film.json`.
- `reels frames` makes the same project checks as `reels render` and `reels cover`: a missing film page is reported at once instead of after 30 seconds, and a project with only `film.json` gets a clear message.
- `reels assets scan` skips dotfiles, files inside hidden folders such as `.cache/`, `Thumbs.db` and `desktop.ini`.
- `reels render` refuses `--provider` for `motion.json` and `--workers` for `film.json` with exit code 2 instead of ignoring them, says which file it renders when a project has both, and its help names the engine each option belongs to.
- `reels webhook serve` answers `408` and closes the connection when a whole request does not arrive within 5 seconds, instead of waiting without an end. A sender that breaks off no longer causes a Python traceback, and the answers `400` and `413` also reach a sender that is still sending.
- Render and doctor recognize the source root when opened through a Windows junction (#156).
- A render that fails or is stopped with Ctrl+C keeps the previous film and leaves no unfinished file in `out/`. `reels render` replaces the old film only when the new one is complete, and explains when it cannot replace a film that is write-protected or open in another program.
- `reels check` refuses a logo that leaves the frame at the bottom or has a `w` of zero or less, and names its size and place. It prints `[WARN]` with both scene numbers and the time when the texts of two scenes overlap.
- `reels loudness` and the check after `reels render` say when the file does not exist (exit code 2), when it has no sound track and when its sound track is silent (exit code 1), instead of printing raw ffmpeg text or `-inf LUFS`.
- `reels check` refuses an `audio_lufs` that ffmpeg cannot make, so it must be from -70 to -5. Before, the check passed and the render stopped with a raw ffmpeg error.
- `reels assets scan` keeps every field that you added to `manifest.json`, such as an author or a note. Before, it deleted them without a word.
- `reels check`, `reels render` and `reels cover` refuse a text film when a font does not have every character of the text, and list the missing characters with the scene and the font, instead of leaving empty boxes in the picture. `reels captions` and `reels check` warn about characters of the captions that the fonts of the film do not have.
- `reels render`, `reels frames` and `reels cover` say that Chromium is not installed and give the command for your system. Before, they ended with a traceback or a message without that command.
- `reels render`, `reels frames` and `reels cover` stop when a picture, font, script, style or data file of an animated film cannot be loaded, and name every missing file with its status, for example `cannot load missing.png (status 404)`. Before, the film was made without the file and no error was shown.
- Mono sound from `compose()` in `score.py` plays at the right speed on both channels. `write_wav`, `master` and `loudness` accept `(samples,)`, `(samples, 1)` and `(samples, 2)` and refuse other shapes, empty sound for a WAV file and NaN or infinite values with a clear message.
- Render and doctor quote the motion extra and only suggest an editable install from the kit's source root (#63).
- `reels assets scan` recognizes a renamed or moved file by its content, keeps its license, source, tags and id, and prints `moved: music/song.mp3 -> music/theme.mp3`. An entry that you filled in stays in the manifest with a `[WARN]` when its file is gone, and never disappears without a message.
- A wrong `--out` stops `reels render` and `reels frames` at once instead of after the whole render: `render` needs a name that ends with `.mp4` and `frames` one that ends with `.png`. A folder given as `--out` gets its own message, also in `reels cover`, which checks the name of its `--grid` picture too.
- An animated film renders from a folder with `#`, `%` or `?` in its name. Before, `reels check` passed and the render stopped after 30 seconds with "the film page did not start".
- `reels render`, `reels frames` and `reels cover` no longer wait for ever for an animated film whose `ready` never finishes. They stop after 30 s and list the requests that are still open, and a rejected `ready` gives its reason instead of a Python traceback. A page that does not load within 30 s because of a slow script or picture is explained in the same way.
- `reels check` refuses unknown fields and wrong types in `reel.json`, also inside `elements` and `lines`, and names the closest field for a typing error in every project file. `loudness_lufs` in `reel.json` is no longer required, because no command reads it: the loudness target of a film is `audio_lufs` in `motion.json` or `film.json`.
- `reels init` creates a project with a short sample film, so `reels render` works at once, and prints the next steps: render it, fill in `brief.md`, change the animation in `film/` and run `reels check`. `reels check` warns when a project has no film file or has both `motion.json` and `film.json`.
- `reels webhook serve` accepts each signed request once: the same signature again gets `409` and writes no event. A new event needs a new signature, so give it a new timestamp or something unique in `data`.
- Text in `film.json` with `fade_s: 0` is fully visible from the first frame of its scene, so the film and a cover saved at 0 s no longer start empty. When one scene ends and the next starts at the same second, that frame shows only the new scene.
- `reels check` and `reels render` refuse a text film with an empty `scenes` list, a text that is too small or too large, a text outside the frame, and a fade that is negative or longer than its scene. Each message names the scene, the field and the accepted range.
- A mistake in the `score` of an animated film gives a short message with the file, the line and the reason instead of a traceback, and `reels check` refuses a score that is not a Python file, such as an MP3.
- `delay()` refuses a delay shorter than one sample with a clear `ValueError` instead of a NumPy error, and a `sidechain()` hit before zero lowers the start of the music with the rest of its curve.
- The quick start on the project site installs everything an animated film needs, with the same commands as the README, and its button opens the repository.
- A skill request sent with the form on GitHub gets the label `area: skills` again.
- `reels skills` reads a `SKILL.md` saved with a byte order mark, quoted values and every `>` or `|` block. Before, it reported a missing header or a wrong name, or showed the `>` sign in the description.
- `reels assets scan` names every file outside the folders it reads, such as `loose.png` or `pictures/a.png`, in a `[WARN]` line that says where to move it. Before, it skipped them without a word.
- `split()` in `motion.js` keeps each character a person sees in one piece: emoji with skin tones, families and flags, and letters with combining accents such as Polish letters written in two parts.
- Ctrl+C during an animated render ends it within five seconds, removes the temporary files and records the reason `stopped by the user`. When one of the browsers fails, the others stop at once instead of finishing their part of the film. When ffmpeg fails in the middle of a render on Windows, its message is shown instead of `Invalid argument`.
- The webhook receiver accepts an event whose project name ends with half of an emoji, which happens when a sender cuts a long name. Before, it closed the connection without an answer and lost the event.
- An animated film renders when the temp folder path has an apostrophe, a space or letters such as ż.
- A damaged logo in a text film no longer makes the render wait for ever. `reels render` and `reels cover` stop with a short message. A GIF logo now works too.
- `reels webhook serve` refuses a port outside 0 to 65535 with a clear message instead of a traceback, and `--port 0` prints the real port the server listens on.

## [0.2.0] - 2026-12-23

The first published version. It includes 0.1.0, which was never released on its own.

### Added

#### Films
- `reels render`: renders a film to MP4 and measures its loudness afterwards.
- Text films from `data/film.json`, drawn with ffmpeg, with scenes, fades and a soundtrack.
- Animated films from `data/motion.json` with HTML, SVG and WebGL animation, motion blur and up to 60 fps.
- `composition` in `film.json`: renders a HyperFrames project (HTML and GSAP) with `reels render`, `reels cover` and previews. HyperFrames is optional and installed separately.
- `reels render --from 4 --to 8`: renders one part of a film with its sound to a separate preview file.
- `reels cover --at 2.5`: saves one sharp frame as a PNG or JPEG cover, and `--grid` shows how a 3:4 profile grid crops it.
- `reels frames`: a sheet of frames for review.
- `examples/`: a text film and an animated film with its own music, free to reuse, with a brief, settings, captions and licenses.

#### Frame rate, size and quality
- `reels render --fps --size --quality`: 24 to 60 fps, 720p, 1080p or 4K, and `draft`, `standard` or `master` quality.
- `reels recommend`: suggests fps and size from the content type, the platform and the footage, with reasons.
- `reels profiles`: lists all choices.
- Footage analysis that finds repeated frames in clips saved as 60 fps and warns about clips too small for a full-screen crop.
- A note before the render when a size breaks a platform limit, and a file size check after it.

#### Sound and captions
- `reelskit.sound`: music and effect synthesis, a limiter and mastering to −14 LUFS.
- `audio` in `film.json`: your own music or voice with a start, fades and volume, brought to the loudness target. `reels check` warns when it has no license entry.
- `reels loudness`: measures the loudness of a finished file.
- `reels captions <project> file.srt`: imports captions and finds overlaps, text without a time, captions past the end of the film and text that is too short on screen to read. `captions()` in `motion.js` shows them with highlighted words.

#### Projects and checks
- `reels init`: creates a project in `work/projects/` with the folders `assets/`, `data/`, `film/`, `out/` and `video/`, a working sample animation and options for the content and platform.
- `reels check`: checks the settings of a project and the 130 px margin.
- `y` and `height` for the elements in `reel.json`: `reels check` finds titles and captions that Instagram, TikTok or YouTube cover with their interface, and `reels frames --zones` shades those places.
- `reels doctor`: checks Python, ffmpeg, the motion packages, Chromium and write access, and prints the install command for each missing part.
- `reels ci`: runs the tests and checks the code, skills, projects, examples and assets. It also checks that git tracks nothing from the private `work/` folder.
- `reels assets scan` and `reels assets verify`: a manifest of shared assets with checksums, sources and licenses.

#### Agents and integrations
- 15 agent skills: `reel-brief`, `reel-captions`, `reel-ci-runner`, `reel-hook-pacing`, `reel-loudness`, `reel-motion-design`, `reel-promo-film`, `reel-publish-copy`, `reel-quality-review`, `reel-render-settings`, `reel-safe-margins`, `reel-sound-design`, `reel-store-assets`, `reel-storyboard` and `reel-transitions-typography`.
- `reels skills list` and `reels skills sync --agent claude-code`.
- `reels events`: a local event log without personal data.
- `reels webhook serve`: a local receiver with an HMAC-SHA256 signature and a 300 s time window.
- Tokens from `REELS_<NAME>_TOKEN`, redacted in messages.

#### Repository
- CI on Linux, Windows and macOS: formatting, types, unit tests with coverage and a check of the package.
- Live tests that render real films and check their picture, sound and loudness.
- Installer test that runs the README commands on clean Windows, macOS and Linux machines.
- Workflows for security checks, contribution rules, labels and an automatic retry when GitHub has no free machine.
- Pull request descriptions in four sections: type of change, what changed, verification, and risk and security impact.
- Releases with the packages, `zawstudioReelsKit.zip`, checksums and notes that list every change with its author and pull request. They stop when the tag, package version and changelog do not agree.
- Issue templates, architecture documentation in `docs/architecture/` and a project page in `site/`.
- The package ships type information (`py.typed`).

### Changed
- The project is named `zawstudioReelsKit`.
- Python 3.14 is required, also in CI and releases.
- The whole project is in English: command output, errors, documentation, skills, templates and the project page.
- The README is shorter: logo, features, installation for Windows, macOS and Linux, commands and contributing.
- The package uses a `src` layout and is split by domain: `cli`, `project`, `film`, `motion`, `sound`, `agents`, `integrations`. Import paths changed, except for `reelskit.sound`.
- Projects, assets and the event log share one private `work/` folder instead of separate folders. `--projects-root` chooses another place for projects.
- Skills moved from `skills/` to `.agents/skills/`, and `reel-promo-film` covers the whole process with the new engine.
- The default frame rate is the recommended one, 30 fps for most reels, instead of 60 fps. `fps` in `motion.json` still wins.
- `fps` and `resolution` in `reel.json` accept `auto`, and new projects start with it.
- Motion blur density no longer depends on the frame rate, and still frames render faster.
- Both engines share one set of encoder settings, with a keyframe every two seconds and 48 kHz audio.
- `reels ci` check names are `tests`, `compile`, `skills`, `projects`, `assets` and `privacy`. Failures are labelled `[FAIL]`.
- `hatchling` builds the package, so `*.egg-info` no longer appears in the root folder.

### Fixed
- Commands that draw an animated film start at once on macOS. Before, each one could wait about 35 seconds for a DNS answer.
- An animated film no longer stops when Chrome refuses one screenshot, and a page that fails during the film gives a readable message.
- Animated films are drawn at the chosen size. Before, 4K was enlarged from a 1080p picture, so text looked soft.
- `reels frames --at` refuses a moment outside the film instead of saving an empty frame.
- `reels skills sync` removes skills and files that no longer exist in `.agents/skills` and leaves your own skills alone.
- `reels webhook serve --host ::1` listens on the IPv6 loopback address.
- The webhook answers 401 to a signature with non-ASCII characters and 400 to a body that is not UTF-8, instead of closing the connection.
- A failed or stopped render writes `render_failed` with the engine, the time and a short reason. Finished renders also record their time.
- `reels events --last 0` is refused instead of printing the whole log.
- `reels render --workers` refuses zero and negative numbers before the render starts.
- Mastering silence returns silence, and sound shorter than 0.4 s can be measured. Both returned NaN before.
- `reels assets scan` gives every file its own id, also when names repeat.
- `reels check` also reads `data/film.json` and reports broken JSON, missing or unknown fields, wrong values and missing files.
- A wrong value type in `motion.json` gives a message with the field and the expected type instead of a traceback.
- Text films draw `%` and other special characters exactly as written.
- The macOS instructions install `ffmpeg-full`, because the plain Homebrew `ffmpeg` cannot draw text.
- A film page with a script error is reported at once instead of after 30 seconds.
- `reels ci` no longer stops with an error when git is not installed.
- `reels assets scan` reads the `fonts/` and `photos/` folders and keeps the licenses and sources you entered.
- `reels ci` passes on a fresh clone when the assets exist only locally.
- Events reject `ip` only as a whole word, so `clip` and `description` are allowed.
- The webhook returns 401 for a bad signature and 400 for a bad body or `Content-Length` header.
