import { createFilm, el, layouts, pose, tween } from 'motion';

const root = el(document.getElementById('stage'), 'section.scene');
const frame = layouts(root, [[0, 'top-bottom'], [2.5, 'picture-in-picture'], [4.5, 'side-by-side']], { border: 6 });
const [moment, reactor] = frame.slots;

const ball = el(moment.node, 'div.moment', '<div class="ball"></div>').firstChild;
const face = el(reactor.node, 'div.reactor', '<div class="face"><i></i><i></i><b></b></div>').firstChild;
const mouth = face.querySelector('b');
el(moment.text, 'p.label', 'The clip');
el(reactor.text, 'p.label', 'The reaction');

createFilm({
  duration: 6,
  scenes: [{
    root,
    from: 0,
    to: 6,
    update(t) {
      frame.update(t);
      const fall = Math.min(1, t / 2);
      pose(ball, { y: -160 + 320 * fall * fall });
      const surprise = tween(t, 2, 0.3);
      mouth.style.height = `${12 + 68 * surprise}px`;
      pose(face, { s: 1 + 0.08 * surprise });
    },
  }],
});
