color => {
  const paint = (selector) => `${selector} { -webkit-text-fill-color: ${color} !important; transition: none !important }`;
  const own = '*:not([data-decor], [data-decor] *)';
  const inDrawing = ':is(text, tspan, textPath):not([data-decor] *)';
  window.reelskitLetters ??= new CSSStyleSheet();
  const rules = [own, `${own}::before`, `${own}::after`].map(paint).join(' ');
  const fill = `${inDrawing} { fill: ${color} !important; fill-opacity: 1 !important }`;
  window.reelskitLetters.replaceSync(color ? `@layer reelskit-letters { ${rules} ${fill} }` : '');
  if (!document.adoptedStyleSheets.includes(window.reelskitLetters)) {
    document.adoptedStyleSheets = [...document.adoptedStyleSheets, window.reelskitLetters];
  }
}
