import { waitFor } from './loading.js';

const KEY = /(?<![\p{L}\p{N}_*])\*(?![\s*])([^*]*?[^\s*])\*(?![\p{L}\p{N}_*])/gu;
const EMOJI = /(?<![\p{L}\p{N}_]):([a-z][a-z0-9_-]*):(?![\p{L}\p{N}_])/gu;

export function readMarks(text) {
  const keys = [];
  let plain = '';
  let end = 0;
  for (const found of text.matchAll(KEY)) {
    plain += text.slice(end, found.index);
    keys.push([plain.length, plain.length + found[1].length]);
    plain += found[1];
    end = found.index + found[0].length;
  }
  return { text: plain + text.slice(end), keys };
}

export const unstarred = (word, keys) => (keys.length ? word.replaceAll('*', '') : word).replace(EMOJI, '');

function picture(node, name, folder) {
  const image = document.createElement('img');
  image.className = `emoji emoji-${name}`;
  image.alt = '';
  image.src = `${folder}/${name}.png`;
  image.style.cssText = 'height: 1em; width: auto; vertical-align: -0.12em';
  node.append(image);
  waitFor(
    image.decode().catch(() => {
      throw new Error(`captions(): there is no picture ${folder}/${name}.png for :${name}:`);
    }),
  );
}

export function write(node, text, folder) {
  text.split(EMOJI).forEach((piece, i) => {
    if (i % 2) picture(node, piece, folder);
    else if (piece) node.append(piece);
  });
}

export const spoken = (text) => text.replace(EMOJI, '');
