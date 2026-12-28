# Film helpers

Ready parts of animated films. All of them come from `motion` (`/@reelskit/motion.js`), calculate their picture from the film time alone, so any frame can be drawn by itself, and need no extra package.

## Devices

```js
import { device } from 'motion';

const phone = device(root, { type: 'phone', screen: 'app.png', width: 480, scroll: [[1, 0], [3, 1]], tap: [{ at: 3.5, x: 0.5, y: 0.8 }] });
const scene = { root, from: 0, to: 4, update: phone };
```

`type` is `phone`, `tablet`, `laptop` or `browser`, whose address bar shows `url`. The frames are drawn in SVG and CSS for this project, carry no brand marks, have the [license of the project](../../LICENSE) and stay sharp at every size. `screen` is the path of a picture or a video, relative to the page, or an element of your own. `scroll` moves a long screen at the given seconds, from `0` (top) to `1` (end), and `tap` marks a touch at a share of the width and the height. `phone.node` is the element of the frame, for its place in your layout.
