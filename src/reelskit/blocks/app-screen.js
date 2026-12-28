import { device, el } from 'motion';
import { block, rise, words } from './base.js';

function sampleScreen() {
  const page = document.createElement('div');
  page.dataset.decor = '';
  page.style.cssText = 'min-height: 100%; padding: 56px 20px 20px; background: #f4f5f7; color: #14120f';
  for (const text of ['Sample app', 'Today', 'Your orders', 'Messages', 'Reports', 'Settings', 'Invoices', 'Calendar', 'Files', 'Team', 'Profile', 'Help']) {
    const row = el(page, 'div');
    row.textContent = text;
    row.style.cssText = 'margin-bottom: 14px; padding: 18px; border-radius: 14px; background: #fff; font-size: 26px';
  }
  return page;
}

export function appScreenBlock(stage, settings = {}) {
  const { at = 0, duration = 4, sound = 'click', heading = 'Sample app' } = settings;
  const { screen = sampleScreen(), type = 'phone', url = 'example.com' } = settings;
  return block(stage, 'app-screen', { at, duration, sound }, (box) => {
    const main = words(box, 'h2.block-heading', heading);
    main.style.fontSize = '64px';
    const show = device(box, {
      type,
      screen,
      url,
      width: type === 'phone' ? 320 : type === 'tablet' ? 500 : 780,
      scroll: [[0.8, 0], [duration - 0.5, 1]],
      tap: [{ at: 1.6, x: 0.5, y: 0.4 }],
    });
    return (t) => {
      rise(main, t);
      rise(show.node, t, 0.2);
      show(t);
    };
  });
}
