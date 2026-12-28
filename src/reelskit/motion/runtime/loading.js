const files = [];

export function waitFor(file) {
  files.push(file);
}

export const loaded = (ready) => Promise.resolve(ready).then(() => Promise.all(files));

export function note(text) {
  window.filmNotes ??= [];
  if (!window.filmNotes.includes(text)) window.filmNotes.push(text);
}
