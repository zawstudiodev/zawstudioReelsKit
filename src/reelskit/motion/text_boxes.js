visible => {
  const open = { left: -Infinity, top: -Infinity, right: Infinity, bottom: Infinity };
  const frame = { left: 0, top: 0, right: innerWidth, bottom: innerHeight };
  const unpainted = '[data-decor], defs, clipPath, mask, marker, pattern, symbol';
  const pen = new OffscreenCanvas(1, 1).getContext('2d');
  const range = document.createRange();
  const looks = new Map();
  const blocks = new Map();

  const meet = (a, b) => ({
    left: Math.max(a.left, b.left),
    top: Math.max(a.top, b.top),
    right: Math.min(a.right, b.right),
    bottom: Math.min(a.bottom, b.bottom),
  });
  const join = (a, b) => ({
    left: Math.min(a.left, b.left),
    top: Math.min(a.top, b.top),
    right: Math.max(a.right, b.right),
    bottom: Math.max(a.bottom, b.bottom),
  });
  const leavesFlow = ({ position }) => position === 'absolute' || position === 'fixed';

  const overflowClip = (element, { display, overflowX, overflowY }) => {
    if (display === 'inline' || (overflowX === 'visible' && overflowY === 'visible')) return open;
    const box = element.getBoundingClientRect();
    return {
      left: overflowX !== 'visible' && box.left > 0 ? box.left : -Infinity,
      top: overflowY !== 'visible' && box.top > 0 ? box.top : -Infinity,
      right: overflowX !== 'visible' && box.right < innerWidth ? box.right : Infinity,
      bottom: overflowY !== 'visible' && box.bottom < innerHeight ? box.bottom : Infinity,
    };
  };

  const insetClip = (element, { clipPath }) => {
    const inset = clipPath.match(/^inset\(([^()]+?)( round [^()]+)?\)/);
    if (!inset) return open;
    const box = element.getBoundingClientRect();
    const [top, right = top, bottom = top, left = right] = inset[1].split(' ');
    const pixels = (value, size, layoutSize) => parseFloat(value) * (value.endsWith('%') ? size / 100 : size / layoutSize || 1);
    const across = (value) => pixels(value, box.width, element.offsetWidth);
    const down = (value) => pixels(value, box.height, element.offsetHeight);
    return {
      left: box.left + across(left),
      top: box.top + down(top),
      right: box.right - across(right),
      bottom: box.bottom - down(bottom),
    };
  };

  const look = (element) => {
    if (!element) return { opacity: 1, overflow: open, inset: open, matrix: new DOMMatrix() };
    if (!looks.has(element)) {
      const style = getComputedStyle(element);
      const parent = look(element.parentElement);
      const holder = leavesFlow(style) ? look(element.offsetParent) : parent;
      looks.set(element, {
        style,
        opacity: parent.opacity * style.opacity,
        overflow: meet(holder.overflow, overflowClip(element, style)),
        inset: meet(parent.inset, insetClip(element, style)),
        matrix: element.getScreenCTM?.() ?? parent.matrix.multiply(new DOMMatrix(style.transform)),
      });
    }
    return looks.get(element);
  };

  const emptySpace = (text, style) => {
    if (style.writingMode !== 'horizontal-tb') return [0, 0];
    pen.font = `${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    const ink = pen.measureText(style.textTransform === 'uppercase' ? text.toUpperCase() : text);
    return [
      ink.fontBoundingBoxAscent - ink.actualBoundingBoxAscent,
      ink.fontBoundingBoxDescent - ink.actualBoundingBoxDescent,
    ];
  };

  const trim = (box, [above, below], { c, d }) => ({
    left: box.left + (c > 0 ? above : -below) * c,
    top: box.top + (d > 0 ? above : -below) * d,
    right: box.right - (c > 0 ? below : -above) * c,
    bottom: box.bottom - (d > 0 ? below : -above) * d,
  });

  const blockOf = (element) => {
    const { style } = look(element);
    const partOfLine = !leavesFlow(style) && (element.localName === 'span' || /^(inline|contents)/.test(style.display));
    return partOfLine && element !== document.body ? blockOf(element.parentElement) : element;
  };

  const place = (element) =>
    element === document.body ? '' : `${place(element.parentElement)}/${[...element.parentElement.children].indexOf(element)}`;

  const texts = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (texts.nextNode()) {
    const node = texts.currentNode;
    const element = node.parentElement;
    if (!node.data.trim() || element.closest(unpainted)) continue;
    const { style, opacity, overflow, inset, matrix } = look(element);
    if (style.visibility !== 'visible' || opacity < visible) continue;
    range.selectNodeContents(node);
    const space = emptySpace(node.data, style);
    for (const line of range.getClientRects()) {
      const box = meet(trim(line, space, matrix), meet(overflow, inset));
      const seen = meet(box, frame);
      if (seen.right - seen.left < 1 || seen.bottom - seen.top < 1) continue;
      const block = blockOf(element);
      blocks.set(block, blocks.has(block) ? join(blocks.get(block), box) : box);
    }
  }
  return Array.from(blocks, ([block, box]) => ({
    ...box,
    element: place(block),
    text: (block.innerText ?? block.textContent).replace(/\s+/g, ' ').trim(),
  }));
}
