# Sample plugin

A package that adds one check (`brief.md` must exist) and one command (`reels hello`).

**A plugin runs code on your computer.** It stays off until you name it in `REELS_PLUGINS`.

```sh
python -m pip install -e examples/plugin
reels plugins
```

Turn it on for one terminal with `export REELS_PLUGINS=reels-sample-plugin`, in PowerShell with
`$env:REELS_PLUGINS = "reels-sample-plugin"`. The interface is described in [render engines](../../docs/architecture/03-providers.md#plugins).
