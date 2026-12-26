color => {
  document.getElementById('reelskit-letters')?.remove();
  if (color) {
    const letters = ':not([data-decor], [data-decor] *)';
    const style = document.createElement('style');
    style.id = 'reelskit-letters';
    style.textContent = `
      ${letters} { -webkit-text-fill-color: ${color} !important }
      :is(text, tspan, textPath)${letters} { fill: ${color} !important }
    `;
    document.head.append(style);
  }
  for (const animation of document.getAnimations()) {
    if (/fill/.test(animation.transitionProperty ?? '')) animation.finish();
  }
}
