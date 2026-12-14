---
name: image-layer-extract
description: Split one flat image into full-canvas, pixel-aligned transparent layers (background JPEG + RGBA PNG foregrounds, hidden parts painted in) with Google Flow's Image Extract via gflow-cli (default) or, for users without a Google AI plan or in mainland China, with Jimeng (即梦) N-3.0 per-layer image-to-image via the dreamina-canvas CLI (paid credits, shown and confirmed before any generation); verify the result numerically and visually, repair single bad layers, and pack the layers into a named, layered PSD that is checked against the original image. Use when the user wants to 拆图层, 分层, turn a poster or illustration into layers, get transparent PNG layers from an image, get a layered PSD, or prepare layers for parallax or 3D-explode animation. If there is no image yet, generate one first, then extract.
---

# Image Layer Extract

One path for every case: **start from a single image, then extract layers.** If the user only has an idea, generate the image first (step 1), then continue. Do not ask a model to draw the layers directly from a prompt; generating the whole image first and then extracting gives the same or better alignment and one consistent workflow.

Measured on 2026-12-12/13 (three posters: realistic ad with a person, kawaii scrapbook, fashion collage): one extract call returns all layers in 79–161 s, costs 0 Flow credits, and the best runs re-stack to 25–31 dB PSNR against the source. 19/19 calls returned valid files.

## Backend

- **Google Flow (default)**: free with a paid Google AI plan, one call for all layers, closest pixels.
- **Jimeng (即梦)**: when the user has no Google AI plan or Google access (mainland China), or asks for it. One N-3.0 image-to-image call per layer, 13 credits per layer at 2K. Follow [references/jimeng.md](references/jimeng.md) in place of step 3, and its repair section in place of step 5.

> **Jimeng spends the user's credits. Before any Jimeng generation (first run, repair, cut-out), quote it, show the user a cost table (per layer: model, resolution, credits; total; current balance) and stop until the user explicitly confirms that total. Never approve a ceiling above the confirmed amount.**

## Requirements

- gflow-cli (`ffroliva/gflow-cli`, installed with `uv tool install gflow-cli`), signed in with `gflow auth login` to a Google account on a paid Google AI plan. Check with `gflow auth status`.
- Jimeng only: `dreamina-canvas` CLI logged in (`dreamina-canvas auth status --format json`), see [references/jimeng.md](references/jimeng.md).
- `uv` for the scripts (they pull numpy, pillow and psd-tools on the fly). `make_psd.py` needs psd-tools ≥ 1.13 (Python ≥ 3.10): older versions write foreground layers without their alpha, so the script refuses them.

## Workflow

### 1. Take the user's input

The user provides one of two things. Do not invent the picture yourself.

- **A finished image**: use it as is. Supported: local PNG/JPEG/WebP/GIF or a Flow media UUID.
- **A prompt** (optionally with reference images): generate the image from the user's prompt without rewriting its content, e.g. `gflow image t2i "<user prompt>" --model nano3 --aspect 3:4 --out <dir> --json`, or `gflow image i2i "<user prompt>" --ref a.jpg --ref b.jpg --model nano3 --aspect 3:4 ...` when product or face references are given. Aspects available: 9:16, 16:9, 1:1, 4:3, 3:4. Show the generated image to the user and continue only after they accept it, since every layer inherits it.
- Tested only on posters, collages and illustrations. Treat other kinds of images (screenshots, dense photos) as untested and say so.

### 2. Plan the layers

Look at the image before writing anything.

**Ask what the layers are for**, because that sets how fine to split. If the user does not say, assume editing (PSD) and state the assumption.

| Purpose | How to split |
| --- | --- |
| Editing (PSD), the default | By module: each thing that may be replaced or moved on its own gets a layer; every text block gets its own layer |
| Animation (parallax, 3D explode, Live Photo) | By depth and motion: each element that sits at a different distance or moves differently gets a layer; text can share a layer |
| Copy change only | Two or three layers: text (each block if possible) and everything else |

**Default layer roles, back to front.** This is a common way to organise poster files, not a verified designer consensus (a 2026-12-13 search of Xiaohongshu found no well-endorsed source). Use only the roles the image actually has, then merge or split by purpose:

1. Background: base colour, scene, texture. Always layer 0; it comes back as an opaque JPEG with covered areas painted in.
2. Ambient decoration: light spots, distant props, pattern elements.
3. Subject: person, product, hero object.
4. Contact shadow: only if the purpose needs it moved separately. Splitting a shadow off its subject is untested.
5. Foreground decoration: stickers, tape, anything that overlaps the subject from the front.
6. Text: headline, subtitle, body, price, call to action.
7. Brand: logo, badge, QR code.

Extracted text is a raster image, not editable type. Say so when the purpose is editing.

Then:

- Keep the total at 3–7 layers per call. The layer count follows the prompt: list N layers and you get N. Without `--prompt` the split is automatic (usually 4–5) and may leave text on the background. More than 7 has not been tested; if the purpose needs more, extract the main roles first and treat finer splitting as an open experiment.
- Find the **hero subject**: the largest or most central element. It is the one the model tends to enlarge, straighten or re-center. Measure where it is: render the image with a 10% grid and note its box as fractions of the canvas width and height, plus one or two neighbouring elements to anchor it against.
- A small piece that sits in front of another element (fingers gripping a can) cannot stay in front if it belongs to a layer behind. Give it its own layer.

### 3. Extract

Jimeng backend: follow [references/jimeng.md](references/jimeng.md) (spec → `jimeng_layers.py plan` → cost table → **user confirms** → `jimeng_layers.py run`), then continue with step 4 using `--fit-source`.

Flow backend: write the prompt from the template in [references/prompts.md](references/prompts.md#extract) into a file, then:

```bash
gflow image layers <source> --prompt "$(cat prompt.txt)" --out-dir <job>/raw --json > <job>/raw_stdout.json
```

Files come back as `layer_00_background.jpg`, `layer_01_fg1.png`, … in back-to-front order. Expect 1.5–2.5 minutes. Run jobs one after another, not in parallel.

### 4. Verify

```bash
uv run -q --with numpy --with pillow python -I <skill>/scripts/check_layers.py <source> <job> [--fit-source]
```

`--fit-source` (Jimeng) resizes layers whose size differs from the source and records `resized_from`; tell the user when that happened.

It writes `layer_N.png` (normalized RGBA), `composite.png`, `sheet.png` (source, re-stack, every layer on a checkerboard) and `metrics.json`. Check the numbers yourself; they are objective.

| Check | Pass |
| --- | --- |
| Every layer size equals the source | `all_equal_source_size: true` |
| Foreground layers are real alpha | corners `corner_alpha` 0 (small values are feathered sticker edges, not a fake backdrop) |
| Background has no holes | `bg_opaque_pct` 100 |
| Re-stack matches the source | `composite_psnr_db` ≥ 25 good, 20–25 inspect, < 20 something was redrawn or moved |

Then hand the visual check to a **fresh sub-agent** that has not seen your extract prompt. The agent that wrote the prompt tends to see what it expected; a missing caption was caught only on a later comparison. Give the sub-agent only:

- the source image path,
- `sheet.png` and the `layer_N.png` paths,
- the planned layer list (what each layer should contain, back to front).

Ask it to compare each layer against the source and the plan, and return per layer: pass, or the defect (missing element, element that moved or changed size, redrawn detail, text left on another layer, ghost of a removed object, hole in the background), plus an overall verdict: accept, or which layers to repair. Use its verdict to decide step 5. After a repair, run the script again and send the new sheet to a new sub-agent.

### 5. Repair a single layer (only when needed)

Do not rerun the whole split for one bad layer. Regenerate just that layer from the source with image-to-image and the eraser template in [references/prompts.md](references/prompts.md#repair-one-foreground-layer):

```bash
gflow image i2i "$(cat repair.txt)" --ref <source> --model nano3 --aspect <same as source> -n 2 --out <job>/repair_layerN --json
```

i2i returns a real RGBA PNG at the source size when the prompt asks for transparency, and an opaque JPEG for a background request. Each call takes 75–150 s. Pick the better of the two results, then re-run `check_layers.py` with `--layers` listing the final files back to front.

If a repair still enlarges the subject, tighten the anchor numbers and phrase it as erasing everything else rather than isolating the subject. That change fixed the one failure seen in testing.

### 6. Pack the PSD and verify it against the original (mandatory, every backend)

Every extraction ends with a PSD, and the PSD is checked against the **original image**, not against the layers. This applies to Flow, Jimeng, repairs, and partial tests alike. Pack the final layers into one layered PSD, naming each layer after the plan (the user's language is fine; CJK names work):

```bash
uv run -q --with 'psd-tools>=1.13' --with numpy python -I <skill>/scripts/make_psd.py <job> --source <original image> \
  --names "Background" "Subject" "Headline" ... [--layers a.png b.png ...] [--out <job>/<name>.psd] [--fit-source] [--allow-partial]
```

- One name per layer, back to front, matching `layer_0 … layer_N` (or `--layers`, e.g. after a reorder).
- `--source` is required by this workflow. After saving, the script reopens the file, flattens the PSD's own layers onto white (not the in-memory layers, not the stored preview) and compares it with the original at the original size: `psd_vs_source_psnr_db` and `psd_vs_source_mean_abs_diff`. If `magick` is installed, ImageMagick flattens the file independently (`magick "<psd>[1--1]" -background white -layers flatten`) and `magick_vs_source_psnr_db` is reported too; the two should agree within ~0.1 dB.
- It writes `<name>_vs_source.png` (original | flattened PSD | difference ×4 heatmap) and `<name>_verify.json`.
- Thresholds on `psd_vs_source_psnr_db`: ≥ 25 dB good, 20–25 review, < 20 fail (missing or redrawn content) with exit code 2. Pass `--allow-partial` only for tests that deliberately extract some of the elements; it keeps the report but does not fail.
- `--fit-source` scales layers whose size differs from the original (Jimeng, low-resolution models) to the original size and records `resized_from` per layer; tell the user when it happened.
- Structural checks stay: canvas size, layer count, names, offsets and the re-composite vs the input layers (≥ 40 dB). Exit code 1 means a check failed; do not deliver that file.
- The script clears specks with alpha ≤ 8 and zeroes the colour under alpha 0 before packing. Extracted layers carry the whole picture under transparent pixels plus faint specks; left in, every layer's bounds cover the full canvas and the file grows ~3×. The visual cost is reported (`cleaned_vs_original_psnr_db`, 61–68 dB on the 2026-12-13 runs, i.e. invisible). `--alpha-floor 0` keeps every speck.
- Layers are trimmed to their content and placed at the original offset; the flattened image is stored so Finder/Quick Look previews the file.
- Layers are raster pixel layers: text is not editable type, and there are no groups, masks or effects.

**Look at `<name>_vs_source.png` yourself** before handing off. The number does not catch everything: a lost contact shadow or one small confetti piece barely moves the PSNR, and a low-resolution redraw can still pass 25 dB. Bright areas in the heatmap are where to look: missing element, wrong stacking order (text over hair), shift, colour shift, lost shadow or glow.

**Hand-off** must include: the layer list (what each layer holds), the PSD path, `psd_vs_source_psnr_db` (and the ImageMagick number), the verdict, the `_vs_source.png` path, any visible defects from your look at it, and the paths to `sheet.png` and the `layer_N.png` files.

Backfilled on 2026-12-14 for all earlier runs: Flow and Jimeng full splits flatten to 29.9–33.2 dB against the original (ImageMagick within 0.1 dB); visible losses were contact shadows (cake stand, shoes, paper bottom edge, fingers on the can), the haze behind the calligraphy title and one small confetti piece. psd-tools and ImageMagick read the files back with correct names/offsets, and macOS Quick Look previews them. Not yet opened in Photoshop itself; if the user reports a problem there, record it in Known limits.

## Known limits

- The hero subject gets enlarged when the prompt lacks the cut-out clause and an anchor (10–18 dB). With both, every tested run stayed in place.
- A layer can silently drop a tiny element (a thin vertical caption went missing once). Always compare text against the source.
- A front piece assigned to a back layer moves behind (see step 2).
- Soft semi-transparent effects can vanish: a white haze behind a calligraphy title was on no layer, so the area behind it re-stacked ~17 levels darker (2026-12-13). Name such glows explicitly and attach them to the text layer they belong to.
- A cast shadow can go with its subject: asking for "the girl TOGETHER WITH her cast shadow" plus "background with NO shadow" gave a semi-transparent shadow on the subject layer and a clean floor in one call (2026-12-13, 8 layers, 30.5 dB). 8 layers in one call worked once.
- Jimeng: one paid call per layer (13 credits each at 2K). Photographic elements are lightly redrawn (MAD 4.7–6.2 vs Flow 1.5–3.0); flat graphics and small text match Flow. One background left a faint yellow stain where a removed shadow was. Tested on two images: a poster with 3 layers, and a collage with 7 layers at 30.3 dB (Flow 31.5). Details in [references/jimeng.md](references/jimeng.md#known-limits).
- Model name: the gflow-cli help calls Image Extract "Nano Banana 3 Image Extract". Flow does not show a model name in its output.

## Fallbacks

- No Flow access: use the Jimeng backend above first. Otherwise: Gemini web can do the same split. Upload the image and ask for one layer per message; asking for several layers in one message failed. It took about 6 minutes for 4–5 layers, and 7 of 20 messages errored without a reason. Quality was comparable when it worked.
- Antigravity (`agy`) can also do it (it generates the whole image, then isolates each layer with its image tool), but its image quota ran out after about 12 images per 5 hours in testing. Do not use it as the default.
