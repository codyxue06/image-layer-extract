<p align="center">
  <img src="./assets/banner.png" alt="image-layer-extract · Layered PSD Extraction Skill" width="100%">
</p>

<h1 align="center">image-layer-extract</h1>
<p align="center"><strong>Agent Skill · Split one flattened image into transparent layers and pack them into a verified, layered PSD</strong></p>
<p align="center"><em>Hand it a poster, get back layers you can move and replace in a PSD, with numbers proving they still match the original.</em></p>
<p align="center"><a href="./README.md">中文</a> · <strong>English</strong></p>
<p align="center"><a href="./LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-blue.svg"></a></p>
<p align="center"><a href="#about">About</a> · <a href="#demo">Demo</a> · <a href="#install">Install</a> · <a href="#usage">Usage</a> · <a href="#how">How it works</a> · <a href="#backends">Backends &amp; cost</a> · <a href="#limits">Known limits</a> · <a href="#privacy">Security &amp; privacy</a> · <a href="#license">License</a></p>
<hr>

<h2 id="about">About</h2>

`image-layer-extract` is an image-processing Skill for coding agents (Codex, Claude Code and others). It splits a flat image (poster, collage, illustration) into **full-canvas, pixel-aligned transparent layers** — an opaque JPEG background with occluded areas painted in, plus true-alpha RGBA PNG foregrounds — then packs them into a **layered PSD with named layers** and checks the flattened PSD against the **original image**, both numerically and visually.

- **Get an editable layered PSD**: change copy, move the subject, or swap individual assets;
- **Get aligned transparent PNG layers**: ready for parallax scrolling, 3D-explode or Live Photo animation;
- **Start from an idea only**: render the whole image from your prompt first, then split it once you accept the look.

> **Scope & boundaries**: extracted text is raster pixels, not editable type; the generated PSD contains pixel layers only (no layer groups, masks or layer effects). Tested only on posters, collages and illustrations so far; screenshots and dense photos are untested.

<h2 id="demo">Demo</h2>

<p align="center">
  <img src="./assets/demo-explode.gif" alt="A flat poster split into 6 independent transparent layers, rotated in 3D and selected individually" width="760">
</p>

| 1. 6 extracted full-canvas layers (inpainted background + 5 RGBA foregrounds) | 2. Packed layered PSD (opened in an online PSD editor with 6 named layers) |
| :---: | :---: |
| <img src="./assets/demo-layers.png" alt="Grid overview of the 6 extracted layers: clean pool background and 5 transparent foreground layers" width="100%"> | <img src="./assets/demo-psd-editor.png" alt="The generated PSD opened in an online PSD editor showing 6 named layers in the panel" width="100%"> |

<p align="center"><sub>Layers from back to front: 1. Pool background (no shadow) · 2. <code>SO FRESH</code> headline · 3. Person + can + cast shadow · 4. <code>KEEP IT CHILL</code> vertical copy · 5. Brush slogan (with white glow) · 6. Green banner + sub-copy.</sub></p>

<p align="center"><strong>3. Automatic PSD re-flatten check against the source (<code>make_psd.py</code> output: original | flattened PSD | diff ×4 heatmap — <code>33.23 dB · good</code> here)</strong></p>

<p align="center">
  <img src="./assets/demo-verify.png" alt="Side-by-side comparison of original image, flattened PSD and 4x difference heatmap (PSNR 33.23 dB)" width="100%">
</p>

<p align="center"><sub>Note: The demo poster is AI-generated for illustration only; trademarks shown belong to their respective owners.</sub></p>

<h2 id="install">Install</h2>

Install the Skill in one line (single-skill repo, `SKILL.md` at the root):

```bash
# Codex
npx skills add codyxue06/image-layer-extract -g -a codex -y
# Claude Code
npx skills add codyxue06/image-layer-extract -g -a claude-code -y
```

For other agents, see the names accepted by `-a` in `npx skills add --help`.

**Script dependencies**: Python 3.10+. [uv](https://docs.astral.sh/uv/) is recommended; `uv run --with ...` pulls dependencies on the fly without touching your system environment:

| Script | Dependencies |
| --- | --- |
| `scripts/check_layers.py` | numpy, Pillow |
| `scripts/make_psd.py` | psd-tools ≥ 1.13, numpy (Pillow comes with psd-tools). Older psd-tools writes foreground layers without their alpha; the script refuses to run |
| `scripts/jimeng_layers.py` | standard library only, plus the `dreamina-canvas` CLI |

Without uv:

```bash
python3 -m venv .venv && . .venv/bin/activate
python3 -m pip install numpy pillow 'psd-tools>=1.13'
```

Optional: with ImageMagick installed (the `magick` command), `make_psd.py` adds an independent flatten as a cross-check.

<h2 id="usage">Usage</h2>

Once installed, ask your agent directly (with an image attached, or describe the image you want generated first):

> "Split this poster into layers and give me a layered PSD."

The Skill walks through planning, extraction, verification, single-layer repair and PSD packing automatically.

The scripts also work on their own. Run these from the Skill root; `<job>` is the job directory:

```bash
# Verify generated layers (reads <job>/raw/layer_*); --fit-source rescales layers of another size and records it
uv run -q --with numpy --with pillow python -I scripts/check_layers.py source.png <job> [--fit-source]

# Pack the PSD and check it against the original; --names back to front, one per layer (CJK names work)
uv run -q --with 'psd-tools>=1.13' --with numpy python -I scripts/make_psd.py <job> --source source.png \
  --names "Background" "Subject" "Headline"

# Jimeng: quote first (spends nothing), run only after the user confirmed the total
uv run -q python -I scripts/jimeng_layers.py plan <job>/jimeng_spec.json <job>
uv run -q python -I scripts/jimeng_layers.py run <job> --confirmed-credits <confirmed total>
```

`make_psd.py` writes `<name>.psd`, `<name>_verify.json` (structure checks, `psd_vs_source_psnr_db`, ...) and `<name>_vs_source.png`. Exit code `1` means a structure check failed, `2` means the PSD is too far from the original (`< 20 dB`); pass `--allow-partial` for tests that deliberately extract only some elements.

<h2 id="how">How it works</h2>

1. **Input**: take an existing image (PNG/JPEG/WebP/GIF), or render one image from the user's prompt first and wait until the user confirms it before splitting.
2. **Plan the layers**: confirm what the layers are for (editing PSD / animation / copy change only) to set the granularity. Default roles, back to front: background, ambient decoration, subject, contact shadow, foreground decoration, text, brand. Keep 3–7 layers per call and write a position anchor for the hero subject so the model does not enlarge or re-center it.
3. **Extract**: Google Flow returns every layer in one call; Jimeng runs one image-to-image call per layer.
4. **Verify the layers**: `scripts/check_layers.py` normalizes them to RGBA and writes `metrics.json` (matching dimensions, real alpha, background without holes, re-stack PSNR) plus an overview `sheet.png`; a fresh sub-agent that never saw the prompt then inspects each layer visually.
5. **Repair only the bad layer (when needed)**: regenerate just that one layer with image-to-image and an "eraser" prompt instead of rerunning the whole split.
6. **Pack the PSD and check it against the original (mandatory every run)**: `scripts/make_psd.py` writes the named layered PSD, reopens the file, flattens its own layers onto white and compares the result against the original (PSNR and mean absolute difference; if ImageMagick is installed it flattens the file independently as a cross-check, typically agreeing within ~0.1 dB). It also writes an "original | flattened PSD | diff ×4 heatmap" image. `≥ 25 dB` good, `20–25 dB` review, `< 20 dB` fail (exit code `2`); full splits in testing flattened to 29.9–33.2 dB.

Prompt templates: [references/prompts.md](references/prompts.md). Jimeng workflow: [references/jimeng.md](references/jimeng.md). Full procedure: [SKILL.md](SKILL.md).

<h2 id="backends">Backends &amp; cost</h2>

| Backend | Requirements | Cost | Notes |
| --- | --- | --- | --- |
| **Google Flow Image Extract** (default) | The third-party open-source [gflow-cli](https://github.com/ffroliva/gflow-cli) (`uv tool install gflow-cli`), signed in with `gflow auth login` to a Google account on a **paid Google AI plan** | No Flow credits were used in testing, but the paid plan is required | One call returns all layers in about 1.5–2.5 min; closest pixels to the source |
| **Jimeng (即梦 / Dreamina)** | `dreamina-canvas` CLI, logged in (`dreamina-canvas auth status --format json`) | **Spends Jimeng credits**: 13 credits per layer at 2K in testing (91 for 7 layers); the `node quote` result is what counts | One N-3.0 image-to-image call per layer; for users without a Google AI plan or Google access; photographic elements are lightly redrawn |

> **Jimeng credit confirmation gate**: before any Jimeng generation (first run, repair, cut-out) the Skill quotes the job, shows a cost table (per layer: model, resolution, credits; total; current balance) and **stops until the user explicitly confirms that total**. `scripts/jimeng_layers.py run` requires `--confirmed-credits` to equal the quoted total, stops if the quote changed, and never approves a ceiling above the confirmed amount.

gflow-cli is an independent third-party project, not affiliated with Google. This repository is not affiliated with Google or Jimeng either.

<h2 id="limits">Known limits</h2>

- **Pixel layers only (not editable text)**: extracted text is a raster image, not editable type. The PSD has pixel layers only: no groups, masks or effects.
- **Soft semi-transparent effects can vanish**: in testing, a white haze behind a title ended up on no layer. Name such glows in the prompt and attach them to their text layer.
- **Contact shadows are often lost**: e.g. cake stand, shoes, paper edge, fingers on a can; asking for the subject together with its shadow preserved a semi-transparent cast shadow in testing.
- **Hero subject enlargement or re-centering**: without the "cut-out, not redraw" clause and a position anchor, PSNR fell to 10–18 dB; with both, every tested run stayed in place.
- **Small elements can be dropped**: a layer can silently omit a tiny element (a thin vertical caption went missing once). Always compare text against the source.
- **Front-to-back occlusion**: a small piece that sits in front (fingers gripping a can) moves behind if assigned to a back layer; give it its own layer.
- **Jimeng redraw differences**: charged per layer; mean absolute difference on photographic elements is 4.7–6.2 (Flow 1.5–3.0); a background once kept a faint stain where a removed shadow was.
- **Tested scope**: tested only on posters, collages and illustrations (3 images on Flow, 2 on Jimeng). More than 7 layers (8 worked once), screenshots and dense photos are not well tested. PSDs were read back with `psd-tools`, ImageMagick, macOS Quick Look and an online PSD editor, but not yet opened in desktop Adobe Photoshop itself.

<h2 id="privacy">Security &amp; privacy</h2>

- The Skill stores no credentials. gflow-cli and dreamina-canvas manage their own sign-in; never put cookies, tokens or account details into Skill files.
- `jimeng_layers.py` never prints or logs the credit confirmation token; CLI replies saved to `<job>/jimeng_log/` have it replaced with `[redacted]`.
- Images are uploaded to the third-party service you choose (Google Flow or Jimeng). Follow their terms and do not upload images you are not allowed to process.
- `.gitignore` excludes job outputs (`*.psd`, `raw/`, `jimeng_log/`) so images and logs are not committed by accident.

<h2 id="license">License &amp; contributing</h2>

Code and documentation are released under the [MIT](LICENSE) license. The repository contains no third-party source images, fonts or models (demo visuals in `assets/` are produced from an AI-generated sample poster for illustration; trademarks shown belong to their respective owners). Dependencies such as gflow-cli, dreamina-canvas and psd-tools follow their own licenses.

Issues and PRs are welcome, especially results on new image types, more layers, or real Photoshop checks.
