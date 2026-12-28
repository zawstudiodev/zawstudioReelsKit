"use strict";

const data = JSON.parse(document.getElementById("data").textContent);
const element = (id) => document.getElementById(id);
const script = element("script");
const parts = data.parts;
const name = data.kind.charAt(0).toUpperCase() + data.kind.slice(1);
let time = 0;
let running = false;
let last = 0;
let size = 3;

const blocks = parts.map((part) => {
  const block = document.createElement("p");
  block.textContent = part.text || "(no text)";
  block.classList.toggle("silent", !part.text);
  script.append(block);
  return block;
});

function index() {
  let found = 0;
  parts.forEach((part, number) => {
    if (part.start <= time) found = number;
  });
  return found;
}

function offset(number) {
  const part = parts[number];
  const block = blocks[number];
  if (time <= part.end) {
    const share = Math.max(0, time - part.start) / (part.end - part.start);
    return block.offsetTop + share * block.offsetHeight;
  }
  return block.offsetTop + block.offsetHeight;
}

function clock(seconds) {
  const whole = Math.ceil(seconds - 0.001);
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

function draw() {
  const number = index();
  script.style.transform = `translateY(${-offset(number)}px)`;
  blocks.forEach((block, at) => block.classList.toggle("current", at === number));
  element("scene").textContent = `${name} ${number + 1} of ${parts.length}`;
  element("left").textContent = `${clock(data.duration - time)} left`;
  element("play").textContent = running ? "Pause" : "Start";
}

function frame(now) {
  if (!running) return;
  time = Math.min(data.duration, time + Math.max(0, now - last) / 1000);
  last = now;
  if (time >= data.duration) running = false;
  draw();
  requestAnimationFrame(frame);
}

function toggle() {
  running = !running;
  if (running) {
    if (time >= data.duration) time = 0;
    last = performance.now();
    requestAnimationFrame(frame);
  }
  draw();
}

function go(seconds) {
  time = seconds;
  draw();
}

function next() {
  const number = index();
  go(number + 1 < parts.length ? parts[number + 1].start : data.duration);
}

function back() {
  const number = index();
  const started = time - parts[number].start > 1;
  go(parts[started ? number : Math.max(0, number - 1)].start);
}

function restart() {
  running = false;
  go(0);
}

function mirror() {
  const on = element("stage").classList.toggle("mirrored");
  element("mirror").setAttribute("aria-pressed", String(on));
}

function resize(step) {
  size = Math.min(8, Math.max(1.5, size + step));
  script.style.setProperty("--size", `${size}rem`);
  draw();
}

const buttons = { play: toggle, back, next, restart, mirror, smaller: () => resize(-0.5), larger: () => resize(0.5) };
for (const [id, action] of Object.entries(buttons)) {
  element(id).addEventListener("click", (event) => {
    action();
    event.currentTarget.blur();
  });
}
element("view").addEventListener("click", toggle);

const keys = {
  " ": toggle,
  Enter: toggle,
  MediaPlayPause: toggle,
  PageDown: next,
  ArrowRight: next,
  ArrowDown: next,
  PageUp: back,
  ArrowLeft: back,
  ArrowUp: back,
  Home: restart,
  r: restart,
  m: mirror,
  "+": () => resize(0.5),
  "-": () => resize(-0.5),
};
document.addEventListener("keydown", (event) => {
  const action = keys[event.key];
  if (!action || event.ctrlKey || event.metaKey || event.altKey) return;
  event.preventDefault();
  if (!event.repeat) action();
});
window.addEventListener("resize", draw);

if (data.mirrored) mirror();
draw();
