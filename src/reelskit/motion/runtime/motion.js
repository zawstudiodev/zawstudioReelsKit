import { followTime } from './animations.js';
import { filmTime, placeCaptions, placedCaptions } from './caption-places.js';
import { readMarks, spoken, unstarred, write } from './caption-marks.js';
import { checkOptions, styleCaptions } from './caption-styles.js';
import { film } from './film.js';
import { loaded } from './loading.js';
import { splitsByWord, textDirection } from './scripts.js';

export { camera, cameraView, coverScale, orbit, pullBack, pushIn, whipPan } from './camera.js';
export { captionStyles } from './caption-styles.js';
export { chart } from './chart.js';
export { code } from './code.js';
export { route } from './route.js';
export { countdown } from './countdown.js';
export * from './cues.js';
export * from './easing.js';
export * from './film.js';
export { fromTimeline } from './from-timeline.js';
export { fontAxes, maskUp, rollingLines, slam, stretch, variableFont, weightWave, wordSwap } from './kinetic.js';
export { scene3d } from './scene3d.js';
export { textDirection } from './scripts.js';
export * from './timeline.js';
export { routeMap } from './route-map.js';
export { transition, transitionTypes } from './transitions.js';

export const clamp = (v, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, v));
export const lerp = (a, b, p) => a + (b - a) * p;

export const ease = {
  linear: (p) => p,
  in: (p) => p ** 3,
  out: (p) => 1 - (1 - p) ** 3,
  inOut: (p) => (p < 0.5 ? 4 * p ** 3 : 1 - (-2 * p + 2) ** 3 / 2),
  expoIn: (p) => (p <= 0 ? 0 : 2 ** (10 * p - 10)),
  expoOut: (p) => (p >= 1 ? 1 : 1 - 2 ** (-10 * p)),
  expoInOut: (p) => (p <= 0 ? 0 : p >= 1 ? 1 : p < 0.5 ? 2 ** (20 * p - 10) / 2 : (2 - 2 ** (-20 * p + 10)) / 2),
  backOut: (p) => 1 + 2.7 * (p - 1) ** 3 + 1.7 * (p - 1) ** 2,
};

export const tween = (t, at, duration, curve = ease.expoOut) => curve(clamp((t - at) / duration));

export function track(t, keys) {
  if (t <= keys[0][0]) return keys[0][1];
  for (let i = 1; i < keys.length; i += 1) {
    const [end, value, curve = ease.inOut] = keys[i];
    const [start, previous] = keys[i - 1];
    if (t < end) return lerp(previous, value, curve((t - start) / (end - start)));
  }
  return keys.at(-1)[1];
}

export function spring(t, at, frequency = 2.4, damping = 7) {
  const x = t - at;
  return x <= 0 ? 0 : 1 - Math.exp(-damping * x) * Math.cos(2 * Math.PI * frequency * x);
}

export const pulse = (t, at, decay = 0.12) => (t < at ? 0 : Math.exp(-(t - at) / decay));

const hash = (n) => {
  const x = Math.sin(n * 127.1) * 43758.5453;
  return x - Math.floor(x);
};

export const random = (seed) => hash(seed + 0.37);

export function wobble(t, seed = 0) {
  const i = Math.floor(t);
  const f = t - i;
  return lerp(hash(i + seed * 57), hash(i + 1 + seed * 57), f * f * (3 - 2 * f)) * 2 - 1;
}

export function el(parent, selector, html = '') {
  const [tag, ...classes] = selector.split('.');
  const node = document.createElement(tag || 'div');
  node.className = classes.join(' ');
  node.innerHTML = html;
  parent.append(node);
  return node;
}

const SVG = 'http://www.w3.org/2000/svg';

export function svg(parent, tag, attributes = {}) {
  const node = document.createElementNS(SVG, tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  parent.append(node);
  return node;
}

const graphemes = new Intl.Segmenter(undefined, { granularity: 'grapheme' });

export function split(node, { by, lang } = {}) {
  const text = node.textContent;
  const unit = by ?? (splitsByWord(text) ? 'word' : 'grapheme');
  if (unit !== 'word' && unit !== 'grapheme') throw new Error(`split(): by must be 'word' or 'grapheme', not ${unit}`);
  if (textDirection(text) === 'rtl') node.dir = 'rtl';
  if (lang) node.lang = lang;
  node.textContent = '';
  const piece = (content) => {
    const mask = el(node, 'span.mask');
    const inner = el(mask, 'span.char');
    inner.textContent = content;
    return inner;
  };
  if (unit === 'grapheme') {
    return Array.from(graphemes.segment(text), ({ segment }) => piece(segment === ' ' ? '\u00a0' : segment));
  }
  const found = [];
  for (const part of text.split(/(\s+)/)) {
    if (part.trim()) found.push(piece(part));
    else if (part) node.append(part);
  }
  return found;
}

function atWidest(node) {
  const before = node.style.fontVariationSettings;
  if (node.dataset.widest) node.style.fontVariationSettings = node.dataset.widest;
  return () => (node.style.fontVariationSettings = before);
}

export function fit(node, width) {
  const restore = atWidest(node);
  node.style.fontSize = '100px';
  node.style.fontSize = `${(100 * width) / node.offsetWidth}px`;
  restore();
}

function shrink(node, min) {
  if (!node.clientWidth) throw new Error('shrinkToFit(): the element must be shown and have a width, use a block');
  if (!Number.isInteger(min) || min < 1) throw new Error(`shrinkToFit(): min must be a whole number of px, not ${min}`);
  const fits = () => node.scrollWidth <= node.clientWidth && node.scrollHeight <= node.clientHeight + 1;
  if (fits()) return;
  let size = Math.floor(Number.parseFloat(getComputedStyle(node).fontSize));
  do {
    size -= 1;
    if (size < min) {
      const text = node.textContent.trim().slice(0, 40);
      throw new Error(`shrinkToFit(): '${text}' does not fit at ${min} px, shorten it or make its box larger`);
    }
    node.style.fontSize = `${size}px`;
  } while (!fits());
}

export function shrinkToFit(node, { min = 40 } = {}) {
  const restore = atWidest(node);
  try {
    shrink(node, min);
  } finally {
    restore();
  }
}

export function pose(node, { x = 0, y = 0, z = 0, s = 1, sx = 1, sy = 1, rx = 0, ry = 0, rz = 0, skew = 0, o, blur }) {
  node.style.transform =
    `translate3d(${x}px,${y}px,${z}px) rotateX(${rx}deg) rotateY(${ry}deg) rotateZ(${rz}deg) ` +
    `skewX(${skew}deg) scale(${s * sx},${s * sy})`;
  if (o !== undefined) node.style.opacity = o;
  if (blur !== undefined) node.style.filter = blur > 0.05 ? `blur(${blur}px)` : 'none';
}

function letterDelays(count, stagger) {
  const isList = Array.isArray(stagger);
  const delays = Array.from({ length: count }, (_, i) => (isList ? stagger[i] : i * stagger));
  if (isList && stagger.length < count) {
    throw new Error(`stagger of reveal must have a delay for each of the ${count} letters, not ${stagger.length}`);
  }
  if (!delays.every(Number.isFinite)) throw new Error('stagger of reveal must be a number of seconds or a list of them');
  return delays;
}

export function reveal(chars, t, { at, stagger = 0.02, duration = 0.5, from = 110, rotate = 0, out, outTo = -110 }) {
  const delays = letterDelays(chars.length, stagger);
  chars.forEach((node, i) => {
    const enter = tween(t, at + delays[i], duration);
    const leave = out === undefined ? 0 : tween(t, out + delays[i] * 0.5, 0.25, ease.in);
    const turn = rotate * (1 - enter) * (node.matches(':dir(rtl)') ? -1 : 1);
    node.style.transform = `translateY(${from * (1 - enter) + outTo * leave}%) rotate(${turn}deg)`;
  });
}

function wordSpan(node, part, at, keys) {
  const word = el(node, 'span.word');
  word.textContent = part;
  if (keys.some(([from, to]) => at < to && at + part.length > from)) word.classList.add('key');
  return word;
}

function words(node, { start, end, text }, keys, folder) {
  const found = [];
  let at = start;
  let place = 0;
  for (const part of text.split(/(\s+)/)) {
    const said = spoken(part).trim();
    if (said) {
      const [before, ...after] = part.split(said);
      write(node, before, folder);
      found.push({ word: wordSpan(node, said, place + before.length, keys), from: at });
      write(node, after.join(said), folder);
    } else {
      write(node, part, folder);
    }
    place += part.length;
    at += ((end - start) * part.length) / text.length;
  }
  return found;
}

function timedWords(node, { text, words: timed }, keys, folder) {
  let place = 0;
  const found = [];
  for (const { text: marked, start } of timed) {
    const part = unstarred(marked, keys);
    if (!part) continue;
    const at = text.indexOf(part, place);
    write(node, text.slice(place, at), folder);
    place = at + part.length;
    found.push({ word: wordSpan(node, part, at, keys), from: start });
  }
  write(node, text.slice(place), folder);
  return found;
}

const SPEAKER_COLORS = ['#FFD400', '#4CC9F0', '#80ED99', '#FF8FAB'];

function speakerLooks(list, written = {}) {
  const names = [...new Set(list.map(({ speaker }) => speaker).filter(Boolean))];
  return new Map(names.map((name, i) => [name, { color: SPEAKER_COLORS[i % SPEAKER_COLORS.length], ...written[name] }]));
}

function markSpeaker(node, speaker, { color, side }) {
  node.classList.add(`speaker-${speaker.trim().toLowerCase().replace(/[^\p{L}\p{N}]+/gu, '-')}`);
  node.style.color = color;
  if (side) node.style.textAlign = side;
}

export function captions(parent, list, options = {}) {
  checkOptions(options);
  const folder = options.emoji ?? 'emoji';
  const voices = speakerLooks(list, options.speakers);
  const blocks = list.map((caption) => {
    const node = el(parent, 'p.caption');
    if (caption.speaker) markSpeaker(node, caption.speaker, voices.get(caption.speaker));
    const { text, keys } = readMarks(caption.text);
    if (textDirection(text) === 'rtl') node.dir = 'rtl';
    if (caption.kind === 'sound') {
      node.classList.add('sound');
      write(node, text, folder);
      return { ...caption, node, words: [] };
    }
    const read = caption.words?.length ? timedWords : words;
    return { ...caption, node, words: read(node, { ...caption, text }, keys, folder) };
  });
  const draw = styleCaptions(blocks, options);
  const place = options.positions && placedCaptions(blocks, options.positions);
  return (t) => {
    for (const block of blocks) {
      const shown = t >= block.start && t < block.end;
      block.node.style.display = shown ? '' : 'none';
      if (!shown) continue;
      for (const { word, from } of block.words) word.classList.toggle('spoken', t >= from);
      draw(block, t);
    }
    place?.();
  };
}

export { clip } from './clip.js';
export { compare } from './compare.js';
export { along, draw, morph, svgFile } from './draw.js';
export { look } from './look.js';
export { photo, photoView } from './photo.js';
export { glow, meshGradient, surface } from './surface.js';
export { layouts } from './layout.js';
export { device } from './device.js';
export { lottie } from './lottie.js';
export { namePlate } from './name-plate.js';
export { particles } from './particles.js';
export { progress } from './progress.js';
export { rive } from './rive.js';

export function createFilm({ duration, scenes, always, ready }) {
  const moveAnimations = followTime(scenes);
  window.film = {
    ...film,
    duration,
    ready: loaded(ready).then(() => placeCaptions((t) => window.film.seek(t), scenes, duration)),
    seek(t) {
      filmTime(t);
      const active = scenes.filter((scene) => t >= scene.from && t < scene.to);
      for (const scene of scenes) scene.root.style.display = active.includes(scene) ? 'block' : 'none';
      moveAnimations(t);
      for (const scene of active) scene.update(t - scene.from, t);
      always?.(t);
      moveAnimations(t);
    },
  };
}
