import { el } from 'motion';

export const INK = '#14120f';
export const CREAM = '#f3ead7';
export const CORAL = '#ff5a3c';
export const SUN = '#ffc93c';
export const TEAL = '#1f7a8c';
export const WHITE = '#ffffff';

const SHARPNESS = 2;

export function canvas(parent, name, width, height) {
  const node = el(parent, `canvas.${name}`);
  Object.assign(node, { width: width * SHARPNESS, height: height * SHARPNESS });
  const pen = node.getContext('2d');
  pen.scale(SHARPNESS, SHARPNESS);
  pen.lineCap = 'round';
  pen.lineJoin = 'round';
  return pen;
}

export function circle(x, y, radius) {
  const path = new Path2D();
  path.arc(x, y, radius, 0, 2 * Math.PI);
  return path;
}

export function box(x, y, width, height, radius = 0) {
  const path = new Path2D();
  path.roundRect(x, y, width, height, radius);
  return path;
}

export function line(pen, path, width, color = INK) {
  Object.assign(pen, { lineWidth: width, strokeStyle: color });
  pen.stroke(new Path2D(path));
}

export function shape(pen, path, color, outline = 0) {
  pen.fillStyle = color;
  pen.fill(new Path2D(path));
  if (outline) line(pen, path, outline);
}

export function moved(pen, { x = 0, y = 0, turn = 0, sx = 1, sy = 1 }, draw) {
  pen.save();
  pen.translate(x, y);
  pen.rotate(turn);
  pen.scale(sx, sy);
  draw();
  pen.restore();
}
