import { positionNames } from './caption-places.js';
import { el, lerp, spring } from './motion.js';
import { textDirection } from './scripts.js';

const LETTER_S = 0.05;
const BLINK_S = 1;
const graphemes = new Intl.Segmenter(undefined, { granularity: 'grapheme' });

function sing({ word, from, to }, t) {
  const part = t >= to ? 1 : t <= from ? 0 : (t - from) / (to - from);
  word.style.setProperty('--sung', part);
}

function readByScript({ word }) {
  const text = word.textContent;
  word.dataset.text = text;
  if (/[\p{L}\p{N}]/u.test(text)) word.classList.add(textDirection(text) === 'rtl' ? 'backward' : 'forward');
}

function popUp({ word, from }, t) {
  word.style.visibility = t < from ? 'hidden' : '';
  word.style.transform = `scale(${lerp(0.7, 1, spring(t, from, 4, 14))})`;
}

function cutIntoLetters(item) {
  const text = item.word.textContent;
  item.letters = Array.from(graphemes.segment(text), ({ segment }) => segment);
  item.word.textContent = '';
  const cell = el(item.word, 'span');
  cell.style.cssText = 'display: inline-grid; text-align: start';
  const whole = el(cell, 'span');
  whole.textContent = text;
  whole.style.cssText = 'grid-area: 1 / 1; visibility: hidden';
  item.typed = el(cell, 'span.typed');
  item.typed.style.gridArea = '1 / 1';
}

function type({ from, to, letters, typed }, t) {
  const pace = Math.min(LETTER_S, (to - from) / letters.length);
  const count = t < from ? 0 : t >= to ? letters.length : Math.min(letters.length, Math.floor((t - from) / pace) + 1);
  typed.textContent = letters.slice(0, count).join('');
  const still = t - from - pace * (count - 1);
  typed.classList.toggle('caret', t >= from && t < to && still % BLINK_S < BLINK_S / 2);
}

export const captionStyles = {
  minimal: {},
  karaoke: { prepare: readByScript, draw: sing },
  pop: { draw: popUp },
  box: {},
  typewriter: { prepare: cutIntoLetters, draw: type },
};

const optionNames = ['style', 'accent', 'emoji', 'speakers', 'positions'];
const names = Object.keys(captionStyles);
const every = `:where(${names.map((name) => `.caption-${name}`).join(', ')})`;
const LOOK = `<style class="caption-look">
${every} {
  --caption-accent: var(--brand-accent, #ffd400);
  position: absolute; left: 150px; right: 150px; bottom: 36%; margin: 0; isolation: isolate;
  color: #fff; font-size: 64px; line-height: 1.35; text-align: center; text-wrap: balance; white-space: pre-line;
  -webkit-text-stroke: 0.16em #14120f; paint-order: stroke fill;
  text-shadow: 0.25em 0.25em transparent, -0.25em -0.25em transparent;
}
${every} :where(.word) { position: relative; display: inline-block; max-width: 100%; overflow-wrap: anywhere }
:where(.caption-minimal) {
  font-size: 56px; -webkit-text-stroke: 0.06em rgb(20 18 15 / 0.7); text-shadow: 0 0.04em 0.3em rgb(20 18 15 / 0.7);
}
:where(.caption-karaoke .word)::after {
  content: attr(data-text); position: absolute; inset: 0; color: var(--caption-accent);
  clip-path: inset(-1em calc((100% + 0.2em) * (1 - var(--sung, 0)) - 0.1em) -1em -0.1em);
}
:where(.caption-karaoke .word:dir(rtl), .caption-karaoke .word.backward)::after {
  clip-path: inset(-1em -0.1em -1em calc((100% + 0.2em) * (1 - var(--sung, 0)) - 0.1em));
}
:where(.caption-karaoke .word.forward)::after {
  clip-path: inset(-1em calc((100% + 0.2em) * (1 - var(--sung, 0)) - 0.1em) -1em -0.1em);
}
:where(.caption-minimal, .caption-karaoke, .caption-typewriter) :where(.word.key) { color: var(--caption-accent) }
:where(.caption-pop, .caption-box) :where(.word.key:not(.now)) { color: var(--caption-accent) }
:where(.caption-pop) { font-size: 80px; line-height: 1.25 }
:where(.caption-pop .now) { color: var(--caption-accent) }
:where(.caption-box .now) {
  color: oklch(from var(--caption-accent) clamp(0, (0.66 / l - 1) * infinity, 1) 0 0); -webkit-text-stroke: 0;
}
:where(.caption-box .now)::before {
  content: ''; position: absolute; inset: 0 -0.14em; z-index: -1; border-radius: 0.2em; background: var(--caption-accent);
}
:where(.caption.sound) { font-size: 48px; font-style: italic; letter-spacing: 0.02em }
:where(.caption-minimal.sound) { -webkit-text-stroke: 0.1em #14120f }
:where(.caption-typewriter .caret)::after {
  content: ''; position: absolute; width: 0.1em; height: 1em; margin: 0.17em 0 0 0.08em; background: var(--caption-accent);
}
</style>`;

const isPosition = (name) => positionNames.includes(name);

function mistake(options) {
  if (options === null || typeof options !== 'object') {
    return `the options must be an object such as { style: 'pop' }, not ${options}`;
  }
  const unknown = Object.keys(options).find((name) => !optionNames.includes(name));
  if (unknown !== undefined) return `there is no option '${unknown}', use ${optionNames.join(', ')}`;
  const { style, accent, emoji, positions } = options;
  if (positions !== undefined && !(Array.isArray(positions) && positions.length && positions.every(isPosition))) {
    return `positions must be a list from ${positionNames.join(', ')}, not ${JSON.stringify(positions)}`;
  }
  if (emoji !== undefined && typeof emoji !== 'string') return `emoji must be a folder with pictures, not ${emoji}`;
  if (style !== undefined && !names.includes(style)) return `there is no style '${style}', use ${names.join(', ')}`;
  if (accent === undefined || (typeof accent === 'string' && CSS.supports('color', accent))) return '';
  return `accent must be a color of CSS such as '#FF3B30', not ${accent}`;
}

export function checkOptions(options) {
  const wrong = mistake(options);
  if (wrong) throw new Error(`captions(): ${wrong}`);
}

export function styleCaptions(blocks, { style, accent }) {
  for (const { node } of accent ? blocks : []) node.style.setProperty('--caption-accent', accent);
  if (!style) return () => {};
  if (!document.querySelector('style.caption-look')) document.head.insertAdjacentHTML('afterbegin', LOOK);
  const { prepare, draw } = captionStyles[style];
  for (const { node, words, end } of blocks) {
    node.classList.add(`caption-${style}`);
    words.forEach((item, i) => (item.to = words[i + 1]?.from ?? end));
    if (prepare) words.forEach(prepare);
  }
  return ({ words }, t) => {
    for (const item of words) {
      item.word.classList.toggle('now', t >= item.from && t < item.to);
      draw?.(item, t);
    }
  };
}
