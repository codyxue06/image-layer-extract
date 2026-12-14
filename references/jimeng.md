# Jimeng (即梦) backend

For users without a paid Google AI plan or without Google access (mainland China). It costs credits, so **nothing runs before the user has seen the cost table and confirmed the total.**

Tested 2026-12-13 on one poster (realistic ad with a person, 3 layers): person layer opaque-area MAD 6.2 against the source (Flow 3.0, ChatGPT 11–14), face MAD 3.8 (Flow 0.9); non-text re-stack 30.4 dB; the same prompt rerun gave almost the same pixels (MAD 6.13 / 6.24). Text layers came back within 6 px of the source glyphs.

Second test 2026-12-13, fashion collage (1530×2720), 7 layers, 91 credits, 78 s for all layers submitted together: re-stack 30.3 dB (Flow 31.5 on the same plan), every layer the source size, a fresh sub-agent accepted all 7 layers. Per-layer numbers are under Known limits.

## How it works

Jimeng has no layer-extract command. Each layer is one image-to-image call with **图片模型 N-3.0** (`jm_image_model_gg_bp_3`, alias N-3; 1–14 reference images, 1K–8K) that references the source node and erases everything except that layer. Foreground layers come back as real RGBA PNGs (person, text, shadow as semi-transparent); the background comes back opaque. Both tests returned exactly the source size at 2K (1752×2336 for a 3:4 source, 1530×2720 for a 9:16 source). A source whose aspect is not one of the model's ratios is untested; `check_layers.py --fit-source` resizes any layer that differs and records it.

Do not call N-3.0 "Nano Banana 3": its spec matches (1–14 references, 1K–8K) but nothing official confirms it. Say "即梦的图片模型 N-3.0".

## Requirements

- `dreamina-canvas` CLI (即梦画布 CLI, v1.2.0 tested, cn region), usually `~/.local/bin/dreamina-canvas`. Install and log in per its own `--help`. Check `dreamina-canvas auth status --format json` (`loggedIn: true`) and the balance with `auth account`.
- Flags change between versions: read `dreamina-canvas schema --format json` before changing the helper, do not guess.

## Cost

- 13 credits per layer at 2K (quoted and charged the same in testing); a 7-layer split is 91. Higher resolutions cost more; take the number from `node quote`, never from this page.
- `node cutout image` (one-click main-subject cut-out) costs 1 credit, keeps the exact source pixels (MAD 2.9), but takes only the main subject, without its shadow, and cannot be told which element to take. Useful as a cheap subject layer when the shadow does not matter; it has no quote command, so confirm `--credit-ceiling` with the user the same way.
- The credit-to-RMB price was not checked.

## Workflow (replaces SKILL.md step 3)

1. Plan the layers with SKILL.md step 2 (same purposes, roles, 3–7 layers, hero anchor).
2. Write `<job>/jimeng_spec.json`, one prompt per layer, back to front. Use `{{source}}` where the prompt names the reference image; the helper turns it into the source node. Pick the model ratio closest to the source (`1:1 3:4 16:9 4:3 9:16 2:3 3:2 21:9 4:5 5:4`) and 2K unless the user wants more.

   ```json
   {"source": "/abs/new.jpg", "ratio": "9:16", "resolution": "2K",
    "layers": [{"name": "Background", "prompt": "Edit the reference image {{source}} to keep ONLY ..."},
               {"name": "Model", "prompt": "Edit the reference image {{source}}. This is an eraser edit, ..."}]}
   ```

   Prompts: background = the background-repair template in [prompts.md](prompts.md#repair-the-background-layer); each foreground layer = the eraser template in [prompts.md](prompts.md#repair-one-foreground-layer). Prefix both with `Edit the reference image {{source}}.` List every other element to erase, quote text exactly, and anchor the hero subject.

3. Validate, then create the nodes and quote (spends nothing):

   ```bash
   H=<skill>/scripts/jimeng_layers.py
   uv run -q python -I $H plan <job>/jimeng_spec.json <job> --dry-run
   uv run -q python -I $H plan <job>/jimeng_spec.json <job> [--project-id <canvas UUID>]
   ```

   It uploads the source, creates one N-3.0 node per layer **without running it**, runs `node quote`, reads the balance, writes `<job>/jimeng_plan.json`, and prints the cost table. Without `--project-id` it creates one canvas for the job and reuses it on later plans.

4. **Stop. Show the user the cost table**: per layer the model, resolution and credits; the total; the current balance and the balance after. Ask for explicit confirmation of the total. Silence, "go on" said earlier, or approval of a different amount is not confirmation.

5. Only after the user confirms that total:

   ```bash
   uv run -q python -I $H run <job> --confirmed-credits <total>
   ```

   It refuses any amount other than the quoted total, re-quotes and stops if the price changed, approves exactly that ceiling (`node confirm --credit-ceiling`), runs, waits and downloads into `<job>/raw/layer_00_background.png`, `layer_01_fg1.png`, …. If it is interrupted after submission, rerunning the same command only waits and downloads; it never resubmits. Expect 30–120 s per layer; layers run in parallel.

6. Continue with SKILL.md step 4, adding `--fit-source` to `check_layers.py`, and tell the user if any layer was resized (`resized_from` in `metrics.json`). Then the fresh sub-agent check.
7. **PSD and check against the original (mandatory)**, SKILL.md step 6:

   ```bash
   uv run -q --with 'psd-tools>=1.13' --with numpy python -I <skill>/scripts/make_psd.py <job> --source <original> --fit-source --names ...
   ```

   Hand off the PSD path, `psd_vs_source_psnr_db` (and the ImageMagick number), the verdict and `<name>_vs_source.png`, and look at that side-by-side yourself before handing off: Jimeng redraws photographic pixels lightly, so check faces, hands and small text in the heatmap. The 2026-12-14 backfill of the 7-layer collage gave 30.30 dB (ImageMagick 30.29), MAD 4.0; the only visible losses were the shoe contact shadows and the paper's drop shadow, as in the Flow run.

## Repairs

Every repair is a new spend and needs its own quote and confirmation. Write the new prompt into the spec, then:

```bash
uv run -q python -I $H plan <job>/jimeng_spec.json <job> --only 2      # new node(s), new quote
# show the table, get confirmation
uv run -q python -I $H run <job> --confirmed-credits <new total>
```

The replaced file moves to `raw/replaced/`. Never pass a ceiling above the amount the user confirmed, and never log or print the credit token (the helper redacts it in `<job>/jimeng_log/`).

## Known limits

- One call per layer, one prompt per layer; no one-shot split. Cost grows linearly with the layer count.
- Pixels are lightly redrawn on photographic elements. Opaque-area MAD against the source, Jimeng vs Flow: person 6.2 vs 3.0 (poster); model 4.7 vs 1.5, products 5.1 vs 2.4, face 4.9 vs 2.7, visible wall 5.4 vs 2.6 (collage). The collage face had slightly stronger eye make-up and smoother skin, visible only when zoomed. Prefer Flow when the user has it.
- Flat graphics matched Flow: paper 2.9 vs 2.4, title 10.5 vs 10.0, captions 12.1 vs 11.5, arrows 21.5 vs 26.2 (thin strokes score high for both). Alpha masks overlapped Flow's at IoU 0.97–1.0. All six small captions were spelled and line-broken as in the source.
- Background fills: on the poster a faint yellow stain was left where the removed person's shadow was (hidden under the subject layer, visible when the background is used alone). On the collage the wall behind the paper (71% of the canvas) was filled with no stain or ghost (no 64-px block warmer than Flow's background). Always check the background layer on its own.
- The paper-sheet layer came back blank and fully opaque under the removed elements (fill luminance 242.5 vs 241.9 on visible blank paper, no holes). The paper's drop shadow was on no layer, as in the Flow run: in the source the wall within 25 px of the paper is ~10 levels darker than further out (158.7 vs 168.5); both re-stacks lose it (169.2 / 168.7). Naming the shadow in the paper prompt may keep it (untested; it worked for a person's cast shadow on Flow).
- Tested on two images (3 and 7 layers). Dense photos, screenshots and more than 7 layers are untested.
