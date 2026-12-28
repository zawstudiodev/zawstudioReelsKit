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
