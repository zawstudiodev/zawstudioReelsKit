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
let cues = [];
let wave = [];
let dragging = false;
let stale = false;

const end = () => Math.max(0, state.duration - 1 / state.fps);

const percent = (seconds) => `${(100 * seconds) / state.duration}%`;

async function send(path, body) {
  const answer = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Reels-Token': token },
    body: JSON.stringify(body),
  });
  const result = await answer.json();
  $('note').textContent = result.error ?? '';
  return result;
}

function make(parent, kind, name = 'div') {
  const node = document.createElement(name);
  node.className = kind;
  parent.append(node);
  return node;
}

function lane(label) {
  const row = make($('tracks'), 'track');
  make(row, 'label').textContent = label;
  const found = make(row, 'lane');
  make(found, 'head');
  return found;
}

function neighbour(list, index, field) {
  const other = field === 'start' ? index - 1 : index + 1;
  const side = field === 'start' ? 'end' : 'start';
  return list[other] && list[other][side] === list[index][field] ? { index: other, field: side } : null;
}

function handle(node, track, index, field) {
  const edge = make(node, 'edge');
  edge.style[field === 'start' ? 'left' : 'right'] = '0';
  edge.title = `${track} ${index + 1}: ${field}`;
  edge.addEventListener('pointerdown', (down) => {
    down.preventDefault();
    stop();
    const list = state.tracks[track];
    const from = list[index][field];
    const width = node.parentElement.getBoundingClientRect().width;
    const at = (event) => {
      const moved = from + ((event.clientX - down.clientX) / width) * state.duration;
      const snapped = Math.round(moved * state.fps) / state.fps;
      return Math.round(Math.min(Math.max(snapped, 0), state.duration) * 1000) / 1000;
    };
    edge.setPointerCapture(down.pointerId);
    dragging = true;
    edge.onlostpointercapture = () => {
      dragging = false;
      if (stale) timeline();
    };
    edge.onpointermove = (event) => show(at(event));
    edge.onpointerup = (event) => {
      edge.onpointermove = null;
      edge.onpointerup = null;
      const value = at(event);
      if (value === from) return;
      const shared = list[index].end === undefined ? null : neighbour(list, index, field);
      const changes = [{ index, field, value }];
      if (shared) changes.push({ ...shared, value });
      send('/edit', { track, changes });
    };
  });
}

function timeline() {
  stale = dragging;
  if (dragging) return;
  $('tracks').replaceChildren();
  $('undo').disabled = !state.undo;
  for (const [track, list] of Object.entries(state.tracks)) {
    if (!list.length) continue;
    const found = lane(track);
    list.forEach((item, index) => {
      const next = list[index + 1];
      const end = item.end ?? next?.start ?? state.duration;
      const node = make(found, 'block');
      node.style.left = percent(item.start);
      node.style.width = percent(Math.max(0, end - item.start));
      node.textContent = item.text ?? item.name ?? String(index + 1);
      handle(node, track, index, 'start');
      if (item.end !== undefined) handle(node, track, index, 'end');
    });
  }
  if (cues.length) {
    const found = lane('sound cues');
    for (const cue of cues) {
      const node = make(found, 'cue');
      node.style.left = percent(cue.at);
      node.title = `${cue.sound} at ${cue.at} s`;
    }
  }
  if (wave.length) {
    const found = lane('sound');
    const canvas = make(found, 'wave', 'canvas');
    canvas.width = wave.length;
    canvas.height = 28;
    const pen = canvas.getContext('2d');
    pen.fillStyle = '#9ece6a';
    wave.forEach((peak, x) => pen.fillRect(x, 14 - peak * 14, 1, Math.max(1, peak * 28)));
  }
  show(time);
}

async function peaks(blob) {
  const context = new OfflineAudioContext(1, 1, 8000);
  const data = await context.decodeAudioData(await blob.arrayBuffer());
  const samples = data.getChannelData(0);
  const size = Math.max(1, Math.floor(data.sampleRate * state.duration / 1200));
  return Array.from({ length: Math.ceil(samples.length / size) }, (_, i) =>
    samples.subarray(i * size, (i + 1) * size).reduce((most, value) => Math.max(most, Math.abs(value)), 0));
}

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
  for (const head of document.querySelectorAll('.head')) head.style.left = percent(time);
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
  const room = Math.max(200, window.innerHeight - 320);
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
  wave = [];
  if (!url) return;
  const blob = await (await fetch(url)).blob();
  sound.src = URL.createObjectURL(blob);
  wave = await peaks(blob).catch(() => []);
}

async function refresh() {
  const found = await (await fetch('/state')).json();
  const changed = !state || found.version !== state.version;
  const newSound = !state || found.sound !== state.sound;
  const moved = !state || found.undo !== state.undo || JSON.stringify(found.tracks) !== JSON.stringify(state.tracks);
  state = found;
  if (newSound) await loadSound(found.sound);
  if (moved || newSound) timeline();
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
    cues = event.data.cues ?? [];
    timeline();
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
  const result = await send('/save', { t: time });
  if (result.saved) $('note').textContent = `Saved ${result.saved}`;
});
$('undo').addEventListener('click', () => send('/undo', {}));
poll();
