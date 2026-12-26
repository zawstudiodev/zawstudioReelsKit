const data = window.filmAudio;
const names = ['level', 'bass', 'middle', 'high', 'hit'];

function valueAt(values, place) {
  const last = values.length - 1;
  const spot = Math.min(Math.max(place, 0), last);
  const step = Math.floor(spot);
  return values[step] + (values[Math.min(step + 1, last)] - values[step]) * (spot - step);
}

export function audio(t) {
  if (!Number.isFinite(t)) throw new Error(`audio(t): t must be a time in seconds, not ${t}`);
  if (data === undefined) throw new Error('audio(t): the sound was not measured, because no file of the page names audio');
  return Object.fromEntries(names.map((name) => [name, valueAt(data[name], t * data.rate)]));
}
