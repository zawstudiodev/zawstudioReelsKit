# Sample plugin

A small Python package that adds one part of each kind to the kit. Copy the folder, change the names and use it as the start of your own plugin. The rules are in [Plugins](../../docs/architecture/03-providers.md#plugins).

| Part | Kind | What it does |
|---|---|---|
| `draft-mark` | render engine | draws a text film with ffmpeg and writes DRAFT at the top of every picture |
| `placeholder-text` | check | finds texts such as "Lorem ipsum" that were meant to be replaced |
| `script` | command | prints the texts of a text film with their times |

Install it into the same Python environment as the kit, from the main folder of the repository:

```sh
pip install ./examples/plugin
reels plugins
reels check examples/text-film
reels script examples/text-film
reels render examples/text-film --provider draft-mark --out examples/text-film/out/draft.mp4
```

`pip uninstall reelskit-sample-plugin` removes it again.
