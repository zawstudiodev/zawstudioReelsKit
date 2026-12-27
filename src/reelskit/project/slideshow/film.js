import { createFilm, el, pose, tween } from 'motion';
import { pictures } from './scenes.js';

const FADE = 0.4;
const DURATION = pictures.at(-1).to;
const stage = document.getElementById('stage');
const images = [];

function slide({ picture, from, to }, index) {
  const root = el(stage, 'section.scene');
  const [behind, front] = ['img.behind', 'img.front'].map((selector) => {
    const image = el(root, selector);
    image.src = picture;
    images.push(image);
    return image;
  });

  return {
    root,
    from,
    to: Math.min(to + FADE, DURATION),
    update(t) {
      pose(root, { o: index ? tween(t, 0, FADE) : 1 });
      pose(behind, { s: 1.1 });
      pose(front, { s: 1 + (0.04 * t) / (to - from) });
    },
  };
}

const scenes = pictures.map(slide);

createFilm({
  duration: DURATION,
  scenes,
  ready: Promise.all([document.fonts.ready, ...images.map((image) => image.decode())]),
});
