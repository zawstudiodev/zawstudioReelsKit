import { clamp } from './motion.js';
import { contours } from './outline.js';

const NAMES = ['path', 'circle', 'ellipse', 'line', 'polygon', 'polyline', 'rect'];
const SHAPES = NAMES.map((name) => `${name}:not(defs *)`).join();
const WINDOW = 0.01;
const FLAT = ['transform', 'translate', 'rotate', 'scale'];

const groups = new WeakMap();
const lengths = new WeakMap();

function shapesOf(node) {
  if (!groups.has(node)) {
    const shapes = node?.matches?.(SHAPES) ? [node] : [...(node?.querySelectorAll?.(SHAPES) ?? [])];
    if (!shapes.length) throw new Error('draw(): the first value must be an SVG shape or an element with shapes inside');
    for (const shape of shapes) {
      const { stroke, strokeLinecap } = getComputedStyle(shape);
      const name = shape.id ? `#${shape.id}` : `<${shape.localName}>`;
      if (stroke === 'none') throw new Error(`draw(): ${name} has no line, give it a stroke in CSS`);
      shape.dataset.cap ??= strokeLinecap;
    }
    groups.set(node, shapes);
  }
  return groups.get(node);
}

function longest(shape) {
  if (shape.localName !== 'path') return shape.getTotalLength();
  const d = shape.getAttribute('d') ?? '';
  if (lengths.get(shape)?.d !== d) {
    const length = Math.max(0, ...contours(d).map((contour) => contour.length));
    lengths.set(shape, { d, length });
  }
  return lengths.get(shape).length;
}

export function draw(node, end, start = 0) {
  const [from, to] = [clamp(start), clamp(end)];
  const isWhole = from === 0 && to === 1;
  for (const shape of shapesOf(node)) {
    const length = isWhole ? 0 : longest(shape);
    shape.style.strokeDasharray = isWhole ? 'none' : `${Math.max(0, to - from) * length} ${length + 1}`;
    shape.style.strokeDashoffset = -from * length;
    shape.style.strokeLinecap = to > from ? shape.dataset.cap : 'butt';
  }
}

function atRest(node, measure) {
  const parts = [];
  for (let part = node; part; part = part.parentElement) parts.push(part);
  const styles = parts.map((part) => part.getAttribute('style'));
  for (const part of parts) for (const name of FLAT) part.style.setProperty(name, 'none', 'important');
  const result = measure();
  parts.forEach((part, i) => (styles[i] === null ? part.removeAttribute('style') : part.setAttribute('style', styles[i])));
  return result;
}

function placeInDrawing(path, node) {
  const { x, y, width, height } = node.getBBox();
  return { middle: [x + width / 2, y + height / 2], matrix: node.parentNode.getCTM().inverse().multiply(path.getCTM()) };
}

function placeOnPage(path, node) {
  return atRest(node, () => {
    const { x, y, width, height } = node.getBoundingClientRect();
    return { middle: [x + width / 2, y + height / 2], matrix: path.getScreenCTM() };
  });
}

function neighbors(path, at, length) {
  const step = WINDOW * length;
  const [first, last] = [path.getPointAtLength(0), path.getPointAtLength(length)];
  const isClosed = Math.hypot(last.x - first.x, last.y - first.y) < WINDOW * step;
  const place = (distance) => path.getPointAtLength(isClosed ? (distance + length) % length : clamp(distance, 0, length));
  return [place(at - step), place(at + step)];
}

export function along(path, node, p, { turn = true } = {}) {
  if (!path.getTotalLength) throw new Error('along(): the first value must be an SVG shape');
  const isDrawn = Boolean(node.ownerSVGElement);
  if (isDrawn && node.ownerSVGElement !== path.ownerSVGElement) {
    throw new Error('along(): the path and the element must be in the same SVG');
  }
  const { middle, matrix } = (isDrawn ? placeInDrawing : placeOnPage)(path, node);
  const length = path.getTotalLength();
  const at = clamp(p) * length;
  const { x, y } = path.getPointAtLength(at).matrixTransform(matrix);
  const [before, after] = neighbors(path, at, length).map((point) => point.matrixTransform(matrix));
  const angle = turn ? (Math.atan2(after.y - before.y, after.x - before.x) * 180) / Math.PI : 0;
  if (isDrawn) node.style.transformBox = 'fill-box';
  node.style.transformOrigin = '50% 50%';
  node.style.transform = `translate(${x - middle[0]}px, ${y - middle[1]}px) rotate(${angle}deg)`;
}
