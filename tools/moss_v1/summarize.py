"""Contact sheets and markdown tables for the MOSS v1 test report.

usage: summarize.py SUITE [SUITE...]   reads tools/moss_v1/runs/<suite>.json; images come through /view, so the
server's --output-directory does not matter."""
import io
import json
import statistics
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
import moss_text as M  # noqa: E402
import run_tests as R  # noqa: E402
import sim_moss_v1 as S  # noqa: E402
import wf as W  # noqa: E402

SHEETS = W.COMFY / "ComfyResult" / "MOSS_2026_12_06" / "v1_test_sheets"
H = 384


def thumb(im):
    return im.resize((round(im.width * H / im.height), H))


def fetch(img):
    url = f"{R.API}/view?{urllib.parse.urlencode(img)}"
    return Image.open(io.BytesIO(urllib.request.urlopen(url, timeout=60).read())).convert("RGB")


def sources(suite):
    folder = M.SRC_I2I if suite == "i2i" else M.SRC_EDIT
    files = sorted((p for p in folder.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")),
                   key=lambda p: p.name.lower())
    return [Image.open(p).convert("RGB") for p in files[:6]]


def sheet(suite, runs):
    spec = R.SUITES[suite]
    cols = ([] if suite == "t2i" else ["src"]) + list(spec["configs"])
    rows = list(spec["items"])
    cell = {(r["config"], r["index"]): thumb(fetch(r["images"][0])) for r in runs if r["images"]}
    if suite != "t2i":
        for i, im in enumerate(sources(suite)):
            cell[("src", i)] = thumb(im)
    cw, pad, top, left = max([im.width for im in cell.values()] + [H]), 8, 40, 60
    out = Image.new("RGB", (left + len(cols) * (cw + pad), top + len(rows) * (H + pad)), "white")
    d = ImageDraw.Draw(out)
    for c, name in enumerate(cols):
        d.text((left + c * (cw + pad) + 4, 12), name, fill="black")
    for r_, i in enumerate(rows):
        d.text((8, top + r_ * (H + pad) + H // 2), f"#{i}", fill="black")
        for c, name in enumerate(cols):
            if (name, i) in cell:
                out.paste(cell[(name, i)], (left + c * (cw + pad), top + r_ * (H + pad)))
    SHEETS.mkdir(parents=True, exist_ok=True)
    path = SHEETS / f"{suite}.jpg"
    out.save(path, quality=88)
    return path


def tables(suite, runs):
    spec = R.SUITES[suite]
    wf = W.load(W.ROOT / "Moss" / M.FILE[suite])
    raws = S.inputs(suite)
    print(f"\n### {suite}\n\n| Cấu hình | Thiết lập | Thành công | Giây TB |\n|---|---|---|---|")
    for c, cfg in spec["configs"].items():
        rs = [r for r in runs if r["config"] == c]
        ok = [r for r in rs if r["status"] == "success"]
        secs = [r["seconds"] for r in ok if r["seconds"]]
        mean = f"{statistics.mean(secs):.1f}" if secs else "–"
        print(f"| {c} | {', '.join(f'{k}={v}' for k, v in cfg.items())} | {len(ok)}/{len(rs)} | {mean} |")
    print("\n| Cấu hình | # | Giây | Kiểm tra prompt | Refine → prompt gốc |\n|---|---|---|---|---|")
    for r in sorted(runs, key=lambda r: (r["config"], r["index"])):
        cfg = spec["configs"][r["config"]]
        nsfw = cfg.get("nsfw", False)
        bad = S.check_final(r["final"], M.TRIGGER[suite], nsfw) if r["final"] else ["no final prompt"]
        fb = "–"
        if cfg.get("refine (LLM)"):
            fb = "có" if r["final"] == S.simulate(wf, raws[r["index"]], nsfw=nsfw) else "không"
        print(f"| {r['config']} | {r['index']} | {r['seconds']} | {', '.join(bad) or 'ok'} | {fb} |")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for suite in sys.argv[1:]:
        runs = json.loads((R.RUNS / f"{suite}.json").read_text(encoding="utf-8"))
        print("sheet:", sheet(suite, runs))
        tables(suite, runs)
