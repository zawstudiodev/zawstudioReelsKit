const SILENCE = { level: 0, bass: 0, mid: 0, high: 0, hit: 0 };

function audio(t) {
  window.filmAudioAsked = true;
  const data = window.filmAudio;
  const count = data?.level?.length ?? 0;
  const at = t * (data?.fps ?? 0);
  if (!count || !(at >= 0) || at >= count) return { ...SILENCE };
  const i = Math.floor(at);
  const next = Math.min(i + 1, count - 1);
  const value = (name) => data[name][i] + (data[name][next] - data[name][i]) * (at - i);
  return Object.fromEntries(Object.keys(SILENCE).map((name) => [name, value(name)]));
}

export const film = { width: 1080, height: 1920, ratio: '9:16', fps: 30, ...window.film, audio };
