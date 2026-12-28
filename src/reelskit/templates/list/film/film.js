import { createFilm } from 'motion';
import { endingBlock } from './blocks/ending.js';
import { listBlock } from './blocks/list.js';
import { titleBlock } from './blocks/title.js';

const stage = document.getElementById('stage');
const scenes = [
  titleBlock(stage, { at: 0, duration: 3, heading: 'Sample: three things', text: 'Sample reason to watch' }),
  listBlock(stage, {
    at: 3,
    duration: 5,
    heading: 'Sample list',
    items: ['Sample first point', 'Sample second point', 'Sample third point'],
  }),
  endingBlock(stage, {
    at: 8,
    duration: 3,
    heading: 'Sample: save this',
    action: 'example.com',
    text: 'Sample ending',
  }),
];

createFilm({ duration: 11, scenes, ready: document.fonts.ready });
