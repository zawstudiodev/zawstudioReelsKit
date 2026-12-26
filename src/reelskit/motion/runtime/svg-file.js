import { svg } from './motion.js';

const MOVING = 'script, animate, animateMotion, animateTransform, set';
const SIZES = {
  circle: ({ cx, cy, r }) => ellipse(cx, cy, r, r),
  ellipse: ({ cx, cy, rx, ry }) => ellipse(cx, cy, rx, ry),
  line: ({ x1, y1, x2, y2 }) => `M${x1} ${y1}L${x2} ${y2}`,
  rect: rectangle,
};

const NUMBERS = ['cx', 'cy', 'r', 'rx', 'ry', 'x', 'y', 'width', 'height', 'x1', 'y1', 'x2', 'y2'];
const LINK = /#([^\s"')\],;:.>+~{]+)/g;

let count = 0;

function ellipse(x, y, rx, ry) {
  const half = (side) => `A${rx} ${ry} 0 0 1 ${x + side * rx} ${y}`;
  return `M${x - rx} ${y}${half(1)}${half(-1)}Z`;
}

function rectangle({ x, y, width, height, rx, ry }) {
  const [across, down] = [Math.min(rx || ry, width / 2), Math.min(ry || rx, height / 2)];
  if (!across || !down) return `M${x} ${y}h${width}v${height}h${-width}Z`;
  const corner = (dx, dy) => `a${across} ${down} 0 0 1 ${dx * across} ${dy * down}`;
  const [wide, high] = [width - 2 * across, height - 2 * down];
  return `M${x + across} ${y}h${wide}${corner(1, 1)}v${high}${corner(-1, 1)}h${-wide}${corner(-1, -1)}v${-high}${corner(1, -1)}Z`;
}

function outlineOf(shape) {
  const { localName, points } = shape;
  if (points) return `M${Array.from(points, ({ x, y }) => `${x} ${y}`).join('L')}${localName === 'polygon' ? 'Z' : ''}`;
  return SIZES[localName](Object.fromEntries(NUMBERS.map((name) => [name, shape[name]?.baseVal.value])));
}

function toPath(shape) {
  const path = svg(shape.parentNode, 'path');
  for (const { name, value } of shape.attributes) path.setAttribute(name, value);
  path.setAttribute('d', outlineOf(shape));
  shape.replaceWith(path);
}

const everything = (drawing) => [drawing, ...drawing.querySelectorAll('*')];

function clean(drawing) {
  for (const node of drawing.querySelectorAll(MOVING)) node.remove();
  for (const node of everything(drawing)) {
    for (const name of node.getAttributeNames()) if (/^on/i.test(name)) node.removeAttribute(name);
  }
}

function freeId(id) {
  return document.getElementById(id) ? `${id}-svg${count}` : id;
}

function renamed(drawing) {
  const nodes = everything(drawing);
  const ids = new Map(nodes.filter(({ id }) => id).map(({ id }) => [id, freeId(id)]));
  const change = (text) => text.replace(LINK, (link, id) => (ids.has(id) ? `#${ids.get(id)}` : link));
  for (const node of nodes) {
    if (node.id) node.id = ids.get(node.id);
    for (const attribute of node.attributes) {
      const isLink = attribute.localName === 'href' || attribute.value.includes('url(');
      if (isLink) attribute.value = change(attribute.value);
    }
    if (node.localName === 'style') node.textContent = `@scope ([data-svg="${count}"]) {${change(node.textContent)}}`;
  }
  drawing.dataset.svg = count;
  return ids;
}

async function read(file) {
  const answer = await fetch(file);
  if (!answer.ok) throw new Error(`svgFile("${file}"): cannot load the file (status ${answer.status})`);
  const { documentElement: drawing } = new DOMParser().parseFromString(await answer.text(), 'image/svg+xml');
  const isDrawing = drawing.localName === 'svg' && !drawing.querySelector('parsererror');
  if (!isDrawing) throw new Error(`svgFile("${file}"): this is not an SVG file`);
  return document.importNode(drawing, true);
}

export async function svgFile(parent, file) {
  const node = await read(file);
  count += 1;
  clean(node);
  const ids = renamed(node);
  parent.append(node);
  for (const shape of node.querySelectorAll('circle, ellipse, line, polygon, polyline, rect')) toPath(shape);
  const part = (id) => {
    const found = ids.has(id) && document.getElementById(ids.get(id));
    if (found) return found;
    throw new Error(`svgFile("${file}"): no element has the id ${id}. The ids are: ${[...ids.keys()].join(', ') || 'none'}`);
  };
  return { node, part };
}
