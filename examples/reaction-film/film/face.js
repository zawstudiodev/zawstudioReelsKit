import { clamp, tween } from 'motion';
import { box, canvas, circle, CORAL, CREAM, INK, line, moved, shape, SUN, TEAL, WHITE } from './drawing.js';
import { ballAt, shot } from './trick-shot.js';

const [WIDTH, HEIGHT] = [720, 1280];
const SKIN = '#f2ae84';
const HAIR = '#5a2a1e';
const MOUTH = '#7a1f1a';
const SIDES = [-1, 1];
const BLINKS = [-0.9, -0.15, 1.55];

const smooth = (p) => p * p * (3 - 2 * p);

function moodAt(t) {
  const ball = ballAt(t);
  const cheering = Math.max(t - shot.basket - 0.05, 0);
  const joy = tween(t, shot.basket + 0.05, 0.25, smooth);
  return {
    joy,
    cheering,
    worry: tween(t, shot.rim[0] - 0.15, 0.25, smooth) * (1 - tween(t, shot.basket, 0.12, smooth)),
    jump: joy * Math.abs(Math.sin(7 * cheering)) * 34 * Math.exp(-0.5 * cheering),
    lookX: clamp((ball.x - 640) / 420, -1, 1),
    lookY: clamp((ball.y - 420) / 260, -1, 1),
    isBlinking: BLINKS.some((at) => Math.abs(t - at) < 0.06),
  };
}

function drawConfetti(pen, cheering) {
  for (let i = 0; i < 26; i += 1) {
    const age = cheering - (i % 5) * 0.05;
    const x = 360 + Math.sin(i * 2.4) * (150 + i * 14) * Math.min(age * 2.2, 1.15);
    const y = 700 - 640 * age + 520 * age * age + (i % 7) * 40;
    const color = [CORAL, TEAL, CREAM][i % 3];
    if (age > 0) moved(pen, { x, y, turn: i + age * 5 }, () => shape(pen, box(-14, -8, 28, 16), color));
  }
}

function drawBody(pen, { joy }) {
  shape(pen, box(150, 1010, 420, 420, 130), TEAL, 10);
  shape(pen, box(305, 900, 110, 150, 40), '#e59a6f', 10);
  if (!joy) return;
  const hand = 900 - 60 * joy;
  for (const side of SIDES) {
    const arm = `M${360 + side * 190} 1120 L${360 + side * 275} ${hand}`;
    line(pen, arm, 78);
    line(pen, arm, 58, TEAL);
    shape(pen, circle(360 + side * 278, hand - 50, 44), SKIN, 10);
  }
}

function drawEye(pen, side, { joy, worry, lookX, lookY, isBlinking }) {
  moved(pen, { x: side * 82, y: -10, sy: isBlinking ? 0.1 : 1 }, () => {
    shape(pen, circle(0, 0, 50 * (1 + 0.22 * worry - 0.1 * joy)), WHITE, 9);
    shape(pen, circle(lookX * 24, lookY * 22, 23), INK);
    shape(pen, circle(lookX * 24 - 7, lookY * 22 - 8, 7), WHITE);
  });
  const brow = -84 - 34 * worry - 20 * joy;
  const [outside, inside] = [brow + 6 + 10 * worry, brow + 4 - 8 * worry];
  line(pen, `M${side * 125} ${outside} L${side * 80} ${brow - 6} L${side * 42} ${inside}`, 17, HAIR);
}

function drawMouth(pen, { joy, worry }) {
  if (joy > 0.05) {
    const laugh = `M-88 106 Q0 128 88 106 C80 ${106 + 110 * joy} -80 ${106 + 110 * joy} -88 106 Z`;
    pen.save();
    pen.clip(new Path2D(laugh));
    shape(pen, laugh, MOUTH);
    shape(pen, circle(0, 215, 52), CORAL);
    shape(pen, box(-90, 90, 180, 36), WHITE);
    pen.restore();
    line(pen, laugh, 10);
  } else if (worry > 0.3) {
    moved(pen, { y: 138, sy: 1.25 }, () => shape(pen, circle(0, 0, 26 * worry), MOUTH, 9));
  } else {
    line(pen, 'M-44 128 L0 136 L44 126', 10);
  }
}

function drawHead(pen, mood) {
  for (const side of SIDES) shape(pen, circle(side * 196, 10, 38), SKIN, 10);
  shape(pen, box(-190, -230, 380, 460, 180), SKIN, 10);
  const hair = 'M-196 -60 C-240 -330 240 -340 196 -60 C150 -170 20 -120 -60 -170 C-100 -120 -170 -130 -196 -60 Z';
  shape(pen, hair, HAIR, 10);
  for (const side of SIDES) {
    drawEye(pen, side, mood);
    shape(pen, circle(side * 128, 78, 26), 'rgba(255, 90, 60, 0.35)');
  }
  line(pen, 'M-6 40 L8 62 L-10 66', 9, '#b9653f');
  drawMouth(pen, mood);
}

export function face(parent) {
  const pen = canvas(parent, 'face', WIDTH, HEIGHT);
  return (t) => {
    const mood = moodAt(t);
    shape(pen, box(0, 0, WIDTH, HEIGHT), SUN);
    shape(pen, circle(360, 620, 470), '#ffd666');
    drawConfetti(pen, mood.cheering);
    moved(pen, { x: mood.lookX * 14, y: 10 * mood.worry - mood.jump }, () => {
      drawBody(pen, mood);
      moved(pen, { x: 360, y: 700, turn: mood.lookX * 0.07 }, () => drawHead(pen, mood));
    });
  };
}
