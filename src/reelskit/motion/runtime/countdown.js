import { cue } from './cues.js';
import { el, lerp, spring } from './motion.js';

const STYLE = `<style class="countdown-look">
:where(.countdown) {
  position: absolute; left: 150px; right: 150px; top: 50%; translate: 0 -50%;
  color: var(--brand-accent, #fff); font-size: 420px; font-weight: 700; line-height: 1; text-align: center;
  -webkit-text-stroke: 0.08em #14120f; paint-order: stroke fill;
}
</style>`;

function mistake(seconds, { at, tick }, unknown) {
  if (!Number.isInteger(seconds) || seconds < 1) return 'the second value must be a whole number of seconds, 1 or more';
  if (unknown.length) return `there is no option '${unknown[0]}', use at, tick`;
  if (!Number.isFinite(at) || at < 0) return 'at must be a second of the film, 0 or more';
  return tick === undefined || (typeof tick === 'string' && tick.trim()) ? '' : 'tick must be the name of a sound';
}

export function countdown(parent, seconds, { at = 0, tick, ...others } = {}) {
  const wrong = mistake(seconds, { at, tick }, Object.keys(others));
  if (wrong) throw new Error(`countdown(): ${wrong}`);
  for (let i = 0; tick !== undefined && i < seconds; i += 1) cue(at + i, tick);
  if (!document.querySelector('style.countdown-look')) document.head.insertAdjacentHTML('afterbegin', STYLE);
  const node = el(parent, 'div.countdown');
  return (t) => {
    const passed = t - at;
    const shown = passed >= 0 && passed < seconds;
    node.style.display = shown ? '' : 'none';
    if (!shown) return;
    const whole = Math.floor(passed);
    node.textContent = seconds - whole;
    node.style.transform = `scale(${lerp(0.6, 1, spring(passed, whole, 3, 10))})`;
  };
}
