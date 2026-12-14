# Prompt templates

Fill every `<…>`. Name concrete elements as they appear in the image, quote visible text exactly, and give positions as fractions of the canvas.

## Extract

Used with `gflow image layers --prompt`. The opening paragraph is what keeps elements in place; keep it verbatim.

```text
Split into exactly <N> layers, back to front. This is a cut-out operation, not a redraw: every layer is the full canvas, pixel-aligned with the source, and keeps the original pixels of its elements at their original coordinates, same position, same scale, same rotation. Do not redraw, enlarge, shrink, move, straighten or re-center any element. Everything else on a layer is transparent.
1) Background: <what the background is> only<, with the areas behind removed elements painted in>.
2) <elements of layer 2>.
3) <hero subject>: it stays exactly where it is in the source, <anchor: e.g. its top just below the letter "O" of the headline and its bottom above the slogan; it spans about 12%–50% of the width>; it must not grow, must not become upright and must not touch the canvas edges.
<…one line per layer…>
<N>) <front-most elements>.
```

Tips:

- Pin only the hero subject (and any element that got enlarged in a previous run). Pinning everything makes the prompt long without helping.
- To complete a hidden part, say exactly what to paint and where: "paint in only the strip of forearm and palm that the can covers, without moving or resizing her".
- To split off a small piece in front of something: "Only the fingers and thumb visible IN FRONT of the can, gripping it: just those few skin-coloured pieces that overlap the can in the source, at their original pixels and position, nothing else on this layer."

Worked example (fashion collage, 5 layers, 31.3 dB):

```text
Split into exactly 5 layers, back to front. This is a cut-out operation, not a redraw: every layer is the full canvas, pixel-aligned with the source, and keeps the original pixels of its elements at their original coordinates, same position, same scale, same rotation. Do not redraw, enlarge, shrink, move, straighten or re-center any element. Everything else on a layer is transparent. 1) Background: the grey concrete wall only. 2) The white torn paper sheet with the tape strip, blank, with the paper painted in where things were removed. 3) The standing model only. 4) The six product cutouts together (beanie, striped tee, bag, cardigan, jeans, loafers), each exactly where it is. 5) All lettering and line art together: the title with its dotted lines, the six captions and the six hand-drawn arrows.
```

## Repair one foreground layer

Used with `gflow image i2i --ref <source>`. Written as an eraser edit; this framing kept the subject in place when "isolate X" did not.

```text
This is an eraser edit, not a redraw. Keep the reference image's composition exactly: same full canvas, nothing zoomed, cropped, moved or resized. ERASE every element of the reference image to true transparency (real alpha channel) EXCEPT <elements of this layer>, which stay untouched as original pixels at their original place and size. <Anchor: e.g. The stack is NOT large: it spans only from about 30% to 76% of the canvas width, its top sits just below the word "Time!" at about 37% of the height, and its base ends at about 72% of the height.> Erase to transparency: <every other element, listed one by one>. <Optional: Fill only the small parts of it hidden behind other elements.> Do NOT paint a checkerboard, white, grey or any solid colour; everything erased must be fully transparent.
```

## Repair the background layer

```text
Edit the reference image to keep ONLY the background, fully opaque: <background elements>, at the exact same perspective, lighting and framing; nothing zoomed, cropped or moved. COMPLETELY REMOVE <every foreground element, listed one by one>. Fill every removed area seamlessly with <what continues behind them>. No shadows of removed objects.
```
