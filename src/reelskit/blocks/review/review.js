import { el, pose, reveal, spring, svg, tween } from 'motion';
import { open, read, rise, scene, words, write, writeAll } from './base.js';
import style from './review.css' with { type: 'css' };

const STAR = '12,1.5 15.2,8.3 22.6,9.2 17.2,14.3 18.6,21.7 12,18.1 5.4,21.7 6.8,14.3 1.4,9.2 8.8,8.3';
const STARS = 5;

function starRow(parent, name) {
  const row = svg(parent, 'svg', { viewBox: `0 0 ${24 * STARS} 24`, class: `review-row review-${name}` });
  for (let i = 0; i < STARS; i += 1) svg(row, 'polygon', { points: STAR, transform: `translate(${24 * i} 0)` });
  return row;
}

export function review(stage, options) {
  const settings = read('review', options, { length: 5, text: null, author: null, stars: STARS, source: '' });
  const block = open(stage, style, settings);
  const card = el(block.content, 'div.review-card');
  const stars = el(card, 'div.review-stars');
  starRow(stars, 'empty');
  const full = starRow(stars, 'full');
  const text = words(write(card, 'blockquote.review-text', settings.text));
  const person = writeAll(card, [
    ['p.review-author', settings.author],
    ['p.block-small', settings.source],
  ]);

  return scene(block, settings, (t) => {
    const part = (settings.stars / STARS) * tween(t, 0.45, 1);
    pose(card, { y: 160 * (1 - spring(t, 0, 0.9, 6)), rz: 3 * (1 - tween(t, 0, 0.9)), o: tween(t, 0, 0.25) });
    full.style.clipPath = `inset(0px ${100 - part * 100}% 0px 0px)`;
    reveal(text, t, { at: 0.6, stagger: 0.04 });
    person.forEach((node, i) => rise(node, t, 1.3 + i * 0.1));
  });
}
