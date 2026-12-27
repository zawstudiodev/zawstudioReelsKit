import { address } from './clip.js';
import { waitFor } from './loading.js';
import { ease, el, tween } from './motion.js';

const STYLE = `<style class="compare-look">
:where(.compare) { position: absolute; left: 150px; right: 150px; top: 20%; bottom: 36%; overflow: hidden }
:where(.compare-side) { position: absolute; inset: 0 }
:where(.compare-side img) { display: block; width: 100%; height: 100%; object-fit: cover }
:where(.compare-label) {
  position: absolute; top: 32px; max-width: calc(50% - 48px); padding: 8px 24px; border-radius: 12px;
  color: #fff; background: rgb(20 18 15 / 0.75); font-size: 48px; line-height: 1.3; overflow-wrap: anywhere;
}
:where(.compare-label.before) { right: 32px }
:where(.compare-label.after) { left: 32px }
:where(.compare-divider) {
  position: absolute; top: 0; bottom: 0; width: 8px; margin-left: -4px; background: var(--brand-accent, #fff);
}
</style>`;

const isPath = (file) => typeof file === 'string' && file !== '';

function mistake(before, after, { at, duration, labels }, unknown) {
  if (!isPath(before) || !isPath(after)) return 'the second and third value must be the paths of two pictures';
  if (unknown.length) return `there is no option '${unknown[0]}', use at, duration, labels`;
  if (!Number.isFinite(at)) return 'at must be a number of seconds';
  if (!Number.isFinite(duration) || !(duration > 0)) return 'duration must be a number of seconds above 0';
  const two = Array.isArray(labels) && labels.length === 2 && labels.every((label) => typeof label === 'string');
  return two ? '' : "labels must be two texts such as ['Before', 'After'], an empty one is not shown";
}

async function load(picture, file) {
  picture.src = address(file);
  try {
    await picture.decode();
  } catch {
    throw new Error(`compare(): cannot load the picture ${file}`);
  }
}

function side(box, name, file, text) {
  const layer = el(box, `div.compare-side.${name}`);
  const picture = el(layer, 'img');
  picture.alt = '';
  waitFor(load(picture, file));
  if (text) el(layer, `span.compare-label.${name}`).textContent = text;
  return layer;
}

export function compare(parent, before, after, { at = 0, duration = 2, labels = ['Before', 'After'], ...others } = {}) {
  const wrong = mistake(before, after, { at, duration, labels }, Object.keys(others));
  if (wrong) throw new Error(`compare(): ${wrong}`);
  if (!document.querySelector('style.compare-look')) document.head.insertAdjacentHTML('afterbegin', STYLE);
  const box = el(parent, 'div.compare');
  side(box, 'before', before, labels[0]);
  const top = side(box, 'after', after, labels[1]);
  const divider = el(box, 'div.compare-divider');
  return (t) => {
    const passed = tween(t, at, duration, ease.inOut);
    top.style.clipPath = `inset(0 ${100 * (1 - passed)}% 0 0)`;
    divider.style.left = `${100 * passed}%`;
    divider.style.display = passed > 0 && passed < 1 ? '' : 'none';
  };
}
