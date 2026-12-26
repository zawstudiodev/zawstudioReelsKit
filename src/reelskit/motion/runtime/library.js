const GRID = 1 / 60;
const SLACK = 1e-6;
const START = 1e-4;
const UNITS = { ms: 1000, s: 1 };

const isGsap = (timeline) => typeof timeline?.totalTime === 'function';

function mistake(timeline, timeUnit) {
  const shown = isGsap(timeline) ? timeline.totalTime() : timeline?.currentTime;
  if (typeof timeline?.seek !== 'function' || !Number.isFinite(shown)) return 'needs a timeline of GSAP or anime.js';
  if (!Object.hasOwn(UNITS, timeUnit)) return `timeUnit must be 'ms' or 's', not ${timeUnit}`;
  const paused = isGsap(timeline) ? timeline.paused() : timeline.paused;
  if (paused || shown <= 0) return '';
  return 'the timeline already plays on its own. Create it with paused: true in GSAP or autoplay: false in anime.js';
}

export function fromTimeline(timeline, { timeUnit = 'ms' } = {}) {
  const wrong = mistake(timeline, timeUnit);
  if (wrong) throw new Error(`fromTimeline(): ${wrong}`);
  timeline.pause();
  const second = isGsap(timeline) ? 1 : UNITS[timeUnit];
  let steps = 0;
  return (t) => {
    const moment = Math.max(t, START);
    while (steps * GRID < moment - SLACK) {
      steps += 1;
      timeline.seek(steps * GRID * second, true);
    }
    timeline.seek(0, true);
    timeline.seek(moment * second, false);
  };
}
