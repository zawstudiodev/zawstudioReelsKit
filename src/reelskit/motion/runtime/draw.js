import { address } from './clip.js';
import { waitFor } from './loading.js';
import { clamp, el, lerp } from './motion.js';

const SHAPES = 'path, line, polyline, polygon, rect, circle, ellipse';
const SAMPLES = 240;
const originals = new WeakMap();
const rings = new Map();

export function draw(node, p, { start = 0, end = 1, ...others } = {}) {
  const unknown = Object.keys(others)[0];
  if (unknown) throw new Error(`draw(): there is no option '${unknown}', use start, end`);
  if (!(start >= 0 && end <= 1 && start < end)) throw new Error('draw(): start and end must go from 0 to 1, start first');
  const shapes = node.matches(SHAPES) ? [node] : [...node.querySelectorAll(SHAPES)];
  if (!shapes.length) throw new Error('draw(): there is no path or shape to draw');
  const lengths = shapes.map((shape) => shape.getTotalLength());
  let left = lengths.reduce((sum, length) => sum + length, 0) * clamp(p);
  shapes.forEach((shape, i) => {
    const length = lengths[i];
    const part = clamp(left / (length || 1));
    left -= length;
    const shown = (end - start) * part * length;
    shape.style.strokeDasharray = `${shown} ${length + 1}`;
    shape.style.strokeDashoffset = -start * length;
    shape.style.strokeOpacity = shown > 0.01 ? '' : 0;
  });
}

function dataOf(shape, name) {
  if (typeof shape === 'string') return shape;
  const data = originals.get(shape) ?? shape?.getAttribute?.('d');
  if (!data) throw new Error(`morph(): ${name} must be a path element or the text of its d`);
  return data;
}

function measure(data) {
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  path.setAttribute('d', data);
  return path.getTotalLength();
}

function sampled(data) {
  if (rings.has(data)) return rings.get(data);
  const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
  path.setAttribute('d', data);
  const starts = [...data.matchAll(/[Mm]/g)].map((found) => found.index);
  const found = starts.map((_, i) => {
    const before = i ? measure(data.slice(0, starts[i])) : 0;
    const after = measure(data.slice(0, starts[i + 1] ?? data.length));
    const closed = /[Zz]\s*$/.test(data.slice(starts[i], starts[i + 1] ?? data.length));
    const step = (after - before) / (closed ? SAMPLES : SAMPLES - 1);
    const points = Array.from({ length: SAMPLES }, (__, k) => {
      const { x, y } = path.getPointAtLength(before + clamp(k * step, 0.001, after - before - 0.001));
      return [x, y];
    });
    return { points, closed };
  });
  rings.set(data, found);
  return found;
}

function turned(from, to) {
  const cost = (shift) =>
    from.reduce((sum, [x, y], i) => {
      const [a, b] = to[(i + shift) % to.length];
      return sum + (a - x) ** 2 + (b - y) ** 2;
    }, 0);
  let best = 0;
  let lowest = cost(0);
  for (let shift = 1; shift < to.length; shift += 1) {
    const found = cost(shift);
    if (found < lowest) [best, lowest] = [shift, found];
  }
  return [...to.slice(best), ...to.slice(0, best)];
}

const pairs = new Map();

function paired(first, second) {
  const key = `${first}|${second}`;
  if (pairs.has(key)) return pairs.get(key);
  const [from, to] = [sampled(first), sampled(second)];
  if (from.length !== to.length) {
    throw new Error(`morph(): both shapes need the same number of parts, not ${from.length} and ${to.length}`);
  }
  const found = from.map(({ points, closed }, i) => {
    const both = closed && to[i].closed;
    return { from: points, to: both ? turned(points, to[i].points) : to[i].points, closed: both };
  });
  pairs.set(key, found);
  return found;
}

export function morph(from, to, p) {
  const first = dataOf(from, 'from');
  const second = dataOf(to, 'to');
  const share = clamp(p);
  let data = share === 0 ? first : second;
  if (share > 0 && share < 1) {
    data = paired(first, second)
      .map(({ from: a, to: b, closed }) => {
        const points = a.map(([x, y], i) => `${lerp(x, b[i][0], share).toFixed(2)} ${lerp(y, b[i][1], share).toFixed(2)}`);
        return `M${points.join('L')}${closed ? 'Z' : ''}`;
      })
      .join('');
  }
  if (typeof from !== 'string') {
    originals.set(from, first);
    from.setAttribute('d', data);
  }
  return data;
}

export function along(path, node, p, { rotate = true, ...others } = {}) {
  const unknown = Object.keys(others)[0];
  if (unknown) throw new Error(`along(): there is no option '${unknown}', use rotate`);
  const length = path.getTotalLength();
  const at = clamp(p) * length;
  const point = path.getPointAtLength(at);
  const before = path.getPointAtLength(Math.max(0, at - 1));
  const after = path.getPointAtLength(Math.min(length, at + 1));
  const angle = rotate ? (Math.atan2(after.y - before.y, after.x - before.x) * 180) / Math.PI : 0;
  if (node instanceof SVGElement) {
    node.setAttribute('transform', `translate(${point.x} ${point.y}) rotate(${angle})`);
    return;
  }
  const matrix = path.getScreenCTM();
  const box = node.offsetParent?.getBoundingClientRect() ?? { x: 0, y: 0 };
  if (!matrix) return;
  const place = new DOMPoint(point.x, point.y).matrixTransform(matrix);
  const x = place.x - box.x - node.offsetWidth / 2;
  const y = place.y - box.y - node.offsetHeight / 2;
  Object.assign(node.style, { left: 0, top: 0, translate: `${x}px ${y}px`, rotate: `${angle}deg` });
}

export function svgFile(parent, file) {
  const node = el(parent, 'div.svg-file');
  const found = {
    node,
    find(id) {
      const shape = node.querySelector(`[id="${CSS.escape(id)}"]`);
      if (!shape) throw new Error(`svgFile(): there is no id '${id}' in ${file}`);
      return shape;
    },
  };
  const load = async () => {
    const response = await fetch(address(file));
    if (!response.ok) throw new Error(`svgFile(): cannot load ${file} (status ${response.status})`);
    const picture = new DOMParser().parseFromString(await response.text(), 'image/svg+xml').documentElement;
    if (picture.localName !== 'svg') throw new Error(`svgFile(): ${file} is not an SVG picture`);
    for (const unsafe of picture.querySelectorAll('script, foreignObject')) unsafe.remove();
    node.append(document.importNode(picture, true));
  };
  waitFor(load());
  return found;
}
