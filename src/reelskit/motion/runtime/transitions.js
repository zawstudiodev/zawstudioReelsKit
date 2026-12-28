import { address } from './clip.js';
import { waitFor } from './loading.js';
import { clamp, ease, el } from './motion.js';

const STYLE = '<style>:where(canvas.transition) { display: block; width: 100%; height: 100% }</style>';

const VERTEX = `#version 300 es
out vec2 uv;
void main() {
  vec2 corner = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
  uv = vec2(corner.x, 1.0 - corner.y);
  gl_Position = vec4(corner * 2.0 - 1.0, 0.0, 1.0);
}`;

const HEADER = `#version 300 es
precision highp float;
in vec2 uv;
out vec4 colour;
uniform sampler2D first;
uniform sampler2D second;
uniform vec2 size;
uniform vec2 firstSize;
uniform vec2 secondSize;
uniform float p;
const float PI = 3.14159265;

vec2 mirror(vec2 at) { return 1.0 - abs(mod(at, 2.0) - 1.0); }
vec2 cover(vec2 at, vec2 picture) {
  float scale = max(size.x / picture.x, size.y / picture.y);
  return (mirror(at) - 0.5) * size / (picture * scale) + 0.5;
}
vec4 A(vec2 at) { return texture(first, cover(at, firstSize)); }
vec4 B(vec2 at) { return texture(second, cover(at, secondSize)); }
float arc() { return sin(p * PI); }
float change() { return smoothstep(0.35, 0.65, p); }
vec4 both(vec2 at) { return mix(A(at), B(at), change()); }
float hash(vec2 at) {
  vec3 q = fract(vec3(at.xyx) * 0.1031);
  q += dot(q, q.yzx + 33.33);
  return fract((q.x + q.y) * q.z);
}
float noise(vec2 at) {
  vec2 cell = floor(at);
  vec2 f = fract(at);
  f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(cell), hash(cell + vec2(1, 0)), f.x), mix(hash(cell + vec2(0, 1)), hash(cell + vec2(1, 1)), f.x), f.y);
}
`;

export const SHADER_LICENSE = 'Written for ZAW Reels Kit by ZAWStudio, MIT license';

const SHADERS = {
  'zoom-blur': `void main() {
  vec4 sum = vec4(0);
  for (int i = 0; i < 32; i++) sum += both(0.5 + (uv - 0.5) * (1.0 - arc() * 0.35 * float(i) / 31.0));
  colour = sum / 32.0;
}`,
  liquid: `void main() {
  vec2 at = uv * vec2(3.0, 5.0);
  vec2 push = vec2(noise(at + 7.3), noise(at + 19.1)) - 0.5;
  float n = noise(at);
  float m = smoothstep(n - 0.1, n + 0.1, p * 1.2 - 0.1);
  colour = mix(A(uv + push * p * 0.4), B(uv + push * (1.0 - p) * 0.4), m);
}`,
  glitch: `void main() {
  float row = floor(uv.y * 28.0);
  float beat = floor(p * 14.0);
  float torn = step(0.55, hash(vec2(row, beat)));
  vec2 at = uv + vec2((hash(vec2(beat, row)) - 0.5) * 0.3 * torn * arc(), 0.0);
  bool next = p > 0.25 + 0.5 * hash(vec2(row, 3.0));
  vec2 split = vec2(0.025 * arc(), 0.0);
  vec4 middle = next ? B(at) : A(at);
  float red = next ? B(at + split).r : A(at + split).r;
  float blue = next ? B(at - split).b : A(at - split).b;
  colour = vec4(red, middle.g, blue, middle.a);
}`,
  'light-leak': `void main() {
  vec4 base = both(uv);
  vec2 away = (uv - vec2(mix(-0.2, 1.2, p), 0.35)) * vec2(1.0, size.y / size.x * 0.6);
  float glow = clamp((exp(-dot(away, away) * 2.5) * 1.3 + 0.25) * arc() * arc(), 0.0, 1.0);
  vec3 light = vec3(1.0, 0.74, 0.45) * glow;
  colour = vec4(1.0 - (1.0 - base.rgb) * (1.0 - light), base.a);
}`,
  'whip-up': `void main() {
  vec4 sum = vec4(0);
  for (int i = 0; i < 32; i++) {
    float y = uv.y + p + (float(i) / 31.0 - 0.5) * 0.16 * arc();
    sum += y < 1.0 ? A(vec2(uv.x, max(y, 0.0))) : B(vec2(uv.x, min(y - 1.0, 1.0)));
  }
  colour = sum / 32.0;
}`,
  swirl: `void main() {
  vec2 shape = vec2(1.0, size.y / size.x);
  vec2 from = (uv - 0.5) * shape;
  float near = clamp(1.0 - length(from) / (0.5 * length(shape)), 0.0, 1.0);
  float angle = arc() * 6.0 * near * near;
  mat2 turn = mat2(cos(angle), sin(angle), -sin(angle), cos(angle));
  colour = both(turn * from / shape + 0.5);
}`,
  ripple: `void main() {
  vec2 shape = vec2(1.0, size.y / size.x);
  vec2 from = (uv - 0.5) * shape;
  float d = length(from);
  float far = 0.5 * length(shape);
  vec2 wave = from / max(d, 0.0001) * sin(d * 45.0 - p * 30.0) * 0.025 * arc() / shape;
  float m = smoothstep(d - 0.1, d + 0.1, p * (far + 0.2) - 0.1);
  colour = mix(A(uv + wave), B(uv + wave), m);
}`,
  pixelate: `void main() {
  float cell = 1.0 + floor(arc() * 14.0) * size.x / 140.0;
  vec2 at = cell > 1.0 ? (floor((uv - 0.5) * size / cell) + 0.5) * cell / size + 0.5 : uv;
  colour = mix(A(at), B(at), smoothstep(0.45, 0.55, p));
}`,
  burn: `void main() {
  vec2 at = uv * vec2(4.0, 4.0 * size.y / size.x);
  float n = noise(at) * 0.65 + noise(at * 2.7) * 0.25 + noise(at * 6.1) * 0.1;
  float front = p * 1.3 - 0.15;
  vec4 base = mix(A(uv), B(uv), smoothstep(n - 0.02, n + 0.02, front));
  float rim = 1.0 - smoothstep(0.0, 0.1, abs(n - front));
  colour = vec4(mix(base.rgb, vec3(1.0, 0.55 + 0.35 * rim, 0.15), rim * 0.9), base.a);
}`,
  slices: `void main() {
  float column = floor(uv.x * 6.0);
  float moved = clamp(p * 1.5 - column * 0.1, 0.0, 1.0);
  moved = moved * moved * (3.0 - 2.0 * moved);
  float y = mod(column, 2.0) < 0.5 ? uv.y + moved : uv.y - moved;
  bool next = y < 0.0 || y > 1.0;
  vec2 at = vec2(uv.x, next ? fract(y) : y);
  colour = next ? B(at) : A(at);
}`,
};

export const transitionTypes = Object.freeze(Object.keys(SHADERS));

const side = (value) => (typeof value === 'string' && value) || value instanceof HTMLCanvasElement;

function mistake(from, to, { type, at, duration, curve }, unknown) {
  if (unknown.length) return `there is no option '${unknown[0]}'`;
  if (!side(from) || !side(to)) return 'each side must be the path of a picture or a canvas';
  if (!Object.hasOwn(SHADERS, type)) return `type must be one of: ${transitionTypes.join(', ')}`;
  if (!Number.isFinite(at)) return 'at must be a number of seconds';
  if (!(duration > 0)) return 'duration must be a number of seconds above 0';
  return typeof curve === 'function' ? '' : 'curve must be a function such as ease.inOut';
}

function program(gl, type) {
  const made = gl.createProgram();
  for (const [kind, source] of [
    [gl.VERTEX_SHADER, VERTEX],
    [gl.FRAGMENT_SHADER, HEADER + SHADERS[type]],
  ]) {
    const shader = gl.createShader(kind);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    gl.attachShader(made, shader);
  }
  gl.linkProgram(made);
  if (!gl.getProgramParameter(made, gl.LINK_STATUS)) {
    const reasons = gl.getAttachedShaders(made).map((shader) => gl.getShaderInfoLog(shader));
    throw new Error(`the shader does not compile: ${reasons.join(' ')}`);
  }
  return made;
}

function upload(item, unit) {
  const { gl, sources } = item;
  const source = sources[unit];
  const width = source.naturalWidth ?? source.width;
  const height = source.naturalHeight ?? source.height;
  gl.activeTexture(gl.TEXTURE0 + unit);
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
  gl.uniform2f(item.at[unit ? 'secondSize' : 'firstSize'], width, height);
}

async function picture(value) {
  if (typeof value !== 'string') return value;
  const image = new Image();
  image.src = address(value);
  await image.decode().catch(() => {
    throw new Error(`cannot load the picture ${value}`);
  });
  return image;
}

async function load(item, from, to) {
  try {
    item.sources = await Promise.all([picture(from), picture(to)]);
    const gl = item.canvas.getContext('webgl2', { preserveDrawingBuffer: true, premultipliedAlpha: false });
    if (!gl) throw new Error('the browser has no WebGL 2');
    const made = program(gl, item.type);
    gl.useProgram(made);
    const names = ['first', 'second', 'size', 'firstSize', 'secondSize', 'p'];
    Object.assign(item, { gl, at: Object.fromEntries(names.map((name) => [name, gl.getUniformLocation(made, name)])) });
    gl.uniform1i(item.at.second, 1);
    for (const unit of [0, 1]) {
      gl.activeTexture(gl.TEXTURE0 + unit);
      gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
      for (const [key, value] of [
        [gl.TEXTURE_MIN_FILTER, gl.LINEAR],
        [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE],
        [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE],
      ]) {
        gl.texParameteri(gl.TEXTURE_2D, key, value);
      }
      if (typeof [from, to][unit] === 'string') upload(item, unit);
    }
  } catch (error) {
    throw new Error(`transition("${item.type}"): ${error.message}`);
  }
}

function draw(item, t) {
  const { gl, canvas, type } = item;
  if (!gl) throw new Error(`transition("${type}") is not loaded yet. Create it before createFilm, which waits for it`);
  const width = Math.round(canvas.offsetWidth * window.devicePixelRatio);
  const height = Math.round(canvas.offsetHeight * window.devicePixelRatio);
  if (!width || !height) return;
  if (canvas.width !== width || canvas.height !== height) Object.assign(canvas, { width, height });
  item.sources.forEach((source, unit) => {
    if (source instanceof HTMLCanvasElement) upload(item, unit);
  });
  gl.viewport(0, 0, width, height);
  gl.uniform2f(item.at.size, width, height);
  gl.uniform1f(item.at.p, clamp(item.curve(clamp((t - item.at0) / item.duration))));
  gl.drawArrays(gl.TRIANGLES, 0, 3);
}

export function transition(parent, from, to, { type = 'zoom-blur', at = 0, duration = 0.6, curve = ease.inOut, ...others } = {}) {
  const wrong = mistake(from, to, { type, at, duration, curve }, Object.keys(others));
  if (wrong) throw new Error(`transition("${type}"): ${wrong}`);
  if (!document.querySelector('canvas.transition')) document.head.insertAdjacentHTML('afterbegin', STYLE);
  const item = { canvas: el(parent, 'canvas.transition'), type, at0: at, duration, curve };
  waitFor(load(item, from, to));
  return (t) => draw(item, t);
}
