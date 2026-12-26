import { ask } from "./server.js";

const SECOND_MS = 1000;
const ROUNDING = 0.001;

export const createPlayer = (film, firstFrame, { draw, change, report }) => {
  const state = { facts: null, frame: firstFrame, playing: false, resumes: false, media: 0, from: { at: 0, frame: 0 } };

  const isVideo = () => state.facts.kind === "video";
  const hasDraft = () => isVideo() && state.media !== 0 && state.media === state.facts.version;
  const lastFrame = () => state.facts.frames - 1;
  const inside = (frame) => Math.min(Math.max(frame, 0), lastFrame());

  const showFrame = () => {
    if (!hasDraft()) {
      draw(state.frame);
    } else if (!state.playing) {
      film.currentTime = (state.frame + 0.5) / state.facts.fps;
    }
    change();
  };

  const readClock = () => {
    if (state.media && !film.paused && !film.ended) {
      state.from = { at: performance.now(), frame: film.currentTime * state.facts.fps };
      return state.from.frame;
    }
    return state.from.frame + ((performance.now() - state.from.at) / SECOND_MS) * state.facts.fps;
  };

  const startMedia = async () => {
    const second = state.frame / state.facts.fps;
    state.from = { at: performance.now(), frame: state.frame };
    if (!state.media || second >= film.duration) {
      film.pause();
      return;
    }
    film.currentTime = second;
    try {
      await film.play();
    } catch (error) {
      if (error.name !== "AbortError") {
        report(`the browser cannot play the sound: ${error.message}`);
      }
    }
  };

  const pause = () => {
    state.playing = false;
    state.resumes = false;
    film.pause();
    showFrame();
  };

  const follow = () => {
    if (!state.playing) {
      return;
    }
    const frame = Math.floor(readClock() + ROUNDING);
    if (frame > lastFrame()) {
      state.frame = lastFrame();
      pause();
      return;
    }
    if (frame !== state.frame) {
      state.frame = inside(frame);
      showFrame();
    }
    requestAnimationFrame(follow);
  };

  const play = () => {
    if (state.frame === lastFrame()) {
      state.frame = 0;
    }
    state.playing = true;
    startMedia();
    showFrame();
    requestAnimationFrame(follow);
  };

  const removeMedia = () => {
    state.media = 0;
    film.removeAttribute("src");
    film.load();
  };

  const loadMedia = async (number) => {
    let file = null;
    try {
      file = await (await ask(`media?version=${number}`)).blob();
    } catch {
      return;
    }
    if (number !== state.facts.media) {
      return;
    }
    URL.revokeObjectURL(film.src);
    film.src = URL.createObjectURL(file);
    state.media = number;
    if (state.playing) {
      startMedia();
    } else if (state.resumes) {
      play();
    } else {
      showFrame();
    }
  };

  const go = (frame) => {
    state.frame = inside(frame);
    if (state.playing) {
      startMedia();
    }
    showFrame();
  };

  return {
    open(facts) {
      state.facts = facts;
      state.frame = inside(state.frame);
      film.hidden = !isVideo();
      if (state.playing && isVideo() && !hasDraft()) {
        pause();
        state.resumes = true;
      }
      if (facts.media === 0 && state.media !== 0) {
        removeMedia();
      } else if (facts.media !== state.media) {
        loadMedia(facts.media);
      }
      change();
    },
    go,
    step(frames) {
      if (state.playing) {
        pause();
      }
      go(state.frame + frames);
    },
    toggle() {
      if (state.playing) {
        pause();
      } else if (!isVideo() || hasDraft()) {
        play();
      }
    },
    get frame() {
      return state.frame;
    },
    get isPlaying() {
      return state.playing;
    },
    get canPlay() {
      return !isVideo() || hasDraft();
    },
    get hasDraft() {
      return hasDraft();
    },
  };
};
