const PLACES = {
  bottom: { position: '', top: '', bottom: '', translate: '' },
  middle: { position: 'absolute', top: '50%', bottom: 'auto', translate: '0 -50%' },
  top: { position: 'absolute', top: '16%', bottom: 'auto', translate: '' },
};
const SAMPLE_S = 0.2;
const EDGE_S = 0.001;
const VISIBLE = 0.05;
const BLOCKED_LOOK = '6px dashed #ff2d2d';
const lists = [];
let now = 0;

export const positionNames = Object.keys(PLACES);

export const filmTime = (t) => (now = t);

export function placedCaptions(blocks, positions) {
  const move = (name) => blocks.forEach(({ node }) => Object.assign(node.style, PLACES[name]));
  const list = { blocks, positions, move, scenes: [] };
  lists.push(list);
  move(positions[0]);
  return () => {
    const scene = list.scenes.find(({ from, to }) => now >= from && now < to);
    list.move(scene?.position ?? positions[0]);
    const marked = scene?.blocked && window.filmMarkBlocked;
    for (const { node } of blocks) node.style.outline = marked ? BLOCKED_LOOK : '';
  };
}

function shown(node) {
  if (getComputedStyle(node).visibility === 'hidden') return false;
  let opacity = 1;
  for (let part = node; part; part = part.parentElement) opacity *= Number(getComputedStyle(part).opacity);
  return opacity > VISIBLE;
}

function textRect(node) {
  const range = document.createRange();
  range.selectNodeContents(node);
  return range.getBoundingClientRect();
}

function overlap(a, b) {
  const width = Math.min(a.right, b.right) - Math.max(a.left, b.left);
  const height = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
  return Math.max(0, width) * Math.max(0, height);
}

function covered({ blocks }) {
  const kept = [...document.querySelectorAll('[data-keep-clear]')].filter(shown);
  const rects = kept.map((node) => node.getBoundingClientRect());
  let area = 0;
  for (const { node } of blocks) {
    if (node.style.display === 'none') continue;
    const text = textRect(node);
    for (const rect of rects) area += overlap(text, rect);
  }
  return area;
}

function moments(from, to) {
  const count = Math.ceil((to - from) / SAMPLE_S);
  return [...Array.from({ length: count }, (_, i) => from + i * SAMPLE_S), to - EDGE_S];
}

export function placeCaptions(seek, scenes, duration) {
  if (!lists.length) return;
  const borders = [...new Set([0, duration, ...scenes.flatMap(({ from, to }) => [from, to])])]
    .filter((time) => time >= 0 && time <= duration)
    .sort((a, b) => a - b);
  const blocked = [];
  for (let i = 1; i < borders.length; i += 1) {
    const [from, to] = [borders[i - 1], borders[i]];
    const areas = lists.map(({ positions }) => positions.map(() => 0));
    for (const t of moments(from, to)) {
      seek(t);
      lists.forEach((item, at) => {
        item.positions.forEach((name, place) => {
          item.move(name);
          areas[at][place] += covered(item);
        });
      });
    }
    lists.forEach((item, at) => {
      const least = Math.min(...areas[at]);
      item.scenes.push({ from, to, position: item.positions[areas[at].indexOf(least)], blocked: least > 0 });
      if (least > 0) blocked.push({ from, to });
    });
  }
  window.filmCaptionsBlocked = blocked;
  seek(0);
}
