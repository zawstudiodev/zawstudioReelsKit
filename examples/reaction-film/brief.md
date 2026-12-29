# Brief: reaction-film

- Goal: show a reaction next to the moment it reacts to
- Length: 6 seconds
- Materials: none, both pictures are drawn with HTML and CSS
- Main idea in one sentence: `layouts()` places two slots and moves between three layouts

## Your own recordings

Two animated placeholders in named layouts: `top-bottom`, then `picture-in-picture`, then `side-by-side`.
The example holds no video, so nothing in it needs a license.

To use your own recordings, put them in `film/` and replace a placeholder with a clip:

```js
const play = clip(moment.node, 'moment.mp4');
```

Then call `play(t)` in `update`. Clips have no sound of their own in an animated film. Sound comes from the tracks
in `data/motion.json`, so add the one sound you want the film to play there.
