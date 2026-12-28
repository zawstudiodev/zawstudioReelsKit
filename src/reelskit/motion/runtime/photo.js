import { address } from './clip.js';
import { film } from './film.js';
import { note, waitFor } from './loading.js';
import { clamp, ease, el, lerp, wobble } from './motion.js';

const MOVES = ['push', 'pull', 'left', 'right', 'up', 'down'];
const DEPTH_SHIFT = 0.12;
const SHARP = 0.9;
const VERTEX = `#version 300 es
in vec2 corner; out vec2 place;
void main() { place = corner * vec2(0.5, -0.5) + 0.5; gl_Position = vec4(corner, 0.0, 1.0); }`;
const FRAGMENT = `#version 300 es
precision highp float;
in vec2 place; out vec4 color;
uniform sampler2D picture, depth;
uniform vec4 view;
uniform vec2 focus;
uniform float push;
void main() {
  vec2 point = view.xy + place * view.zw;
  float near = textureLod(depth, point, 4.0).r - 0.5;
  point = focus + (point - focus) * (1.0 - near * push);
  color = texture(picture, point);
}`;

export function photoView(progress, { move, zoom, focus, image, box, drift = [0, 0] }) {
  const push = move === 'push' ? progress : move === 'pull' ? 1 - progress : 1;
  const z = lerp(1, zoom, push);
  const width = Math.min(1, box / image) / z;
  const height = Math.min(1, image / box) / z;
  const place = (centre, size, shift) => clamp(centre + shift, size / 2, 1 - size / 2);
  let x = place(focus[0], width, 0);
  let y = place(focus[1], height, 0);
  if (move === 'left' || move === 'right') {
    const way = move === 'right' ? progress : 1 - progress;
    x = lerp(place(focus[0], width, -width / 3), place(focus[0], width, width / 3), way);
  }
  if (move === 'up' || move === 'down') {
    const way = move === 'down' ? progress : 1 - progress;
    y = lerp(place(focus[1], height, -height / 3), place(focus[1], height, height / 3), way);
  }
  x = place(x, width, drift[0] * width);
  y = place(y, height, drift[1] * height);
  return { x: x - width / 2, y: y - height / 2, width, height, push };
}

const isShare = (value) => Number.isFinite(value) && value >= 0 && value <= 1;

function mistake(file, { move, focus, zoom, at, duration, seed }, unknown) {
  if (typeof file !== 'string' || !file) return 'the second value must be the path of a picture';
  if (unknown.length) return `there is no option '${unknown[0]}', use move, focus, zoom, depth, at, duration, seed`;
  if (!MOVES.includes(move)) return `move must be one of: ${MOVES.join(', ')}`;
  if (!Array.isArray(focus) || focus.length !== 2 || !focus.every(isShare)) return 'focus must be [x, y] from 0 to 1';
  if (!(zoom >= 1 && zoom <= 3)) return 'zoom must be a number from 1 to 3';
  if (!Number.isFinite(at) || !(duration > 0) || !Number.isFinite(seed)) {
    return 'at and seed must be numbers, and duration must be above 0';
  }
  return '';
}

async function picture(file) {
  const image = new Image();
  image.src = address(file);
  try {
    await image.decode();
  } catch {
    throw new Error(`photo(): cannot load the picture ${file}`);
  }
  return image;
}

function painter(canvas) {
  const gl = canvas.getContext('webgl2', { preserveDrawingBuffer: true, antialias: false });
  if (!gl) throw new Error('photo(): this browser has no WebGL 2');
  const program = gl.createProgram();
  for (const [type, code] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, code);
    gl.compileShader(shader);
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);
  gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  const texture = (unit, source) => {
    gl.activeTexture(gl.TEXTURE0 + unit);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    if (source) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
    else gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([128, 128, 128, 255]));
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
  };
  const uniform = (name) => gl.getUniformLocation(program, name);
  return (image, depth) => {
    texture(0, image);
    texture(1, depth);
    gl.uniform1i(uniform('picture'), 0);
    gl.uniform1i(uniform('depth'), 1);
    return ({ x, y, width, height, push }, focus) => {
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.uniform4f(uniform('view'), x, y, width, height);
      gl.uniform2f(uniform('focus'), ...focus);
      gl.uniform1f(uniform('push'), depth ? DEPTH_SHIFT * push : 0);
      gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
    };
  };
}

export function photo(parent, file, options = {}) {
  const { move = 'push', focus = [0.5, 0.5], zoom = 1.15, depth, at = 0, duration = 4, seed = 1, ...others } = options;
  const wrong = mistake(file, { move, focus, zoom, at, duration, seed }, Object.keys(others));
  if (wrong) throw new Error(`photo(): ${wrong}`);
  const canvas = el(parent, 'canvas.photo');
  canvas.style.cssText = 'position: absolute; inset: 0; width: 100%; height: 100%';
  let show = null;
  let last = 0;
  const update = (t) => {
    last = t;
    if (!show) return;
    const progress = ease.inOut(clamp((t - at) / duration)) * 0.5 + clamp((t - at) / duration) * 0.5;
    const drift = [1, 2].map((part) => wobble(t * 0.4, seed + part) * 0.004);
    show(progress, drift);
  };
  const load = async () => {
    const [image, near] = await Promise.all([picture(file), depth ? picture(depth) : null]);
    const width = canvas.offsetWidth || film.width;
    const height = canvas.offsetHeight || film.height;
    Object.assign(canvas, {
      width: Math.round(width * window.devicePixelRatio),
      height: Math.round(height * window.devicePixelRatio),
    });
    const size = { image: image.naturalWidth / image.naturalHeight, box: width / height };
    const used = (image.naturalWidth * Math.min(1, size.box / size.image)) / zoom;
    if (used < canvas.width * SHARP) {
      note(`photo(): ${file} is too small, at zoom ${zoom} it shows ${Math.round(used)} px across ${canvas.width} px and looks soft`);
    }
    const paint = painter(canvas)(image, near);
    show = (progress, drift) => paint(photoView(progress, { move, zoom, focus, drift, ...size }), focus);
    update(last);
  };
  waitFor(load());
  return update;
}
