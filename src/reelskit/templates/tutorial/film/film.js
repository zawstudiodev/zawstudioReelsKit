import { createFilm } from 'motion';
import { beforeAfterBlock } from './blocks/before-after.js';
import { endingBlock } from './blocks/ending.js';
import { stepsBlock } from './blocks/steps.js';
import { titleBlock } from './blocks/title.js';

const stage = document.getElementById('stage');
const scenes = [
  titleBlock(stage, { at: 0, duration: 3, heading: 'Sample how-to', text: 'Sample promise of the result' }),
  stepsBlock(stage, {
    at: 3,
    duration: 5,
    heading: 'Sample steps',
    steps: ['Sample first step', 'Sample second step', 'Sample third step'],
  }),
  beforeAfterBlock(stage, {
    at: 8,
    duration: 4,
    heading: 'Sample result',
    before: 'Sample: before',
    after: 'Sample: after',
  }),
  endingBlock(stage, { at: 12, duration: 3, heading: 'Sample: try it', action: 'example.com', text: 'Sample ending' }),
];

createFilm({ duration: 15, scenes, ready: document.fonts.ready });
