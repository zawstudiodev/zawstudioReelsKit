# Roadmap

This is a proposal. The order may change after the first community feedback.

## 0.1.0 (done)

- [x] The `reels` command: `init`, `check`, `loudness`, `version`.
- [x] The 130 px margin rule with tests.
- [x] LUFS measurement with ffmpeg.
- [x] Issue and pull request templates, CI.

## 0.2.0 (done in the repository, waiting for review)

- [x] Python 3.14 as the required version.
- [x] Skills in `.agents/skills`.
- [x] Rendering with the `ffmpeg` provider (`reels render`) and a loudness check afterwards.
- [x] CI Runner: `reels ci` and the GitHub Actions workflow.
- [x] Tokens (`REELS_<NAME>_TOKEN`), JSONL events and HMAC webhooks.
- [x] Assets: SHA-256 manifest, licenses, verification.
- [x] Documentation in `docs/architecture/` and the page in `site/`.

## 0.3.0 (proposal)

- [x] `motion` engine: HTML, SVG and WebGL animation, motion blur, up to 60 fps.
- [x] Music and effect synthesis with mastering (`reelskit.sound`).
- [x] Review sheet of frames (`reels frames`).
- [x] Recommended fps and size from content, footage and platform, with 720p, 1080p and 4K output.
- [x] Six editor skills.
- [x] Private `work/` folder separated from the code.
- [x] Project, documentation and skills in English.
- [x] `src` layout with one subpackage per domain.
- [ ] `hyperframes` provider (HTML and GSAP), after checking its version and license.
- [ ] Caption check: does every word have a time?
- [ ] Sample project in `examples/` that goes through every stage.

## Out of scope for now

- Downloading material from social platforms. It needs a review of rights and terms for each platform.
- Automatic publishing. The project publishes nothing without a human decision.
