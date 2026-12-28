import { cue, ease, el, tween } from 'motion';

const STYLE = `<style class="block-look">
:where(.block) {
  --block-background: var(--brand-background, #14120f);
  --block-accent: var(--brand-accent, #ffd400);
  position: absolute; inset: 0; overflow: hidden; background: var(--block-background);
  color: oklch(from var(--block-background) clamp(0, (0.66 / l - 1) * infinity, 1) 0 0);
  font-family: var(--brand-font, system-ui), sans-serif; line-height: 1.3; text-align: center;
}
:where(.block-box) {
  position: absolute; left: 150px; right: 150px; top: 20%; bottom: 36%;
  display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 40px;
}
:where(.block-box *) { margin: 0; max-width: 100%; box-sizing: border-box; overflow-wrap: anywhere }
:where(.block-heading) { font-size: 80px; font-weight: 800 }
:where(.block-text) { font-size: 44px }
:where(.block-card) {
  width: 100%; padding: 32px 40px; border-radius: 24px; font-size: 44px;
  background: color-mix(in srgb, currentColor 10%, transparent);
}
:where(.block-mark) { color: var(--block-accent) }
</style>`;

export function block(stage, name, { at, duration, sound }, build) {
  if (!document.querySelector('style.block-look')) document.head.insertAdjacentHTML('afterbegin', STYLE);
  const root = el(stage, `section.block.block-${name}`);
  const box = el(root, 'div.block-box');
  const draw = build(box, root);
  if (sound) cue(at, sound);
  const update = (t) => {
    box.style.scale = 1 + t * 0.008;
    draw(t);
  };
  return { root, from: at, to: at + duration, update };
}

export function words(parent, selector, text) {
  const node = el(parent, selector);
  node.textContent = text;
  return node;
}

export function rise(node, t, at = 0) {
  const shown = tween(t, at, 0.6, ease.expoOut);
  node.style.opacity = shown;
  node.style.translate = `0 ${60 * (1 - shown)}px`;
}
