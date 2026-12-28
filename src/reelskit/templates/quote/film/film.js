import { createFilm } from 'motion';
import { endingBlock } from './blocks/ending.js';
import { quoteBlock } from './blocks/quote.js';

const stage = document.getElementById('stage');
const scenes = [
  quoteBlock(stage, { at: 0, duration: 5, quote: 'Sample quote. Put your own words here.', author: 'Sample author' }),
  endingBlock(stage, {
    at: 5,
    duration: 3,
    heading: 'Sample: read more',
    action: 'example.com',
    text: 'Sample ending',
  }),
];

createFilm({ duration: 8, scenes, ready: document.fonts.ready });
