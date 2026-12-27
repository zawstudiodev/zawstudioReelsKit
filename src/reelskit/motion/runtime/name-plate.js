import { ease, el, tween } from './motion.js';

const STYLE = `<style class="name-plate-look">
:where(.name-plate) {
  --plate: var(--brand-background, #14120f);
  position: absolute; left: 150px; bottom: 36%; max-width: calc(100% - 300px); box-sizing: border-box;
  padding: 24px 40px; border-left: 12px solid var(--brand-accent, #ffd400);
  color: oklch(from var(--plate) clamp(0, (0.66 / l - 1) * infinity, 1) 0 0); background: var(--plate);
  line-height: 1.3; overflow-wrap: anywhere;
}
:where(.name-plate .name) { font-size: 56px; font-weight: 700 }
:where(.name-plate .role) { font-size: 40px }
</style>`;

function mistake(name, role, { at, duration }, unknown) {
  if (typeof name !== 'string' || !name.trim()) return 'the second value must be the name';
  if (typeof role !== 'string') return "the third value must be the role, or '' without one";
  if (unknown.length) return `there is no option '${unknown[0]}', use at, duration`;
  if (!Number.isFinite(at)) return 'at must be a number of seconds';
  return duration > 0 ? '' : 'duration must be a number of seconds above 0';
}

export function namePlate(parent, name, role = '', { at = 0, duration = Infinity, ...others } = {}) {
  const wrong = mistake(name, role, { at, duration }, Object.keys(others));
  if (wrong) throw new Error(`namePlate(): ${wrong}`);
  if (!document.querySelector('style.name-plate-look')) document.head.insertAdjacentHTML('afterbegin', STYLE);
  const node = el(parent, 'div.name-plate');
  el(node, 'div.name').textContent = name;
  if (role) el(node, 'div.role').textContent = role;
  const end = at + duration;
  return (t) => {
    node.style.display = t >= at && t < end ? '' : 'none';
    const shown = tween(t, at, 0.5) * (1 - tween(t, end - 0.25, 0.25, ease.in));
    node.style.opacity = shown;
    node.style.transform = `translateX(${-60 * (1 - shown)}px)`;
  };
}
