import { address } from './clip.js';
import { waitFor } from './loading.js';
import { clamp, ease, el, fit, lerp, spring, split, tween } from './motion.js';

const SFNT = [0x00010000, 0x4f54544f, 0x74727565];
const STYLE = `<style class="kinetic-look">
:where(.kinetic-mask) { display: block; overflow: hidden; padding: 0.12em 0; margin: -0.12em 0 }
:where(.kinetic-line) { display: block; white-space: pre }
:where(.kinetic-swap) { display: inline-grid; justify-items: center }
:where(.kinetic-swap > *) { grid-area: 1 / 1; white-space: pre }
</style>`;

export function fontAxes(bytes) {
  const data = new DataView(bytes);
  if (bytes.byteLength < 12 || !SFNT.includes(data.getUint32(0))) {
    throw new Error('the file must be a TrueType or OpenType font (.ttf or .otf)');
  }
  const tag = (at) => String.fromCharCode(...new Uint8Array(bytes, at, 4));
  for (let i = 0; i < data.getUint16(4); i += 1) {
    const record = 12 + i * 16;
    if (tag(record) !== 'fvar') continue;
    const table = data.getUint32(record + 8);
    const first = table + data.getUint16(table + 4);
    const size = data.getUint16(table + 10);
    return Object.fromEntries(
      Array.from({ length: data.getUint16(table + 8) }, (_, n) => {
        const at = first + n * size;
        const [min, start, max] = [4, 8, 12].map((offset) => data.getInt32(at + offset) / 65536);
        return [tag(at), { min, start, max }];
      }),
    );
  }
  return {};
}

export function variableFont(file) {
  const family = `kinetic-${file.replace(/[^\p{L}\p{N}]+/gu, '-')}`;
  const font = { file, family, axes: null };
  font.ready = (async () => {
    const answer = await fetch(address(file));
    if (!answer.ok) throw new Error(`variableFont("${file}"): cannot load the file (status ${answer.status})`);
    const bytes = await answer.arrayBuffer();
    font.axes = fontAxes(bytes);
    const stretch = font.axes.wdth ? `${font.axes.wdth.min}% ${font.axes.wdth.max}%` : 'normal';
    const weight = font.axes.wght ? `${font.axes.wght.min} ${font.axes.wght.max}` : 'normal';
    document.fonts.add(await new FontFace(family, bytes, { stretch, weight }).load());
  })();
  waitFor(font.ready);
  return font;
}

function need(preset, font, axis) {
  const found = font.axes[axis];
  if (found) return found;
  const present = Object.keys(font.axes).join(', ') || 'none';
  throw new Error(`${preset}(): ${font.file} has no '${axis}' axis, its axes are: ${present}`);
}

const settings = (values) => Object.entries(values).map(([axis, value]) => `'${axis}' ${value}`).join(', ');

function prepare(node, font, width, needed, widest) {
  if (!document.querySelector('style.kinetic-look')) document.head.insertAdjacentHTML('afterbegin', STYLE);
  node.style.fontFamily = `'${font.family}'`;
  node.style.display = 'inline-block';
  node.style.whiteSpace = 'nowrap';
  waitFor(
    font.ready.then(async () => {
      const axes = Object.fromEntries(needed.map(([preset, axis]) => [axis, need(preset, font, axis)]));
      const values = widest(axes);
      if (Object.keys(values).length) node.dataset.widest = settings(values);
      await document.fonts.load(`100px '${font.family}'`, node.textContent);
      if (width) fit(node, width);
    }),
  );
}

const range = (font, axis) => font.axes?.[axis] ?? { min: 0, max: 0, start: 0 };
const wide = (axes) => Object.fromEntries(Object.entries(axes).map(([name, { max }]) => [name, max]));

export function weightWave(node, font, { at = 0, period = 1.2, spread = 0.12, width } = {}) {
  const letters = split(node);
  prepare(node, font, width, [['weightWave', 'wght']], wide);
  return (t) => {
    const { min, max } = range(font, 'wght');
    letters.forEach((letter, i) => {
      const phase = clamp((t - at - i * spread) / period, 0, Infinity);
      const share = (1 - Math.cos(2 * Math.PI * phase)) / 2;
      letter.style.fontVariationSettings = settings({ wght: lerp(min, max, share) });
    });
  };
}

export function stretch(node, font, { at = 0, duration = 0.7, from, to, width } = {}) {
  prepare(node, font, width, [['stretch', 'wdth']], wide);
  return (t) => {
    const axis = range(font, 'wdth');
    const share = tween(t, at, duration);
    node.style.fontVariationSettings = settings({ wdth: lerp(from ?? axis.min, to ?? axis.max, share) });
  };
}

export function slam(node, font, { at = 0, from = 1.3, slant = false, width } = {}) {
  const needed = [['slam', 'wght'], ...(slant ? [['slam', 'slnt']] : [])];
  prepare(node, font, width && width / Math.max(from, 1), needed, (axes) => ({ ...wide(axes), ...(slant && { slnt: axes.slnt.min }) }));
  return (t) => {
    const weight = range(font, 'wght');
    const hit = tween(t, at, 0.18, ease.expoIn);
    const settle = spring(t, at + 0.18, 4, 12);
    const values = { wght: lerp(weight.min, weight.max, hit) };
    if (slant) values.slnt = lerp(range(font, 'slnt').min, 0, settle);
    node.style.fontVariationSettings = settings(values);
    node.style.transform = `scale(${lerp(from, 1, hit) - 0.06 * Math.sin(Math.PI * clamp(settle)) * (t > at + 0.18)})`;
    node.style.opacity = tween(t, at, 0.08, ease.linear);
  };
}

function masked(node, texts) {
  node.textContent = '';
  return texts.map((text) => {
    const line = el(el(node, 'span.kinetic-mask'), 'span.kinetic-line');
    line.textContent = text;
    return line;
  });
}

const linesOf = (node) => node.textContent.trim().split('\n').map((line) => line.trim());

export function maskUp(node, font, { at = 0, stagger = 0.15, duration = 0.6, width } = {}) {
  const lines = masked(node, linesOf(node));
  prepare(node, font, width, [], () => ({}));
  return (t) => {
    lines.forEach((line, i) => (line.style.transform = `translateY(${110 * (1 - tween(t, at + i * stagger, duration))}%)`));
  };
}

export function rollingLines(node, font, { at = 0, hold = 0.9, duration = 0.35, width } = {}) {
  const lines = masked(node, linesOf(node));
  prepare(node, font, width, [], () => ({}));
  return (t) => {
    lines.forEach((line, i) => {
      const enter = tween(t, at + i * duration, duration, ease.out);
      const roll = tween(t, at + hold + i * duration, duration, ease.inOut);
      const leave = tween(t, at + 2 * hold + i * duration, duration, ease.in);
      line.style.transform = `translateY(${110 * (1 - enter) - 220 * leave}%) rotateX(${360 * roll}deg)`;
    });
  };
}

export function wordSwap(node, font, words, { at = 0, hold = 0.8, duration = 0.3, width } = {}) {
  if (!Array.isArray(words) || words.length < 2) throw new Error('wordSwap(): give a list of at least two words');
  node.textContent = '';
  const box = el(el(node, 'span.kinetic-mask'), 'span.kinetic-swap');
  const parts = words.map((word) => {
    const part = el(box, 'span');
    part.textContent = word;
    return part;
  });
  prepare(node, font, width, [], () => ({}));
  return (t) => {
    parts.forEach((part, i) => {
      const enter = tween(t, at + i * hold, duration, ease.inOut);
      const leave = i === parts.length - 1 ? 0 : tween(t, at + (i + 1) * hold, duration, ease.inOut);
      part.style.transform = `translateY(${110 * (1 - enter) - 110 * leave}%)`;
      part.style.visibility = enter > 0 && leave < 1 ? '' : 'hidden';
    });
  };
}
