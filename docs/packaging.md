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

CI installs the wheel in an empty folder on Linux, Windows and macOS (job `Installed package`). There
`scripts/outside_clone.py` runs every command: each one has to work or to say what it needs. On Linux the job also
renders a first film with the installed wheel.

The sample film needs a browser, so after the install of the package with the `motion` extra one more step installs
Chromium. `reels doctor` prints its command.

## Homebrew and Scoop

`packaging/homebrew/zawstudio-reels.rb` and `packaging/scoop/zawstudio-reels.json` install the source of a release tag
into an environment of their own, with ffmpeg and Python as dependencies. They are not published anywhere.
After each release, write them again. The script downloads both archives of the tag and computes their checksums:

```sh
python scripts/package_manifests.py 1.2.3
```

The workflow `packages.yml` tests both on a pull request that changes them. It makes archives of the commit, writes the
two files for these archives, installs `reels`, makes, checks and renders a film, updates `reels` to a trial version
999.0.0, removes it and compares `work/` before and after. On Windows it also runs the Scoop command of the README,
which installs the published manifest. To do the same on your computer, serve archives named `v1.2.3.tar.gz` and `v1.2.3.zip` from a folder and write
the files into another one:

```sh
python -m http.server --bind 127.0.0.1 --directory archives 8000
python scripts/package_manifests.py 1.2.3 --from http://127.0.0.1:8000 --out trial
```

Removal deletes only the folder of the package. Your `work/` folder lies where you made it and stays.

Scoop also installs from the address of the manifest, so Windows users need no bucket. The command is in the
[README](../README.md#windows). Homebrew installs only from a tap, so macOS users have no short way yet.

To publish, put the formula into a tap repository (`homebrew-<name>`, folder `Formula/`) and the manifest into a
bucket repository. Then the install is one command: `brew install <owner>/<tap>/zawstudio-reels`, or
`scoop bucket add <name> <address>` once and `scoop install zawstudio-reels`.

## winget

There is no winget manifest. winget installs only installers and portable programs, and the kit has no Windows
installer or `.exe` yet. A manifest needs the address and checksum of such a file, so write it after a release has one.
On Windows, use Scoop.
