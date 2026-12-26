const SIGNATURES = [0x00010000, 0x4f54544f, 0x74727565];
const FIXED = 65536;

const files = new Map();

function rulesOf(sheet) {
  try {
    return [...sheet.cssRules];
  } catch {
    return [];
  }
}

const fontRules = (rules) =>
  rules.flatMap((rule) => (rule instanceof CSSFontFaceRule ? rule : fontRules(rulesOf(rule.styleSheet ?? rule))));

const firstFamily = (list) => list.match(/^\s*(?:"([^"]*)"|'([^']*)'|([^,]*))/).slice(1).find((name) => name !== undefined).trim();

const sameName = (a, b) => a.toLowerCase() === b.toLowerCase();

function links(rule) {
  const base = rule.parentStyleSheet.href ?? document.baseURI;
  const sources = rule.style.getPropertyValue('src').matchAll(/url\("([^"]+)"\)/g);
  return Array.from(sources, ([, link]) => new URL(link, base).href);
}

const tagAt = (data, at) => String.fromCharCode(...[0, 1, 2, 3].map((i) => data.getUint8(at + i)));

function axesIn(data) {
  const tables = Array.from({ length: data.getUint16(4) }, (_, i) => 12 + 16 * i);
  const entry = tables.find((at) => tagAt(data, at) === 'fvar');
  if (entry === undefined) return {};
  const start = data.getUint32(entry + 8);
  const [first, count, size] = [start + data.getUint16(start + 4), data.getUint16(start + 8), data.getUint16(start + 10)];
  const records = Array.from({ length: count }, (_, i) => first + size * i);
  const range = (at) => [data.getInt32(at + 4) / FIXED, data.getInt32(at + 12) / FIXED];
  return Object.fromEntries(records.map((at) => [tagAt(data, at), range(at)]));
}

async function readFile(address) {
  const name = address.startsWith('data:') ? 'the font' : decodeURIComponent(new URL(address).pathname.split('/').at(-1));
  const answer = await fetch(address);
  if (!answer.ok) throw new Error(`${name} was not found, check its address in @font-face`);
  const data = new DataView(await answer.arrayBuffer());
  const isReadable = data.byteLength > 12 && SIGNATURES.includes(data.getUint32(0));
  return { name, axes: isReadable ? axesIn(data) : undefined };
}

function open(address) {
  if (!files.has(address)) files.set(address, readFile(address));
  return files.get(address);
}

async function readable(rule) {
  const found = await Promise.all(links(rule).map(open));
  const file = found.find(({ axes }) => axes) ?? found[0];
  if (!file) return [];
  if (!file.axes) throw new Error(`the axes of ${file.name} cannot be read, take the .ttf or .otf file of this font`);
  return [file];
}

function rangeIn({ name, axes }, tag) {
  if (axes[tag]) return axes[tag];
  const names = Object.keys(axes);
  const reason = names.length ? `has no axis ${tag}, only ${names.join(', ')}` : `has no axis ${tag}, because it is not a variable font`;
  throw new Error(`${name} ${reason}. Take a font with this axis or another preset`);
}

export async function axisRange(node, tag) {
  const family = firstFamily(getComputedStyle(node).fontFamily);
  const rules = fontRules([...document.styleSheets].flatMap(rulesOf));
  const own = rules.filter((rule) => sameName(firstFamily(rule.style.getPropertyValue('font-family')), family));
  const fonts = (await Promise.all(own.map(readable))).flat();
  if (!fonts.length) throw new Error(`the axes of the font ${family} cannot be read, add its file with @font-face`);
  const ranges = fonts.map((font) => rangeIn(font, tag));
  return [Math.max(...ranges.map(([low]) => low)), Math.min(...ranges.map(([, high]) => high))];
}
