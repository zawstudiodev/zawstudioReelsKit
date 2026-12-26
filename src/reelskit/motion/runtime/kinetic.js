import { axisRange } from './font-axes.js';
import { waitFor } from './loading.js';
import { clamp, ease, el, fit, lerp, tween } from './motion.js';

const STYLE = `<style>
:where(.kinetic) { white-space: nowrap; font-synthesis: none; text-rendering: geometricPrecision }
:where(.kinetic-word, .kinetic-letter) { display: inline-block }
:where(.kinetic-line) { display: block }
:where(.kinetic-swap) { display: inline-grid; justify-items: start; grid-template-columns: max-content }
:where(.kinetic-swap) > * { grid-area: 1 / 1 }
:where(.kinetic-mask) { clip-path: inset(-0.25em -100vw) }
</style>`;
const RISE = 150;
const DRUM = 0.6;
const HIT = 0.3;
const HIT_SIZE = 1.8;
const FIT_PASSES = 3;

const isNumber = Number.isFinite;
const RULES = {
  at: [isNumber, 'a number of seconds'],
  duration: [(value) => isNumber(value) && value > 0, 'a number of seconds above 0'],
  each: [(value) => isNumber(value) && value > 0, 'a number of seconds above 0'],
  stagger: [(value) => [value].flat().every(isNumber), 'a number of seconds or a list of them'],
  from: [isNumber, 'a number'],
  to: [isNumber, 'a number'],
  lean: [(value) => typeof value === 'boolean', 'true or false'],
};

const graphemes = new Intl.Segmenter(undefined, { granularity: 'grapheme' });
const texts = [];
const fitted = new Map();

function read(name, options, defaults) {
  const unknown = Object.keys(options).find((key) => !(key in defaults));
  if (unknown) throw new Error(`${name}(): unknown option ${unknown}, it takes ${Object.keys(defaults).join(', ')}`);
  for (const [key, value] of Object.entries(options)) {
    const [isRight, wanted] = RULES[key];
    if (!isRight(value)) throw new Error(`${name}(): ${key} must be ${wanted}, not ${value}`);
  }
  return { ...defaults, ...options };
}

function delaysOf(name, parts, stagger) {
  if (!parts.length) throw new Error(`${name}(): the element has no text`);
  if (!Array.isArray(stagger)) return parts.map((_, i) => i * stagger);
  if (stagger.length >= parts.length) return stagger;
  throw new Error(`${name}(): stagger must have a delay for each of the ${parts.length} parts, not ${stagger.length}`);
}

function textNodes(node) {
  const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
  const found = [];
  while (walker.nextNode()) found.push(walker.currentNode);
  return found;
}

function splitWord(parent, text) {
  const word = el(parent, 'span.kinetic-word');
  return Array.from(graphemes.segment(text), ({ segment }) => {
    const letter = el(word, 'span.kinetic-letter');
    letter.textContent = segment;
    return letter;
  });
}

function letters(node) {
  return textNodes(node).flatMap((text) => {
    const parts = document.createDocumentFragment();
    const found = text.data.split(/(\s+)/).flatMap((part) => {
      if (part.trim()) return splitWord(parts, part);
      parts.append(part);
      return [];
    });
    text.replaceWith(parts);
    return found;
  });
}

function lines(node) {
  const rows = [[]];
  for (const child of [...node.childNodes]) {
    if (child.nodeName === 'BR') rows.push([]);
    else rows.at(-1).push(child);
  }
  node.replaceChildren();
  return rows.map((row) => {
    const line = el(node, 'span.kinetic-line');
    line.append(...row);
    return line;
  });
}

function showWidest(states, node) {
  const widths = states.map((show) => {
    show();
    return node.offsetWidth;
  });
  states[widths.indexOf(Math.max(...widths))]();
}

export function fitWidest(node, width) {
  fitted.set(node, width);
  const inside = texts.filter((text) => text.ready && text.states.length && node.contains(text.node));
  if (inside.length) node.classList.add('kinetic');
  inside.forEach(({ states }) => showWidest(states, node));
  for (let pass = 0; inside.length && pass < FIT_PASSES; pass += 1) {
    node.style.fontSize = `${(parseFloat(node.style.fontSize) * width) / node.offsetWidth}px`;
  }
}

async function loadFont(node) {
  const { fontStyle, fontWeight, fontFamily } = getComputedStyle(node);
  try {
    await document.fonts.load(`${fontStyle} ${fontWeight} 100px ${fontFamily}`, node.textContent);
  } catch {
    throw new Error(`the font ${fontFamily} cannot be loaded, check its file`);
  }
}

async function prepare(text, name, { open, place }) {
  try {
    await document.fonts.ready;
    await open();
    await loadFont(text.node);
    place();
  } catch (error) {
    throw new Error(`${name}(): ${error.message}`);
  }
  text.ready = true;
  for (const [node, width] of fitted) if (node.contains(text.node)) fit(node, width);
}

function animate(name, node, { states = [], open = () => {}, place = () => {}, draw }) {
  if (!texts.length) document.head.insertAdjacentHTML('afterbegin', STYLE);
  node.classList.add('kinetic');
  const text = { node, states, ready: false };
  texts.push(text);
  waitFor(prepare(text, name, { open, place }));
  return (t) => {
    if (!text.ready) throw new Error(`${name}(): the font is not loaded yet. Create it before createFilm, which waits for it`);
    draw(t);
  };
}

function axisOf(node, tag) {
  const axis = {
    async open() {
      const { fontVariationSettings: others, fontWeight } = getComputedStyle(node);
      axis.others = others === 'normal' ? '' : `${others}, `;
      [axis.low, axis.high] = await axisRange(node, tag);
      axis.rest = clamp(parseFloat(fontWeight), axis.low, axis.high);
    },
    set(part, value) {
      part.style.fontVariationSettings = `${axis.others}"${tag}" ${value.toFixed(2)}`;
    },
  };
  return axis;
}

function ends({ low, high }, chosen) {
  for (const [key, value] of Object.entries(chosen)) {
    if (value < low || value > high) throw new Error(`${key} must be from ${low} to ${high} for this font, not ${value}`);
  }
  return chosen;
}

function growInside(parts, node) {
  const box = node.getBoundingClientRect();
  for (const part of parts) {
    const { left, width } = part.getBoundingClientRect();
    part.style.transformOrigin = `${100 * clamp((left - box.left) / (box.width - width || 1))}% 70%`;
  }
}

function axisPreset(name, tag, { timing, usual, place = () => {}, move }) {
  return (node, options = {}) => {
    const { at, duration, stagger, ...given } = read(name, options, { at: 0, ...timing, from: undefined, to: undefined });
    const parts = letters(node);
    const delays = delaysOf(name, parts, stagger);
    const axis = axisOf(node, tag);
    let values;
    const open = async () => {
      await axis.open();
      const { from, to } = usual(axis);
      values = ends(axis, { from: given.from ?? from, to: given.to ?? to });
    };
    const all = (key) => () => parts.forEach((part) => axis.set(part, values[key]));
    const draw = (t) =>
      parts.forEach((part, i) => {
        axis.set(part, lerp(values.from, values.to, move((t - at - delays[i]) / duration, part)));
      });
    return animate(name, node, { open, place: () => place(parts, node), states: [all('from'), all('to')], draw });
  };
}

function hit(p, letter) {
  const fall = clamp(p / HIT);
  letter.style.transform = `scale(${lerp(HIT_SIZE, 1, ease.in(fall))})`;
  letter.style.opacity = clamp(fall * 2);
  return ease.expoOut(clamp((p - HIT) / (1 - HIT)));
}

export const weightWave = axisPreset('weightWave', 'wght', {
  timing: { duration: 0.9, stagger: 0.06 },
  usual: ({ low, high, rest }) => ({ from: rest, to: high - rest >= rest - low ? high : low }),
  move: (p) => Math.sin(Math.PI * clamp(p)) ** 2,
});

export const stretch = axisPreset('stretch', 'wdth', {
  timing: { duration: 0.8, stagger: 0.03 },
  usual: ({ low, high }) => ({ from: low, to: high }),
  move: (p) => ease.expoOut(clamp(p)),
});

export const slam = axisPreset('slam', 'wght', {
  timing: { duration: 0.6, stagger: 0.04 },
  usual: ({ high, rest }) => ({ from: high, to: rest }),
  place: growInside,
  move: hit,
});

function leaning(node, lean) {
  if (!lean) return { open() {}, set() {} };
  const axis = axisOf(node, 'slnt');
  return { open: axis.open, set: (part, share) => axis.set(part, share * (-axis.low > axis.high ? axis.low : axis.high)) };
}

function entrance(name, { timing, split, move }) {
  return (node, options = {}) => {
    const { at, duration, stagger, lean } = read(name, options, { at: 0, ...timing, lean: false });
    const parts = split(node);
    const delays = delaysOf(name, parts, stagger);
    const slant = leaning(node, lean);
    const draw = (t) =>
      parts.forEach((part, i) => {
        const left = 1 - tween(t, at + delays[i], duration);
        part.style.visibility = left < 1 ? '' : 'hidden';
        slant.set(part, left);
        part.style.transform = move(left);
      });
    return animate(name, node, { open: slant.open, draw });
  };
}

function maskedLetters(node) {
  const parts = letters(node);
  for (const { parentElement } of parts) parentElement.classList.add('kinetic-mask');
  return parts;
}

export const maskUp = entrance('maskUp', {
  timing: { duration: 0.6, stagger: 0.03 },
  split: maskedLetters,
  move: (left) => `translateY(${RISE * left}%)`,
});

export const rollingLines = entrance('rollingLines', {
  timing: { duration: 0.7, stagger: 0.12 },
  split: lines,
  move: (left) => {
    const back = DRUM * (1 + Math.sin((Math.PI / 2) * left));
    return `perspective(8em) translateZ(${-back}em) rotateX(${-90 * left}deg) translateZ(${DRUM}em)`;
  },
});

export function wordSwap(node, words, options = {}) {
  const { at, each, duration, lean } = read('wordSwap', options, { at: 1, each: 1, duration: 0.5, lean: false });
  const isList = Array.isArray(words) && words.length > 1 && words.every((word) => typeof word === 'string' && word.trim());
  if (!isList) throw new Error('wordSwap(): the second value must be a list of two or more words');
  if (node.textContent.trim()) throw new Error('wordSwap(): the element must be empty, put its text into the list of words');
  const parts = words.map((word) => {
    const part = el(node, 'span');
    part.textContent = word;
    return part;
  });
  node.classList.add('kinetic-swap', 'kinetic-mask');
  const slant = leaning(node, lean);
  const wide = () => (node.style.width = '');
  const draw = (t) => {
    const shown = parts.map((_, i) => (i ? tween(t, at + (i - 1) * each, duration, ease.expoInOut) : 1));
    node.style.width = `${parts.reduce((width, part, i) => lerp(width, part.offsetWidth, shown[i]), 0)}px`;
    parts.forEach((part, i) => {
      const [enter, leave] = [shown[i], shown[i + 1] ?? 0];
      part.style.visibility = enter > 0 && leave < 1 ? '' : 'hidden';
      part.style.transform = `translateY(${RISE * (1 - enter - leave)}%)`;
      slant.set(part, 1 - enter + leave);
    });
  };
  return animate('wordSwap', node, { open: slant.open, states: [wide], draw });
}
