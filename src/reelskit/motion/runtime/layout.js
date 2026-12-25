import { clamp, el, lerp } from './motion.js';

const PARTS = { 'top-bottom': 2, 'side-by-side': 2, 'three-rows': 3, 'picture-in-picture': 2, window: 1 };
const CORNERS = ['top-left', 'top-right', 'bottom-left', 'bottom-right'];
const AREAS = ['visible', 'frame'];
const COVERED = { top: 288, bottom: 672 };
const SAFE_SIDE = 130;
const PHONE = { width: 1080, height: 1920 };
const SMALL_WINDOW = { w: 390, h: 520 };

function demand(valid, message) {
  if (!valid) throw new Error(`layout(): ${message}`);
}

function readStep({ at, duration = 0.5, name, places, corner = 'top-right', area = 'visible' }) {
  demand(places ? !name : name in PARTS, `needs places or a name, one of: ${Object.keys(PARTS).join(', ')}`);
  demand(CORNERS.includes(corner), `unknown corner '${corner}', use one of: ${CORNERS.join(', ')}`);
  demand(AREAS.includes(area), `unknown area '${area}', use one of: ${AREAS.join(', ')}`);
  demand(Number.isFinite(at), 'each change needs at, the second in which it starts');
  demand(duration >= 0, 'the duration of a change cannot be negative');
  return { at, duration, name, places, corner, area };
}

function freeZones({ width, height }) {
  const zoom = width / PHONE.width;
  const beside = (PHONE.height - height / zoom) / 2;
  const zone = (covered) => Math.max(SAFE_SIDE, Math.ceil((covered - beside) * zoom));
  return { top: zone(COVERED.top), bottom: zone(COVERED.bottom) };
}

function share(start, length, count, gap) {
  const edge = (i) => start + Math.round((i * (length + gap)) / count);
  return Array.from({ length: count }, (_, i) => [edge(i), edge(i + 1) - gap]);
}

function smallWindow(corner, { width, height }, zones, margin) {
  const side = Math.max(margin, SAFE_SIDE);
  const x = corner.endsWith('left') ? side : width - side - SMALL_WINDOW.w;
  const y = corner.startsWith('top') ? zones.top + margin : height - zones.bottom - margin - SMALL_WINDOW.h;
  return { x, y, ...SMALL_WINDOW };
}

function arrange({ name, places, corner, area }, frame, { zones, gap, margin }) {
  if (places) return places;
  const { width, height } = frame;
  if (name === 'picture-in-picture') {
    return [{ x: 0, y: 0, w: width, h: height }, smallWindow(corner, frame, zones, margin)];
  }
  const [top, bottom] = [zones.top + margin, height - zones.bottom - margin];
  const columns = name === 'side-by-side' ? PARTS[name] : 1;
  const across = share(margin, width - 2 * margin, columns, gap);
  const down = share(top, bottom - top, PARTS[name] / columns, gap);
  const edges = area === 'frame' ? { [top]: margin, [bottom]: height - margin } : {};
  const outer = (edge) => edges[edge] ?? edge;
  return down.flatMap(([y, end]) =>
    across.map(([x, right]) => ({ x, y: outer(y), w: right - x, h: outer(end) - outer(y) })),
  );
}

function withHidden(rows, count, below) {
  return rows.map((row, i) =>
    Array.from({ length: count }, (_, slot) => {
      const nearest = [...rows.slice(0, i).reverse(), ...rows.slice(i + 1)];
      return row[slot] ?? { ...nearest.find((other) => other[slot])[slot], y: below };
    }),
  );
}

function progress(t, { at, duration }) {
  const p = duration ? clamp((t - at) / duration) : Number(t >= at);
  return p * p * (3 - 2 * p);
}

function show(node, { x, y, w, h, radius, border }, below) {
  const style = { left: x, top: y, width: w, height: h, borderRadius: radius, borderWidth: border };
  for (const [name, value] of Object.entries(style)) node.style[name] = `${value}px`;
  node.style.display = y < below ? '' : 'none';
}

function between(from, to, p) {
  return Object.fromEntries(Object.entries(from).map(([side, value]) => [side, lerp(value, to[side], p)]));
}

export function layout(parent, options) {
  const { gap = 16, margin = 0, radius = 0, border = 0, borderColor = '#fff', shadow = 0, ...arrangement } = options;
  const frame = { ...PHONE, ...window.film };
  const { zones = freeZones(frame), changes = [], ...first } = arrangement;
  const steps = [{ ...first, at: 0 }, ...changes].map(readStep);
  const rows = steps.map((step) => arrange(step, frame, { zones, gap, margin }));
  const count = Math.max(...rows.map((row) => row.length));
  const windows = withHidden(rows, count, frame.height + shadow).map((row) =>
    row.map((place) => {
      const isWhole = place.w === frame.width && place.h === frame.height;
      return { ...place, radius: isWhole ? 0 : radius, border: isWhole ? 0 : border };
    }),
  );
  const slots = Array.from({ length: count }, () => {
    const node = el(parent, 'div.slot');
    node.style.cssText = `position: absolute; overflow: hidden; box-sizing: border-box; border: 0 solid ${borderColor}`;
    if (shadow) node.style.boxShadow = `0 0 ${shadow}px rgba(0, 0, 0, 0.5)`;
    return node;
  });
  const update = (t) => {
    slots.forEach((node, slot) => {
      const now = steps.slice(1).reduce(
        (from, step, i) => between(from, windows[i + 1][slot], progress(t, step)),
        windows[0][slot],
      );
      show(node, now, frame.height + shadow);
    });
  };
  update(0);
  return { slots, update };
}
