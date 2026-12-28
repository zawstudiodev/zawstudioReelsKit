import { film } from './film.js';
import { el, random } from './motion.js';
import { noiseImage, TILE_PX } from './noise.js';

const ABOVE = '.caption, .name-plate, .logo, [data-above-look]';
const LEAKS = { warm: ['#ff8a1f', '#ff3d5a'], cool: ['#2fb8ff', '#6a5cff'] };
const STYLE = `<style class="effect-look">
:where(${ABOVE}) { position: relative; z-index: 2 }
:where(.effect) { position: absolute; inset: 0; z-index: 1; overflow: hidden; pointer-events: none }
:where(.effect-halation) { backdrop-filter: brightness(0.62) contrast(5) sepia(1) saturate(5) hue-rotate(-25deg) blur(22px); mix-blend-mode: screen }
:where(.effect-leak) { mix-blend-mode: screen }
:where(.effect-leak > div) { position: absolute; width: 140%; aspect-ratio: 1; border-radius: 50% }
:where(.effect-grain > div) { position: absolute; inset: -${TILE_PX}px 0 0 -${TILE_PX}px }
</style>`;

const isAmount = (value) => Number.isFinite(value) && value >= 0 && value <= 1;

function mistake({ grain, leak, vignette, halation, seed, cover }, unknown) {
  if (unknown.length) return `there is no option '${unknown[0]}', use grain, leak, vignette, halation, seed, cover`;
  if (![grain, vignette, halation].every(isAmount)) return 'grain, vignette and halation must be numbers from 0 to 1';
  if (leak !== undefined && !Object.hasOwn(LEAKS, leak)) return `leak must be one of: ${Object.keys(LEAKS).join(', ')}`;
  if (!Number.isInteger(seed)) return 'seed must be a whole number';
  return typeof cover === 'boolean' ? '' : 'cover must be true or false';
}

function leakLayer(stage, leak, seed) {
  const layer = el(stage, 'div.effect.effect-leak');
  const spots = LEAKS[leak].map((color, i) => {
    const node = el(layer, 'div');
    node.style.background = `radial-gradient(closest-side, ${color}, transparent)`;
    return { node, turn: random(seed * 13 + i) * 2 * Math.PI, side: i ? 1 : -1 };
  });
  return (t) => {
    for (const { node, turn, side } of spots) {
      const across = side < 0 ? -75 : 35;
      const x = across + 14 * Math.sin(turn + t * 0.7);
      const y = (side < 0 ? -25 : 55) + 10 * Math.cos(turn + t * 0.5);
      Object.assign(node.style, { left: `${x}%`, top: `${y}%`, opacity: 0.45 + 0.15 * Math.sin(turn + t * 1.1) });
    }
  };
}

function grainLayer(stage, amount, seed) {
  const layer = el(stage, 'div.effect.effect-grain');
  const tile = el(layer, 'div');
  tile.style.backgroundImage = noiseImage(seed);
  layer.style.opacity = amount;
  return (t) => {
    const frame = Math.floor(t * film.fps + 1e-6);
    const [x, y] = [0, 1].map((axis) => Math.floor(random(seed + frame * 2 + axis) * TILE_PX));
    tile.style.translate = `${x}px ${y}px`;
  };
}

function covered(stage) {
  for (const node of stage.querySelectorAll(ABOVE)) {
    for (let box = node.parentElement; box && box !== stage; box = box.parentElement) {
      const { transform, filter, opacity, zIndex } = box.style;
      const moved = (transform && transform !== 'none') || (filter && filter !== 'none');
      if (moved || (opacity && Number(opacity) < 1) || zIndex) return node;
    }
  }
  return null;
}

export function look(stage, { grain = 0, leak, vignette = 0, halation = 0, seed = 1, cover = false, ...others } = {}) {
  const wrong = mistake({ grain, leak, vignette, halation, seed, cover }, Object.keys(others));
  if (wrong) throw new Error(`look(): ${wrong}`);
  if (!document.querySelector('style.effect-look')) document.head.insertAdjacentHTML('afterbegin', STYLE);
  const moving = [];
  if (halation) el(stage, 'div.effect.effect-halation').style.opacity = halation;
  if (leak) moving.push(leakLayer(stage, leak, seed));
  if (vignette) {
    const layer = el(stage, 'div.effect.effect-vignette');
    layer.style.background = `radial-gradient(ellipse farthest-corner, transparent 45%, rgb(0 0 0 / ${vignette}))`;
  }
  if (grain) moving.push(grainLayer(stage, grain, seed));
  return (t) => {
    for (const update of moving) update(t);
    const hidden = cover ? null : covered(stage);
    if (hidden) {
      const name = hidden.className || hidden.tagName.toLowerCase();
      throw new Error(`look(): '${name}' is in a box that moves or fades, so the effects cover it. Put it straight in the stage, or pass cover: true`);
    }
  };
}
