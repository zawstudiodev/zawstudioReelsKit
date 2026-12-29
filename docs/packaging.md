# Packaging, for maintainers

Nothing here publishes by itself. Do each step by hand when you decide to publish.

## PyPI

The kit is not on PyPI yet. `packaging/pypi/publish-pypi.yml` is ready but inactive.

1. Choose the name. `pyproject.toml` says `zawstudioReelsKit`. The package has the commands `reels` and `reelskit`, so
   `uvx reelskit` works only if the project is renamed to `reelskit`. Otherwise it is `uvx --from zawstudioReelsKit reels`.
   Check on PyPI that the name is free.
2. On PyPI, add a [pending trusted publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/):
   owner `zawstudiodev`, repository `zawstudioReelsKit`, workflow `publish-pypi.yml`, environment `pypi`.
   No token is stored anywhere.
3. Create the GitHub environment `pypi` with a required reviewer.
4. Copy the workflow to `.github/workflows/`, merge it, then run it by hand on a release tag.
   The publish action uploads [attestations](https://docs.pypi.org/attestations/producing-attestations/), the proof of origin.
5. Only then add the install commands to the README:

   ```sh
   pipx install zawstudioReelsKit
   reels setup films
   cd films
   reels init my-film
   reels render work/projects/my-film
   ```

   The sample film of `reels init` needs the `motion` extra, Chromium and ffmpeg: `reels doctor` names what is missing.

CI installs the wheel in an empty folder on Linux, Windows and macOS (job `Installed package`).
