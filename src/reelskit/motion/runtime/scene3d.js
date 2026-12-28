import { address } from './clip.js';
import { waitFor } from './loading.js';
import { clamp, ease, el } from './motion.js';

const LIBRARY = 'vendor/three/';
const CORE = `${LIBRARY}build/three.module.js`;
const LOADER = `${LIBRARY}examples/jsm/loaders/GLTFLoader.js`;
const STYLE = '<style>:where(canvas.scene3d) { display: block; width: 100%; height: 100% }</style>';
const MOVES = { turntable: 0, 'push-in': -20, orbit: -150 };
const RADIANS = Math.PI / 180;
const FAR_START = 1.45;

function mistake({ model, move, at, duration, turns, angle, samples }, unknown) {
  if (unknown.length) return `there is no option '${unknown[0]}'`;
  if (typeof model !== 'string' || !model) return 'model must be the path of a .glb or .gltf file';
  if (!(move in MOVES)) return `move must be one of: ${Object.keys(MOVES).join(', ')}`;
  if (![at, turns, angle].every(Number.isFinite)) return 'at, turns and angle must be numbers';
  if (!(duration > 0)) return 'duration must be a number of seconds above 0';
  if (!Number.isFinite(samples) || samples < 1 || samples > 4) return 'samples must be a number from 1 to 4';
  return '';
}

export function viewAt(t, { move, at = 0, duration = 4, turns = 1, angle = MOVES[move] }) {
  const p = clamp((t - at) / duration);
  if (move === 'turntable') return { spin: angle + 360 * turns * p, around: 0, away: 1 };
  if (move === 'push-in') return { spin: angle, around: 0, away: FAR_START - (FAR_START - 1) * ease.inOut(p) };
  return { spin: 0, around: angle * (1 - ease.out(p)), away: 1 };
}

async function library() {
  try {
    const [three, { GLTFLoader }] = await Promise.all(
      [CORE, LOADER].map((file) => import(new URL(file, document.baseURI).href)),
    );
    return { three, GLTFLoader };
  } catch (error) {
    throw new Error(
      `cannot load three.js. The kit does not contain it: copy build/ and examples/jsm/ of the npm package three into ${LIBRARY}, and add "three": "./${CORE}" to the import map of the page (${error.message})`,
    );
  }
}

function lights(three, { intensity = 1, azimuth = -35, elevation = 45, color = '#ffffff' }) {
  const around = azimuth * RADIANS;
  const up = elevation * RADIANS;
  const key = new three.DirectionalLight(color, 2.2 * intensity);
  key.position.set(Math.sin(around) * Math.cos(up), Math.sin(up), Math.cos(around) * Math.cos(up));
  const rim = new three.DirectionalLight(color, 1.4 * intensity);
  rim.position.set(0.7, 0.4, -1);
  return [new three.HemisphereLight('#ffffff', '#3a3a48', 1.3 * intensity), key, rim];
}

async function load(item) {
  const { model, light, camera } = item.options;
  try {
    const { three, GLTFLoader } = await library();
    const gltf = await new GLTFLoader().loadAsync(address(model));
    const box = new three.Box3().setFromObject(gltf.scene);
    if (box.isEmpty()) throw new Error('the model has nothing to draw');
    const size = box.getSize(new three.Vector3());
    gltf.scene.position.sub(box.getCenter(new three.Vector3()));
    const turner = new three.Group();
    turner.add(gltf.scene);
    const scene = new three.Scene();
    scene.add(turner, ...lights(three, light));
    const renderer = new three.WebGLRenderer({ canvas: item.canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
    renderer.toneMapping = three.NeutralToneMapping;
    Object.assign(item, {
      renderer,
      scene,
      turner,
      camera: new three.PerspectiveCamera(camera.fov ?? 28, 1),
      radius: Math.hypot(size.x, size.z) / 2,
      half: size.y / 2,
    });
  } catch (error) {
    throw new Error(`scene3d("${model}"): ${error.message}`);
  }
}

function distance(item, width, height) {
  const { elevation = 12, margin = 1.15 } = item.options.camera;
  const up = elevation * RADIANS;
  const vertical = Math.tan((item.camera.fov / 2) * RADIANS);
  const tall = item.half * Math.cos(up) + item.radius * Math.sin(up);
  const wide = Math.sin(Math.atan((vertical * width) / height));
  return margin * Math.max(tall / vertical + item.radius, item.radius / wide);
}

function draw(item, t) {
  const { canvas, renderer, camera, options } = item;
  if (!renderer) throw new Error(`scene3d("${options.model}") is not loaded yet. Create it before createFilm, which waits for it`);
  const width = canvas.offsetWidth;
  const height = canvas.offsetHeight;
  if (!width || !height) return;
  const limit = renderer.capabilities.maxTextureSize / Math.max(width, height);
  const ratio = Math.min(window.devicePixelRatio * options.samples, limit);
  if (item.size !== `${width} ${height} ${ratio}`) {
    renderer.setPixelRatio(ratio);
    renderer.setSize(width, height, false);
    item.size = `${width} ${height} ${ratio}`;
  }
  const { spin, around, away } = viewAt(t, options);
  const far = distance(item, width, height) * away;
  const up = (options.camera.elevation ?? 12) * RADIANS;
  item.turner.rotation.y = spin * RADIANS;
  camera.aspect = width / height;
  camera.near = far / 100;
  camera.far = far * 10;
  camera.position.set(
    far * Math.cos(up) * Math.sin(around * RADIANS),
    far * Math.sin(up),
    far * Math.cos(up) * Math.cos(around * RADIANS),
  );
  camera.lookAt(0, 0, 0);
  camera.updateProjectionMatrix();
  renderer.render(item.scene, camera);
}

export function scene3d(
  parent,
  { model, camera = {}, light = {}, move = 'turntable', at = 0, duration = 4, turns = 1, angle = MOVES[move], samples = 2, ...others } = {},
) {
  const options = { model, camera, light, move, at, duration, turns, angle, samples };
  const wrong = mistake({ ...options, angle: angle ?? 0 }, Object.keys(others));
  if (wrong) throw new Error(`scene3d("${model}"): ${wrong}`);
  if (!document.querySelector('canvas.scene3d')) document.head.insertAdjacentHTML('afterbegin', STYLE);
  const item = { canvas: el(parent, 'canvas.scene3d'), options };
  waitFor(load(item));
  return (t) => draw(item, t);
}
