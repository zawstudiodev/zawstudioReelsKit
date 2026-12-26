import { createPlayer } from "./player.js";
import { createScreen } from "./screen.js";
import { ask, listen } from "./server.js";

const WORK = { page: "Making the sound…", video: "Drawing the draft…" };
const ENDED = "The preview has ended. Start reels preview again, and this page will come back.";

const element = (id) => document.getElementById(id);
const film = element("film");
const state = { facts: null, version: 0, problems: [], ended: false };

const showProblems = () => {
  const { problems = [], file_problems: files = [] } = state.facts ?? {};
  const found = [...(state.ended ? [ENDED] : []), ...problems, ...files, ...state.problems];
  element("problems").textContent = [...new Set(found)].join("\n");
};

const report = (problem) => {
  state.problems = [...state.problems, problem];
  showProblems();
};

const say = (text) => {
  element("status").textContent = text;
};

const clock = (frame) => {
  const hundredths = Math.ceil((frame * 100) / state.facts.fps - 0.001);
  const seconds = ((hundredths % 6000) / 100).toFixed(2).padStart(5, "0");
  return `${Math.floor(hundredths / 6000)}:${seconds}`;
};

const showBar = () => {
  const { frames, making, kind, note } = state.facts;
  const place = clock(player.frame);
  element("time").value = player.frame;
  element("time").setAttribute("aria-valuetext", `${place}, frame ${player.frame}`);
  element("place").textContent = `${place} / ${clock(frames)}, frame ${player.frame}`;
  element("play").textContent = player.isPlaying ? "Pause" : "Play";
  element("play").disabled = !player.canPlay;
  element("work").textContent = [making ? WORK[kind] : "", note].filter(Boolean).join(" ");
  sessionStorage.setItem("frame", player.frame);
};

const screen = createScreen(element("screen"), element("still"), report);
const player = createPlayer(film, Number(sessionStorage.getItem("frame")), {
  draw: screen.draw,
  change: showBar,
  report,
});

const fit = () => {
  if (state.facts) {
    const { width, height } = state.facts;
    const { clientWidth, clientHeight } = element("stage");
    const scale = Math.min(clientWidth / width, clientHeight / height);
    element("screen").style.transform = `scale(${scale}) translateX(-50%)`;
  }
};

const showFilm = ({ name, frames, width, height, zones, platform }) => {
  document.title = `Preview of ${name}`;
  element("name").textContent = name;
  element("time").max = frames - 1;
  element("screen").style.width = `${width}px`;
  element("screen").style.height = `${height}px`;
  element("zones").style.borderWidth = `${zones.top}px ${zones.side}px ${zones.bottom}px`;
  element("zones-name").textContent = platform === "all" ? "Safe zones" : `Safe zones of ${platform}`;
  fit();
};

const apply = (facts) => {
  const isNew = facts.version !== state.version;
  Object.assign(state, { facts, version: facts.version, ended: false, problems: isNew ? [] : state.problems });
  if (isNew) {
    showFilm(facts);
  }
  player.open(facts);
  if (isNew) {
    screen.open(facts, player.frame);
  }
  showProblems();
};

const lose = () => {
  state.ended = true;
  showProblems();
};

const save = async () => {
  element("save").disabled = true;
  say("Saving the picture…");
  try {
    const { file } = await (await ask("save", player.frame)).json();
    say(`Saved ${file}`);
  } catch (error) {
    say(`The picture was not saved: ${error.message}`);
  }
  element("save").disabled = false;
};

const useKey = (event) => {
  const actions = { " ": player.toggle, ArrowLeft: () => player.step(-1), ArrowRight: () => player.step(1) };
  const isTaken = event.target.closest("button, input") || event.ctrlKey || event.altKey || event.metaKey;
  if (!isTaken && actions[event.key] && state.facts) {
    event.preventDefault();
    actions[event.key]();
  }
};

film.addEventListener("seeked", () => {
  if (player.hasDraft) {
    screen.hideStill();
  }
});
element("play").addEventListener("click", player.toggle);
element("back").addEventListener("click", () => player.step(-1));
element("forward").addEventListener("click", () => player.step(1));
element("time").addEventListener("input", (event) => player.go(Number(event.target.value)));
element("save").addEventListener("click", save);
element("show-zones").addEventListener("change", (event) => {
  element("zones").hidden = !event.target.checked;
});
document.addEventListener("keydown", useKey);
new ResizeObserver(fit).observe(element("stage"));
listen(apply, lose);
