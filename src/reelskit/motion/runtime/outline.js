const SVG = 'http://www.w3.org/2000/svg';
const NUMBER = '([-+]?(?:\\d+\\.?\\d*|\\.\\d+)(?:e[-+]?\\d+)?)';
const COMMANDS = /([mlhvcsqtaz])([^mlhvcsqtaz]*)/gi;
const COUNTS = { m: 2, l: 2, h: 1, v: 1, c: 6, s: 4, q: 4, t: 2 };

const pattern = (parts) => new RegExp(parts.join('[\\s,]*'), 'gi');
const numbers = (count) => Array(count).fill(NUMBER);
const STEPS = {
  ...Object.fromEntries(Object.entries(COUNTS).map(([letter, count]) => [letter, pattern(numbers(count))])),
  a: pattern([...numbers(3), '([01])', '([01])', ...numbers(2)]),
};

const REWRITTEN = {
  H: ([x], { at }) => ['L', [x, at[1]]],
  V: ([y], { at }) => ['L', [at[0], y]],
  S: (values, pen) => ['C', [...mirrored(pen, 'C'), ...values]],
  T: (values, pen) => ['Q', [...mirrored(pen, 'Q'), ...values]],
};

function mirrored({ at, last, control }, kind) {
  return last === kind ? [2 * at[0] - control[0], 2 * at[1] - control[1]] : at;
}

export function pathOf(d) {
  const node = document.createElementNS(SVG, 'path');
  node.setAttribute('d', d);
  return node;
}

function shifted(letter, values, [x, y]) {
  if (letter === 'v') return values.map((value) => value + y);
  const first = letter === 'a' ? 5 : 0;
  return values.map((value, i) => (i < first ? value : value + ((i - first) % 2 ? y : x)));
}

function* steps(d, pen) {
  for (const [, letter, text] of d.matchAll(COMMANDS)) {
    const [kind, small] = [letter.toUpperCase(), letter.toLowerCase()];
    if (kind === 'Z') yield ['Z', pen.start];
    else {
      const groups = [...text.matchAll(STEPS[small])].map((group) => group.slice(1).map(Number));
      for (const [i, group] of groups.entries()) {
        const values = letter === kind ? group : shifted(small, group, pen.at);
        yield kind === 'M' && i ? ['L', values] : [kind, values];
      }
    }
  }
}

function extend(pen, kind, values) {
  const [command, all] = REWRITTEN[kind]?.(values, pen) ?? [kind, values];
  const node = pathOf(`M${pen.at}${command}${all}`);
  const { contour } = pen;
  contour.parts.push({ node, from: contour.length });
  contour.length += node.getTotalLength();
  contour.d += `${command}${all}`;
  Object.assign(pen, { at: all.slice(-2), last: command, control: all.slice(-4, -2) });
}

export function contours(d) {
  const found = [];
  const pen = { at: [0, 0], start: [0, 0], last: '', control: [0, 0] };
  const open = () => found.push((pen.contour = { d: `M${pen.start}`, parts: [], length: 0, isClosed: false }));
  for (const [kind, values] of steps(d, pen)) {
    if (kind === 'M') Object.assign(pen, { at: values, start: values, last: '' });
    if (kind === 'M' || !pen.contour) open();
    if (kind === 'Z') {
      if (pen.at.some((value, i) => value !== values[i])) extend(pen, 'L', values);
      Object.assign(pen.contour, { isClosed: true, d: `${pen.contour.d}Z` });
      Object.assign(pen, { contour: undefined, last: '' });
    } else if (kind !== 'M') extend(pen, kind, values);
  }
  return found.filter(({ parts, isClosed }) => parts.length || isClosed);
}

export function pointAt({ parts, length }, share) {
  const distance = Math.min(1, Math.max(0, share)) * length;
  const { node, from } = parts.findLast((part) => part.from <= distance);
  const { x, y } = node.getPointAtLength(distance - from);
  return [x, y];
}
