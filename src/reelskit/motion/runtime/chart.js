import { address } from './clip.js';
import { note, waitFor } from './loading.js';
import { clamp, ease, el, lerp, svg, tween } from './motion.js';

const TYPES = ['bar', 'line', 'ring', 'counter'];
const STAGGER_S = 0.12;
const RING = 'M300 40A260 260 0 1 1 299.99 40';
const STYLE = `<style class="chart-look">
:where(.chart) {
  --chart-ink: currentColor; --chart-accent: var(--brand-accent, #ffd400);
  --chart-muted: color-mix(in srgb, currentColor 35%, transparent);
  position: absolute; left: 150px; right: 150px; top: 20%; bottom: 36%;
  display: flex; flex-direction: column; gap: 24px; font-size: 40px; line-height: 1.3; font-variant-numeric: tabular-nums;
}
:where(.chart-source) { font-size: 28px; opacity: 0.75; overflow-wrap: anywhere }
:where(.chart-body) { position: relative; flex: 1; min-height: 0 }
:where(.chart-bars) { display: flex; align-items: stretch; gap: 16px; height: 100% }
:where(.chart-column) { flex: 1; display: flex; flex-direction: column; justify-content: flex-end; min-width: 0; text-align: center }
:where(.chart-track) { flex: 1; display: flex; flex-direction: column; justify-content: flex-end; min-height: 0 }
:where(.chart-value, .chart-label) { white-space: nowrap }
:where(.chart-bar) { border-radius: 10px 10px 0 0; background: var(--chart-muted) }
:where(.chart-column.highlight .chart-bar) { background: var(--chart-accent) }
:where(.chart-column.highlight) { font-weight: 800 }
:where(.chart-body > svg) { width: 100%; height: 100%; overflow: visible; fill: currentColor; font-size: 40px; text-anchor: middle }
:where(.chart-counter) { display: grid; place-content: center; height: 100%; text-align: center }
:where(.chart-number) { font-size: 200px; font-weight: 800; line-height: 1.1; white-space: nowrap }
:where(.chart-legend) { display: flex; flex-wrap: wrap; justify-content: center; gap: 8px 32px }
:where(.chart-key)::before {
  content: ''; display: inline-block; width: 28px; height: 28px; margin-right: 12px; background: var(--key);
}
</style>`;

function cells(line) {
  const found = [...line.matchAll(/("(?:[^"]|"")*"|[^,]*)(?:,|$)/g)].map(([, cell]) => cell.trim());
  return found.map((cell) => (cell.startsWith('"') ? cell.slice(1, -1).replaceAll('""', '"') : cell));
}

export function readTable(text) {
  const lines = text.replace(/^\uFEFF/, '').split(/\r?\n/).filter((line) => line.trim());
  const notes = lines.filter((line) => line.startsWith('#'));
  const source = notes.map((line) => /^#\s*source\s*:(.*)$/i.exec(line)?.[1].trim()).find(Boolean) ?? '';
  const [, ...records] = lines.filter((line) => !line.startsWith('#'));
  let digits = 0;
  const rows = records.map((line) => {
    const [label, raw = ''] = cells(line);
    const value = Number(raw);
    if (!raw || !Number.isFinite(value)) throw new Error(`the value of '${label}' must be a number with a dot, not '${raw}'`);
    digits = Math.max(digits, raw.split('.')[1]?.length ?? 0);
    return { label, value };
  });
  if (!rows.length) throw new Error('the file needs a header line and at least one row of label,value');
  return { source, rows, digits };
}

export function numbers(lang, digits) {
  const format = new Intl.NumberFormat(lang, {
    useGrouping: 'always',
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  return (value) => format.format(value);
}

const shade = (i, count) => `color-mix(in srgb, currentColor ${Math.round(90 - (65 * i) / count)}%, transparent)`;

function bars(body, { rows }, look) {
  if (rows.some(({ value }) => value < 0)) throw new Error('chart(): a bar chart takes values of 0 or more');
  const top = Math.max(...rows.map(({ value }) => value)) || 1;
  const row = el(body, 'div.chart-bars');
  const columns = rows.map(({ label, value }, i) => {
    const column = el(row, label === look.highlight ? 'div.chart-column.highlight' : 'div.chart-column');
    const track = el(column, 'div.chart-track');
    const number = el(track, 'div.chart-value');
    const bar = el(track, 'div.chart-bar');
    el(column, 'div.chart-label').textContent = label;
    return { number, bar, value, share: value / top, at: i * STAGGER_S };
  });
  return (t) => {
    for (const { number, bar, value, share, at } of columns) {
      const grown = tween(t, at, look.duration);
      bar.style.height = `calc((100% - 60px) * ${share * grown})`;
      number.textContent = look.text(value * grown);
    }
  };
}

function line(body, { rows }, look) {
  const width = body.clientWidth;
  const height = body.clientHeight;
  const low = Math.min(0, ...rows.map(({ value }) => value));
  const high = Math.max(...rows.map(({ value }) => value));
  const points = rows.map(({ label, value }, i) => ({
    label,
    value,
    x: rows.length > 1 ? 60 + ((width - 120) * i) / (rows.length - 1) : width / 2,
    y: height - 80 - ((height - 160) * (value - low)) / (high - low || 1),
  }));
  const drawing = svg(body, 'svg', { viewBox: `0 0 ${width} ${height}` });
  const path = svg(drawing, 'polyline', {
    points: points.map(({ x, y }) => `${x},${y}`).join(' '),
    fill: 'none',
    stroke: 'var(--chart-accent)',
    'stroke-width': 10,
    'stroke-linejoin': 'round',
    'stroke-linecap': 'round',
    pathLength: 1,
    'stroke-dasharray': 1,
  });
  const marks = points.map(({ label, value, x, y }, i) => {
    const mark = svg(drawing, 'g');
    const chosen = label === look.highlight;
    svg(mark, 'circle', { cx: x, cy: y, r: chosen ? 18 : 10, fill: chosen ? 'var(--chart-accent)' : 'currentColor' });
    svg(mark, 'text', { x, y: y - 44 }).textContent = look.text(value);
    svg(drawing, 'text', { x, y: height - 8 }).textContent = label;
    return { mark, at: rows.length > 1 ? i / (rows.length - 1) : 0 };
  });
  return (t) => {
    const drawn = ease.inOut(clamp(t / look.duration));
    path.style.strokeDashoffset = 1 - drawn;
    path.style.opacity = drawn > 0 ? 1 : 0;
    for (const { mark, at } of marks) mark.style.opacity = drawn > 0 ? clamp((drawn - at) * 8 + 1) : 0;
  };
}

function ring(body, { rows }, look) {
  const total = rows.reduce((sum, { value }) => sum + value, 0);
  if (rows.some(({ value }) => value < 0) || total <= 0) throw new Error('chart(): a ring takes values of 0 or more');
  const chosen = rows.find(({ label }) => label === look.highlight) ?? rows[0];
  const drawing = svg(body, 'svg', { viewBox: '0 0 600 600' });
  let before = 0;
  const parts = rows.map((row, i) => {
    const share = row.value / total;
    const color = row === chosen ? 'var(--chart-accent)' : shade(i, rows.length);
    const part = svg(drawing, 'path', { d: RING, fill: 'none', pathLength: 1, 'stroke-width': row === chosen ? 76 : 60 });
    part.style.stroke = color;
    const start = before;
    before += share;
    return { part, share, start, color, label: row.label };
  });
  const middle = svg(drawing, 'text', { x: 300, y: 325, 'font-size': 84, 'font-weight': 800 });
  const legend = el(body.parentElement, 'div.chart-legend');
  body.after(legend);
  for (const { label, color } of parts) {
    const key = el(legend, 'span.chart-key');
    key.textContent = label;
    key.style.setProperty('--key', color);
  }
  return (t) => {
    const drawn = ease.inOut(clamp(t / look.duration));
    for (const { part, share, start } of parts) {
      const length = clamp(drawn - start, 0, share);
      part.style.strokeDasharray = `${length} 1`;
      part.style.strokeDashoffset = -start;
      part.style.display = length > 0 ? '' : 'none';
    }
    middle.textContent = look.text(chosen.value * drawn);
  };
}

function counter(body, { rows }, look) {
  const row = rows.find(({ label }) => label === look.highlight) ?? rows.at(-1);
  const box = el(body, 'div.chart-counter');
  const number = el(box, 'div.chart-number');
  el(box, 'div.chart-label').textContent = row.label;
  number.textContent = look.text(row.value);
  const size = Math.min(200, (200 * body.clientWidth) / number.scrollWidth);
  number.style.fontSize = `${size}px`;
  return (t) => {
    const counted = tween(t, 0, look.duration);
    number.textContent = look.text(counted === 1 ? row.value : lerp(0, row.value, counted));
  };
}

const DRAWN = { bar: bars, line, ring, counter };

function mistake(data, { type, at, duration }, unknown) {
  if (typeof data !== 'string' || !data) return 'the second value must be the path of a CSV file';
  if (unknown.length) return `there is no option '${unknown[0]}', use type, highlight, at, duration, lang`;
  if (!TYPES.includes(type)) return `type must be one of: ${TYPES.join(', ')}`;
  if (!Number.isFinite(at)) return 'at must be a number of seconds';
  return duration > 0 ? '' : 'duration must be a number of seconds above 0';
}

export function chart(parent, data, { type = 'bar', highlight, at = 0, duration = 1.2, lang, ...others } = {}) {
  const wrong = mistake(data, { type, at, duration }, Object.keys(others));
  if (wrong) throw new Error(`chart(): ${wrong}`);
  if (!document.querySelector('style.chart-look')) document.head.insertAdjacentHTML('afterbegin', STYLE);
  const node = el(parent, `div.chart.chart-of-${type}`);
  let update = () => {};
  let last = 0;
  const build = async () => {
    const response = await fetch(address(data));
    if (!response.ok) throw new Error(`chart(): cannot load ${data} (status ${response.status})`);
    const table = readTable(await response.text());
    if (highlight !== undefined && !table.rows.some(({ label }) => label === highlight)) {
      throw new Error(`chart(): there is no row '${highlight}' in ${data}`);
    }
    await document.fonts.ready;
    const body = el(node, 'div.chart-body');
    const text = numbers(lang ?? (document.documentElement.lang || 'en'), table.digits);
    update = DRAWN[type](body, table, { highlight, duration, text });
    if (table.source) el(node, 'div.chart-source').textContent = table.source;
    else note(`chart(): ${data} names no source, add the line '# source: ...' at its start`);
    update(last);
  };
  waitFor(build());
  return (t) => {
    last = t - at;
    node.style.visibility = t >= at ? '' : 'hidden';
    update(last);
  };
}
