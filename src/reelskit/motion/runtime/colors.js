const NOT_ACCENTS = /(^|-)(background|bg|paper|surface|box|text|ink|foreground|on)(-|$)/;

export function brandColors(fallback) {
  const style = getComputedStyle(document.documentElement);
  const colors = Array.from(style)
    .filter((name) => name.startsWith('--brand-') && !NOT_ACCENTS.test(name.slice('--brand-'.length)))
    .map((name) => style.getPropertyValue(name).trim())
    .filter((value) => CSS.supports('color', value));
  return colors.length ? [...new Set(colors)] : fallback;
}
