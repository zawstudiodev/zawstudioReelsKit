import { address, clip } from './clip.js';
import { waitFor } from './loading.js';
import { clamp, el, svg, track } from './motion.js';

const TAP_S = 0.5;
const VIDEO = /\.(avi|m4v|mkv|mov|mp4|webm)$/i;
const BODY = '#1c1d22';
const EDGE = '#8a8d96';
const rect = (x, y, width, height, rx, fill = BODY) => ['rect', { x, y, width, height, rx, fill }];
const dot = (cx, cy, r) => ['circle', { cx, cy, r, fill: EDGE }];
const SHAPES = {
  phone: {
    size: [400, 830],
    width: 480,
    screen: [16, 16, 368, 798, 40],
    body: [rect(1, 1, 398, 828, 56), rect(6, 6, 388, 818, 50, '#0b0c0f')],
    front: [rect(172, 28, 56, 14, 7, '#0b0c0f')],
  },
  tablet: {
    size: [760, 1000],
    width: 680,
    screen: [32, 32, 696, 936, 18],
    body: [rect(1, 1, 758, 998, 52), rect(8, 8, 744, 984, 46, '#0b0c0f')],
    front: [dot(380, 20, 6)],
  },
  laptop: {
    size: [1200, 700],
    width: 780,
    screen: [124, 24, 952, 612, 6],
    body: [
      rect(100, 0, 1000, 660, 28),
      ['path', { d: 'M0 660H1200V672Q1190 700 1150 700H50Q10 700 0 672Z', fill: EDGE }],
      rect(520, 660, 160, 14, 7),
    ],
    front: [dot(600, 12, 4)],
  },
  browser: {
    size: [1000, 720],
    width: 780,
    screen: [0, 80, 1000, 640, 0],
    body: [rect(0, 0, 1000, 720, 24, '#e6e7eb'), dot(34, 40, 9), dot(64, 40, 9), dot(94, 40, 9), rect(140, 18, 820, 44, 22, '#fff')],
    front: [],
  },
};
const STYLE = `<style class="device-look">
:where(.device) { position: relative; flex: none }
:where(.device > svg) { position: absolute; inset: 0; width: 100%; height: 100%; overflow: visible }
:where(.device > svg.front) { pointer-events: none }
:where(.device-screen) { position: absolute; overflow: hidden; background: #fff; color: #14120f }
:where(.device-content) { position: absolute; left: 0; top: 0; width: 100%; height: 100% }
:where(.device-content > img:not(.clip)) { display: block; width: 100%; min-height: 100%; object-fit: cover }
:where(.device-tap) {
  position: absolute; width: 18%; aspect-ratio: 1; border-radius: 50%; translate: -50% -50%;
  background: rgb(20 18 15 / 0.35); border: 3px solid #fff;
}
:where(.device-address) {
  position: absolute; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; color: #4a4d55;
}
</style>`;

const isPoint = (value) => Number.isFinite(value) && value >= 0 && value <= 1;

function mistake({ type, screen, width, url, scroll, tap }, unknown) {
  if (unknown.length) return `there is no option '${unknown[0]}', use type, screen, width, url, scroll, tap`;
  if (!Object.hasOwn(SHAPES, type)) return `type must be one of: ${Object.keys(SHAPES).join(', ')}`;
  if (!(screen instanceof Element) && (typeof screen !== 'string' || !screen)) {
    return 'screen must be the path of a picture or a video, or an element';
  }
  if (width !== undefined && !(width > 0)) return 'width must be a number of px above 0';
  if (typeof url !== 'string') return 'url must be a text';
  const keys = Array.isArray(scroll) && scroll.every((key) => Array.isArray(key) && Number.isFinite(key[0]) && isPoint(key[1]));
  if (!keys) return 'scroll must be a list of [second, place] keys, where place goes from 0 (top) to 1 (end)';
  const taps = Array.isArray(tap) && tap.every(({ at, x, y }) => Number.isFinite(at) && isPoint(x) && isPoint(y));
  return taps ? '' : 'tap must be a list of { at, x, y }, where x and y go from 0 to 1';
}

async function loaded(picture, file) {
  picture.src = address(file);
  try {
    await picture.decode();
  } catch {
    throw new Error(`device(): cannot load the picture ${file}`);
  }
}

function fill(content, screen) {
  if (screen instanceof Element) {
    content.append(screen);
    return null;
  }
  if (VIDEO.test(screen)) return clip(content, screen);
  const picture = el(content, 'img');
  picture.alt = '';
  waitFor(loaded(picture, screen));
  return null;
}

function drawing(node, name, shapes, [width, height]) {
  const layer = svg(node, 'svg', { viewBox: `0 0 ${width} ${height}`, class: name });
  for (const [tag, attributes] of shapes) svg(layer, tag, attributes);
}

function frame(parent, { type, width, url }) {
  const shape = SHAPES[type];
  const [across, down] = shape.size;
  const scale = (width ?? shape.width) / across;
  const node = el(parent, `div.device.${type}`);
  Object.assign(node.style, { width: `${across * scale}px`, height: `${down * scale}px` });
  drawing(node, 'back', shape.body, shape.size);
  const screen = el(node, 'div.device-screen');
  const [x, y, w, h, radius] = shape.screen;
  const corner = `${radius * scale}px`;
  Object.assign(screen.style, {
    left: `${x * scale}px`,
    top: `${y * scale}px`,
    width: `${w * scale}px`,
    height: `${h * scale}px`,
    borderRadius: type === 'browser' ? `0 0 ${24 * scale}px ${24 * scale}px` : corner,
  });
  drawing(node, 'front', shape.front, shape.size);
  if (type === 'browser') {
    const bar = el(node, 'div.device-address');
    bar.textContent = url;
    Object.assign(bar.style, {
      left: `${164 * scale}px`,
      top: `${24 * scale}px`,
      width: `${772 * scale}px`,
      font: `${24 * scale}px/${32 * scale}px system-ui, sans-serif`,
    });
  }
  return { node, screen };
}

export function device(parent, { type = 'phone', screen, width, url = '', scroll = [], tap = [], ...others } = {}) {
  const wrong = mistake({ type, screen, width, url, scroll, tap }, Object.keys(others));
  if (wrong) throw new Error(`device(): ${wrong}`);
  if (!document.querySelector('style.device-look')) document.head.insertAdjacentHTML('afterbegin', STYLE);
  const { node, screen: view } = frame(parent, { type, width, url });
  const content = el(view, 'div.device-content');
  const play = fill(content, screen);
  const taps = tap.map(({ at, x, y }) => {
    const mark = el(view, 'div.device-tap');
    Object.assign(mark.style, { left: `${100 * x}%`, top: `${100 * y}%` });
    return { at, mark };
  });
  const update = (t) => {
    play?.(t);
    if (scroll.length) {
      const hidden = Math.max(0, content.firstElementChild.scrollHeight - view.clientHeight);
      content.style.transform = `translateY(${-hidden * track(t, scroll)}px)`;
    }
    for (const { at, mark } of taps) {
      const passed = (t - at) / TAP_S;
      mark.style.display = passed >= 0 && passed < 1 ? '' : 'none';
      mark.style.opacity = 1 - clamp(passed);
      mark.style.scale = 0.5 + clamp(passed);
    }
  };
  return Object.assign(update, { node });
}
