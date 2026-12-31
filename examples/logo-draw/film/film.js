import { along, captions, createFilm, cue, draw, ease, el, morph, svgFile, tween } from 'motion';

const stage = document.getElementById('stage');
const { captions: sounds } = await fetch('../data/captions.json').then((response) => response.json());

function logo() {
  const root = el(stage, 'section.scene');
  const file = svgFile(root, '../../assets/logo/logo-draw.svg');
  let parts = null;
  cue(0.1, 'whoosh', { strength: 0.6 });
  cue(2, 'pop');
  cue(3, 'click');
  const showSounds = captions(root, sounds, { style: 'minimal' });
  const update = (t) => {
    showSounds(t);
    if (!file.node.firstChild) return;
    parts ??= Object.fromEntries(['outline', 'icon', 'pause', 'path', 'dot'].map((id) => [id, file.find(id)]));
    draw(parts.outline, tween(t, 0.1, 1.9, ease.inOut));
    parts.outline.style.fillOpacity = tween(t, 1.9, 0.5);
    parts.icon.style.opacity = tween(t, 2.2, 0.3);
    morph(parts.icon, parts.pause, tween(t, 3, 0.5, ease.inOut));
    draw(parts.path, tween(t, 3.6, 0.6));
    parts.dot.style.opacity = tween(t, 3.9, 0.2);
    along(parts.path, parts.dot, tween(t, 3.9, 1, ease.inOut));
  };
  return { root, from: 0, to: 5, update };
}

createFilm({ duration: 5, scenes: [logo()] });
