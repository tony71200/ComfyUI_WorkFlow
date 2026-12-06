"""Offline copy of the MOSS v1 prompt chain (random_swap off) and the final-prompt invariants.

usage: sim_moss_v1.py [t2i|i2i|edit|all] — simulates every test input (SFW and NSFW, refine off) through each built
workflow and asserts check_final; T2I also gets a fake LLM output through the refine branch."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[1] / "krea2_v4"))
import moss_text as M  # noqa: E402
import pipeline_v4 as P  # noqa: E402
import wf as W  # noqa: E402

MOSS_DIR = W.ROOT / "Moss"
T = M.TITLE


def _value(wf, title):
    return W.Graph(wf).node(title)["widgets_values_named"]["value"]


def simulate(wf, raw, refined=None, nsfw=False):
    """Final prompt of a built workflow. refined=None means refine off (or fallback); else the raw LLM output."""
    trig, prefix, suffix = (_value(wf, t) for t in ("MainTrigger", "Prefix", "Suffix"))
    s = raw.replace(trig, "{char}")                                   # 2a
    if "{char}" not in s:                                             # 2b-2d
        s = "{char}. " + s
    body = s
    if refined is not None:
        out = P._rx(wf, T["4a"], refined)
        m = P._named(wf, T["4f"])
        if not re.search(m["regex_pattern"], out, re.I if m["case_insensitive"] else 0):
            for k in ("4b", "4c", "4d"):
                out = P._rx(wf, T[k], out)
            body = out.strip()                                        # 4e
    for k in ("5a", "5b", "5c", "5d", "5e", "5f"):
        body = P._rx(wf, T[k], body)
    if not nsfw:                                                      # S1-S6
        body = P._rx(wf, T["S2"], P._rx(wf, T["S1"], body))
        m = P._named(wf, T["S3"])
        if not re.search(m["regex_pattern"], body, re.I if m["case_insensitive"] else 0):
            body = body + ". " + P._named(wf, T["S4"])["string_b"]
    for k in ("6a", "6b", "6c"):
        body = P._rx(wf, T[k], body)
    body = body.replace("{char}", trig)                               # 6d
    s = ". ".join([trig, prefix, body, suffix])                       # 6e-6g, then 7f (swap off) -> 7c
    s = P._rx(wf, T["7c"], s)
    return P._rx(wf, T["7d"], s).strip()                              # 7d / 7e


def check_final(final, trig, nsfw):
    """Spec invariants of a final prompt; returns the failures (empty = ok)."""
    bad = []
    if not final.startswith(trig):
        bad.append("not starting with trigger")
    for needle in ("{char}", "<think>", "</think>", "..", "\n"):
        if needle in final:
            bad.append(f"contains {needle!r}")
    if re.search(r"\b\w+_(?:brief|bikini)\b", final):
        bad.append("swap token while random_swap is off")
    if not nsfw:
        bad += P.check_sfw(final)
    return bad


def inputs(kind):
    if kind == "t2i":
        return P.split_txt(M.TEST_TXT)[:6]
    if kind == "i2i":
        txts = sorted(M.SRC_I2I.glob("*.txt"), key=lambda p: p.name.lower())[:6]
        return [p.read_text(encoding="utf-8-sig").strip() for p in txts]
    return [ins for _, ins in M.EDIT_SET]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    want = sys.argv[1] if len(sys.argv) > 1 else "all"
    kinds = [k for k in M.FILE if (MOSS_DIR / M.FILE[k]).exists()] if want == "all" else [want]
    for kind in kinds:
        wf = W.load(MOSS_DIR / M.FILE[kind])
        for i, raw in enumerate(inputs(kind)):
            for nsfw in (True, False):   # last = SFW, the one printed
                final = simulate(wf, raw, nsfw=nsfw)
                bad = check_final(final, M.TRIGGER[kind], nsfw)
                assert not bad, (kind, i, nsfw, bad, final[:300])
            print(f"[{kind} {i}] {final[:150]}")
        if kind == "t2i":
            fake = ("plan: keep it short</think>\n\nHere is the caption:\n"
                    "**{char}** stands in a pool, sharp jawline, wet skin. Let me know if you want changes!")
            out = simulate(wf, "{char} in a pool", refined=fake, nsfw=True)
            print("[llm]", out)
            assert not check_final(out, M.TRIGGER["t2i"], True), (check_final(out, M.TRIGGER["t2i"], True), out)
            assert "plan: keep it short" not in out and "**" not in out, out      # 4a cut + markdown cleanup
            raw = "{char} sits on a float"                                        # refusal -> same as refine off
            assert simulate(wf, raw, refined="I'm sorry, I can't help.", nsfw=True) == simulate(wf, raw, nsfw=True)
    print("simulation ok:", kinds)
