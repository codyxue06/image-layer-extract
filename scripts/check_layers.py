"""Normalize extracted layers, compute acceptance metrics and draw an overview sheet.

Usage:
  uv run -q --with numpy --with pillow python -I check_layers.py <source> <job_dir> [--title TEXT]

<job_dir>/raw/ holds the files gflow returned (layer_00_background.jpg, layer_01_fg1.png, ...).
Writes <job_dir>/layer_0.png ... layer_N.png (RGBA PNG), composite.png,
sheet.png (source, re-stack, each layer on a checkerboard) and metrics.json.
Use --fit-source to resize layers of another size (Jimeng) to the source size; each resize is
recorded as resized_from / aspect_diff_pct in metrics.json.
Use --layers a.png b.png ... to pass back-to-front layer files explicitly (e.g. after a repair).
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont


def checker(size, cell=24):
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w]
    m = ((xx // cell) + (yy // cell)) % 2
    arr = np.where(m[..., None] == 0, 235, 190).astype(np.uint8)
    return Image.fromarray(np.repeat(arr, 3, axis=2), "RGB")


def psnr(a, b):
    mse = np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2)
    return float("inf") if mse == 0 else 10 * math.log10(255 ** 2 / mse)


def font(sz):
    for p in ("/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Medium.ttc",
              "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(p, sz)
        except OSError:
            continue
    return ImageFont.load_default()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source")
    ap.add_argument("outdir")
    ap.add_argument("--title", default="")
    ap.add_argument("--layers", nargs="*", help="back-to-front layer files; default outdir/raw/layer_*")
    ap.add_argument("--fit-source", action="store_true",
                    help="resize layers whose size differs from the source to the source size (Jimeng outputs); reported per layer")
    ap.add_argument("--no-normalize", action="store_true", help="do not write layer_N.png (metrics and sheet only)")
    a = ap.parse_args()

    out = Path(a.outdir)
    src = Image.open(a.source).convert("RGB")
    if a.layers:
        files = [Path(p) for p in a.layers]
    else:
        files = sorted((out / "raw").glob("layer_*"), key=lambda p: int(re.search(r"layer_(\d+)", p.name).group(1)))
    if not files:
        sys.exit("no layers found")

    metrics = {"source": str(a.source), "source_size": list(src.size), "layer_count": len(files), "layers": []}
    layers = []
    for i, f in enumerate(files):
        raw = Image.open(f)
        info = {"index": i, "raw_file": f.name, "raw_format": raw.format, "raw_mode": raw.mode,
                "size": list(raw.size), "size_equals_source": raw.size == src.size}
        im = raw.convert("RGBA")
        if a.fit_source and im.size != src.size:
            info["resized_from"] = list(im.size)
            info["aspect_diff_pct"] = round(abs(im.width / im.height - src.width / src.height) / (src.width / src.height) * 100, 2)
            im = im.resize(src.size, Image.LANCZOS)
        al = np.asarray(im)[..., 3]
        info["has_alpha_channel"] = raw.mode in ("RGBA", "LA", "PA") or "transparency" in raw.info
        info["alpha_min"], info["alpha_max"] = int(al.min()), int(al.max())
        info["pct_alpha_0"] = round(float((al == 0).mean()) * 100, 2)
        info["pct_alpha_255"] = round(float((al == 255).mean()) * 100, 2)
        info["pct_alpha_partial"] = round(100 - info["pct_alpha_0"] - info["pct_alpha_255"], 2)
        # Colour left under transparent pixels does not affect the re-stack; only check that the corners are alpha 0 (rules out a fake black/white backdrop)
        h, w = al.shape
        corners = [al[2, 2], al[2, w - 3], al[h - 3, 2], al[h - 3, w - 3]]
        info["corner_alpha"] = [int(c) for c in corners]
        metrics["layers"].append(info)
        layers.append(im)
        if not a.no_normalize:
            im.save(out / f"layer_{i}.png")

    base = layers[0].size
    metrics["all_same_size"] = all(l.size == base for l in layers)
    metrics["all_equal_source_size"] = all(l.size == src.size for l in layers)
    comp = Image.new("RGBA", base, (0, 0, 0, 0))
    for l in layers:
        if l.size != base:
            l = l.resize(base, Image.LANCZOS)
        comp = Image.alpha_composite(comp, l)
    comp_rgb = Image.alpha_composite(Image.new("RGBA", base, (255, 0, 255, 255)), comp).convert("RGB")
    comp_rgb.save(out / "composite.png")
    src_cmp = src if src.size == base else src.resize(base, Image.LANCZOS)
    A, B = np.asarray(src_cmp), np.asarray(comp_rgb)
    metrics["composite_psnr_db"] = round(psnr(A, B), 2)
    metrics["composite_mean_abs_diff"] = round(float(np.abs(A.astype(int) - B.astype(int)).mean()), 2)
    metrics["composite_uncovered_pct"] = round(float((np.asarray(comp)[..., 3] < 255).mean()) * 100, 3)

    # Background layer: difference to the source inside the foreground area. A tiny difference means the
    # foreground was not removed (leftover); the background must also be fully opaque (no holes).
    if len(layers) > 1:
        fg = np.zeros(base[::-1], bool)
        for l in layers[1:]:
            ll = l if l.size == base else l.resize(base, Image.LANCZOS)
            fg |= np.asarray(ll)[..., 3] > 128
        bg = np.asarray(layers[0].convert("RGB")).astype(int)
        d = np.abs(bg - A.astype(int)).mean(axis=2)
        metrics["fg_union_pct"] = round(float(fg.mean()) * 100, 2)
        metrics["bg_opaque_pct"] = metrics["layers"][0]["pct_alpha_255"]
        if fg.any():
            metrics["bg_vs_source_in_fg_region_mean_abs_diff"] = round(float(d[fg].mean()), 2)
            metrics["bg_same_as_source_in_fg_region_pct"] = round(float((d[fg] < 10).mean()) * 100, 2)
        if (~fg).any():
            metrics["bg_vs_source_outside_fg_mean_abs_diff"] = round(float(d[~fg].mean()), 2)

    (out / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2))

    # overview sheet
    th = 760
    tiles = [("source", src_cmp), ("re-stack PSNR %.1f dB" % metrics["composite_psnr_db"], comp_rgb)]
    for i, l in enumerate(layers):
        bgc = checker(l.size)
        bgc.paste(l, (0, 0), l)
        m = metrics["layers"][i]
        tiles.append(("layer_%d  %dx%d  transparent %.0f%%" % (i, m["size"][0], m["size"][1], m["pct_alpha_0"]), bgc))
    pad, lab, head = 16, 40, 56 if a.title else 0
    scaled = [(t, im.resize((max(1, round(im.width * th / im.height)), th), Image.LANCZOS)) for t, im in tiles]
    W = sum(im.width for _, im in scaled) + pad * (len(scaled) + 1)
    sheet = Image.new("RGB", (W, th + lab + pad * 2 + head), (32, 32, 36))
    dr = ImageDraw.Draw(sheet)
    if a.title:
        dr.text((pad, 12), a.title, fill=(255, 255, 255), font=font(28))
    x = pad
    f = font(20)
    for t, im in scaled:
        dr.text((x, head + pad), t, fill=(230, 230, 230), font=f)
        sheet.paste(im, (x, head + pad + lab))
        x += im.width + pad
    sheet.save(out / "sheet.png")
    print(json.dumps(metrics, ensure_ascii=False))


if __name__ == "__main__":
    main()
