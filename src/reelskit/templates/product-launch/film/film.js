import { createFilm } from 'motion';
import { appScreenBlock } from './blocks/app-screen.js';
import { endingBlock } from './blocks/ending.js';
import { priceBlock } from './blocks/price.js';
import { titleBlock } from './blocks/title.js';

const stage = document.getElementById('stage');
const scenes = [
  titleBlock(stage, { at: 0, duration: 3, heading: 'Sample product is here', text: 'Sample line about what it does' }),
  appScreenBlock(stage, { at: 3, duration: 4, heading: 'Sample screen', url: 'example.com' }),
  priceBlock(stage, {
    at: 7,
    duration: 3,
    heading: 'Sample offer',
    price: '49 EUR',
    old: '79 EUR',
    text: 'Sample price for the first week',
  }),
  endingBlock(stage, {
    at: 10,
    duration: 3,
    heading: 'Sample: get it today',
    action: 'example.com',
    text: 'Sample ending',
  }),
];

createFilm({ duration: 13, scenes, ready: document.fonts.ready });
