# Film helpers

Ready parts of animated films. All of them come from `motion` (`/@reelskit/motion.js`), calculate their picture from the film time alone, so any frame can be drawn by itself, and need no extra package.

## Devices

```js
import { device } from 'motion';

const phone = device(root, { type: 'phone', screen: 'app.png', width: 480, scroll: [[1, 0], [3, 1]], tap: [{ at: 3.5, x: 0.5, y: 0.8 }] });
const scene = { root, from: 0, to: 4, update: phone };
```

`type` is `phone`, `tablet`, `laptop` or `browser`, whose address bar shows `url`. The frames are drawn in SVG and CSS for this project, carry no brand marks, have the [license of the project](../../LICENSE) and stay sharp at every size. `screen` is the path of a picture or a video, relative to the page, or an element of your own. `scroll` moves a long screen at the given seconds, from `0` (top) to `1` (end), and `tap` marks a touch at a share of the width and the height. `phone.node` is the element of the frame, for its place in your layout.

## Ready blocks

`reels blocks list` shows ten tested scenes with their settings and preview pictures: `title`, `list`, `quote`, `before-after`, `price`, `counter`, `app-screen`, `review`, `steps` and `ending`. `reels blocks add <name> <project>` copies the source into `film/blocks/` of the project, so you can change everything and an update of the kit never changes a finished film.

```js
import { titleBlock } from './blocks/title.js';

const scenes = [titleBlock(stage, { at: 0, duration: 3, heading: 'Sample heading' })];
```

A block takes its colors from the variables `--brand-background`, `--brand-accent` and `--brand-font` of the [brand theme](09-store-assets.md#brand-theme). A copy that you changed stays as it is, and `--replace` overwrites it. `base.js` is shared by the blocks of a project.

## Particles

```js
import { particles } from 'motion';

const confetti = particles(root, { preset: 'confetti', at: 0.5, count: 500 });
```

`preset` is `confetti`, `sparks`, `dust` or `snow`, and `count`, `at`, `seed`, `shape` (`rect`, `circle` or `line`), `gravity`, `from` (the start point as shares of the frame) and `colors` change it. Call the returned function in `update`. Every position follows from the time, and all particles are drawn on one canvas. The canvas lies behind the content of its box, so text stays readable, and `front: true` puts it on top. Without `colors`, confetti and sparks take the colors of the brand theme.

At 1080 × 1920, 500 particles changed the time of a sample by less than 6 % (see [render cost](#render-cost)).

## Charts from CSV

```text
# source: Sample sales report 2026
label,value
Q1,1200.5
Q2,1509.8
```

```js
import { chart } from 'motion';

const sales = chart(root, 'data/sales.csv', { type: 'bar', highlight: 'Q2', at: 0.5 });
```

`type` is `bar`, `line`, `ring` or `counter`. The path is relative to the page. The first line that is not a comment is the header, values use a dot and keep their number of decimal places, and every chart ends on the exact values of the file. `# source:` is shown in small text under the chart, and a file without it gives a `[WARN]`. Numbers follow `lang` of the option or of `<html>`: `1 509,8` for `pl`, `1,509.8` for `en`.

## Surfaces

```js
import { glow, meshGradient, surface } from 'motion';

const background = meshGradient(root, ['#10123a', '#2a1650', '#0b2b3c'], { seed: 3 });
surface(card, 'glass');
glow(title, '#2fb8ff');
```

`meshGradient` returns a function for `update`. It adds a little fixed noise, which keeps dark gradients free of color bands after H.264 encoding. `surface(node, 'glass', { tint })` blurs what is behind the box, and `glow(node, color, { radius, strength })` lights a text, a box or an SVG shape. Without colors they take those of the brand theme. `cheap: true` draws `surface` without blur and `meshGradient` without noise, for drafts.

## Film looks

```js
import { look } from 'motion';

const finish = look(stage, { grain: 0.15, leak: 'warm', vignette: 0.2, halation: 0.1 });
```

Each of the four effects is optional. `leak` is `warm` or `cool`. The noise comes from `seed` and the frame number, so two renders are identical. Call the returned function in `update` or in `always` of `createFilm`. Captions, name plates, elements with the class `logo` and elements with `data-above-look` stay above the effects. Put them in a box that does not move or fade, or straight in the stage: otherwise the film stops with an error, and `cover: true` accepts that the effects cover them.

Grain costs a lot of bitrate. A 4 second dark gradient at 1080 × 1920, 30 fps and standard quality:

| Picture | File size |
|---|---|
| without noise (`cheap: true`) | 2.4 MB |
| mesh gradient with its fixed noise | 3.7 MB |
| with `grain: 0.15` | 14.4 MB |

Check the size limit of the platform before a long film with grain.

## SVG paths

```js
import { along, draw, morph, svgFile } from 'motion';

const logo = svgFile(root, 'logo.svg');
const update = (t) => {
  if (!logo.node.firstChild) return;
  draw(logo.find('outline'), t);
  morph(logo.find('play'), logo.find('pause'), t - 1);
  along(logo.find('line'), logo.find('dot'), t - 2);
};
```

`draw(node, p, { start, end })` draws the stroke of a shape, or of all shapes inside a node. `morph(from, to, p)` takes path elements or the texts of their `d`, and returns the exact shapes at `0` and `1`. Both shapes need the same number of parts, so holes stay holes. `along(path, node, p, { rotate })` moves an element along a path. `svgFile` loads a file of the project without its scripts, and `find(id)` returns one of its elements. See the [logo example](../../examples/logo-draw/).

## Photos in motion

```js
import { photo } from 'motion';

const move = photo(root, 'portrait.jpg', { move: 'push', focus: [0.5, 0.35], depth: 'portrait-depth.png', duration: 4 });
```

`move` is `push`, `pull`, `left`, `right`, `up` or `down`, `zoom` goes from 1 to 3 (default 1.15) and `focus` is a point of the picture that stays in the frame during the whole move. The optional `depth` picture is gray, where white is near and moves more. `seed` changes the small natural drift. The picture is drawn with WebGL between its pixels, so slow moves have no steps. A `[WARN]` names a picture that is too small and would look soft.

## Render cost

Time of one sample at 1080 × 1920 on a desktop computer, with one worker. A frame with motion blur takes several samples. Compare the values with each other, another computer gives other numbers.

| Film | ms per sample |
|---|---|
| background and one text | 38 |
| 500 confetti or 500 snow particles | 38 to 40 |
| mesh gradient, `cheap: true` | 41 |
| mesh gradient | 51 |
| glass over a cheap mesh gradient, `cheap: true` or not | 38 to 40 |
| glow | 39 |
| grain | 68 |
| light leak, vignette or halation | 35 to 38 |

## Shooting plan

A scene of `data/storyboard.json` names what it needs:

```json
{ "scenes": [{ "title": "hook", "duration_s": 3, "needs": ["product close-up", "logo"] }] }
```

`reels shots <project>` compares the needs with the `tags` in `manifest.json` of `work/assets` and of `assets/` in the project, without a network. A need is `found` when one file has all its words, a `possible` match when one file shares a word, and `missing` otherwise. The missing ones go to `out/shooting-plan.md` (`--out` names another file), one line for each shot with its length and format.

## Templates

`reels templates` lists `product-launch`, `tutorial`, `quote`, `list`, `before-after` and `event`. `reels init <name> --template quote` creates a project with a brief, `data/storyboard.json`, scenes made of [ready blocks](#ready-blocks) and their sound effects, which renders at once. Every text starts with `Sample`: replace them all before you publish.

A folder of your own works too: `reels init client --template path/to/studio-template`. It needs `film/index.html` and `data/motion.json`, and its `film/`, `data/`, `assets/` and `brief.md` are copied. The name of the new project replaces `slug`.

## Right-to-left and joined scripts

```js
import { reveal, split } from 'motion';

const words = split(title, { lang: 'ar' });
const update = (t) => reveal(words, t, { at: 0.2, stagger: 0.1, rotate: 6 });
```

`split(node, { by, lang })` cuts a text into what a person sees as one character (`by: 'grapheme'`) or into words (`by: 'word'`). Without `by`, a text with
Arabic, Hebrew, Indic, Thai or another script that joins its letters or runs from right to left is split into words, because single letters in their own boxes
lose their joined shape and order. A text whose first letter runs from right to left gets `dir="rtl"`, so the first word starts on the right,
`reveal()` mirrors its `rotate` and captions fill in karaoke from the right. `lang` picks the letter forms of a language.

Tested scripts, each with one sample line in Chromium and system fonts, by `tests/live_motion_kit.py`:

| Script | Sample | Direction | Split layout equals a normal web page | `reveal()` and karaoke captions |
|---|---|---|---|---|
| Arabic | Arabic | right to left | yes | yes |
| Hebrew | Hebrew | right to left | yes | yes |
| Devanagari | Hindi | left to right | yes | yes |
| Latin | English | left to right | not compared, it is split by character | yes |

"Split layout equals a normal web page" is checked by the test: after `split()` by word, the place and width of every
word differ by at most 2 px from the same line without it. The lines were also compared once as pictures: Chromium on
Windows 11, 56 px text, a 1000 x 120 px screenshot of the line without and with `split()`, compared with the `psnr`
filter of FFmpeg. It gave 45.5 dB for Arabic, 45.4 dB for Hebrew and 38.5 dB for Hindi, and the two pictures of each
line looked the same when viewed side by side. This was not judged by a native reader.

A word of Latin letters or digits inside a right-to-left caption fills from the left. Other scripts are not tested. Latin and Cyrillic are split by character
as before.
`reels check` names letters that the fonts of a page do not have. Use an animated film for these scripts: the text films of `film.json` estimate the width
of a line from the number of characters.

## Movement from the sound

```js
import { film } from 'motion';

const update = (t) => {
  const { bass, level, hit } = film.audio(t);
  bar.style.transform = `scaleY(${0.05 + bass})`;
};
```

Before the frames are drawn, `reels render` measures the finished sound of the film once, for every frame: `level`, `bass` (20 to 250 Hz), `mid` (250 to 4000 Hz),
`high` (above 4000 Hz) and `hit`, which is 1 where the level jumps and then fades. Every value is from 0 to 1, where 1 is the loudest moment of that range in this
film. Values rise at once and fall over about 0.15 s, so small elements do not shake. They are saved as `audio-data.json` next to the film, two renders get the
same values, and a film without sound gets zeros. `reels frames` and other still pictures measure the sound only when the page asks for it.
See the [audio bars example](../../examples/audio-bars/).

## Camera

`camera(parent, { keys, layers, shake, seed })` moves the layers of a scene as one camera would see them. It returns a function that takes the time, so motion blur works with it.

```js
const move = camera(scene.root, { keys: pushIn({ duration: 4 }), layers: [{ node: sky, depth: 0.3 }, { node: front, depth: 1 }] });
scene.update = (_, t) => move(t);
```

- `keys` is a list of `[seconds, { x, y, zoom, turn }, ease]`. `x` and `y` are px, `turn` is degrees, `zoom` 1 changes nothing.
- `depth` says how much a layer moves: 0 stays still, 1 follows the camera in full, a nearer layer can take more than 1.
- `shake` is a small hand movement in px. `seed` picks another one.
- `pushIn`, `pullBack`, `whipPan` and `orbit` make ready keys. They take `at`, `duration` and the size of the move.
- The first layer is enlarged by a constant amount, so its borders never show. Set `cover: true` on another layer that fills the frame, or `cover: false` on the first one.
- Keep captions, the logo and other fixed text outside the layers, inside the safe area. The camera refuses a layer that holds `.caption`, `.logo` or `[data-fixed]`.

## Kinetic type

Six presets animate a line of text with a variable font. The font is a `.ttf` or `.otf` file of the project. `variableFont(file)` loads it and reads its axes, and a preset that needs a missing axis stops the film with the list of the axes the font has.

```js
const flex = variableFont('assets/RobotoFlex.ttf');
const title = slam(node, flex, { at: 0.4, width: 800 });
scene.update = (_, t) => title(t);
```

| Preset | What it does | Needs |
|---|---|---|
| `weightWave(node, font, { at, period, spread })` | the weight runs through the letters | `wght` |
| `stretch(node, font, { at, duration, from, to })` | the line grows from narrow to wide | `wdth` |
| `slam(node, font, { at, from, slant })` | the line lands large and heavy, then settles | `wght`, and `slnt` with `slant: true` |
| `rollingLines(node, font, { at, hold, duration })` | lines enter, turn once and leave | nothing |
| `maskUp(node, font, { at, stagger, duration })` | lines rise out of a mask | nothing |
| `wordSwap(node, font, words, { at, hold, duration })` | one word replaces another in place | nothing |

- Each preset returns a function that takes the time. Put each line of `rollingLines` and `maskUp` on its own row of the element text.
- `width` sizes the text to that many px in its widest state, so it stays in the safe area during the whole animation.
- `fit()` and `shrinkToFit()` measure the widest state of a node that a preset has prepared.
- Text in a joined script is split by word, so `weightWave` then moves whole words.

![The six presets at three moments, with Roboto Flex](../assets/kinetic.png)

## GSAP and anime.js

A timeline of another library runs on the clock, so a film cannot play it. `fromTimeline(timeline, { at })` pauses it and returns a function that moves it to the time of the film.

```js
const timeline = gsap.timeline({ paused: true });
timeline.from(letters, { yPercent: 120, stagger: 0.05 });
scene.update = fromTimeline(timeline);
```

- It takes a GSAP timeline and an anime.js timeline with the default time unit, milliseconds (checked with GSAP 3.15.1 and anime.js 5.1.0).
- Put every tween into the timeline. A tween outside it runs on its own clock and gives wrong frames.
- The kit does not contain either library. Copy its files to `film/vendor/` of the project. `reels lint` does not read `vendor` folders.
- anime.js has the [MIT license](https://github.com/juliangarnier/anime/blob/master/LICENSE.md). GSAP has its own [standard license](https://gsap.com/community/standard-license/), free of charge but not open source.
- See [gsap-film](../../examples/gsap-film/brief.md), with split text, and [anime-film](../../examples/anime-film/brief.md).

## Rive

`rive(parent, file, options)` draws a `.riv` file on a canvas that fills `parent`. It returns a function that takes the time, so the same time always gives the same frame.

```js
const stars = rive(box, 'assets/rating.riv', {
  inputs: [[1.2, 'rating', 3], [2.6, 'rating', 5]],
});
createFilm({ duration: 4, always: [stars] });
```

| Option | Meaning |
|---|---|
| `artboard` | the name of the artboard, or the default one |
| `stateMachine`, `animation` | what plays. Give one of them. Without them the first state machine plays, or the first animation |
| `inputs` | changes of state machine inputs as `[second of the film, name, value]`. A number input takes a number. A boolean or trigger input takes `true` or `false` |
| `at`, `speed` | when the file starts, and how fast it plays |

- The player advances in fixed steps of 1/120 s from the start. A step back starts it again. So every worker of the render gets the same states.
- Each worker plays the file from the start up to its own part, so a long film with a complex file takes longer to begin each part.
- The states are the same in every render, but the pixels can be a little different. With a test file, some edges changed between two renders, also with one worker, so `reels verify` failed on it.
- The kit does not contain the Rive runtime (MIT). Copy `canvas_advanced_single.mjs` from the npm package `@rive-app/canvas-advanced-single` (checked with 2.61.0) to `film/vendor/rive/` of the project.
- Use only a `.riv` file that you have the right to use.

## 3D models

`scene3d(parent, options)` draws a glTF model on a canvas that fills `parent`, with three.js. It returns a function that takes the time and draws only then.

```js
const turn = scene3d(stand, { model: 'bottle.glb', move: 'orbit', at: 0.5, duration: 3 });
createFilm({ duration: 5, always: [turn] });
```

| Option | Meaning |
|---|---|
| `model` | the path of a `.glb` or `.gltf` file. A `.glb` file holds everything in one file, so prefer it |
| `move` | `turntable` turns the model at one speed, `push-in` comes closer, `orbit` goes around it and stops at the front |
| `at`, `duration` | when the move starts and how long it takes, in seconds |
| `turns` | the number of turns of `turntable` |
| `angle` | the first angle in degrees. For `push-in` it is the angle that stays |
| `camera` | `{ fov: 28, elevation: 12, margin: 1.15 }`. The distance comes from the size of the model |
| `light` | `{ intensity: 1, azimuth: -35, elevation: 45, color: '#ffffff' }` of the main light |
| `samples` | from 1 to 4, by default 2. The picture is drawn this many times larger in each direction, for clean edges |

- The model stays in the canvas in every frame of the move. Leave the canvas inside the safe area.
- Animations inside the file do not play. There are no shadows and no surroundings to mirror, so a mirror-like metal looks dark. Compressed models (Draco, KTX2) do not load.
- The kit does not contain three.js (MIT). Copy `build/` and `examples/jsm/` of the npm package `three` (checked with 0.188.0) to `film/vendor/three/`, and add `"three": "./vendor/three/build/three.module.js"` to the import map of the page.
- Two renders on one computer give the same frames. Another graphics card can give slightly other pixels.
- Without a graphics card, the browser draws in software (SwiftShader). It works, but it is much slower: the 6 second example took about 3 minutes instead of less than one on one test computer. Set `samples: 1` for drafts.
- Add a model to your assets with `reels assets add` and its license. Use only a model that you have the right to use.

See [three-film](../../examples/three-film/brief.md).

## Shader transitions

`transition(parent, from, to, { type, at, duration, curve })` mixes two pictures with WebGL on a canvas that fills `parent`. It returns a function that takes the time.

```js
const change = transition(box, 'before.jpg', 'after.jpg', { type: 'liquid', at: 2, duration: 0.6 });
createFilm({ duration: 5, always: [change] });
```

| `type` | What the viewer sees |
|---|---|
| `zoom-blur` | the picture rushes forward into the next one |
| `liquid` | the next one flows in through soft drops |
| `glitch` | rows tear apart with split colours |
| `light-leak` | a warm light crosses the picture and covers the change |
| `whip-up` | a fast move upwards |
| `swirl` | the middle twists and opens as the next one |
| `ripple` | a wave spreads from the middle |
| `pixelate` | large blocks, then sharp again |
| `burn` | the picture burns away along an orange edge |
| `slices` | six columns slide up and down in turn |

- A side is the path of a picture or a canvas, for example one that the page draws itself. A picture covers the whole frame. A canvas is read again at each frame, so draw it before the transition. A WebGL canvas needs `preserveDrawingBuffer`.
- A scene made of HTML elements cannot be a side, because WebGL cannot read it. A playing video clip cannot be a side either. For these use a cut, a move or a mask.
- Before `at` the canvas shows `from`, after the end it shows `to`. In the `update` of a scene, the time starts at 0 with the scene.
- `curve` changes the speed, by default `ease.inOut`. `transitionTypes` lists the names.
- A browser keeps only about 16 WebGL canvases, so use `always` with a few transitions and not a new one for each of many cuts.
- `glitch`, `light-leak` and `burn` change brightness quickly. Run `reels flashing` on a film that uses them often.
- The ten shaders were written for this kit by ZAWStudio and have the MIT license of the project. None is taken from another collection.

The first, middle and last moments of each type, between two test pictures:

![Ten transitions at five moments](../assets/transitions.jpg)
