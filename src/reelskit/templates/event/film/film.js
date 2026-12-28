import { createFilm } from 'motion';
import { counterBlock } from './blocks/counter.js';
import { endingBlock } from './blocks/ending.js';
import { listBlock } from './blocks/list.js';
import { titleBlock } from './blocks/title.js';

const stage = document.getElementById('stage');
const scenes = [
  titleBlock(stage, { at: 0, duration: 3, heading: 'Sample event', text: 'Sample date and place' }),
  counterBlock(stage, { at: 3, duration: 3, value: 120, suffix: '', text: 'Sample seats' }),
  listBlock(stage, {
    at: 6,
    duration: 5,
    heading: 'Sample programme',
    items: ['Sample talk', 'Sample workshop', 'Sample party'],
  }),
  endingBlock(stage, { at: 11, duration: 3, heading: 'Sample: sign up', action: 'example.com', text: 'Sample ending' }),
];

createFilm({ duration: 14, scenes, ready: document.fonts.ready });
