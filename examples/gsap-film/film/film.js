import { createFilm, el, fromTimeline } from 'motion';

const missing = () => {
  throw new Error('copy GSAP to film/vendor/gsap, see brief.md of this example');
};
const { gsap } = await import('./vendor/gsap/index.js').catch(missing);
const { SplitText } = await import('./vendor/gsap/SplitText.js').catch(missing);
gsap.registerPlugin(SplitText);

const root = el(document.getElementById('stage'), 'section.scene');
const title = el(root, 'h1', 'Made with GSAP');
const rule = el(root, 'div.rule');
const letters = new SplitText(title, { type: 'words,chars' }).chars;

const timeline = gsap.timeline({ paused: true });
timeline.from(letters, { yPercent: 120, opacity: 0, rotation: 8, duration: 0.7, stagger: 0.05, ease: 'back.out(1.7)' }, 0.2);
timeline.from(rule, { scaleX: 0, duration: 0.8, ease: 'expo.out' }, 1.4);
timeline.to(title, { y: -40, duration: 1.2, ease: 'sine.inOut' }, 2.4);

createFilm({ duration: 4, scenes: [{ root, from: 0, to: 4, update: fromTimeline(timeline) }] });
