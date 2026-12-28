export function fromTimeline(timeline, { at = 0, ...others } = {}) {
  const gsap = typeof timeline?.totalTime === 'function';
  if (!gsap && typeof timeline?.seek !== 'function') {
    throw new Error('fromTimeline(): give a timeline of GSAP or of anime.js');
  }
  const unknown = Object.keys(others);
  if (unknown.length) throw new Error(`fromTimeline(): there is no option '${unknown[0]}', use at`);
  if (!Number.isFinite(at)) throw new Error('fromTimeline(): at must be a number of seconds');
  timeline.pause();
  return (t) => {
    const time = Math.max(0, t - at);
    if (gsap) timeline.totalTime(time, false);
    else timeline.seek(time * 1000);
  };
}
