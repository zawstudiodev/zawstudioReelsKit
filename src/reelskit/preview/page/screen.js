import { ask, wait } from "./server.js";

const CLIPS_PATIENCE_MS = 700;

const makePage = (address) => {
  const page = document.createElement("iframe");
  page.className = "waiting";
  page.title = "Film";
  page.tabIndex = -1;
  page.inert = true;
  page.sandbox = "allow-scripts allow-same-origin";
  page.src = address;
  return page;
};

export const createScreen = (box, still, report) => {
  const state = { facts: null, frame: 0, current: null, next: null, needsStill: false, drawing: false, drawn: -1 };

  const send = (page, message) => page.contentWindow?.postMessage(message, state.facts.film);

  const drawStill = async () => {
    if (state.drawing) {
      return;
    }
    state.drawing = true;
    while (state.needsStill && state.drawn !== state.frame) {
      state.drawn = state.frame;
      try {
        const picture = await (await ask(`frame?number=${state.drawn}`)).blob();
        URL.revokeObjectURL(still.src);
        still.src = URL.createObjectURL(picture);
        still.hidden = !state.needsStill;
      } catch (error) {
        report(error.message);
      }
    }
    state.drawing = false;
  };

  const openPage = () => {
    state.next?.remove();
    state.next = makePage(`${state.facts.film}/${state.facts.page}`);
    box.prepend(state.next);
  };

  const closePages = () => {
    state.current?.remove();
    state.next?.remove();
    state.current = null;
    state.next = null;
  };

  const swapPages = () => {
    state.current?.remove();
    state.current = state.next;
    state.next = null;
    state.current.className = "";
    send(state.current, { frame: state.frame });
  };

  const openClips = async (page, clips) => {
    try {
      const { folder } = await (await ask("clips", clips)).json();
      send(page, { folder, frame: state.frame });
    } catch (error) {
      report(error.message);
    }
  };

  const startPage = async (page, clips) => {
    if (clips.length) {
      await Promise.race([openClips(page, clips), wait(CLIPS_PATIENCE_MS)]);
    }
    send(page, { frame: state.frame });
  };

  window.addEventListener("message", ({ source, origin, data }) => {
    const page = [state.current, state.next].find((item) => item?.contentWindow === source);
    if (!page || origin !== state.facts.film) {
      return;
    }
    if (typeof data.problem === "string") {
      report(data.problem);
    } else if (Array.isArray(data.clips)) {
      startPage(page, data.clips);
    } else if (page === state.next && Number.isInteger(data.shown)) {
      swapPages();
    }
  });

  return {
    open(facts, frame) {
      Object.assign(state, { facts, frame, drawn: -1, needsStill: facts.kind === "video" });
      if (state.needsStill) {
        closePages();
        drawStill();
      } else {
        still.hidden = true;
        openPage();
      }
    },
    draw(frame) {
      state.frame = frame;
      if (state.needsStill) {
        drawStill();
      } else if (state.current) {
        send(state.current, { frame });
      }
    },
    hideStill() {
      state.needsStill = false;
      still.hidden = true;
    },
  };
};
