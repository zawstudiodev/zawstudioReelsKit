import { brandColors } from './colors.js';
import { clamp, el, random } from './motion.js';

const PALETTE = ['#ffd400', '#2f6fed', '#ff5a5f', '#2ec4a6', '#ffffff'];
const FADE_IN_S = 0.5;
const SHAPES = ['rect', 'circle', 'line'];
const PRESETS = {
  confetti: { count: 160, shape: 'rect', gravity: 900, drag: 2.2, speed: [500, 1700], fan: [-160, -20], life: [2.5, 3.5], size: [14, 26], from: [0.5, 0.34], opacity: 1 },
  sparks: { count: 90, shape: 'line', gravity: 600, drag: 3, speed: [400, 1500], fan: [-180, 180], life: [0.3, 0.9], size: [3, 6], from: [0.5, 0.5], opacity: 1 },
  dust: { palette: ['#fff4d6'], count: 120, shape: 'circle', gravity: -8, speed: [6, 28], size: [2, 6], sway: 24, opacity: 0.4 },
  snow: { palette: ['#ffffff'], count: 220, shape: 'circle', gravity: 140, speed: [0, 60], size: [4, 10], sway: 30, opacity: 0.75 },
};
const STYLE = '<style>:where(canvas.particles) { position: absolute; inset: 0; width: 100%; height: 100%; z-index: -1; pointer-events: none }</style>';

const between = ([low, high], share) => low + (high - low) * share;
const around = (value, size) => ((value % size) + size) % size;
const isPlace = (value) => Array.isArray(value) && value.length === 2 && value.every(Number.isFinite);

function mistake({ preset, count, at, seed, shape, gravity, from, colors, front }, unknown) {
  if (unknown.length) return `there is no option '${unknown[0]}', use preset, count, at, seed, shape, gravity, from, colors, front`;
  if (!Object.hasOwn(PRESETS, preset)) return `preset must be one of: ${Object.keys(PRESETS).join(', ')}`;
  if (!Number.isInteger(count) || count < 1 || count > 5000) return 'count must be a whole number from 1 to 5000';
  if (!Number.isFinite(at)) return 'at must be a number of seconds';
  if (!Number.isInteger(seed)) return 'seed must be a whole number';
  if (!SHAPES.includes(shape)) return `shape must be one of: ${SHAPES.join(', ')}`;
  if (!Number.isFinite(gravity)) return 'gravity must be a number of px per second squared';
  if (!isPlace(from)) return 'from must be [x, y] as shares of the width and the height';
  if (!Array.isArray(colors) || !colors.length) return 'colors must be a list of CSS colors';
  return typeof front === 'boolean' ? '' : 'front must be true or false';
}

function burst(look, item, tau, width, height) {
  const [a, b, c, d, e] = item.random;
  const life = between(look.life, c);
  if (tau >= life) return null;
  const angle = (between(look.fan, a) * Math.PI) / 180;
  const speed = between(look.speed, b);
  const drag = look.drag;
  const slowed = (1 - Math.exp(-drag * tau)) / drag;
  const fall = look.gravity / drag;
  const vx = speed * Math.cos(angle);
  const vy = speed * Math.sin(angle);
  const decay = Math.exp(-drag * tau);
  return {
    x: look.from[0] * width + vx * slowed,
    y: look.from[1] * height + (vy - fall) * slowed + fall * tau,
    vx: vx * decay,
    vy: fall + (vy - fall) * decay,
    turn: (d * 2 - 1) * 9 * tau + e * 6.3,
    alpha: clamp((life - tau) / (life * 0.3)),
  };
}

function drift(look, item, tau, width, height) {
  const [a, b, c, d, e] = item.random;
  const size = between(look.size, d);
  const speed = between(look.speed, c) * (e < 0.5 ? -1 : 1);
  const sway = look.sway * Math.sin(tau * (0.6 + c) + e * 6.3);
  const depth = size / look.size[1];
  return {
    x: around(a * width + speed * tau * 0.5 + sway, width + 2 * size) - size,
    y: around(b * height + (look.gravity * depth + speed * 0.3) * tau, height + 2 * size) - size,
    vx: 0,
    vy: look.gravity,
    turn: 0,
    alpha: clamp(tau / FADE_IN_S),
  };
}

function shapeOf(paper, shape, size, { vx, vy, turn }) {
  if (shape === 'circle') {
    paper.beginPath();
    paper.arc(0, 0, size / 2, 0, 2 * Math.PI);
    paper.fill();
  } else if (shape === 'line') {
    paper.rotate(Math.atan2(vy, vx));
    const length = Math.max(size, Math.hypot(vx, vy) * 0.04);
    paper.fillRect(-length, -size / 2, length, size);
  } else {
    paper.rotate(turn);
    paper.scale(1, Math.max(0.15, Math.abs(Math.cos(turn * 1.7))));
    paper.fillRect(-size / 2, -size / 3, size, (size * 2) / 3);
  }
}

function draw(canvas, look, items, t) {
  const width = canvas.offsetWidth;
  const height = canvas.offsetHeight;
  const density = window.devicePixelRatio;
  if (!width || !height) return;
  const [across, down] = [Math.round(width * density), Math.round(height * density)];
  if (canvas.width !== across || canvas.height !== down) Object.assign(canvas, { width: across, height: down });
  const paper = canvas.getContext('2d');
  paper.setTransform(1, 0, 0, 1, 0, 0);
  paper.clearRect(0, 0, across, down);
  const tau = t - look.at;
  if (tau < 0) return;
  for (const item of items) {
    const place = (look.life ? burst : drift)(look, item, tau, width, height);
    if (!place) continue;
    paper.setTransform(density, 0, 0, density, place.x * density, place.y * density);
    paper.globalAlpha = look.opacity * place.alpha;
    paper.fillStyle = paper.strokeStyle = item.color;
    shapeOf(paper, look.shape, between(look.size, item.random[3]), place);
  }
}

export function particles(parent, { preset = 'confetti', ...options } = {}) {
  const base = PRESETS[preset] ?? PRESETS.confetti;
  const {
    count = base.count,
    at = 0,
    seed = 1,
    shape = base.shape,
    gravity = base.gravity,
    from = base.from ?? [0.5, 0.5],
    colors = brandColors(base.palette ?? PALETTE),
    front = false,
    ...others
  } = options;
  const wrong = mistake({ preset, count, at, seed, shape, gravity, from, colors, front }, Object.keys(others));
  if (wrong) throw new Error(`particles(): ${wrong}`);
  if (!document.querySelector('canvas.particles')) document.head.insertAdjacentHTML('afterbegin', STYLE);
  const canvas = el(parent, 'canvas.particles');
  parent.style.isolation = 'isolate';
  if (front) canvas.style.zIndex = 1;
  const look = { ...base, at, shape, gravity, from };
  const items = Array.from({ length: count }, (_, i) => ({
    random: Array.from({ length: 5 }, (__, part) => random(seed * 9973 + i * 7 + part * 0.173)),
    color: colors[i % colors.length],
  }));
  return (t) => draw(canvas, look, items, t);
}
