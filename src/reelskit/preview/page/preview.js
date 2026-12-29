const $ = (id) => document.getElementById(id);
const film = $('film');
const still = $('still');
const sound = $('sound');
const token = document.querySelector('meta[name=token]').content;

let state = null;
let time = 0;
let playing = false;
let started = 0;
let ready = false;
let busy = false;
let wanted = false;

const end = () => Math.max(0, state.duration - 1 / state.fps);

async function draw() {
  if (state.page) {
    if (ready) film.contentWindow.postMessage({ seek: time }, new URL(state.page).origin);
    return;
  }
  wanted = true;
  if (busy) return;
  busy = true;
  while (wanted) {
    wanted = false;
    const answer = await fetch(`/frame?t=${time.toFixed(3)}`);
    if (answer.ok) {
      URL.revokeObjectURL(still.src);
      still.src = URL.createObjectURL(await answer.blob());
    } else {
      $('problem').textContent = (await answer.json()).error;
    }
  }
  busy = false;
}

function show(value) {
  time = Math.min(Math.max(value, 0), end());
  $('time').value = time;
  $('clock').textContent = `${time.toFixed(2)} / ${state.duration.toFixed(2)} s`;
  draw();
}

function stop() {
  playing = false;
  sound.pause();
  $('play').textContent = 'Play';
}

function tick(now) {
  if (!playing) return;
  const heard = sound.src && !sound.paused;
  const next = heard ? sound.currentTime : (now - started) / 1000;
  if (next >= end()) {
    show(end());
    stop();
    return;
  }
  show(next);
  requestAnimationFrame(tick);
}

function play() {
  if (playing) return stop();
  if (time >= end()) time = 0;
  playing = true;
  $('play').textContent = 'Pause';
  if (sound.src) {
    sound.currentTime = time;
    sound.play().catch(() => {});
  }
  started = performance.now() - time * 1000;
  requestAnimationFrame(tick);
}

function step(frames) {
  stop();
  show((Math.round(time * state.fps) + frames) / state.fps);
}

function layout() {
  const room = window.innerHeight - 130;
  const scale = Math.min(room / state.height, (window.innerWidth - 40) / state.width);
  $('frame').style.width = `${state.width * scale}px`;
  $('frame').style.height = `${state.height * scale}px`;
  film.style.width = `${state.width}px`;
  film.style.height = `${state.height}px`;
  film.style.transform = `scale(${scale})`;
  const { top, bottom, left, right } = state.zones;
  const [a, b, c, d] = $('zones').children;
  a.style.cssText = `top:0;left:0;right:0;height:${top * scale}px`;
  b.style.cssText = `bottom:0;left:0;right:0;height:${bottom * scale}px`;
  c.style.cssText = `top:${top * scale}px;bottom:${bottom * scale}px;left:0;width:${left * scale}px`;
  d.style.cssText = `top:${top * scale}px;bottom:${bottom * scale}px;right:0;width:${right * scale}px`;
}

async function loadSound(url) {
  stop();
  URL.revokeObjectURL(sound.src);
  sound.removeAttribute('src');
  if (!url) return;
  sound.src = URL.createObjectURL(await (await fetch(url)).blob());
}

async function refresh() {
  const found = await (await fetch('/state')).json();
  const changed = !state || found.version !== state.version;
  const newSound = !state || found.sound !== state.sound;
  state = found;
  if (newSound) await loadSound(found.sound);
  if (!changed) return;
  document.title = `${found.name}, reels preview`;
  $('problem').textContent = found.problem;
  $('time').max = end();
  $('time').step = 1 / found.fps;
  layout();
  film.hidden = !found.page;
  still.hidden = Boolean(found.page);
  if (found.page) {
    ready = false;
    film.src = `${found.page}?v=${found.version}`;
  }
  show(time);
}

async function poll() {
  try {
    await refresh();
  } catch {
    $('problem').textContent = 'The preview has ended. Start reels preview again.';
  }
  setTimeout(poll, 200);
}

addEventListener('message', (event) => {
  if (event.source !== film.contentWindow || !state?.page || event.origin !== new URL(state.page).origin) return;
  if (event.data.error) $('problem').textContent = String(event.data.error);
  if (event.data.ready) {
    ready = true;
    draw();
  }
});
addEventListener('resize', () => state && layout());
$('play').addEventListener('click', play);
$('back').addEventListener('click', () => step(-1));
$('forward').addEventListener('click', () => step(1));
$('time').addEventListener('input', (event) => {
  stop();
  show(Number(event.target.value));
});
$('safe').addEventListener('change', (event) => {
  $('zones').hidden = !event.target.checked;
});
$('save').addEventListener('click', async () => {
  $('note').textContent = 'Saving...';
  const answer = await fetch('/save', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Reels-Token': token },
    body: JSON.stringify({ t: time }),
  });
  const result = await answer.json();
  $('note').textContent = result.saved ? `Saved ${result.saved}` : result.error;
});
poll();
