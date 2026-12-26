import { createFilm, fromTimeline } from 'motion';

const { gsap, SplitText } = window;
gsap.config({ force3D: false });

await document.fonts.load("100px 'Archivo Black'");
const [first, second] = ['.first', '.second'].map((title) => SplitText.create(title, { type: 'lines,chars', mask: 'lines' }));
const letters = first.chars.length + second.chars.length;
const count = document.querySelector('.count');
const counter = { value: 0 };

const timeline = gsap
  .timeline({ paused: true, defaults: { duration: 0.7, ease: 'power4.out' } })
  .from(first.chars, { yPercent: 120, stagger: 0.03 }, 0.1)
  .from('.bar', { width: 0, duration: 4.2, ease: 'none' }, 0.1)
  .to(counter, { value: first.chars.length, duration: 1.4, ease: 'power2.out', onUpdate: write }, 0.1)
  .to(first.chars, { yPercent: -120, duration: 0.3, ease: 'power2.in', stagger: 0.01 }, 2.1)
  .from(second.chars, { yPercent: 120, stagger: { each: 0.03, from: 'center' } }, 2.7)
  .to(counter, { value: letters, duration: 1.4, ease: 'power2.out', onUpdate: write }, 2.7);

function write() {
  count.textContent = Math.round(counter.value);
}

createFilm({ duration: 5, scenes: [], always: fromTimeline(timeline) });
