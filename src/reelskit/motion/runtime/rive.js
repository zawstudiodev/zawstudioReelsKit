import { address } from './clip.js';
import { waitFor } from './loading.js';
import { el } from './motion.js';

const PLAYER = 'vendor/rive/canvas_advanced_single.mjs';
const PACKAGE = '@rive-app/canvas-advanced-single';
const RATE = 120;
const STYLE = '<style>:where(canvas.rive) { display: block; width: 100%; height: 100% }</style>';

let player;

function mistake(file, { at, speed, inputs, animation, stateMachine }, unknown) {
  if (typeof file !== 'string' || !file) return 'the second value must be the path of a .riv file';
  if (unknown.length) return `there is no option '${unknown[0]}'`;
  if (!Number.isFinite(at)) return 'at must be a number of seconds';
  if (!Number.isFinite(speed) || !(speed > 0)) return 'speed must be a number above 0';
  if (animation && stateMachine) return 'give animation or stateMachine, not both';
  const right = ([time, name, value]) =>
    Number.isFinite(time) && typeof name === 'string' && (typeof value === 'boolean' || Number.isFinite(value));
  if (!Array.isArray(inputs) || !inputs.every((item) => Array.isArray(item) && right(item))) {
    return "inputs must be a list such as [[1.2, 'happy', true]]";
  }
  if (inputs.length && animation) return 'only a state machine takes inputs';
  return '';
}

async function startPlayer() {
  const url = new URL(PLAYER, document.baseURI);
  try {
    const { default: Rive } = await import(url.href);
    return await Rive();
  } catch (error) {
    const place = decodeURIComponent(url.pathname.slice(1));
    throw new Error(
      `the kit does not contain the Rive runtime. Put canvas_advanced_single.mjs from the npm package ${PACKAGE} into ${place} (${error.message})`,
    );
  }
}

function found(value, what, name) {
  if (value) return value;
  throw new Error(`there is no ${what} '${name}' in the file`);
}

function chosen(artboard, { animation, stateMachine }) {
  if (stateMachine) return { machine: found(artboard.stateMachineByName(stateMachine), 'state machine', stateMachine) };
  if (animation) return { linear: found(artboard.animationByName(animation), 'animation', animation) };
  if (artboard.stateMachineCount()) return { machine: artboard.stateMachineByIndex(0) };
  return { linear: found(artboard.animationCount() && artboard.animationByIndex(0), 'animation', 'first') };
}

function inputNamed(rive, machine, name, value) {
  const all = Array.from({ length: machine.inputCount() }, (_, i) => machine.input(i));
  const input = all.find((one) => one.name === name);
  if (!input) {
    const names = all.map((one) => one.name).join(', ') || 'none';
    throw new Error(`there is no input '${name}', the state machine has: ${names}`);
  }
  if (input.type === rive.SMIInput.number) {
    if (typeof value !== 'number') throw new Error(`the input '${name}' takes a number`);
    return () => (input.asNumber().value = value);
  }
  if (typeof value !== 'boolean') throw new Error(`the input '${name}' takes true or false`);
  if (input.type === rive.SMIInput.trigger) return () => value && input.asTrigger().fire();
  return () => (input.asBool().value = value);
}

function start(item) {
  item.instance?.drop();
  const { rive, source, options } = item;
  const artboard = options.artboard
    ? found(source.artboardByName(options.artboard), 'artboard', options.artboard)
    : source.defaultArtboard();
  const { machine, linear } = chosen(artboard, options);
  const player = machine
    ? new rive.StateMachineInstance(machine, artboard)
    : new rive.LinearAnimationInstance(linear, artboard);
  const changes = options.inputs
    .map(([time, name, value]) => ({
      step: Math.max(0, Math.round((time - options.at) * options.speed * RATE)),
      apply: inputNamed(rive, player, name, value),
    }))
    .sort((a, b) => a.step - b.step);
  const advance = (seconds) => {
    if (machine) {
      player.advanceAndApply(seconds);
      return;
    }
    player.advance(seconds);
    player.apply(1);
    artboard.advance(seconds);
  };
  const instance = { artboard, step: 0, next: 0, changes, advance };
  instance.drop = () => {
    player.delete();
    artboard.delete();
  };
  advance(0);
  item.instance = instance;
}

async function load(item) {
  try {
    player ??= startPlayer();
    const [rive, answer] = await Promise.all([player, fetch(address(item.file))]);
    if (!answer.ok) throw new Error(`cannot load the file (status ${answer.status})`);
    const source = await rive.load(new Uint8Array(await answer.arrayBuffer()));
    if (!source) throw new Error('the file is damaged or is not a Rive file');
    Object.assign(item, { rive, source, renderer: rive.makeRenderer(item.canvas) });
    start(item);
  } catch (error) {
    throw new Error(`rive("${item.file}"): ${error.message}`);
  }
}

function move(item, t) {
  const { at, speed } = item.options;
  const target = Math.round(Math.max(0, t - at) * speed * RATE);
  if (target < item.instance.step) start(item);
  const { instance } = item;
  const change = () => {
    while (instance.changes[instance.next]?.step <= instance.step) instance.changes[instance.next++].apply();
  };
  change();
  while (instance.step < target) {
    instance.advance(1 / RATE);
    instance.step += 1;
    change();
  }
}

function draw(item, t) {
  const { rive, canvas, renderer, file } = item;
  if (!item.instance) throw new Error(`rive("${file}") is not loaded yet. Create it before createFilm, which waits for it`);
  move(item, t);
  const width = Math.round(canvas.offsetWidth * window.devicePixelRatio);
  const height = Math.round(canvas.offsetHeight * window.devicePixelRatio);
  if (!width || !height) return;
  if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, { width, height });
  const { artboard } = item.instance;
  renderer.clear();
  renderer.save();
  renderer.align(rive.Fit.contain, rive.Alignment.center, { minX: 0, minY: 0, maxX: width, maxY: height }, artboard.bounds);
  artboard.draw(renderer);
  renderer.restore();
  rive.resolveAnimationFrame();
}

export function rive(parent, file, { artboard, animation, stateMachine, inputs = [], at = 0, speed = 1, ...others } = {}) {
  const options = { artboard, animation, stateMachine, inputs, at, speed };
  const wrong = mistake(file, options, Object.keys(others));
  if (wrong) throw new Error(`rive("${file}"): ${wrong}`);
  if (!document.querySelector('canvas.rive')) document.head.insertAdjacentHTML('afterbegin', STYLE);
  const item = { canvas: el(parent, 'canvas.rive'), file, options };
  waitFor(load(item));
  return (t) => draw(item, t);
}
