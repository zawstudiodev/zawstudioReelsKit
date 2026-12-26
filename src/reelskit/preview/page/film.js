(() => {
  "use strict";

  const { fps, frames } = document.currentScript.dataset;
  const START_LIMIT_MS = 30000;
  const PAUSE_MS = 10;
  const HIDDEN_ERROR = "Script error.";
  const LISTING_MS = 50;
  const film = { failed: false, playsClips: false, folder: false, wanted: null, drawing: false };

  const tell = (message) => window.parent.postMessage(message, "*");
  const wait = (time) => new Promise((resolve) => setTimeout(resolve, time));
  const reason = (error) => (error instanceof Error ? error.message : String(error));

  const fail = (problem) => {
    film.failed = true;
    tell({ problem });
  };

  const blocked = ({ blockedURI: address, effectiveDirective: kind }) => {
    const fix = "Save the file next to the film page, or name the address in allow_network of motion.json";
    return `the film page may not use ${address} (${kind}). ${fix}`;
  };

  const watchErrors = () => {
    addEventListener(
      "error",
      (event) => {
        const address = event.target.src || event.target.href;
        if (event instanceof ErrorEvent) {
          fail(event.message === HIDDEN_ERROR ? "a file of the film page has an error" : event.message);
        } else if (address && new URL(address).origin !== location.origin) {
          fail(`cannot load ${address}`);
        }
      },
      true,
    );
    addEventListener("unhandledrejection", (event) => fail(reason(event.reason)));
    addEventListener("securitypolicyviolation", (event) => fail(blocked(event)));
  };

  const listClips = async () => {
    let start = performance.now();
    for (let frame = 0; frame < Number(frames); frame += 1) {
      window.filmClips.seek(frame / fps);
      if (performance.now() - start > LISTING_MS) {
        await wait(0);
        start = performance.now();
      }
    }
    return window.filmClips.list();
  };

  const waitForFilm = async () => {
    const end = performance.now() + START_LIMIT_MS;
    while (window.film === undefined && !film.failed && performance.now() < end) {
      await wait(PAUSE_MS);
    }
    if (window.film === undefined) {
      throw new Error(film.failed ? "the film page did not start" : "window.film is missing");
    }
    const late = Symbol("late");
    const first = await Promise.race([window.film.ready, wait(START_LIMIT_MS).then(() => late)]);
    if (first === late) {
      throw new Error(`window.film.ready did not finish within ${START_LIMIT_MS / 1000} s`);
    }
  };

  const start = async () => {
    try {
      await waitForFilm();
      film.playsClips = Boolean(window.filmClips?.start(Number(fps)));
      tell({ ready: true, clips: film.playsClips ? await listClips() : [] });
    } catch (error) {
      fail(reason(error));
    }
  };

  const draw = async (frame) => {
    (film.playsClips ? window.filmClips : window.film).seek(frame / fps);
    if (film.folder) {
      await window.filmClips.draw();
    }
    tell({ shown: frame });
  };

  const drawWanted = async () => {
    if (film.drawing) {
      return;
    }
    film.drawing = true;
    while (film.wanted !== null) {
      const frame = film.wanted;
      film.wanted = null;
      try {
        await draw(frame);
      } catch (error) {
        fail(`the film page failed at ${Number((frame / fps).toFixed(3))} s: ${reason(error)}`);
      }
    }
    film.drawing = false;
  };

  watchErrors();
  addEventListener("message", ({ source, data }) => {
    if (source !== window.parent || !data) {
      return;
    }
    if (typeof data.folder === "string") {
      window.filmClips.open(data.folder);
      film.folder = true;
    }
    if (Number.isInteger(data.frame)) {
      film.wanted = data.frame;
      drawWanted();
    }
  });
  start();
})();
