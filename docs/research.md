# Analysis: szyman-reel-studio and similar projects

As of 2026-12-22. Sources: a clone of `MatSzyman/szyman-reel-studio` (branch `main`) and web search results.
The search results were read as page excerpts, not full repositories, so check stars, licenses
and update dates before making a decision.

## 1. What szyman-reel-studio contains

**In one sentence:** the repository combines an agent (Claude Code or Codex), the HyperFrames framework and GSAP to produce
vertical 9:16 reels from code instead of a video editor.

### Architecture

| Layer | Contents |
|---|---|
| Rules | `CLAUDE.md`, `AGENTS.md`, `reels/CLAUDE.md`: rendering in HyperFrames, animation in GSAP, seeded randomness, one review sheet before the render |
| Studio skills | 4 custom: `szyman-style-copy`, `szyman-karaoke-captions`, `szyman-speaker-split`, `szyman-revoice-merge` |
| External skills | 36 installed with `skills@1.11.0` from `skills-lock.json` (HyperFrames, GSAP, Higgsfield, agent tools) |
| Tools | `tools/audio` (transcription, word alignment, speaker recognition), `tools/captions` (HTML template and render), `tools/motion` (voice editing, effect synthesizer), `tools/download` (yt-dlp), `tools/sheet.py` (frame sheet), `tools/synth.py` (NumPy music) |
| Quality | CI: Python compilation, `unittest`, JSON and Node checks, actions pinned to exact SHAs |
| Repository | `CONTRIBUTING.md`, PR template, `CODEOWNERS`, MIT, `.gitignore` excluding recordings and cookies |

### Strengths

- **Rules written as code.** 130 px margin, −14 LUFS, 1080×1920, H.264 CRF 16 or 10-bit HEVC at 60 fps.
- **One review sheet instead of rating loops.** The author explicitly banned 1–10 rating loops because they used many tokens.
- **Pinned versions.** HyperFrames 0.10.46 and skills from `skills-lock.json` with checksums.
- **Documentation for agents.** A map of 40 skills with selection rules, stage order and edge cases.
- **Practical lessons in the rules**, e.g. `1.4e-05` read as 1.4 moved 11 cuts, and rubberband blurred the voice.

### Notes and risks

- **Downloading from Instagram and LinkedIn** (`tools/download`) needs session cookies. Keeping them out of the repository is right,
  but an open source project needs clear information about content rights for such a module.
- **Only one test file** (`tests/test_align_words.py`). Most tools have no tests.
- **Documentation in Polish** with code and names partly in English, which is a barrier for an international community.
- **Strong dependency on one framework** (HyperFrames in a specific version). An API change means reviewing many files.
- **The `reels/` folder is empty** (`_(none yet)_`), so the repository shows no finished example.
- **Heavy dependencies** (PyTorch, faster-whisper) of several GB. They are optional (`requirements-voice.txt`), which is good.

## 2. Similar projects from web search

Search: three queries, results read as page excerpts.

| Project | Engine | Vertical 9:16 | Word captions | Agent skills | License (per source) |
|---|---|---|---|---|---|
| [heygen-com/hyperframes](https://github.com/heygen-com/hyperframes) | HTML, GSAP, CLI renderer | ✓ | ✓ | ✓ | Apache 2.0 |
| [remotion-dev](https://www.remotion.dev/docs/agents.md) (official skills) | React, Remotion | ✓ | ✓ | ✓ | MIT (skills); Remotion itself is source-available |
| [kajisho5/ffmpeg-skill](https://github.com/kajisho5/ffmpeg-skill) | ffmpeg, Python | — | ✓ | ✓ | not stated |
| [agricidaniel/claude-shorts](https://skillselion.com/skills/agricidaniel/claude-shorts/shorts) | Remotion | ✓ | ✓ | ✓ | not stated |
| [tenfoldmarc/video-edit-skill](https://github.com/tenfoldmarc/video-edit-skill) | ffmpeg, phone footage | ✓ | — | ✓ | not stated |
| [affaan-m/ecc (video-editing)](https://skillselion.com/skills/affaan-m/ecc/video-editing) | ffmpeg, Remotion, ElevenLabs, fal.ai | — | — | ✓ | MIT (per listing) |
| [SwiftClip](https://github.com/zz41354899/SwiftClip/wiki) | Remotion, 30 templates | ✓ | — | ✓ | not stated |
| [digitalsamba/claude-code-video-toolkit](https://github.com/digitalsamba/claude-code-video-toolkit) | Python, moviepy | ✓ | — | ✓ | MIT (per source) |
| [Ali Abassi remotion-templates](https://skills.sh/ali-abassi) | Remotion | ✓ | — | ✓ | not stated |

Legend: ✓ mentioned in the source, — not mentioned in the source, which does not mean the project lacks it.

## 3. What these projects have in common

1. **A render engine driven by code.** HyperFrames (HTML and GSAP) or Remotion (React). The video is a text file the agent edits.
2. **Agent skills.** Instructions in the `SKILL.md` format for Claude Code or Codex, more and more often for several agents at once.
3. **9:16 templates.** Ready 1080×1920 sizes and layouts with margins for the platform interface.
4. **Word captions** based on a transcript with word times, in most projects focused on reels.
5. **Local sound and transcription tools** (Whisper or faster-whisper), often optional because they are heavy.
6. **The loop: plan, review sheet, render.** Good projects show a preview before the render, and so does szyman-reel-studio.
7. **Downloading other people's material.** Some projects fetch video from platforms, which needs legal attention.

## 4. Conclusions for ZAWStudio Reels Kit

- Keep the **core in plain Python** without heavy dependencies and treat **skills as the main product**.
- Treat a render engine such as HyperFrames or Remotion as an optional dependency.
- Add **simple rule validation** (margins, LUFS, format), because it is easy to test.
- Do not include modules that download other people's material without clear information about rights.
- Show sample projects in `examples/` when the first reels are ready.

## To verify before a decision

- Current stars, last commit dates and licenses. Listings give different numbers, e.g. about 20 thousand stars for HyperFrames,
  which comes from an aggregator and may be outdated.
- Whether the listed skills work with current versions of Claude Code and Codex.
