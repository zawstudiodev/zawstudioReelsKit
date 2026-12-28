import { createFilm, el, reveal, scene3d, split } from 'motion';

const root = el(document.getElementById('stage'), 'section.scene');
const title = el(root, 'h1', 'One simple bottle');
const letters = split(title);
const stand = el(root, 'div.stand');
const turn = scene3d(stand, { model: '../../assets/models/bottle.glb', move: 'turntable', duration: 6, angle: -30 });

const update = (t) => {
  turn(t);
  reveal(letters, t, { at: 0.2 });
};

createFilm({ duration: 6, scenes: [{ root, from: 0, to: 6, update }] });
