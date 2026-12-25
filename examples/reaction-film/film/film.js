import { createFilm, el, layout, pose, sequence, spring, tween } from 'motion';
import { face } from './face.js';
import { shot, trickShot } from './trick-shot.js';

const stage = document.getElementById('stage');
const load = (file) => fetch(`../data/${file}`).then((response) => response.json());
const { parts, end } = sequence((await load('timeline.json')).parts);

function askTheQuestion() {
  const root = el(stage, 'section.scene');
  const showFace = face(root);
  const title = el(root, 'h1.title', 'Can I stay<br>calm?');

  return {
    root,
    from: parts.question.start,
    to: parts.question.end,
    update(t) {
      showFace(t - parts.question.duration);
      pose(title, { y: 60 * (1 - spring(t, -0.1, 1.8, 8)) });
    },
  };
}

function watchTheShot() {
  const root = el(stage, 'section.scene');
  const { slots, update: moveSlots } = layout(root, {
    name: 'top-bottom',
    area: 'frame',
    radius: 40,
    border: 8,
    borderColor: '#f3ead7',
    changes: [
      { at: 1.7, name: 'picture-in-picture', corner: 'bottom-left' },
      { at: 4, name: 'top-bottom', area: 'frame' },
    ],
  });
  const showShot = trickShot(slots[0]);
  const showFace = face(slots[1]);
  const sign = el(root, 'p.sign', 'Will it go in?');
  const cheer = el(root, 'p.cheer', 'Yes!');

  return {
    root,
    from: parts.shot.start,
    to: parts.shot.end,
    update(t) {
      moveSlots(t);
      showShot(t);
      showFace(t);
      pose(sign, { sx: spring(t, 0, 1.8, 9), o: 1 - tween(t, 1.6, 0.1) });
      pose(cheer, { s: spring(t, shot.floor[1], 2, 7), rz: -4 });
    },
  };
}

function inviteThePeople() {
  const root = el(stage, 'section.scene.invitation');
  const title = el(root, 'h2.title', 'Your turn<br>to react');
  const rule = el(root, 'div.rule');

  return {
    root,
    from: parts.invitation.start,
    to: parts.invitation.end,
    update(t) {
      pose(title, { y: 60 * (1 - spring(t, -0.1, 1.8, 8)) });
      pose(rule, { sx: tween(t, 0.05, 0.6) });
    },
  };
}

const scenes = [askTheQuestion(), watchTheShot(), inviteThePeople()];
const fonts = document.fonts.load("100px 'Archivo Black'");

createFilm({ duration: end, scenes, ready: fonts });
