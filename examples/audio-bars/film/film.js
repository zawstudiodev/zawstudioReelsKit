import { captions, createFilm, el, film } from 'motion';

const stage = document.getElementById('stage');
const load = (file) => fetch(`../data/${file}`).then((response) => response.json());

function bars() {
  const root = el(stage, 'section.scene');
  const made = ['bass', 'mid', 'high'].map((range, i) => {
    const bar = el(root, 'div.bar');
    bar.style.left = `${190 + i * 260}px`;
    return { range, bar };
  });
  const flash = el(root, 'div.flash');
  const update = (_, t) => {
    const sound = film.audio(t);
    for (const { range, bar } of made) bar.style.transform = `scaleY(${0.05 + 0.95 * sound[range]})`;
    flash.style.opacity = sound.hit;
  };
  return { root, from: 0, to: 5, update };
}

const showCaptions = captions(stage, (await load('captions.json')).captions);
createFilm({ duration: 5, scenes: [bars()], always: showCaptions });
