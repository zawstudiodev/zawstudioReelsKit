import { waitFor } from './loading.js';

export const TILE_PX = 256;

function generator(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6d2b79f5) >>> 0;
    let mixed = Math.imul(state ^ (state >>> 15), state | 1);
    mixed ^= mixed + Math.imul(mixed ^ (mixed >>> 7), mixed | 61);
    return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
  };
}

export function noiseImage(seed) {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = TILE_PX;
  const paper = canvas.getContext('2d');
  const image = paper.createImageData(TILE_PX, TILE_PX);
  const next = generator(seed);
  for (let i = 0; i < image.data.length; i += 4) {
    const value = next() * 2 - 1;
    image.data.fill(value > 0 ? 255 : 0, i, i + 3);
    image.data[i + 3] = Math.abs(value) * 255;
  }
  paper.putImageData(image, 0, 0);
  const address = canvas.toDataURL();
  const picture = new Image();
  picture.src = address;
  waitFor(picture.decode());
  return `url("${address}")`;
}
