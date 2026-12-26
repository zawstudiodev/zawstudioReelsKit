import { lerp } from './motion.js';
import { contours, pointAt } from './outline.js';

const EVEN = Array.from({ length: 256 }, (_, i) => i / 256);
const TURNS = 64;
const PROBES = 9;
const NEAR = 1e-3;

const plans = new WeakMap();
const sheet = document.createElement('canvas').getContext('2d');

const minus = (a, b) => [a[0] - b[0], a[1] - b[1]];
const distance = (a, b) => Math.hypot(...minus(a, b));
const wrap = (share) => ((share % 1) + 1) % 1;

const areaOf = (points) =>
  points.reduce((sum, [x, y], i) => {
    const [nextX, nextY] = points[(i + 1) % points.length];
    return sum + (x * nextY - nextX * y) / 2;
  }, 0);

function middleOf(points) {
  const [xs, ys] = [0, 1].map((axis) => points.map((point) => point[axis]));
  return [xs, ys].map((values) => (Math.min(...values) + Math.max(...values)) / 2);
}

function isHole(points, area, isFilled) {
  const step = Math.sqrt(Math.abs(area)) * NEAR * Math.sign(area);
  const inside = Array.from({ length: PROBES }, (_, i) => {
    const at = Math.floor((i * points.length) / PROBES);
    const [x, y] = points[at];
    const [dx, dy] = minus(points[(at + 1) % points.length], [x, y]);
    const length = Math.hypot(dx, dy) || 1;
    return isFilled(x + dx / 2 - (dy / length) * step, y + dy / 2 + (dx / length) * step);
  });
  return inside.filter(Boolean).length < PROBES / 2;
}

function partsOf(d, { fill, fillRule }) {
  const shape = new Path2D(d);
  const isFilled = (x, y) => sheet.isPointInPath(shape, x, y, fillRule);
  return contours(d)
    .filter(({ length }) => length > 0)
    .map((contour) => {
      const points = EVEN.map((share) => pointAt(contour, share));
      const area = areaOf(points);
      const hole = fill !== 'none' && contour.isClosed && isHole(points, area, isFilled);
      const isBackward = contour.isClosed && area < 0 !== hole;
      return { ...contour, points, area, hole, isBackward, middle: middleOf(points) };
    });
}

const costOf = (a, b) => distance(a.middle, b.middle) + Math.abs(Math.sqrt(Math.abs(a.area)) - Math.sqrt(Math.abs(b.area)));

function pairUp(from, to) {
  const pairs = from
    .flatMap((a) => to.filter((b) => a.hole === b.hole).map((b) => [a, b, costOf(a, b)]))
    .sort((one, other) => one[2] - other[2]);
  const used = new Set();
  const chosen = pairs.filter(([a, b]) => !used.has(a) && !used.has(b) && used.add(a).add(b));
  return { chosen, single: (part) => !used.has(part) };
}

const placeOn = ({ isBackward }, share) => (isBackward ? 1 - share : share);

function startOf(a, b) {
  if (!a.isClosed || !b.isClosed) return 0;
  const [first, second] = [a, b].map((part) =>
    Array.from({ length: TURNS }, (_, i) => pointAt(part, placeOn(part, i / TURNS))),
  );
  const costs = first.map((_, turn) =>
    first.reduce((sum, point, i) => sum + distance(point, second[(i + turn) % TURNS]) ** 2, 0),
  );
  return costs.indexOf(Math.min(...costs)) / TURNS;
}

function openDirection(a, b) {
  if (a.isClosed && b.isClosed) return b;
  const cost = (isBackward) =>
    [0, 0.5, 1]
      .map((share) => distance(pointAt(a, placeOn(a, share)), pointAt(b, placeOn({ isBackward }, share))) ** 2)
      .reduce((sum, value) => sum + value);
  return { ...b, isBackward: cost(true) < cost(false) };
}

const inOrder = (shares, isClosed) =>
  [...new Set([...EVEN, ...shares, ...(isClosed ? [] : [1])])].sort((one, other) => one - other);

const corners = (part) => part.parts.map(({ from }) => placeOn(part, from / part.length));

function together(a, to) {
  const b = openDirection(a, to);
  const isClosed = a.isClosed && b.isClosed;
  const turn = startOf(a, b);
  const shares = [...corners(a), ...corners(b).map((share) => (isClosed ? wrap(share - turn) : share))];
  const ends = inOrder(shares, isClosed).map((share) => [
    pointAt(a, placeOn(a, share)),
    pointAt(b, placeOn(b, isClosed ? wrap(share + turn) : share)),
  ]);
  return { ends, isClosed };
}

function nearest(point, parts) {
  const points = parts.flatMap((part) => part.points);
  if (!points.length) return point;
  const distances = points.map((other) => distance(point, other));
  return points[distances.indexOf(Math.min(...distances))];
}

function alone(part, others, isLeaving) {
  const point = part.hole ? part.middle : nearest(part.middle, others);
  const ends = inOrder(corners(part), part.isClosed).map((share) => {
    const own = pointAt(part, placeOn(part, share));
    return isLeaving ? [own, point] : [point, own];
  });
  return { ends, isClosed: part.isClosed };
}

function planOf(first, second) {
  const [from, to] = [partsOf(first.d, first), partsOf(second.d, second)];
  if (!from.length || !to.length) throw new Error('morph(): one of the shapes is empty');
  const { chosen, single } = pairUp(from, to);
  const lines = [
    ...chosen.map(([a, b]) => together(a, b)),
    ...from.filter(single).map((part) => alone(part, to, true)),
    ...to.filter(single).map((part) => alone(part, from, false)),
  ];
  return { lines, first, second, fillRule: first.fillRule === second.fillRule ? first.fillRule : 'nonzero' };
}

function shapeOf(node, like) {
  if (typeof node === 'string') return { d: node, fill: like.fill, fillRule: like.fillRule };
  if (node?.localName !== 'path') throw new Error('morph(): each shape must be a <path>, or the second one its d text');
  const { fill, fillRule } = getComputedStyle(node);
  return { d: node.getAttribute('d') ?? '', fill, fillRule };
}

function planFor(node, to) {
  if (!plans.has(node)) plans.set(node, { first: shapeOf(node), all: new Map() });
  const { first, all } = plans.get(node);
  if (!all.has(to)) all.set(to, planOf(first, plans.get(to)?.first ?? shapeOf(to, first)));
  return all.get(to);
}

const between = (p) => ([a, b]) => `${lerp(a[0], b[0], p).toFixed(3)} ${lerp(a[1], b[1], p).toFixed(3)}`;

export function morph(from, to, p) {
  const { lines, first, second, fillRule } = planFor(from, to);
  const shape = { 0: first, 1: second }[p];
  const line = ({ ends, isClosed }) => `M${ends.map(between(p)).join('L')}${isClosed ? 'Z' : ''}`;
  from.setAttribute('d', shape?.d ?? lines.map(line).join(''));
  from.style.fillRule = shape?.fillRule ?? fillRule;
}
