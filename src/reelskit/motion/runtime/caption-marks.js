import { el } from './motion.js';

const PICTURE = /(?<![\p{L}\p{N}_]):([A-Za-z][A-Za-z0-9_-]*):(?![\p{L}\p{N}_])/gu;
const KEY = /(?<![\p{L}\p{N}_*:])\*(?![\s*])([^*]+)(?<!\s)\*(?![\p{L}\p{N}_*])/gu;
const PLACE = '\0';
const LOOK = `<style class="caption-pictures">
:where(.caption .emoji) { display: inline-block }
:where(.caption .emoji img) { display: block; height: 1.15em; margin: 0 0.04em -0.2em }
</style>`;
const loading = [];

export const picturesReady = () => Promise.all(loading);

export function readMarks(text) {
  const pictures = [];
  const marked = text.replace(PICTURE, (mark, name) => {
    pictures.push(name.toLowerCase());
    return PLACE;
  });
  const keys = [];
  let shown = '';
  let place = 0;
  for (const found of marked.matchAll(KEY)) {
    shown += marked.slice(place, found.index);
    keys.push([shown.length, shown.length + found[1].length]);
    shown += found[1];
    place = found.index + found[0].length;
  }
  return { shown: shown + marked.slice(place), pictures, keys };
}

function spreadWords(shown, { start, end }) {
  const pace = (end - start) / shown.length;
  return Array.from(shown.matchAll(/[^\s\0]+/g), ({ 0: { length }, index }) => {
    return { begin: index, stop: index + length, from: start + pace * index };
  });
}

function timedWords(shown, { words }) {
  let place = 0;
  const skip = () => {
    while (/[\s\0]/.test(shown.charAt(place))) place += 1;
  };
  return words.map(({ text, start }) => {
    skip();
    const begin = place;
    for (let left = text.replace(/\s/g, '').length; left > 0; left -= 1) {
      skip();
      place += 1;
    }
    return { begin, stop: place, from: start };
  });
}

function drawPicture(node, name) {
  const address = window.captionPictures?.[name];
  if (!address) {
    throw new Error(`captions(): no picture for :${name}:, put ${name}.svg in the folder assets/emoji of the project`);
  }
  if (!document.querySelector('style.caption-pictures')) document.head.insertAdjacentHTML('afterbegin', LOOK);
  const image = Object.assign(new Image(), { src: address, alt: '', decoding: 'sync' });
  const failed = () => Promise.reject(new Error(`captions(): cannot show ${address.slice(1)}, it is not a picture`));
  loading.push(image.decode().catch(failed));
  const word = el(node, 'span.word.emoji');
  word.append(image);
  return word;
}

function setTimes(items, { start, end }) {
  const spoken = items.filter(({ isPicture }) => !isPicture);
  spoken.forEach((item, i) => (item.to = spoken[i + 1]?.from ?? end));
  let host;
  for (const item of items) {
    if (item.isPicture) {
      const { from, to } = host ?? spoken[0] ?? { from: start, to: end };
      Object.assign(item, { from, to, host });
    } else {
      host = item;
    }
  }
  return items;
}

function writeWord(node, text, isKey) {
  const word = el(node, isKey ? 'span.word.key' : 'span.word');
  word.textContent = text;
  return word;
}

export function writeWords(node, caption) {
  const { shown, pictures, keys } = readMarks(caption.text);
  const isKey = (begin, stop) => keys.some(([first, last]) => begin < last && stop > first);
  const items = [];
  const write = (begin, stop, from) => {
    for (const part of shown.slice(begin, stop).split(/(\0)/)) {
      if (part === PLACE) items.push({ word: drawPicture(node, pictures.shift()), isPicture: true });
      else if (from !== undefined && part.trim()) items.push({ word: writeWord(node, part, isKey(begin, stop)), from });
      else node.append(part);
    }
  };
  let place = 0;
  for (const { begin, stop, from } of (caption.words?.length ? timedWords : spreadWords)(shown, caption)) {
    write(place, begin);
    write(begin, stop, from);
    place = stop;
  }
  write(place, shown.length);
  return setTimes(items, caption);
}
