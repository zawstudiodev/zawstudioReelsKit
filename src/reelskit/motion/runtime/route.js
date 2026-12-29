import { el } from './motion.js';

const COLORS = { background: '#141821', outline: '#5b6478', route: '#82aaff', marker: '#ffffff', credit: '#c3cad9' };
const SAFE = 130;
const CREDIT = 60;
const SVG = 'http://www.w3.org/2000/svg';

const smooth = (p) => p * p * (3 - 2 * p);

function mistake(data, { x, y, draw }, unknown) {
  if (!data?.route?.length) return 'the second value must be the data that `reels route` wrote';
  if (typeof data.credit !== 'string' || !data.credit.trim()) return 'the data has no map credit, run `reels route`';
  if (unknown.length) return `there is no option '${unknown[0]}', use x, y, draw, theme`;
  if (!(draw?.duration > 0) || !(draw.at >= 0)) return 'draw needs at, 0 or more, and a duration above 0';
  const inside = x >= SAFE && y >= SAFE && x + data.width <= window.innerWidth - SAFE
    && y + data.height + CREDIT <= window.innerHeight - SAFE;
  return inside ? '' : 'the map and its credit must stay inside the safe area, move it or make --height smaller';
}

const path = (lines) => lines.map((line) => `M${line.map((point) => point.join(' ')).join('L')}`).join('');

function shape(parent, name, attributes) {
  const node = parent.appendChild(document.createElementNS(SVG, name));
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  return node;
}

export function route(parent, data, { x = SAFE, y = 400, draw, theme = {}, ...others } = {}) {
  const wrong = mistake(data, { x, y, draw }, Object.keys(others));
  if (wrong) throw new Error(`route(): ${wrong}`);
  const colors = { ...COLORS, ...theme };
  const node = el(parent, 'div.route');
  node.style.cssText = `position:absolute;left:${x}px;top:${y}px;width:${data.width}px;
    height:${data.height + CREDIT}px;border-radius:24px;background:${colors.background}`;
  const svg = shape(node, 'svg', { width: data.width, height: data.height, fill: 'none' });
  const line = { 'stroke-linecap': 'round', 'stroke-linejoin': 'round' };
  shape(svg, 'path', { ...line, d: path(data.outline), stroke: colors.outline, 'stroke-width': 3 });
  shape(svg, 'path', { ...line, d: path(data.route), stroke: colors.route, 'stroke-width': 10, opacity: 0.25 });
  const trail = shape(svg, 'path', { ...line, stroke: colors.route, 'stroke-width': 10 });
  const marker = shape(svg, 'circle', { r: 16, fill: colors.marker, stroke: colors.route, 'stroke-width': 8 });

  const credit = el(node, 'div');
  credit.textContent = data.credit;
  const fixed = {
    display: 'block', visibility: 'visible', opacity: '1', position: 'absolute', left: '24px', right: '24px',
    bottom: '10px', font: '34px/44px sans-serif', 'text-align': 'right', color: colors.credit,
    overflow: 'hidden', 'white-space': 'nowrap',
  };
  for (const [key, value] of Object.entries(fixed)) credit.style.setProperty(key, value, 'important');

  const steps = data.route.flatMap((part) => part.slice(1).map((to, index) => {
    const from = part[index];
    return { from, to, length: Math.hypot(to[0] - from[0], to[1] - from[1]) };
  }));
  const total = steps.reduce((sum, step) => sum + step.length, 0);

  return (t) => {
    let left = smooth(Math.min(1, Math.max(0, (t - draw.at) / draw.duration))) * total;
    let here = data.route[0][0];
    let drawn = `M${here.join(' ')}`;
    let end = here;
    for (const { from, to, length } of steps) {
      if (left <= 0) break;
      const share = length ? Math.min(1, left / length) : 1;
      here = [from[0] + (to[0] - from[0]) * share, from[1] + (to[1] - from[1]) * share];
      if (from[0] !== end[0] || from[1] !== end[1]) drawn += `M${from.join(' ')}`;
      drawn += `L${here[0].toFixed(2)} ${here[1].toFixed(2)}`;
      end = to;
      left -= length;
    }
    trail.setAttribute('d', drawn);
    marker.setAttribute('cx', here[0].toFixed(2));
    marker.setAttribute('cy', here[1].toFixed(2));
  };
}
