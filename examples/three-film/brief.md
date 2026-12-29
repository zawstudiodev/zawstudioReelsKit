# Brief: three-film

- Goal: show a slow turn of a product in 3D
- Length: 6 seconds
- Materials: `examples/assets/models/bottle.glb`, a model that `make_model.py` writes, and three.js, which is not part of the kit
- Main idea in one sentence: `scene3d()` draws the model for the time of each frame

## Before the first render

three.js has the [MIT license](https://github.com/mrdoob/three.js/blob/dev/LICENSE).

1. Download the package with `npm pack three` and unpack it.
2. Copy its `build/` and `examples/jsm/` folders to `film/vendor/three/`, so that `film/vendor/three/build/three.module.js` exists.

| Seconds | Picture |
|---|---|
| 0 to 6 | a title comes in, and the bottle turns once |

The model has the MIT license of this project. To change it, edit `make_model.py` and run `python examples/three-film/make_model.py`.
