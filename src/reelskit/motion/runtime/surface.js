import { brandColors } from './colors.js';
import { el, random } from './motion.js';
import { noiseImage } from './noise.js';

const PALETTE = ['#2f6fed', '#7a3cf0', '#ff5a5f'];
const SURFACES = ['glass'];
const SCALE = 6;
const DITHER = 0.045;
const STYLE = `<style class="surface-look">
:where(.surface-glass) {
  --tint: #fff;
  background: color-mix(in srgb, var(--tint) 16%, transparent);
  border: 2px solid color-mix(in srgb, #fff 35%, transparent);
  border-radius: 40px;
  box-shadow: 0 24px 64px rgb(0 0 0 / 0.25);
  backdrop-filter: blur(32px) saturate(1.5);
}
:where(.surface-glass.cheap) { backdrop-filter: none; background: color-mix(in srgb, var(--tint) 30%, transparent) }
:where(.mesh) { position: absolute; inset: 0; z-index: -1; overflow: hidden; pointer-events: none }
:where(.mesh > canvas) { display: block; width: 100%; height: 100% }
:where(.mesh > .dither) { position: absolute; inset: 0; opacity: ${DITHER} }
</style>`;

function addStyle() {
  if (!document.querySelector('style.surface-look')) document.head.insertAdjacentHTML('afterbegin', STYLE);
}

export function surface(node, kind = 'glass', { tint, cheap = false, ...others } = {}) {
  const unknown = Object.keys(others)[0];
  if (unknown) throw new Error(`surface(): there is no option '${unknown}', use tint, cheap`);
  if (!SURFACES.includes(kind)) throw new Error(`surface(): the second value must be one of: ${SURFACES.join(', ')}`);
  addStyle();
  node.classList.add(`surface-${kind}`);
  node.classList.toggle('cheap', cheap);
  if (tint) node.style.setProperty('--tint', tint);
  return node;
}

function paint(canvas, spots, t) {
  const across = Math.max(1, Math.round(canvas.offsetWidth / SCALE));
  const down = Math.max(1, Math.round(canvas.offsetHeight / SCALE));
  if (canvas.width !== across || canvas.height !== down) Object.assign(canvas, { width: across, height: down });
  const paper = canvas.getContext('2d');
  paper.fillStyle = spots[0].color;
  paper.fillRect(0, 0, across, down);
  for (const { color, x, y, turn, rate } of spots) {
    const centre = [(x + 0.22 * Math.sin(turn + t * rate)) * across, (y + 0.18 * Math.cos(turn * 1.7 + t * rate)) * down];
    const fade = paper.createRadialGradient(...centre, 0, ...centre, Math.max(across, down) * 0.65);
    fade.addColorStop(0, color);
    fade.addColorStop(1, `rgb(from ${color} r g b / 0)`);
    paper.fillStyle = fade;
    paper.fillRect(0, 0, across, down);
  }
}

export function meshGradient(parent, colors, { seed = 1, speed = 1, cheap = false, ...others } = {}) {
  const unknown = Object.keys(others)[0];
  if (unknown) throw new Error(`meshGradient(): there is no option '${unknown}', use seed, speed, cheap`);
  const list = colors ?? brandColors(PALETTE);
  if (!Array.isArray(list) || !list.length || !list.every((color) => CSS.supports('color', color))) {
    throw new Error('meshGradient(): colors must be a list of CSS colors');
  }
  if (!Number.isFinite(seed) || !Number.isFinite(speed)) throw new Error('meshGradient(): seed and speed must be numbers');
  addStyle();
  const node = el(parent, 'div.mesh');
  parent.style.isolation = 'isolate';
  const canvas = el(node, 'canvas');
  if (!cheap) el(node, 'div.dither').style.backgroundImage = noiseImage(seed);
  const spots = Array.from({ length: Math.max(4, list.length) }, (_, i) => ({
    color: list[i % list.length],
    x: random(seed * 31 + i),
    y: (i + random(seed * 47 + i)) / Math.max(4, list.length),
    turn: random(seed * 59 + i) * 2 * Math.PI,
    rate: speed * (0.25 + random(seed * 71 + i) * 0.45),
  }));
  return Object.assign((t) => paint(canvas, spots, t), { node });
}

export function glow(node, color, { radius = 48, strength = 1, ...others } = {}) {
  const unknown = Object.keys(others)[0];
  if (unknown) throw new Error(`glow(): there is no option '${unknown}', use radius, strength`);
  const chosen = color ?? brandColors(PALETTE)[0];
  if (!CSS.supports('color', chosen)) throw new Error(`glow(): '${chosen}' is not a CSS color`);
  if (!(radius > 0) || !(strength > 0 && strength <= 1)) {
    throw new Error('glow(): radius must be above 0 and strength above 0 and at most 1');
  }
  const soft = `rgb(from ${chosen} r g b / ${strength})`;
  const shadows = (inner) => [`0 0 ${inner}px ${soft}`, `0 0 ${radius}px ${soft}`].join(', ');
  if (node instanceof SVGElement) {
    node.style.filter = `drop-shadow(0 0 ${radius / 4}px ${soft}) drop-shadow(0 0 ${radius}px ${soft})`;
  } else if (!node.childElementCount && node.textContent.trim()) node.style.textShadow = shadows(radius / 4);
  else node.style.boxShadow = shadows(radius / 4);
  return node;
}
