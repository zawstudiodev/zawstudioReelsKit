() => {
  const faces = {};
  const plain = (family) => family.trim().replace(/^(["'])(.*)\1$/, '$2');
  const collect = (rules, base) => {
    for (const rule of rules) {
      if (rule instanceof CSSFontFaceRule) {
        const files = [...rule.style.getPropertyValue('src').matchAll(/url\(\s*(["']?)(.*?)\1\s*\)/g)];
        const family = plain(rule.style.getPropertyValue('font-family')).toLowerCase();
        (faces[family] ??= []).push(...files.map(([, , address]) => new URL(address.replaceAll('\\', ''), base).href));
      } else if (rule instanceof CSSImportRule) {
        read(rule.styleSheet);
      } else if (rule.cssRules) {
        collect(rule.cssRules, base);
      }
    }
  };
  const read = (sheet) => {
    try {
      collect(sheet?.cssRules ?? [], sheet?.href ?? document.baseURI);
    } catch (error) {
      if (error.name !== 'SecurityError') throw error;
    }
  };
  [...document.styleSheets, ...document.adoptedStyleSheets].forEach(read);

  const shown = (text, { textTransform }) => {
    if (textTransform === 'uppercase') return text.toUpperCase();
    return textTransform === 'capitalize' ? `${text} ${text.toUpperCase()}` : text;
  };
  const clean = (text) => text.replace(/\s+/g, ' ').trim();
  const lineOf = (element) =>
    element.localName === 'span' || getComputedStyle(element).display === 'inline' ? lineOf(element.parentElement) : element;

  const texts = {};
  const nodes = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (nodes.nextNode()) {
    const element = nodes.currentNode.parentElement;
    if (!nodes.currentNode.data.trim() || element.closest('script, style, noscript, title, desc')) continue;
    const style = getComputedStyle(element);
    (texts[style.fontFamily] ??= {})[clean(shown(nodes.currentNode.data, style))] ??= clean(lineOf(element).textContent);
  }
  const written = Object.entries(texts).map(([stack, found]) => ({
    families: stack.match(/"[^"]*"|'[^']*'|[^,]+/g).map(plain).filter(Boolean),
    texts: found,
  }));
  return { faces, written };
}
