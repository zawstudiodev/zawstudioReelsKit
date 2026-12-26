const NEAR = 64;
const HIGHLIGHTS = ['#ffffff', '#ffd400'];

function look({ speaker }, number, speakers) {
  if (!speaker || !speakers) return {};
  if (Object.hasOwn(speakers, speaker)) return speakers[speaker];
  const known = Object.keys(speakers).join(', ') || 'nobody';
  throw new Error(`captions(): caption ${number} is spoken by '${speaker}', but speakers has only ${known}`);
}

export function markSpeakers(blocks, speakers) {
  blocks.forEach((block, i) => {
    const { color, side } = look(block, i + 1, speakers);
    if (block.speaker) block.node.classList.add(`speaker-${block.speaker}`);
    if (color) block.node.style.setProperty('--speaker-color', color);
    if (side) block.node.classList.add(`side-${side}`);
  });
}

function levels(color) {
  const pen = new OffscreenCanvas(1, 1).getContext('2d', { willReadFrequently: true });
  pen.fillStyle = color;
  pen.fillRect(0, 0, 1, 1);
  return Array.from(pen.getImageData(0, 0, 1, 1).data);
}

function isNear(first, second) {
  const other = levels(second);
  return levels(first).every((level, i) => Math.abs(level - other[i]) <= NEAR);
}

export function keepHighlight({ node }) {
  const [color, accent] = ['--speaker-color', '--caption-accent'].map((name) => {
    return getComputedStyle(node).getPropertyValue(name);
  });
  if (!color || !accent || !isNear(color, accent)) return;
  node.style.setProperty('--caption-accent', HIGHLIGHTS.find((highlight) => !isNear(highlight, color)));
}
