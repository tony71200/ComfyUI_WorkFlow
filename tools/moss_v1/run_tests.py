"""Queue the MOSS v1 test matrix through the ComfyUI API and record every run.

usage: run_tests.py SUITE [--smoke]    SUITE: t2i | i2i | edit
Reads the API prompt exported from the UI (ComfyUI/user/default/moss_v1/api_<suite>.json) and writes
tools/moss_v1/runs/<suite>.json (or <suite>_smoke.json) after every run."""
import argparse
import datetime
import json
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import moss_text as M  # noqa: E402
import wf as W  # noqa: E402

API = "http://127.0.0.1:8188"
API_DIR = W.COMFY / "ComfyUI/user/default/moss_v1"
RUNS = Path(__file__).parent / "runs"
CLIENT = str(uuid.uuid4())
TIMEOUT = 1800  # seconds per run
OFF = {"refine (LLM)": False, "nsfw": False}
SUITES = {
    "t2i": {"items": range(6), "configs": {
        "A": {"turbo": True, **OFF},
        "B": {"turbo": False, **OFF},
        "C": {"turbo": True, "refine (LLM)": True, "nsfw": False},
        "D": {"turbo": True, "refine (LLM)": True, "nsfw": True}}},
    "i2i": {"items": range(6), "configs": {
        "E": {"turbo": True, "denoise": 0.6, "llm_see_image": False, **OFF},
        "F": {"turbo": True, "denoise": 0.75, "llm_see_image": False, **OFF},
        "G": {"turbo": True, "denoise": 0.6, "llm_see_image": True, "refine (LLM)": True, "nsfw": False}}},
    "edit": {"items": range(6), "configs": {
        "H": {"turbo": False, **OFF},
        "I": {"turbo": True, **OFF}}},
}


def req(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    r = urllib.request.Request(API + path, data=data, headers={"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(r, timeout=60))


def key_by_title(api, title):
    hits = [k for k, v in api.items() if v.get("_meta", {}).get("title") == title]
    assert len(hits) == 1, (title, hits)
    return hits[0]


def prepare(api, suite, cfg, idx, cfg_name="x"):
    p = json.loads(json.dumps(api))
    for title, v in {**cfg, "Seed": 1000 + idx, "random_swap": False}.items():
        p[key_by_title(p, title)]["inputs"]["value"] = v
    if suite == "t2i":
        p[key_by_title(p, "use_txt (bật = .txt, tắt = tay)")]["inputs"]["value"] = True
        ts = p[key_by_title(p, "TextSplitter")]["inputs"]
        ts["txt_path"], ts["index"] = str(M.TEST_TXT), idx
    else:
        use_batch = next(k for k, v in p.items() if v.get("_meta", {}).get("title", "").startswith("⚡"))
        p[use_batch]["inputs"]["value"] = True
        b = p[key_by_title(p, "ImageBatch")]["inputs"]
        b["folder_path"] = b["txt_folder_path"] = str(M.SRC_I2I if suite == "i2i" else M.SRC_EDIT)
        b["index"] = idx
    d = datetime.date.today()
    p[key_by_title(p, "Save (A1111 metadata)")]["inputs"]["filename_prefix"] = (
        f"MOSS_{d:%Y_%m_%d}/MOSS_{suite.upper()}_v1_test_{cfg_name}_{idx}_{1000 + idx}")
    return p


def run_one(prompt):
    try:
        pid = req("/prompt", {"prompt": prompt, "client_id": CLIENT})["prompt_id"]
    except urllib.error.HTTPError as e:              # validation error: nothing was queued
        return None, {"error": e.read().decode("utf-8", "replace")[:3000]}
    deadline = time.time() + TIMEOUT
    while time.time() < deadline:
        time.sleep(3)
        try:
            h = req(f"/history/{pid}").get(pid)
        except (urllib.error.URLError, OSError) as e:    # server died / restarting
            return pid, {"error": f"poll failed: {e}", "status": {"status_str": "timeout"}}
        if h and h.get("status", {}).get("completed") is not None:
            return pid, h
    return pid, {"error": f"no result after {TIMEOUT}s", "status": {"status_str": "timeout"}}


def record(suite, cfg_name, idx, pid, h, api):
    outs = h.get("outputs", {})
    final = "".join(outs.get(key_by_title(api, "Preview final prompt"), {}).get("text", [""]))
    imgs = [{k: i[k] for k in ("filename", "subfolder", "type")}
            for i in outs.get(key_by_title(api, "Save (A1111 metadata)"), {}).get("images", [])]
    msgs = {m[0]: m[1] for m in h.get("status", {}).get("messages", [])}
    t0 = msgs.get("execution_start", {}).get("timestamp")
    t1 = (msgs.get("execution_success") or msgs.get("execution_error") or {}).get("timestamp")
    return {"suite": suite, "config": cfg_name, "index": idx, "prompt_id": pid,
            "status": h.get("status", {}).get("status_str", "rejected"),
            "seconds": round((t1 - t0) / 1000, 1) if t0 and t1 else None, "final": final, "images": imgs,
            "error": h.get("error") or msgs.get("execution_error", {}).get("exception_message")}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("suite", choices=list(SUITES))
    ap.add_argument("--smoke", action="store_true", help="first config, index 0 only")
    a = ap.parse_args()
    edit_lora = W.COMFY / "ComfyUI/models/loras" / M.LORA_EDIT.replace("\\", "/")
    if a.suite == "edit" and not edit_lora.exists():
        print("SKIP edit: missing", edit_lora)
        sys.exit(2)
    api = json.loads((API_DIR / f"api_{a.suite}.json").read_text(encoding="utf-8"))
    spec = SUITES[a.suite]
    configs = dict(list(spec["configs"].items())[:1]) if a.smoke else spec["configs"]
    items = [0] if a.smoke else list(spec["items"])
    out_path = RUNS / f"{a.suite}{'_smoke' if a.smoke else ''}.json"
    RUNS.mkdir(exist_ok=True)
    runs = []
    for c, cfg in configs.items():
        for i in items:
            pid, h = run_one(prepare(api, a.suite, cfg, i, c))
            r = record(a.suite, c, i, pid, h, api)
            runs.append(r)
            out_path.write_text(json.dumps(runs, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"{a.suite} {c} #{i} {r['status']} {r['seconds']}s {r['images'][:1]} {r['error'] or ''}", flush=True)
    print("wrote", out_path)
    sys.exit(0 if all(r["status"] == "success" for r in runs) else 1)
