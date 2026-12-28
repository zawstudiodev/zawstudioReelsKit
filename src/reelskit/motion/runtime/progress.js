import { clamp, el } from './motion.js';

const STYLE = `<style class="progress-look">
:where(.progress) {
  position: absolute; left: 150px; right: 150px; top: calc(15% + 24px); display: flex; gap: 10px;
  color: var(--brand-accent, #fff);
}
:where(.progress .step) {
  flex: 1; height: 12px; background: color-mix(in srgb, currentColor 35%, transparent); overflow: hidden;
}
:where(.progress .fill) { height: 100%; background: currentColor; transform-origin: left }
:where(.progress .count) {
  flex: 1; font-size: 48px; line-height: 1; font-weight: 700; text-align: center;
  text-shadow: 2px 2px rgb(0 0 0 / 0.6);
}
</style>`;

const STYLES = ['bar', 'segments', 'counter'];

const isScene = (scene) => Number.isFinite(scene?.start) && Number.isFinite(scene?.end) && scene.end > scene.start;

function mistake(scenes, style, skipFirst, skipLast, unknown) {
  if (!scenes.length || !scenes.every(isScene)) return 'the second value must be scenes with a start and a later end';
  if (unknown.length) return `there is no option '${unknown[0]}', use style, skipFirst, skipLast`;
  if (!STYLES.includes(style)) return `there is no style '${style}', use ${STYLES.join(', ')}`;
  const skips = [skipFirst, skipLast];
  if (!skips.every((skip) => Number.isInteger(skip) && skip >= 0)) return 'skipFirst and skipLast must be 0 or more';
  return skipFirst + skipLast < scenes.length ? '' : 'skipFirst and skipLast leave no scene to count';
}

export function progress(parent, scenes, { style = 'bar', skipFirst = 0, skipLast = 0, ...others } = {}) {
  const all = Array.isArray(scenes) ? scenes : Object.values(scenes ?? {});
  const wrong = mistake(all, style, skipFirst, skipLast, Object.keys(others));
  if (wrong) throw new Error(`progress(): ${wrong}`);
  const steps = all.toSorted((a, b) => a.start - b.start).slice(skipFirst, all.length - skipLast);
  const start = steps[0].start;
  const end = Math.max(...steps.map((step) => step.end));
  if (!document.querySelector('style.progress-look')) document.head.insertAdjacentHTML('afterbegin', STYLE);
  const node = el(parent, 'div.progress');
  const spans = style === 'bar' ? [{ start, end }] : steps;
  const count = style === 'counter' ? el(node, 'div.count') : null;
  const fills = count ? [] : spans.map(() => el(el(node, 'div.step'), 'div.fill'));
  return (t) => {
    node.style.display = t >= start && t < end ? '' : 'none';
    if (count) {
      const current = steps.findLastIndex((step) => t >= step.start);
      count.textContent = `${current + 1}/${steps.length}`;
    }
    fills.forEach((fill, index) => {
      const span = spans[index];
      fill.style.transform = `scaleX(${clamp((t - span.start) / (span.end - span.start))})`;
    });
  };
}
