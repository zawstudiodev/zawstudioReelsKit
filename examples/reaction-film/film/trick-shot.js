import { clamp, ease, lerp } from 'motion';
import { box, canvas, circle, CORAL, CREAM, INK, line, moved, shape, SUN, TEAL } from './drawing.js';

const [WIDTH, HEIGHT] = [1280, 720];
const FLOOR = 640;
const TRAMPOLINE = 588;
const RIM = 330;
const RADIUS = 34;

export const shot = await fetch('../data/shot.json').then((response) => response.json());

const [firstTouch, secondTouch] = shot.rim;
const [landing, hop, roll] = shot.floor;
const FLIGHTS = [
  { from: shot.bounce - 0.55, to: shot.bounce, x: [-60, 130], bottom: [454, FLOOR], rise: 40 },
  { from: shot.bounce, to: shot.trampoline, x: [130, 330], bottom: [FLOOR, TRAMPOLINE], rise: 150 },
  { from: shot.trampoline, to: firstTouch, x: [330, 838], bottom: [TRAMPOLINE, RIM], rise: 330 },
  { from: firstTouch, to: secondTouch, x: [838, 880], bottom: [RIM, RIM], rise: 130 },
  { from: secondTouch, to: shot.basket, x: [880, 872], bottom: [RIM, RIM], rise: 70 },
  { from: shot.basket, to: landing, x: [872, 872], bottom: [RIM, FLOOR], curve: ease.linear, fall: true },
  { from: landing, to: hop, x: [872, 930], bottom: [FLOOR, FLOOR], rise: 110 },
  { from: hop, to: roll, x: [930, 975], bottom: [FLOOR, FLOOR], rise: 45 },
  { from: roll, to: roll + 3.8, x: [975, 1180], bottom: [FLOOR, FLOOR], curve: ease.out },
];

export function ballAt(t) {
  const flight = FLIGHTS.find(({ to }) => t < to) ?? FLIGHTS.at(-1);
  const { from, to, x, bottom, rise = 0, curve = ease.linear, fall } = flight;
  const p = clamp((t - from) / (to - from));
  return {
    x: lerp(...x, curve(p)),
    y: lerp(...bottom, fall ? p * p : p) - 4 * rise * p * (1 - p) - RADIUS,
  };
}

function drawHall(pen) {
  shape(pen, box(0, 0, WIDTH, HEIGHT), TEAL);
  for (let x = 40; x < WIDTH; x += 160) shape(pen, box(x, 0, 60, FLOOR), '#2a8fa3');
  shape(pen, box(0, FLOOR, WIDTH, HEIGHT - FLOOR), CREAM);
  shape(pen, box(0, FLOOR, WIDTH, 8), INK);
}

function drawTrampoline(pen, t) {
  const dip = 32 * Math.exp(-((t - shot.trampoline - 0.05) ** 2) / 0.004);
  line(pen, `M250 ${FLOOR} L262 592 M410 ${FLOOR} L398 592`, 12);
  line(pen, `M240 ${TRAMPOLINE} Q330 ${TRAMPOLINE + dip} 420 ${TRAMPOLINE}`, 16, SUN);
}

function drawBoard(pen) {
  shape(pen, box(958, 170, 24, 200, 8), CREAM, 8);
  shape(pen, box(976, 250, 22, 390, 4), INK);
  line(pen, `M944 ${RIM} H960`, 14);
}

function drawBall(pen, { x, y }) {
  const seam = RADIUS - 5;
  moved(pen, { x, y, turn: x / 40 }, () => {
    shape(pen, circle(0, 0, RADIUS), CORAL, 7);
    line(pen, `M${-seam} 0 H${seam} M0 ${-seam} V${seam}`, 5);
  });
}

function netStrings(t, ball) {
  const after = Math.max(t - shot.basket - 0.05, 0);
  const swing = 18 * Math.exp(-3 * after) * Math.sin(18 * after);
  const isInside = t > shot.basket && t < landing;
  const bulge = isInside ? 14 * clamp(1 - Math.abs(ball.y - 410) / 90) : 0;
  const strings = Array.from({ length: 5 }, (_, i) => {
    const bottom = 822 + i * 25 + swing + (i - 2) * bulge * 0.6;
    return `M${800 + i * 36} 334 L${bottom} 440 `;
  });
  const knot = `M${812 + swing * 0.4 - bulge} 385 H${932 + swing * 0.4 + bulge}`;
  return {
    behind: strings.filter((_, i) => i % 2 === 0).join(''),
    before: strings.filter((_, i) => i % 2).join('') + knot,
  };
}

export function trickShot(parent) {
  const pen = canvas(parent, 'trick-shot', WIDTH, HEIGHT);
  return (t) => {
    const ball = ballAt(t);
    const net = netStrings(t, ball);
    drawHall(pen);
    drawTrampoline(pen, t);
    drawBoard(pen);
    line(pen, net.behind, 6, CREAM);
    drawBall(pen, ball);
    line(pen, net.before, 6, CREAM);
    line(pen, `M798 ${RIM} H946`, 14, CORAL);
  };
}
