const moved = new Set();
const skipped = new Set();

function refuse(animation, label) {
  const { target, pseudoElement } = animation.effect;
  const element = `<${target.localName}${target.id && ` id="${target.id}"`}>${pseudoElement ?? ''}`;
  const reason = 'follows the scroll position, and a film does not scroll';
  throw new Error(`${label} of ${element} ${reason}. Remove its scroll or view timeline, then it follows the film time`);
}

function hold(animation, scenes, held) {
  if (held.has(animation) || animation.playState === 'paused') return;
  const label = animation.animationName ?? 'element.animate()';
  if (animation.timeline && !(animation.timeline instanceof DocumentTimeline)) refuse(animation, label);
  const around = scenes.filter(({ root }) => root.contains(animation.effect.target));
  held.set(animation, Math.max(0, ...around.map(({ from }) => from)));
  moved.add(label);
}

function place(animation, elapsed) {
  const rate = animation.playbackRate;
  const origin = rate < 0 ? animation.effect.getComputedTiming().endTime : 0;
  animation.pause();
  animation.currentTime = origin + Math.round(elapsed * rate * 1e6) / 1e3;
}

const isTransition = (animation) => animation instanceof CSSTransition;

function endTransitions() {
  const running = document.getAnimations().filter((item) => isTransition(item) && item.playState !== 'paused');
  for (const transition of running) {
    skipped.add(transition.transitionProperty);
    transition.finish();
  }
  if (running.length) endTransitions();
}

export function followTime(scenes) {
  const held = new Map();
  window.filmAnimations = { list: () => ({ moved: [...moved], skipped: [...skipped] }) };
  return (t) => {
    for (const animation of document.getAnimations()) if (!isTransition(animation)) hold(animation, scenes, held);
    for (const [animation, start] of held) {
      if (animation.playState === 'idle') held.delete(animation);
      else place(animation, t - start);
    }
    endTransitions();
  };
}
