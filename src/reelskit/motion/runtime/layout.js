import { film } from './film.js';
import { ease, el, lerp, tween } from './motion.js';

const COVERED = { top: 288, bottom: 672, left: 0, right: 0 };
const MARGIN = 130;
const CORNERS = ['top-left', 'top-right', 'bottom-left', 'bottom-right'];
const DEFAULTS = {
  gap: 16,
  radius: 24,
  border: 0,
  borderColor: '#fff',
  full: false,
  corner: 'top-right',
  small: 0.34,
  transition: 0.5,
  zones: COVERED,
};
const STYLE = `<style class="layout-look">
:where(.layout-slot) { position: absolute; box-sizing: border-box; overflow: hidden; border-style: solid }
:where(.layout-slot > img, .layout-slot > video) { display: block; width: 100%; height: 100%; object-fit: cover }
:where(.layout-text) { position: absolute; z-index: 1; pointer-events: none }
</style>`;

function free(zones, least) {
  const zoom = film.width / 1080;
  const beside = (1920 - film.height / zoom) / 2;
  const edge = (value) => Math.max(least, Math.ceil(value * zoom));
  const top = edge(zones.top - beside);
  const left = edge(zones.left);
  return {
    x: left,
    y: top,
    w: film.width - left - edge(zones.right),
    h: film.height - top - edge(zones.bottom - beside),
  };
}

function split(area, count, gap, across) {
  const size = ((across ? area.w : area.h) - gap * (count - 1)) / count;
  return Array.from({ length: count }, (_, i) =>
    across ? { ...area, x: area.x + i * (size + gap), w: size } : { ...area, y: area.y + i * (size + gap), h: size },
  );
}

function inset(area, { corner, gap, small }) {
  const w = small * film.width;
  const h = Math.min(w * (film.height / film.width), area.h - 2 * gap);
  const [end, side] = corner.split('-');
  return {
    x: side === 'left' ? area.x + gap : area.x + area.w - gap - w,
    y: end === 'top' ? area.y + gap : area.y + area.h - gap - h,
    w,
    h,
  };
}

function rectangles(name, options) {
  const covered = free(options.zones, 0);
  const whole = { x: 0, y: 0, w: film.width, h: film.height };
  const area = options.full ? whole : covered;
  if (name === 'picture-in-picture') return [{ ...whole, bare: true }, inset(covered, options)];
  if (name === 'three-rows') return split(area, 3, options.gap, false);
  return split(area, 2, options.gap, name === 'side-by-side');
}

const NAMES = ['top-bottom', 'picture-in-picture', 'three-rows', 'side-by-side'];

function mistake(plan, options) {
  const unknown = Object.keys(options).find((key) => !(key in DEFAULTS));
  if (unknown) return `there is no option '${unknown}', use ${Object.keys(DEFAULTS).join(', ')}`;
  if (!plan.length) return 'give the name of a layout or a list of [second, name] pairs';
  const wrong = plan.find(([, name]) => !NAMES.includes(name));
  if (wrong) return `there is no layout '${wrong[1]}', use ${NAMES.join(', ')}`;
  if (plan.some(([at], i) => !Number.isFinite(at) || (i > 0 && at <= plan[i - 1][0])))
    return 'the seconds of the layouts must be numbers that grow';
  const { corner } = options;
  if (corner !== undefined && !CORNERS.includes(corner)) return `corner must be one of ${CORNERS.join(', ')}`;
  const bad = ['gap', 'radius', 'border', 'transition'].find((key) => key in options && !(options[key] >= 0));
  if (bad) return `${bad} must be a number, 0 or more`;
  if ('small' in options && !(options.small > 0 && options.small <= 0.5)) return 'small must be above 0, at most 0.5';
  return '';
}

function place(slot, rect, shown, options, safe) {
  const { node, text } = slot;
  const border = rect.bare * options.border;
  const style = node.style;
  style.display = shown > 0 ? '' : 'none';
  style.opacity = shown;
  style.left = `${rect.x}px`;
  style.top = `${rect.y}px`;
  style.width = `${rect.w}px`;
  style.height = `${rect.h}px`;
  style.borderWidth = `${border}px`;
  style.borderColor = options.borderColor;
  style.borderRadius = `${rect.bare * options.radius}px`;
  const left = Math.max(0, safe.x - rect.x - border);
  const top = Math.max(0, safe.y - rect.y - border);
  const right = Math.max(0, rect.x + rect.w - border - safe.x - safe.w);
  const bottom = Math.max(0, rect.y + rect.h - border - safe.y - safe.h);
  text.style.inset = `${top}px ${right}px ${bottom}px ${left}px`;
}

const framed = (rect) => rect && { ...rect, bare: rect.bare ? 0 : 1 };

function between(before, after, p) {
  return Object.fromEntries(Object.keys(after).map((key) => [key, lerp(before[key], after[key], p)]));
}

export function layouts(parent, plan, options = {}) {
  const steps = typeof plan === 'string' ? [[0, plan]] : plan;
  const wrong = mistake(steps, options);
  if (wrong) throw new Error(`layouts(): ${wrong}`);
  const set = { ...DEFAULTS, ...options };
  if (!document.querySelector('style.layout-look')) document.head.insertAdjacentHTML('afterbegin', STYLE);
  const places = steps.map(([, name]) => rectangles(name, set).map(framed));
  const slots = Array.from({ length: Math.max(...places.map((rects) => rects.length)) }, () => {
    const node = el(parent, 'div.layout-slot');
    return { node, text: el(node, 'div.layout-text') };
  });
  const safe = free(set.zones, MARGIN);
  const update = (t) => {
    let now = 0;
    while (now + 1 < steps.length && t >= steps[now + 1][0]) now += 1;
    const p = now && set.transition ? tween(t, steps[now][0], set.transition, ease.inOut) : 1;
    slots.forEach((slot, i) => {
      const after = places[now][i];
      const before = now ? places[now - 1][i] : after;
      if (!after && !before) return place(slot, { x: 0, y: 0, w: 0, h: 0, bare: 0 }, 0, set, safe);
      if (!after) return place(slot, before, 1 - p, set, safe);
      if (!before) return place(slot, after, p, set, safe);
      return place(slot, between(before, after, p), 1, set, safe);
    });
  };
  update(0);
  return { slots, update };
}
