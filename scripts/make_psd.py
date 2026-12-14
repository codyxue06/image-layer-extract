"""Pack full-canvas layers into a layered PSD, then verify the saved file against the original image.

Usage:
  uv run -q --with 'psd-tools>=1.13' --with numpy python -I make_psd.py <job_dir> --source <original image> \
      --names "Background" "Subject" ... [--layers a.png b.png ...] [--out file.psd] [--fit-source] [--allow-partial]

Reads <job_dir>/layer_0.png ... layer_N.png (back to front, as written by check_layers.py)
unless --layers gives files explicitly. --names gives one layer name per file, same order.

Packing: before packing, specks with alpha <= --alpha-floor (default 8, i.e. <= 3% opacity) are cleared and
the colour under fully transparent pixels is zeroed. Extracted layers carry the whole picture's colour
under alpha 0 plus scattered faint specks; left in, they stretch every layer's bounds to the full canvas
and make the PSD ~75 MB. The visual cost is reported as cleaned_vs_original_psnr_db.
Each layer is trimmed to its non-transparent bounding box and placed at its original offset,
so the PSD stays pixel-aligned. The flattened preview is stored too, so Finder/Quick Look shows it.

Verification (after saving):
  1. Structure: the PSD is reopened; layer count, names, offsets, canvas size and the re-composite are
     checked against the input layers (>= 40 dB). Any failure -> exit code 1.
  2. Against the original (--source): the saved PSD is flattened from the file (psd-tools composite of its
     layers, ignoring the stored preview) onto white and compared with the original image at the original
     size: psd_vs_source_psnr_db and mean abs diff. If `magick` is on PATH, ImageMagick flattens the file
     independently and its PSNR vs the source is reported too.
     >= 25 dB good, 20-25 review, < 20 fail (missing or redrawn content) -> exit code 2,
     unless --allow-partial (tests that deliberately extract only some elements).
     Writes <out>_vs_source.png: original | flattened PSD | amplified difference heatmap.
  --fit-source resizes layers whose size differs from the source to the source size (recorded per layer).
The full report is printed and written to <out>_verify.json.
"""
import argparse
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
import psd_tools
from psd_tools import PSDImage
from psd_tools.api.layers import PixelLayer

# psd-tools < 1.13 drops the alpha of RGBA layers in PixelLayer.frompil (foregrounds become opaque boxes).
if tuple(int(x) for x in re.findall(r"\d+", psd_tools.__version__)[:2]) < (1, 13):
    sys.exit(f"psd-tools {psd_tools.__version__} is too old: need >= 1.13 (Python >= 3.10)")

GOOD_DB, FAIL_DB = 25.0, 20.0


def psnr(a, b):
    mse = np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2)
    return float("inf") if mse == 0 else 10 * math.log10(255 ** 2 / mse)


def mad(a, b):
    return float(np.abs(a.astype(np.int16) - b.astype(np.int16)).mean())


def on_white(im):
    im = im.convert("RGBA")
    return Image.alpha_composite(Image.new("RGBA", im.size, (255, 255, 255, 255)), im).convert("RGB")


def flatten(layers):
    out = Image.new("RGBA", layers[0].size, (255, 255, 255, 255))
    for im in layers:
        out = Image.alpha_composite(out, im)
    return out.convert("RGB")


def verdict(db, allow_partial):
    if db >= GOOD_DB:
        return "good"
    if db >= FAIL_DB:
        return "review"
    return "fail (partial test, allowed)" if allow_partial else "fail: missing or redrawn content"


def font(sz):
    for p in ("/System/Library/Fonts/PingFang.ttc", "/System/Library/Fonts/STHeiti Medium.ttc",
              "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(p, sz)
        except OSError:
            continue
    return ImageFont.load_default()


def heatmap(src, flat, gain=4):
    """Per-pixel mean |diff| x gain, black -> red -> yellow -> white."""
    d = np.abs(np.asarray(src, np.int16) - np.asarray(flat, np.int16)).mean(axis=2) * gain
    d = np.clip(d, 0, 765)
    r = np.clip(d, 0, 255)
    g = np.clip(d - 255, 0, 255)
    b = np.clip(d - 510, 0, 255)
    return Image.fromarray(np.stack([r, g, b], axis=2).astype(np.uint8), "RGB")


def side_by_side(src, flat, path, title, gain=4, th=1200):
    tiles = [("original", src), ("PSD flattened", flat), (f"diff x{gain}", heatmap(src, flat, gain))]
    pad, lab, head = 16, 40, 52
    scaled = [(t, im.resize((max(1, round(im.width * th / im.height)), th), Image.LANCZOS)) for t, im in tiles]
    W = sum(im.width for _, im in scaled) + pad * (len(scaled) + 1)
    sheet = Image.new("RGB", (W, th + lab + head + pad * 2), (32, 32, 36))
    dr = ImageDraw.Draw(sheet)
    dr.text((pad, 12), title, fill=(255, 255, 255), font=font(26))
    x = pad
    for t, im in scaled:
        dr.text((x, head + pad), t, fill=(230, 230, 230), font=font(22))
        sheet.paste(im, (x, head + pad + lab))
        x += im.width + pad
    sheet.save(path)


def magick_flatten(psd_path, size):
    exe = shutil.which("magick")
    if not exe:
        return None, "magick not found"
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "flat.png"
        r = subprocess.run([exe, f"{psd_path}[1--1]", "-background", "white", "-layers", "flatten",
                            "-alpha", "remove", str(out)], capture_output=True, text=True)
        if r.returncode != 0 or not out.exists():
            return None, (r.stderr or "magick failed").strip()[:300]
        im = Image.open(out).convert("RGB")
        im.load()
    if im.size != size:
        return None, f"magick flatten size {im.size} != canvas {size}"
    return im, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job_dir")
    ap.add_argument("--names", nargs="+", required=True, help="one name per layer, back to front")
    ap.add_argument("--layers", nargs="*", help="back-to-front layer files; default job_dir/layer_N.png")
    ap.add_argument("--source", help="the original image; the saved PSD is checked against it (required by the workflow)")
    ap.add_argument("--fit-source", action="store_true", help="resize layers whose size differs from the source to the source size")
    ap.add_argument("--allow-partial", action="store_true",
                    help="do not fail (exit 2) when PSD vs source < 20 dB; for tests that extract only some elements")
    ap.add_argument("--alpha-floor", type=int, default=8, help="clear alpha <= this; 0 keeps every speck")
    ap.add_argument("--out", help="default <job_dir>/<job_dir name>.psd")
    a = ap.parse_args()

    job = Path(a.job_dir)
    if a.layers:
        files = [Path(p) for p in a.layers]
    else:
        files = sorted(job.glob("layer_*.png"), key=lambda p: int(re.search(r"layer_(\d+)\.png$", p.name).group(1)))
    if len(files) != len(a.names):
        sys.exit(f"{len(files)} layer files but {len(a.names)} names")
    out = (Path(a.out) if a.out else job / f"{job.resolve().name}.psd").resolve()
    stem = out.with_suffix("")

    src = None
    if a.source:
        src = Image.open(a.source).convert("RGB")
    else:
        print("warning: no --source given; the PSD is not checked against the original image", file=sys.stderr)

    originals, resized = [], []
    for f in files:
        im = Image.open(f).convert("RGBA")
        if src is not None and im.size != src.size:
            if not a.fit_source:
                sys.exit(f"{f} is {im.size[0]}x{im.size[1]}, source is {src.size[0]}x{src.size[1]}; pass --fit-source to scale layers to the source")
            resized.append({"file": str(f), "resized_from": list(im.size), "aspect_diff_pct": round(
                abs(im.width / im.height - src.width / src.height) / (src.width / src.height) * 100, 2)})
            im = im.resize(src.size, Image.LANCZOS)
        originals.append(im)

    layers = []
    for i, im in enumerate(originals):
        arr = np.asarray(im).copy()
        if i > 0 and a.alpha_floor > 0:  # never touch the bottom layer
            arr[arr[..., 3] <= a.alpha_floor, 3] = 0
        arr[arr[..., 3] == 0, :3] = 0
        layers.append(Image.fromarray(arr, "RGBA"))
    size = layers[0].size
    if any(im.size != size for im in layers):
        sys.exit("layers differ in size; run check_layers.py first or pass --source with --fit-source")

    psd = PSDImage.new("RGB", size, depth=8)
    placed = []
    for im, name in zip(layers, a.names):
        bbox = im.getchannel("A").getbbox()
        if bbox is None:
            print(f"warning: layer '{name}' is fully transparent, kept as 1x1", file=sys.stderr)
            bbox = (0, 0, 1, 1)
        left, top = bbox[0], bbox[1]
        layer = PixelLayer.frompil(im.crop(bbox), psd, name="Layer", top=top, left=left)
        layer.name = name  # setter writes the Unicode name block Photoshop reads, so CJK names work
        try:
            name.encode("macroman")
        except UnicodeEncodeError:
            layer._record.name = f"layer_{len(placed)}"  # ASCII fallback for readers that skip the Unicode name
        psd.append(layer)
        placed.append((name, left, top, bbox[2] - bbox[0], bbox[3] - bbox[1]))
    # store the flattened image as the PSD's composite/preview
    flat = flatten(layers)
    psd._record.image_data.set_data([flat.getchannel(c).tobytes() for c in "RGB"], psd._record.header)
    psd.save(out)

    # 1. structure: read back and verify against the input layers
    back = PSDImage.open(out)
    got = list(back)
    checks = {
        "canvas_size": tuple(back.size) == size,
        "layer_count": len(got) == len(layers),
        "names": [l.name for l in got] == list(a.names),
        "offsets": [(l.left, l.top, l.width, l.height) for l in got] == [p[1:] for p in placed],
    }
    psd_flat = on_white(back.composite(ignore_preview=True))  # flattened from the saved file's layers
    recomposed = np.asarray(psd_flat)
    stored = np.asarray(back.topil().convert("RGB"))
    ref = np.asarray(flat)
    report = {
        "psd": str(out),
        "bytes": out.stat().st_size,
        "canvas": list(size),
        "layers": [{"name": n, "left": x, "top": y, "w": w, "h": h} for n, x, y, w, h in placed],
        "checks": checks,
        "alpha_floor": a.alpha_floor,
        "cleaned_vs_original_psnr_db": round(psnr(ref, np.asarray(flatten(originals))), 2),
        "recomposite_vs_layers_psnr_db": round(psnr(recomposed, ref), 2),
        "stored_preview_vs_layers_psnr_db": round(psnr(stored, ref), 2),
    }
    structure_ok = all(checks.values()) and report["recomposite_vs_layers_psnr_db"] >= 40 \
        and report["stored_preview_vs_layers_psnr_db"] >= 40
    report["structure_ok"] = structure_ok

    # 2. against the original image
    exit_code = 0 if structure_ok else 1
    if src is not None:
        S = np.asarray(src)
        db = psnr(S, recomposed)
        report["source"] = str(a.source)
        report["source_size"] = list(src.size)
        report["fit_source"] = resized
        report["allow_partial"] = a.allow_partial
        report["psd_vs_source_psnr_db"] = round(db, 2)
        report["psd_vs_source_mean_abs_diff"] = round(mad(S, recomposed), 2)
        mg, err = magick_flatten(out, size)
        if mg is not None:
            M = np.asarray(mg)
            report["magick_vs_source_psnr_db"] = round(psnr(S, M), 2)
            report["magick_vs_psd_tools_psnr_db"] = round(psnr(M, recomposed), 2)
        else:
            report["magick_vs_source_psnr_db"] = None
            report["magick_error"] = err
        report["verdict"] = verdict(db, a.allow_partial)
        vs = Path(f"{stem}_vs_source.png")
        side_by_side(src, psd_flat, vs, f"{out.name}  ·  PSD vs original {db:.2f} dB  ·  {report['verdict']}")
        report["side_by_side"] = str(vs)
        if exit_code == 0 and db < FAIL_DB and not a.allow_partial:
            exit_code = 2
    else:
        report["verdict"] = "not checked against the original (no --source)"
    report["ok"] = exit_code == 0
    Path(f"{stem}_verify.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print(json.dumps(report, ensure_ascii=False, indent=1))
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
