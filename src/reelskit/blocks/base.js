import { ease, el, pose, tween, wobble } from 'motion';
import style from './base.css' with { type: 'css' };

const TONES = ['light', 'dark', 'accent'];
const SHAPES = ['above', 'below'];
const SMALLEST = 0.36;
const LEAVE = 0.35;

function mistake(settings, known) {
  const unknown = Object.keys(settings).find((name) => !(name in known));
  if (unknown) return `has no setting "${unknown}", it has: ${Object.keys(known).join(', ')}`;
  const missing = Object.keys(known).find((name) => (settings[name] ?? known[name]) === null);
  if (missing) return `needs the setting "${missing}"`;
  if (!TONES.includes(settings.tone ?? TONES[0])) return `has the tones ${TONES.join(', ')}, not "${settings.tone}"`;
  return '';
}

export function read(name, settings, { length, ...own }) {
  const known = { from: 0, to: undefined, tone: TONES[0], ...own };
  const wrong = mistake(settings, known);
  if (wrong) throw new Error(`the block ${name} ${wrong}`);
  const { from = known.from, to = from + length } = settings;
  if (!(to > from)) throw new Error(`the block ${name} must end after its start, not from ${from} to ${to}`);
  return { ...known, ...settings, block: name, from, to };
}

export function open(stage, sheet, { block, tone }) {
  document.adoptedStyleSheets = [...new Set([...document.adoptedStyleSheets, style, sheet])];
  const root = el(stage, `section.block.block-${tone}.block-${block}`);
  const shapes = SHAPES.map((name) => el(root, `div.block-shape.block-${name}`));
  const content = el(el(root, 'div.block-area'), 'div.block-content');
  content.dir = 'auto';
  return { root, shapes, content };
}

export function write(parent, selector, text) {
  const node = el(parent, selector);
  node.textContent = text;
  return node;
}

export const writeAll = (parent, texts) =>
  texts.filter(([, text]) => text !== '').map(([selector, text]) => write(parent, selector, text));

export function words(node) {
  const parts = node.textContent.trim().split(/(\s+)/);
  node.textContent = '';
  return parts.flatMap((part, i) => {
    if (i % 2) node.append(' ');
    if (i % 2 || !part) return [];
    const word = el(el(node, 'span.block-word'), 'span');
    word.textContent = part;
    return [word];
  });
}

export function rise(node, t, at, { by = 50, duration = 0.6 } = {}) {
  const shown = tween(t, at, duration);
  pose(node, { y: by * (1 - shown), o: shown });
}

const sizeOf = (node) => parseFloat(getComputedStyle(node).fontSize);

function narrow(line, width) {
  const size = sizeOf(line) / sizeOf(line.parentElement);
  line.style.fontSize = `${size * Math.min(1, width / line.offsetWidth)}em`;
}

function shrink(content, size) {
  const { clientWidth: width, clientHeight: height } = content.parentElement;
  for (let part = 1; part >= SMALLEST; part -= 0.02) {
    content.style.fontSize = `${size * part}px`;
    if (content.offsetHeight <= height && content.scrollWidth <= width) return true;
  }
  return false;
}

function arrange(name, content) {
  const size = sizeOf(content);
  for (const line of content.querySelectorAll('.block-line')) narrow(line, content.clientWidth);
  if (shrink(content, size)) return;
  content.style.overflowWrap = 'anywhere';
  if (!shrink(content, size)) throw new Error(`the texts of the block ${name} are too long for the safe area`);
}

export function scene({ root, shapes, content }, { block, from, to }, update, { leaves = true } = {}) {
  const length = to - from;
  let ready = false;
  return {
    root,
    from,
    to,
    update(t) {
      if (!ready) arrange(block, content);
      ready = true;
      const gone = leaves ? tween(t, length - LEAVE, LEAVE, ease.in) : 0;
      const drift = (from + t) * 0.4;
      shapes.forEach((shape, i) => pose(shape, { x: wobble(drift, 2 * i + 1) * 40, y: wobble(drift, 2 * i + 2) * 40 }));
      pose(content, { y: -90 * gone, o: 1 - gone });
      update(t, length);
    },
  };
}
