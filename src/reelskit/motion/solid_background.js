() => {
  const isOpaque = (color) => color !== 'transparent' && !color.startsWith('rgba(') && !color.includes(' / ');
  const coversPicture = (element) => {
    if (element === document.documentElement || element === document.body) return true;
    const { left, top, right, bottom } = element.getBoundingClientRect();
    return left <= 0 && top <= 0 && right >= innerWidth && bottom >= innerHeight;
  };
  const name = (element) =>
    element.localName + (element.id ? `#${element.id}` : '') + Array.from(element.classList, (part) => `.${part}`).join('');
  const covering = Array.from(document.querySelectorAll('html, body, body *')).filter(
    (element) => element.checkVisibility({ opacityProperty: true, visibilityProperty: true }) && coversPicture(element),
  );
  const colored = covering.filter((element) => isOpaque(getComputedStyle(element).backgroundColor));
  const drawn = covering.filter(
    (element) => element.matches('canvas, img, video, svg') || getComputedStyle(element).backgroundImage !== 'none',
  );
  return Array.from(new Set((colored.length ? colored : drawn).map(name)));
}
