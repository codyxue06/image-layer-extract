"""Extract layers with Jimeng (即梦) through the dreamina-canvas CLI: one image-to-image node per layer.

Two steps, with the user's explicit confirmation of the credit cost in between:

  plan  Upload the source, create one N-3.0 i2i node per layer WITHOUT running it, quote them,
        and print the cost table (per layer, total, current balance). Spends nothing.
  run   Only after the user confirmed the quoted total. Requires --confirmed-credits equal to the
        quote; re-quotes, approves exactly that ceiling, runs, waits, and downloads the layers into
        <job>/raw/layer_00_background.<ext>, layer_01_fg1.png, ... so check_layers.py works unchanged.

Usage:
  uv run -q python -I jimeng_layers.py plan <spec.json> <job_dir> [--project-id UUID] [--only 2,5] [--dry-run]
  uv run -q python -I jimeng_layers.py run <job_dir> --confirmed-credits N

spec.json:
  {"source": "/abs/source.jpg", "ratio": "9:16", "resolution": "2K",
   "canvas_name": "layer-extract-<job>",            (used only when no --project-id is given)
   "layers": [{"name": "Background", "prompt": "Edit the reference image {{source}} ..."}, ...]}
Layers are back to front; layer 0 is the background. {{source}} in a prompt becomes the source node.

State goes to <job>/jimeng_plan.json; raw CLI replies to <job>/jimeng_log/ (credit tokens redacted).
A repair is a new plan with --only <layer indices> (new nodes, new quote, new confirmation), then run.
Standard library only; the CLI is ~/.local/bin/dreamina-canvas (override with DREAMINA_CANVAS).
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

CLI = os.environ.get("DREAMINA_CANVAS") or shutil.which("dreamina-canvas") or str(Path.home() / ".local/bin/dreamina-canvas")
MODEL = "jm_image_model_gg_bp_3"  # 图片模型 N-3.0 (alias N-3)
REDACT_KEYS = {"creditConfirmationToken", "creditToken", "credit_token", "token"}


def redact(obj):
    if isinstance(obj, dict):
        return {k: ("[redacted]" if k in REDACT_KEYS else redact(v)) for k, v in obj.items()}
    if isinstance(obj, list):
        return [redact(v) for v in obj]
    return obj


class CliError(RuntimeError):
    pass


def cli(args, log_dir=None, log_name=None, secret_args=()):
    """Run the CLI with --format json; return data. Never logs secret args or tokens."""
    cmd = [CLI, *args, "--format", "json", "--non-interactive"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    out = p.stdout.strip()
    try:
        reply = json.loads(out) if out else {}
    except json.JSONDecodeError:
        reply = {"ok": False, "raw_stdout": out[-2000:]}
    shown = ["[redacted]" if a in secret_args else a for a in args]
    if log_dir and log_name:
        log_dir.mkdir(parents=True, exist_ok=True)
        (log_dir / f"{log_name}.json").write_text(json.dumps(
            {"cmd": shown, "exit": p.returncode, "reply": redact(reply), "stderr": p.stderr[-2000:]},
            ensure_ascii=False, indent=2))
    if p.returncode != 0 or not reply.get("ok", False):
        err = reply.get("error") or reply.get("raw_stdout") or p.stderr.strip()
        raise CliError(f"{' '.join(shown[:3])} failed (exit {p.returncode}): {json.dumps(redact(err), ensure_ascii=False)[:1500]}")
    return reply.get("data", {})


def balance():
    d = cli(["auth", "account"])
    return int(float(d.get("availableCredits") or d.get("credits", {}).get("available") or 0))


def check_login():
    d = cli(["auth", "status"])
    if not d.get("loggedIn"):
        sys.exit("dreamina-canvas is not logged in: run `dreamina-canvas login` (see its --help), then retry.")
    return d


def layer_file_stem(i):
    return "layer_00_background" if i == 0 else f"layer_{i:02d}_fg{i}"


def cost_table(state):
    rows = [f"| # | layer | model | resolution | credits |", "|---|---|---|---|---|"]
    for L in state["layers"]:
        rows.append(f"| {L['index']} | {L['name']} | N-3.0 i2i | {state['resolution']} {state['ratio']} | {L['credits']} |")
    rows.append(f"| | **total** | | | **{state['total_credits']}** |")
    return "\n".join(rows) + f"\n\nBalance now: {state['balance_before']} credits; after this run: {state['balance_before'] - state['total_credits']}."


def quote(state, log_dir, name):
    q = cli(["node", "quote", "--project-id", state["project_id"],
             *sum((["--node-id", L["node_id"]] for L in state["layers"]), [])], log_dir, name)
    per = {it["nodeId"]: it for it in q.get("items", [])}
    for L in state["layers"]:
        it = per.get(L["node_id"], {})
        if "error" in it or it.get("maxCredits") is None:
            raise CliError(f"quote failed for layer {L['index']} ({L['name']}): {it}")
        L["credits"] = int(it["maxCredits"])
    total = int(q.get("totalMaxCredits", sum(L["credits"] for L in state["layers"])))
    return total, q.get("confirmable", True)


def cmd_plan(a):
    spec = json.loads(Path(a.spec).read_text())
    job = Path(a.job)
    src = Path(spec["source"]).expanduser().resolve()
    if not src.is_file():
        sys.exit(f"source not found: {src}")
    layers = spec["layers"]
    only = sorted({int(x) for x in a.only.split(",")}) if a.only else list(range(len(layers)))
    ratio, res = spec.get("ratio"), spec.get("resolution", "2K")
    if not ratio:
        sys.exit("spec needs ratio (one of the model's ratios, closest to the source aspect)")
    for i in only:
        if "{{source}}" not in layers[i]["prompt"]:
            sys.exit(f"layer {i} prompt must reference the source as {{{{source}}}}")

    if a.dry_run:  # local validation of every node create call: no canvas, no upload, no quote
        for i in only:
            d = cli(["node", "create", "image", "--dry-run", "--title", f"L{i} {layers[i]['name']}",
                     "--mode", "i2i", "--model", MODEL, "--ref", "node:node_dryrun0000",
                     "--prompt", layers[i]["prompt"].replace("{{source}}", "{{node:node_dryrun0000}}"),
                     "--ratio", ratio, "--resolution", res, "--count", "1"])
            print(f"layer {i} {layers[i]['name']}: dry-run ok ({d.get('validationScope', '')})")
        print("Dry run only: nothing was uploaded, created or quoted.")
        return

    job.mkdir(parents=True, exist_ok=True)
    log = job / "jimeng_log"
    stamp = time.strftime("%H%M%S")
    check_login()
    bal = balance()

    prev = json.loads((job / "jimeng_plan.json").read_text()) if (job / "jimeng_plan.json").exists() else {}
    pid = a.project_id or prev.get("project_id")
    if not pid:
        c = cli(["canvas", "create", spec.get("canvas_name") or f"layer-extract-{job.name}"], log, f"canvas_{stamp}")
        pid = c["project"]["projectId"]
    src_node = prev.get("source_node") if prev.get("project_id") == pid and prev.get("source") == str(src) else None
    y = int(a.y if a.y is not None else prev.get("next_y", 0))
    if not src_node:
        up = cli(["resource", "upload", "--file", str(src), "--project-id", pid], log, f"upload_{stamp}")
        n = cli(["node", "create", "image", "--project-id", pid, "--title", f"source {src.name}",
                 "--resource-id", up["resourceId"], "--import-kind", "local_upload",
                 "--x", "0", "--y", str(y)], log, f"node_source_{stamp}")
        src_node = n["node"]["nodeId"]

    state = {"backend": "jimeng", "cli": CLI, "project_id": pid,
             "canvas_url": f"https://jimeng.jianying.com/ai-tool/ai-canvas/{pid}",
             "source": str(src), "source_node": src_node, "model": MODEL, "ratio": ratio, "resolution": res,
             "planned_at": time.strftime("%Y-%m-%d %H:%M:%S"), "layer_count": len(layers), "layers": []}
    for k, i in enumerate(only):
        L = layers[i]
        n = cli(["node", "create", "image", "--project-id", pid, "--title", f"L{i} {L['name']}",
                 "--mode", "i2i", "--model", MODEL, "--ref", f"node:{src_node}",
                 "--prompt", L["prompt"].replace("{{source}}", "{{node:%s}}" % src_node),
                 "--ratio", ratio, "--resolution", res, "--count", "1",
                 "--x", str(400 * (k + 1)), "--y", str(y)], log, f"node_L{i}_{stamp}")
        state["layers"].append({"index": i, "name": L["name"], "node_id": n["node"]["nodeId"],
                                "file_stem": layer_file_stem(i), "submit_id": str(uuid.uuid4())})
    total, confirmable = quote(state, log, f"quote_{stamp}")
    state.update(total_credits=total, confirmable=confirmable, balance_before=bal, next_y=y + 600,
                 status="quoted, waiting for the user's confirmation")
    (job / "jimeng_plan.json").write_text(json.dumps(state, ensure_ascii=False, indent=2))
    print(json.dumps({k: state[k] for k in ("project_id", "canvas_url", "ratio", "resolution", "total_credits", "balance_before")}
                     | {"layers": [{k: L[k] for k in ("index", "name", "node_id", "credits")} for L in state["layers"]]},
                     ensure_ascii=False, indent=2))
    print("\n" + cost_table(state))
    if total > bal:
        print(f"\nNOT ENOUGH CREDITS: need {total}, have {bal}.")
    print(f"\nNothing was spent. After the user confirms {total} credits:\n"
          f"  uv run -q python -I {Path(__file__).resolve()} run {job.resolve()} --confirmed-credits {total}")


def sniff_ext(path):
    head = path.read_bytes()[:12]
    if head.startswith(b"\x89PNG"):
        return ".png"
    if head[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return ".webp"
    return path.suffix


def cmd_run(a):
    job = Path(a.job)
    sp = job / "jimeng_plan.json"
    state = json.loads(sp.read_text())
    log = job / "jimeng_log"
    stamp = time.strftime("%H%M%S")
    nodes = sum((["--node-id", L["node_id"]] for L in state["layers"]), [])
    if a.confirmed_credits != state["total_credits"]:
        sys.exit(f"--confirmed-credits {a.confirmed_credits} != quoted total {state['total_credits']}. "
                 "Show the cost table and get the user's confirmation of the quoted total.")

    if state.get("submitted"):
        print("Already submitted: waiting and downloading only (no new charge).")
    else:
        check_login()
        total, _ = quote(state, log, f"requote_{stamp}")
        if total != a.confirmed_credits:
            sys.exit(f"The quote changed to {total} (confirmed {a.confirmed_credits}). Nothing was spent; "
                     "show the new table and ask again.")
        bal = balance()
        if bal < total:
            sys.exit(f"Not enough credits: need {total}, have {bal}.")
        conf = cli(["node", "confirm", "--project-id", state["project_id"], *nodes,
                    "--credit-ceiling", str(a.confirmed_credits)], log, f"confirm_{stamp}")
        token = conf["creditConfirmationToken"]
        subs = sum((["--submit-id", L["submit_id"]] for L in state["layers"]), [])
        # Mark as submitted before the call: if it dies mid-flight, a rerun must wait, never resubmit.
        state["submitted"] = time.strftime("%Y-%m-%d %H:%M:%S")
        sp.write_text(json.dumps(state, ensure_ascii=False, indent=2))
        r = cli(["node", "run", "--project-id", state["project_id"], *nodes, *subs, "--credit-token", token],
                log, f"run_{stamp}", secret_args=(token,))
        del token
        for it in r.get("items", []):
            for L in state["layers"]:
                if L["node_id"] == it["nodeId"]:
                    L["submit_id"] = it["submitId"]
        state["status"] = "running"
        sp.write_text(json.dumps(state, ensure_ascii=False, indent=2))

    raw = job / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    failed = []
    for L in state["layers"]:
        try:
            w = cli(["operation", "wait", L["submit_id"], "--project-id", state["project_id"], "--timeout", a.timeout],
                    log, f"wait_L{L['index']}_{stamp}")
        except CliError as e:
            failed.append((L["index"], str(e)))
            continue
        res = [x for x in w.get("resources", []) if x.get("state") == "succeeded"]
        if w.get("state") != "succeeded" or not res:
            failed.append((L["index"], f"state {w.get('state')}"))
            continue
        tmp = raw / f"dl_{L['file_stem']}.tmp"
        cli(["resource", "download", res[0]["resourceId"], "--project-id", state["project_id"], "--output", str(tmp)],
            log, f"download_L{L['index']}_{stamp}")
        dest = raw / f"{L['file_stem']}{sniff_ext(tmp)}"
        for old in raw.glob(f"{L['file_stem']}.*"):  # a repair keeps the earlier file under raw/replaced/
            if old != tmp:
                (raw / "replaced").mkdir(exist_ok=True)
                old.rename(raw / "replaced" / f"{stamp}_{old.name}")
        tmp.rename(dest)
        L.update(resource_id=res[0]["resourceId"], file=str(dest), size=[res[0].get("width"), res[0].get("height")])
        print(f"layer {L['index']} {L['name']}: {dest.name} {L['size'][0]}x{L['size'][1]}")
    state["status"] = "downloaded" if not failed else f"failed layers: {[i for i, _ in failed]}"
    try:
        state["balance_after"] = balance()
    except CliError:
        pass
    sp.write_text(json.dumps(state, ensure_ascii=False, indent=2))
    if failed:
        for i, e in failed:
            print(f"layer {i} FAILED: {e}", file=sys.stderr)
        sys.exit("Some layers failed; rerun `run` with the same arguments to keep waiting (it never resubmits).")
    print("Next: check_layers.py <source> <job> --fit-source")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="create nodes and quote; spends nothing")
    p.add_argument("spec")
    p.add_argument("job")
    p.add_argument("--project-id", help="reuse this canvas (default: the job's canvas, else a new one)")
    p.add_argument("--only", help="comma-separated layer indices (repairs)")
    p.add_argument("--y", type=int, help="canvas row for the new nodes")
    p.add_argument("--dry-run", action="store_true", help="validate the node calls locally; no network writes")
    r = sub.add_parser("run", help="after the user's confirmation: approve, run, wait, download")
    r.add_argument("job")
    r.add_argument("--confirmed-credits", type=int, required=True)
    r.add_argument("--timeout", default="10m")
    a = ap.parse_args()
    try:
        cmd_plan(a) if a.cmd == "plan" else cmd_run(a)
    except CliError as e:
        sys.exit(str(e))


if __name__ == "__main__":
    main()
