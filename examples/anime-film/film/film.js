import { createTimeline, splitText, stagger } from 'animejs';
import { createFilm, el, fromTimeline } from 'motion';

const GRID = [15, 7];

await document.fonts.load("100px 'Archivo Black'");
const { words } = splitText('.title', { words: { wrap: 'clip' } });
const dots = Array.from({ length: GRID[0] * GRID[1] }, () => el(document.querySelector('.grid'), 'div.dot'));
const wave = (step, options) => stagger(step, { grid: GRID, from: 'center', ...options });

const timeline = createTimeline({ autoplay: false })
  .add(words, { y: { from: '110%' }, duration: 700, ease: 'outExpo', delay: stagger(90) }, 100)
  .add(dots, { scale: { from: 0 }, duration: 600, ease: 'outBack', delay: wave(60) }, 300)
  .add(dots, { y: [0, -46, 0], backgroundColor: ['#ffc93c', '#ff5a3c', '#ffc93c'], duration: 900, ease: 'inOutSine', delay: wave(70) }, 1500)
  .add(dots, { rotate: 45, borderRadius: '12%', duration: 600, ease: 'inOutQuad', delay: wave(50) }, 2900)
  .add(words, { y: '-110%', duration: 350, ease: 'inQuad', delay: stagger(40) }, 4300)
  .init();

createFilm({ duration: 5, scenes: [], always: fromTimeline(timeline) });
