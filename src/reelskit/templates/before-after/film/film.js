import { createFilm } from 'motion';
import { beforeAfterBlock } from './blocks/before-after.js';
import { endingBlock } from './blocks/ending.js';
import { reviewBlock } from './blocks/review.js';
import { titleBlock } from './blocks/title.js';

const stage = document.getElementById('stage');
const scenes = [
  titleBlock(stage, { at: 0, duration: 3, heading: 'Sample makeover', text: 'Sample line about the change' }),
  beforeAfterBlock(stage, {
    at: 3,
    duration: 5,
    heading: 'Sample change',
    before: 'Sample: before',
    after: 'Sample: after',
  }),
  reviewBlock(stage, { at: 8, duration: 4, text: 'Sample review: a clear difference.', author: 'Sample customer' }),
  endingBlock(stage, {
    at: 12,
    duration: 3,
    heading: 'Sample: book a visit',
    action: 'example.com',
    text: 'Sample ending',
  }),
];

createFilm({ duration: 15, scenes, ready: document.fonts.ready });
