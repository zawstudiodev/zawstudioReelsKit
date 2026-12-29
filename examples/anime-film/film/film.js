import { createFilm, el, fromTimeline } from 'motion';

const { createTimeline, stagger } = await import('./vendor/animejs/anime.esm.min.js').catch(() => {
  throw new Error('copy anime.js to film/vendor/animejs, see brief.md of this example');
});

const root = el(document.getElementById('stage'), 'section.scene');
const title = el(root, 'h1', 'Made with anime.js');
const dots = Array.from({ length: 5 }, (_, i) => {
  const dot = el(root, 'div.dot');
  dot.style.left = `${200 + i * 150}px`;
  return dot;
});

const timeline = createTimeline({ autoplay: false, defaults: { ease: 'outExpo' } });
timeline.add(title, { opacity: [0, 1], translateY: [80, 0], duration: 900 }, 200);
timeline.add(dots, { translateY: [700, 0], rotate: [-180, 0], duration: 1200, delay: stagger(140) }, 800);

createFilm({ duration: 4, scenes: [{ root, from: 0, to: 4, update: fromTimeline(timeline) }] });
