import { clamp, ease, el, lerp, svg, tween } from './motion.js';

const OPTIONS = ['library', 'file', 'style', 'route', 'at', 'duration', 'curve', 'zoom', 'follow', 'credit'];
const PROTOCOL = 'reels-map';
const MARGIN = 130;
const COVERED = { top: 288, bottom: 672 };
const AIR = 70;
const CLOSER = 2;
const SMALLEST_CREDIT = 20;
const EARTH_M = 6371008.8;
const NEAR = 0.03;
const VISIBLE = { opacityProperty: true, visibilityProperty: true };

const LOOK = `<style class="map-look">
:where(.map) { position: absolute; inset: 0; overflow: hidden; background: var(--map-land, #1b2026) }
:where(.map-tiles), :where(.map-route) { position: absolute; inset: 0; width: 100%; height: 100% }
:where(.map-tiles canvas) { position: absolute; left: 0; top: 0 }
:where(.map-route path) { fill: none; stroke-width: 14px; stroke-linecap: round; stroke-linejoin: round }
:where(.map-route .map-ahead) { stroke: var(--map-ahead, rgba(255, 255, 255, 0.45)) }
:where(.map-route .map-done) { stroke: var(--map-accent, var(--brand-accent, #ffd400)) }
:where(.map-marker) {
  position: absolute; left: -26px; top: -26px; width: 52px; height: 52px; box-sizing: border-box; border-radius: 50%;
  border: 9px solid #fff; background: var(--map-accent, var(--brand-accent, #ffd400)); box-shadow: 0 6px 24px rgba(0, 0, 0, 0.45);
}
:where(.map-credit) {
  position: absolute; left: var(--shown-left); bottom: var(--shown-bottom); max-width: 800px; padding: 6px 16px;
  border-radius: 10px; font-size: 34px; line-height: 1.25; color: #fff; background: rgba(0, 0, 0, 0.6);
}
</style>`;

const COLORS = {
  land: '#1b2026',
  water: '#10324a',
  green: '#1f3229',
  building: '#2a313a',
  road: '#3b4552',
  main: '#5d6a7b',
  border: '#8593a5',
};
const GREEN = ['forest', 'garden', 'golf_course', 'grass', 'grassland', 'meadow', 'national_park', 'nature_reserve', 'park', 'scrub', 'wood'];
const MAIN = ['highway', 'major_road', 'motorway', 'trunk', 'primary', 'secondary'];
const SIDE = ['minor_road', 'path', 'tertiary', 'minor', 'service', 'track'];
const areas = (...rules) => ['all', ['==', '$type', 'Polygon'], ...rules];
const lines = (...rules) => ['all', ['==', '$type', 'LineString'], ...rules];
const among = (names) => ['any', ['in', 'kind', ...names], ['in', 'class', ...names]];
const DRAWN = [
  ['earth', 'land', areas()],
  ['landcover', 'green', areas(among(GREEN))],
  ['landuse', 'green', areas(among(GREEN))],
  ['park', 'green', areas()],
  ['water', 'water', areas()],
  ['waterway', 'water', lines(), [8, 0.5, 14, 4, 18, 20]],
  ['buildings', 'building', areas()],
  ['building', 'building', areas()],
  ...['roads', 'transportation'].flatMap((layer) => [
    [layer, 'road', lines(among(SIDE)), [11, 0.5, 14, 4, 18, 28]],
    [layer, 'main', lines(among(MAIN)), [6, 1, 12, 5, 18, 44]],
  ]),
  ['boundaries', 'border', lines(['in', 'kind', 'country', 'region']), [2, 1.5, 10, 4]],
  ['boundary', 'border', lines(['<=', 'admin_level', 4], ['!=', 'maritime', 1]), [2, 1.5, 10, 4]],
];

const isNumber = Number.isFinite;
const isText = (value) => typeof value === 'string' && value.trim() !== '';
const unique = (texts) => [...new Set(texts.filter(isText))];

function mistake({ library, file, style, route, at, duration, curve, zoom, follow, credit, ...others }) {
  const unknown = Object.keys(others)[0];
  if (unknown) return `unknown option ${unknown}, use ${OPTIONS.join(', ')}`;
  if (typeof library?.Map !== 'function' || typeof library.addProtocol !== 'function') {
    return "library must be MapLibre, for example library: maplibregl after import * as maplibregl from './maplibre/maplibre-gl.mjs'";
  }
  if (Boolean(file) === Boolean(style)) return 'name one file of the map, or give a style that names its files';
  if (file && !isText(file)) return "file must be the path of a map file, for example '/work/assets/maps/city.pmtiles'";
  if (!isText(route)) return "route must be the path of a GPX or GeoJSON file, for example '../data/ride.gpx'";
  if (!isNumber(at) || !isNumber(duration) || duration <= 0) return 'at and duration must be numbers of seconds, and duration above 0';
  if (typeof curve !== 'function') return 'curve must be a function, for example ease.inOut';
  if (zoom !== undefined && !isNumber(zoom)) return 'zoom must be a number, for example 13';
  if (typeof follow !== 'boolean') return 'follow must be true or false';
  if (credit !== undefined && !isText(credit)) return "credit must name the source of the map, for example '© OpenStreetMap'";
  return '';
}

async function load(file) {
  const answer = await fetch(file);
  if (!answer.ok) throw new Error(`cannot load ${file}`);
  return answer;
}

async function ask(file, question) {
  const answer = await load(`${file}?${new URLSearchParams(question)}`);
  if (!answer.headers.get('Content-Type').startsWith('application/json')) return answer.arrayBuffer();
  const { error, ...found } = await answer.json();
  if (error) throw new Error(error);
  return found;
}

function linesOf(shape) {
  if (Array.isArray(shape?.features)) return shape.features.flatMap(linesOf);
  if (Array.isArray(shape?.geometries)) return shape.geometries.flatMap(linesOf);
  if (shape?.geometry) return linesOf(shape.geometry);
  if (shape?.type === 'LineString') return [shape.coordinates];
  return shape?.type === 'MultiLineString' ? shape.coordinates : [];
}

function pointsOf(text) {
  if (text.trimStart().startsWith('{')) return linesOf(JSON.parse(text)).flat();
  const nodes = new DOMParser().parseFromString(text, 'text/xml');
  const found = ['trkpt', 'rtept'].map((name) => Array.from(nodes.getElementsByTagNameNS('*', name)));
  return (found[0].length ? found[0] : found[1]).map((node) => [parseFloat(node.getAttribute('lon')), parseFloat(node.getAttribute('lat'))]);
}

function meters([west, south], [east, north]) {
  const angle = (degrees) => (degrees * Math.PI) / 180;
  const half = (a, b) => Math.sin(angle(b - a) / 2) ** 2;
  const chord = half(south, north) + Math.cos(angle(south)) * Math.cos(angle(north)) * half(west, east);
  return 2 * EARTH_M * Math.asin(Math.min(1, Math.sqrt(chord)));
}

async function loadRoute(file) {
  const text = await (await load(file)).text();
  let points = [];
  try {
    points = pointsOf(text);
  } catch {
    throw new Error(`${file} is not a readable GPX or GeoJSON file`);
  }
  const isPlace = ([lon, lat]) => Math.abs(lon) <= 180 && Math.abs(lat) <= 90;
  if (!points.every(isPlace)) throw new Error(`${file} has a point without a longitude and latitude in degrees`);
  const route = [];
  for (const [lon, lat] of points) {
    const last = route.at(-1);
    const near = last ? lon + 360 * Math.round((last.place[0] - lon) / 360) : lon;
    const step = last ? meters(last.place, [near, lat]) : 0;
    if (!last || step) route.push({ place: [near, lat], done: (last?.done ?? 0) + step });
  }
  if (route.length < 2) throw new Error(`${file} has no track or line with two different points`);
  return route;
}

function placeAt(route, done) {
  const index = clamp(route.findIndex((point) => point.done >= done), 1, route.length - 1);
  const [from, to] = [route[index - 1], route[index]];
  const part = clamp((done - from.done) / (to.done - from.done));
  return { index, place: from.place.map((value, i) => lerp(value, to.place[i], part)) };
}

function calmPlace(route, done) {
  const { done: length } = route.at(-1);
  const near = Array.from({ length: 13 }, (_, i) => placeAt(route, clamp(done + length * NEAR * (i / 6 - 1), 0, length)).place);
  return [0, 1].map((i) => near.reduce((sum, place) => sum + place[i], 0) / near.length);
}

function middleLatitude(south, north) {
  const height = (degrees) => Math.asinh(Math.tan((degrees * Math.PI) / 180));
  return (Math.atan(Math.sinh((height(south) + height(north)) / 2)) * 180) / Math.PI;
}

const tilesOf = (file, { kind, zooms }) => ({
  type: kind,
  tiles: [`${PROTOCOL}://{z}/{x}/{y}/${encodeURIComponent(file)}`],
  minzoom: zooms[0],
  maxzoom: zooms[1],
});

function ownLayers(file, { kind, layers }, node) {
  if (kind === 'raster') return [{ id: 'picture', type: 'raster', source: 'map', paint: { 'raster-fade-duration': 0 } }];
  const written = getComputedStyle(node);
  const color = (name) => written.getPropertyValue(`--map-${name}`).trim() || COLORS[name];
  const drawn = DRAWN.filter(([layer]) => layers.includes(layer));
  if (!drawn.length) throw new Error(`${file} has only the layers ${layers.join(', ')}, which the kit does not know. Give your own style`);
  const base = layers.includes('earth') ? 'water' : 'land';
  return [
    { id: 'base', type: 'background', paint: { 'background-color': color(base) } },
    ...drawn.map(([layer, name, filter, width], i) => {
      const type = width ? 'line' : 'fill';
      const paint = { [`${type}-color`]: color(name) };
      if (width) paint['line-width'] = ['interpolate', ['exponential', 1.6], ['zoom'], ...width];
      const look = width ? { layout: { 'line-cap': 'round', 'line-join': 'round' } } : {};
      return { id: `${layer}-${i}`, type, source: 'map', 'source-layer': layer, filter, paint, ...look };
    }),
  ];
}

async function ownStyle(file, node) {
  const found = await ask(file, 'map-info');
  const size = found.kind === 'raster' ? { tileSize: 256 } : {};
  const map = { ...tilesOf(file, found), ...size, attribution: found.credit };
  return { version: 8, sources: { map }, layers: ownLayers(file, found, node) };
}

async function givenStyle(style) {
  const read = isText(style) ? await (await load(style)).json() : style;
  const full = (address) => new URL(address, document.baseURI).href.replaceAll('%7B', '{').replaceAll('%7D', '}');
  const sources = {};
  for (const [name, source] of Object.entries(read.sources ?? {})) {
    const file = source.url?.startsWith('pmtiles://') && source.url.slice('pmtiles://'.length);
    const { url, ...kept } = source;
    const found = file && (await ask(file, 'map-info'));
    sources[name] = found ? { ...kept, ...tilesOf(file, found), attribution: source.attribution ?? found.credit } : source;
  }
  const addresses = Object.fromEntries(['glyphs', 'sprite'].filter((name) => isText(read[name])).map((name) => [name, full(read[name])]));
  return { ...read, ...addresses, sources, transition: { duration: 0, delay: 0 } };
}

function plainText(credit) {
  return new DOMParser().parseFromString(credit, 'text/html').body.textContent.replace(/\s+/g, ' ').trim();
}

function giveTiles(library) {
  library.addProtocol(PROTOCOL, async ({ url }) => {
    const [zoom, x, y, file] = url.slice(`${PROTOCOL}://`.length).split('/');
    return { data: await ask(decodeURIComponent(file), `map-tile=${zoom}/${x}/${y}`) };
  });
}

function placeOf(node) {
  let [left, top] = [0, 0];
  for (let part = node; part; part = part.offsetParent) [left, top] = [left + part.offsetLeft, top + part.offsetTop];
  return { left, top, right: left + node.offsetWidth, bottom: top + node.offsetHeight };
}

function coveredSides() {
  const isPhone = innerHeight > innerWidth * 1.7;
  return isPhone ? COVERED : { top: MARGIN, bottom: MARGIN };
}

function freeArea(node) {
  const place = placeOf(node);
  const { top, bottom } = coveredSides();
  return {
    left: Math.max(0, MARGIN - place.left),
    right: Math.max(0, place.right - innerWidth + MARGIN),
    top: Math.max(0, top - place.top),
    bottom: Math.max(0, place.bottom - innerHeight + bottom),
  };
}

function checkCredit(node, credit, fail) {
  if (!node.checkVisibility(VISIBLE)) return;
  if (!credit.isConnected || !credit.checkVisibility(VISIBLE) || !credit.offsetWidth || !credit.textContent.trim()) {
    fail('the credit of the map is hidden, and the license of the map asks for it');
  }
  const [map, box] = [placeOf(node), placeOf(credit)];
  const size = parseFloat(getComputedStyle(credit).fontSize);
  if (size < SMALLEST_CREDIT) fail(`the credit of the map has ${size} px, use at least ${SMALLEST_CREDIT} px`);
  const { top, bottom } = coveredSides();
  const isInside =
    box.left >= Math.max(map.left, MARGIN) &&
    box.right <= Math.min(map.right, innerWidth - MARGIN) &&
    box.top >= Math.max(map.top, top) &&
    box.bottom <= Math.min(map.bottom, innerHeight - bottom);
  if (!isInside) {
    const room = `${top} px at the top, ${bottom} px at the bottom and ${MARGIN} px at the sides`;
    fail(`the credit of the map leaves the map or the free area (${room}), change left and bottom of .map-credit`);
  }
}

const WORKER = 'Worker failed to load';
const maps = [];

async function drawAll() {
  await Promise.all(maps.filter(({ node }) => node.clientWidth).map(({ draw }) => draw()));
}

function waitForTiles(map, fail) {
  const problems = [];
  let stop = () => {};
  map.on('error', ({ error }) => {
    problems.push(error?.message ?? String(error));
    stop();
  });
  return async () => {
    const isDrawn = new Promise((resolve) => {
      stop = resolve;
      map.once('idle', resolve);
    });
    map.redraw();
    if (!problems.length) await isDrawn;
    if (!problems.length) return;
    if (problems[0].startsWith(WORKER)) fail('MapLibre cannot start its worker, so copy maplibre-gl-worker.mjs into the folder of maplibre-gl.mjs');
    const area = map.getBounds().toArray().flat().map((degrees) => degrees.toFixed(4));
    fail(`${problems[0].replace(/\.+$/, '')}. The picture shows the area ${area.join(',')}`);
  };
}

function edges(route) {
  const places = route.map(({ place }) => place);
  return [Math.min, Math.max].map((pick) => [0, 1].map((i) => places.reduce((edge, place) => pick(edge, place[i]), places[0][i])));
}

function openMap(library, container, style, bounds) {
  giveTiles(library);
  return new library.Map({
    container,
    style,
    center: bounds[0],
    interactive: false,
    attributionControl: false,
    fadeDuration: 0,
    trackResize: false,
    canvasContextAttributes: { preserveDrawingBuffer: true, antialias: true },
    preserveDrawingBuffer: true,
  });
}

function findView(map, bounds, free, sources, { zoom: wanted, follow }, fail) {
  const deepest = Math.max(...sources.map(({ maxzoom = 0 }) => maxzoom)) + CLOSER;
  const padding = Object.fromEntries(Object.entries(free).map(([side, size]) => [side, size + AIR]));
  const whole = map.cameraForBounds(bounds, { padding, maxZoom: deepest });
  if (!whole && wanted === undefined) fail('the map is too small to show the route, make it larger or set zoom');
  const zoom = wanted ?? (follow ? Math.min(whole.zoom + CLOSER, deepest) : whole.zoom);
  for (const { type, minzoom = 0, tileSize = 512 } of sources) {
    const needed = type === 'raster' ? Math.round(zoom + Math.log2(512 / tileSize)) : Math.floor(zoom);
    if (needed < minzoom) fail(`the map file starts at zoom ${minzoom}, and the picture needs zoom ${needed}. Set a larger zoom or use another file`);
  }
  return { zoom, padding: free };
}

export async function routeMap(parent, options = {}) {
  const settings = { at: 0, duration: 3, curve: ease.inOut, follow: false, ...options };
  const fail = (reason) => {
    throw new Error(`routeMap(${settings.file ?? settings.route}): ${reason}`);
  };
  const wrong = mistake(settings);
  if (wrong) fail(wrong);
  const { library, file, at, duration, curve, follow } = settings;
  if (!document.querySelector('style.map-look')) document.head.insertAdjacentHTML('afterbegin', LOOK);
  const node = el(parent, 'div.map');
  const loading = [loadRoute(settings.route), file ? ownStyle(file, node) : givenStyle(settings.style)];
  const [route, style] = await Promise.all(loading).catch((error) => fail(error.message));
  const sources = Object.values(style.sources);
  const credits = unique([settings.credit ?? '', ...sources.map(({ attribution }) => attribution ?? '')].map(plainText));
  if (!credits.length) fail("the map file does not name its source, so add it, for example credit: '© OpenStreetMap'");

  const tiles = el(node, 'div.map-tiles');
  const overlay = svg(node, 'svg', { class: 'map-route' });
  const [ahead, done] = ['map-ahead', 'map-done'].map((name) => svg(overlay, 'path', { class: name }));
  const marker = el(node, 'div.map-marker');
  const credit = el(node, 'div.map-credit');
  credit.textContent = credits.join(', ');
  const [length, bounds] = [route.at(-1).done, edges(route)];
  const middle = [(bounds[0][0] + bounds[1][0]) / 2, middleLatitude(bounds[0][1], bounds[1][1])];
  let map;
  let view;
  const start = () => {
    const free = freeArea(node);
    node.style.setProperty('--shown-left', `${free.left + 24}px`);
    node.style.setProperty('--shown-bottom', `${free.bottom + 24}px`);
    map = openMap(library, tiles, style, bounds);
    view = findView(map, bounds, free, sources, settings, fail);
    maps.push({ node, draw: waitForTiles(map, fail) });
  };
  window.filmMaps = { draw: drawAll };
  return (t) => {
    if (!node.clientWidth) return null;
    if (!view) start();
    const part = clamp(tween(t, at, duration, curve));
    const { index, place } = placeAt(route, length * part);
    map.jumpTo({ ...view, center: follow ? calmPlace(route, length * part) : middle });
    const draw = (places) => `M${places.map((point) => map.project(point)).map(({ x, y }) => `${x.toFixed(2)} ${y.toFixed(2)}`).join('L')}`;
    const places = route.map((point) => point.place);
    ahead.setAttribute('d', draw([place, ...places.slice(index)]));
    done.setAttribute('d', draw([...places.slice(0, index), place]));
    const { x, y } = map.project(place);
    marker.style.transform = `translate3d(${x}px, ${y}px, 0)`;
    checkCredit(node, credit, fail);
    return { x, y, part, meters: length * part };
  };
}
