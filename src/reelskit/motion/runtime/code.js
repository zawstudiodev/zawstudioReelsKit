import { el, lerp } from './motion.js';

const COLORS = {
  background: '#141821', name: '#e6e9ef', keyword: '#ff7ab2', string: '#a5d6a7', comment: '#8a93a6',
  number: '#ffcb6b', call: '#82aaff', punct: '#c3cad9', mark: '#ffffff1f',
};
const DIMMED = 0.3;
const RAMP = 0.25;

const part = (t, at, duration) => Math.min(1, Math.max(0, (t - at) / duration));
const smooth = (p) => p * p * (3 - 2 * p);

function mistake(data, { type, morph, highlight }, unknown) {
  if (!data?.versions?.length) return 'the second value must be the data that `reels code` wrote';
  if (unknown.length) return `there is no option '${unknown[0]}', use x, y, type, highlight, morph, theme`;
  if (type && !(type.duration > 0)) return 'type needs at and a duration above 0';
  if (morph && !(morph.duration > 0)) return 'morph needs at and a duration above 0';
  if (morph && data.versions.length < 2) return 'morph needs two versions, make the data with --before';
  if (highlight.some((mark) => !(mark.until > mark.at) || !Array.isArray(mark.lines)))
    return 'every highlight needs at, until after it and a list of lines';
  return '';
}

export function code(parent, data, options = {}) {
  const { x = 130, y = 400, type, morph, theme = {}, ...rest } = options;
  const { highlight: marks = [], ...others } = rest;
  const highlight = [marks].flat();
  const wrong = mistake(data, { type, morph, highlight }, Object.keys(others));
  if (wrong) throw new Error(`code(): ${wrong}`);
  const colors = { ...COLORS, ...theme };
  const line = data.size * 1.5;
  const [first, second = first] = data.versions;
  const node = el(parent, 'div.code');
  node.style.cssText = `position:absolute;left:${x}px;top:${y}px;width:${data.width}px;border-radius:24px;
    font:${data.size}px/${line}px ${theme.font ?? "ui-monospace, Consolas, 'DejaVu Sans Mono', monospace"};
    background:${colors.background};box-shadow:0 0 0 28px ${colors.background};white-space:pre`;
  const bars = Array.from({ length: Math.max(first.lines, second.lines) }, (_, row) => {
    const bar = el(node, 'div');
    bar.style.cssText = `position:absolute;left:-28px;right:-28px;top:${row * line}px;height:${line}px;
      background:${colors.mark};opacity:0`;
    return bar;
  });

  const tokens = new Map();
  const place = (version, side) => {
    let typed = 0;
    for (const [id, row, column, text, kind] of version.tokens) {
      const token = tokens.get(id) ?? tokens.set(id, { text, kind }).get(id);
      token[side] = { row, column, typed };
      typed += text.length;
    }
    return typed;
  };
  const length = place(first, 'old');
  place(second, 'new');
  for (const token of tokens.values()) {
    token.node = el(node, 'span');
    token.node.style.cssText = `position:absolute;left:0;top:0;color:${colors[token.kind] ?? colors.name}`;
  }

  return (t) => {
    const moved = morph ? smooth(part(t, morph.at, morph.duration)) : 0;
    const leaving = morph ? part(t, morph.at, morph.duration * 0.4) : 0;
    const coming = morph ? part(t, morph.at + morph.duration * 0.6, morph.duration * 0.4) : 0;
    const typed = type ? Math.floor(part(t, type.at, type.duration) * length) : length;
    const lit = highlight.map((mark) => ({
      lines: mark.lines,
      amount: part(t, mark.at, RAMP) * (1 - part(t, mark.until - RAMP, RAMP)),
    }));
    const strongest = Math.max(0, ...lit.map((mark) => mark.amount));
    const marked = (row) => Math.max(0, ...lit.filter((mark) => mark.lines.includes(row + 1)).map((m) => m.amount));
    for (const token of tokens.values()) {
      const from = token.old ?? token.new;
      const to = token.new ?? token.old;
      const row = lerp(from.row, to.row, moved);
      const column = lerp(from.column, to.column, moved);
      const present = !token.old ? coming : !token.new && morph ? 1 - leaving : 1;
      const written = token.old ? Math.max(0, typed - token.old.typed) : token.text.length;
      const current = moved < 0.5 ? from.row : to.row;
      token.node.textContent = token.text.slice(0, written);
      token.node.style.transform = `translate(${column}ch, ${row * line}px)`;
      token.node.style.opacity = present * lerp(1, DIMMED, Math.max(0, strongest - marked(current)));
    }
    const lines = Math.round(lerp(first.lines, second.lines, moved) * 1000) / 1000;
    node.style.height = `${lines * line}px`;
    bars.forEach((bar, row) => { bar.style.opacity = marked(row); });
  };
}
