"""Structural check of the MOSS v1 workflows (spec 2026-12-06-moss-v1-design).

usage: check_moss_v1.py [t2i|i2i|edit|all] [--object-info FILE]"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import moss_text as M  # noqa: E402
import wf as W  # noqa: E402

MOSS_DIR = W.ROOT / "Moss"
UI_ONLY = {"MarkdownNote", "Note"}


def sub(wf, name):
    return W.Graph(wf, next(s for s in W.subgraphs(wf) if s["name"] == name))


def inst_of(wf, name):
    sg = next(s for s in W.subgraphs(wf) if s["name"] == name)
    return W.Graph(wf).node(lambda n: n["type"] == sg["id"])


def wv(n, name):
    return n["widgets_values_named"][name]


def in_group(wf, title, n):
    x, y, w, h = next(g for g in wf["groups"] if g["title"] == title)["bounding"]
    return x <= n["pos"][0] < x + w and y <= n["pos"][1] < y + h


def common(wf, kind):
    root = W.Graph(wf)
    assert {s["name"] for s in W.subgraphs(wf)} == {M.PB_NAME, M.SAMPLER[kind]}
    for n in W.all_nodes(wf):                      # nothing left from the Krea2 frame
        texts = [n.get("title") or ""] + [v for v in n.get("widgets_values", []) if isinstance(v, str)]
        assert not any("krea" in t.lower() or "qwen3-vl" in t.lower() for t in texts), (n.get("title"), n["type"])
    unet, clip, vae = root.node(M.TITLE_UNET), root.node(M.TITLE_CLIP), root.node(M.TITLE_VAE)
    assert (wv(unet, "unet_name"), wv(clip, "clip_name"), wv(clip, "type"), wv(vae, "vae_name")) == \
           (M.UNET, M.CLIP, "moss_image", M.VAE)
    lora = root.node("Power Lora Loader")
    rows = [v for k, v in lora["widgets_values_named"].items() if k.startswith("lora_")]
    assert rows == [{"on": True, "lora": M.LORA_IVAN, "strength": M.IVAN_STRENGTH, "strengthTwo": None}], rows
    assert lora["widgets_values"] == list(lora["widgets_values_named"].values())
    expect = {"MainTrigger": M.TRIGGER[kind], "Prefix": "", "Suffix": "", "refine (LLM)": False, "nsfw": False,
              "turbo": True, "random_swap": False}
    for title, v in expect.items():
        assert wv(root.node(title), "value") == v, (title, wv(root.node(title), "value"))
    for title in ("turbo", "random_swap"):
        assert in_group(wf, "Switcher", root.node(title)), title

    pb, sampler = inst_of(wf, M.PB_NAME), inst_of(wf, M.SAMPLER[kind])
    t = {k: root.node(M.TITLE[k]) for k in ("7a", "7b", "7c", "7e", "7f")}
    assert root.origin(t["7f"], "switch") is root.node("random_swap")
    assert root.origin(t["7f"], "on_false") is pb and root.origin(t["7f"], "on_true") is t["7b"]
    assert root.origin(t["7b"], "text") is pb and root.origin(t["7b"], "replace_in") is t["7a"]
    assert root.origin(t["7c"], "string") is t["7f"]
    assert root.origin(pb, "clip") is clip
    for name, title in (("MainTrigger", "MainTrigger"), ("Prefix", "Prefix"), ("Suffix", "Suffix"),
                        ("refine", "refine (LLM)"), ("nsfw", "nsfw")):
        assert root.origin(pb, name) is root.node(title), name
    for name, src in (("model", lora), ("clip", clip), ("vae", vae), ("prompt", t["7e"]), ("nsfw", root.node("nsfw")),
                      ("turbo", root.node("turbo")), ("seed", root.node("Seed"))):
        assert root.origin(sampler, name) is src, name
    save = root.node("Save (A1111 metadata)")
    assert root.origin(save, "images") is sampler and root.origin(save, "positive_prompt_override") is t["7e"]
    assert root.origin(root.node("Preview final prompt"), "source") is t["7e"]
    fp = wv(save, "filename_prefix")
    assert fp == M.FILENAME[kind], fp
    srs = [n.get("properties", {}).get("Node name for S&R") for n in wf["nodes"]]
    for ref in re.findall(r"%([A-Za-z0-9_]+)\.", fp):
        assert srs.count(ref) == 1, (ref, srs.count(ref))
    assert wv(root.node(M.README_TITLE[kind]), "text") == M.README[kind]
    assert wv(root.node("Regex – bảng tra"), "text") == M.REGEX_NOTE

    g = sub(wf, M.PB_NAME)
    assert [e["name"] for e in g.sg["inputs"]] == M.PB_INPUTS
    assert not [n for n in g.nodes if n["type"] == "TextGenerate"]
    txt, img, pick, four_a = (g.node(M.TITLE[k]) for k in ("3b", "3b_img", "3c", "4a"))
    for n in (txt, img):
        assert n["type"] == "TextGenerateV2" and wv(n, "thinking") is False and wv(n, "max_length") == 1024
        assert g.origin(n, "clip") == "in:clip" and g.origin(n, "system_prompt") is g.node(M.TITLE["3a"])
        assert g.origin(n, "prompt") is g.node(M.TITLE["2d"])
    assert g.origin(img, "images.image1") == "in:image"
    assert g.origin(pick, "switch") == "in:llm_see_image"
    assert g.origin(pick, "on_true") is img and g.origin(pick, "on_false") is txt
    assert g.origin(four_a, "string") is pick
    assert wv(g.node("System prompt SFW"), "value") == M.SYS_SFW
    assert wv(g.node("System prompt NSFW"), "value") == M.SYS_NSFW
    return root, pb, sampler


def sampler_common(wf, kind, model_src):
    g = sub(wf, M.SAMPLER[kind])
    ks = {k: g.node(f"KSampler {k}") for k in ("turbo", "full")}
    turbo, slg = g.node("Turbo LoRA"), g.node("SLG (full)")
    assert (wv(turbo, "lora_name"), wv(turbo, "strength_model")) == (M.LORA_TURBO, M.TURBO_STRENGTH)
    assert (wv(slg, "single_layers"), wv(slg, "start_percent"), wv(slg, "end_percent")) == ("22", 0, 1)
    for n in (turbo, slg):
        assert g.origin(n, "model") == model_src(g), n["title"]
    table = M.KS_EDIT if kind == "edit" else M.KS_T2I
    for k, model in (("turbo", turbo), ("full", slg)):
        n = ks[k]
        assert tuple(wv(n, x) for x in ("steps", "cfg", "sampler_name", "scheduler")) == table[k], k
        assert g.origin(n, "model") is model and g.origin(n, "seed") == "in:seed"
    pick = g.node("Latent: turbo / full")
    assert g.origin(pick, "switch") == "in:turbo"
    assert g.origin(pick, "on_true") is ks["turbo"] and g.origin(pick, "on_false") is ks["full"]
    neg = g.node("Negative: SFW / NSFW")
    assert g.origin(neg, "switch") == "in:nsfw"
    assert wv(g.origin(neg, "on_false"), "value") == M.NEG_SFW and wv(g.origin(neg, "on_true"), "value") == M.NEG_NSFW
    dec = g.node("VAE Decode")
    assert g.origin(dec, "samples") is pick and g.origin(dec, "vae") == "in:vae"
    assert g.sg["outputs"][0]["linkIds"], "IMAGE output not wired"
    return g, ks, neg


def check_t2i(wf):
    root, pb, sampler = common(wf, "t2i")
    g, ks, neg = sampler_common(wf, "t2i", lambda g: "in:model")
    res = root.node("Kích thước")
    assert (wv(res, "aspect_ratio"), wv(res, "megapixels"), wv(res, "multiple")) == ("9:16 (Portrait Widescreen)", 1.0, 16)
    assert root.origin(sampler, "width") is res and root.origin(sampler, "height") is res
    ts = root.node("TextSplitter")
    assert wv(ts, "txt_path") == str(M.TEST_TXT) and root.origin(pb, "prompt_txt") is ts
    assert wv(root.node("use_txt (bật = .txt, tắt = tay)"), "value") is True
    pos, negc, lat = g.node("CLIP Encode positive"), g.node("CLIP Encode negative"), g.node("Empty Flux2 latent")
    assert g.origin(pos, "text") == "in:prompt" and g.origin(negc, "text") is neg
    assert g.origin(pos, "clip") == "in:clip" and g.origin(negc, "clip") == "in:clip"
    assert (g.origin(lat, "width"), g.origin(lat, "height")) == ("in:width", "in:height")
    for n in ks.values():
        assert g.origin(n, "positive") is pos and g.origin(n, "negative") is negc and g.origin(n, "latent_image") is lat
        assert wv(n, "denoise") == 1
    for name in ("image", "llm_see_image"):         # T2I leaves the image inputs of the Prompt Builder empty
        assert next(i for i in pb["inputs"] if i["name"] == name)["link"] is None


def options(info, cls, inp):
    spec = info[cls]["input"]["required"][inp]
    return spec[1]["options"] if spec[0] == "COMBO" else spec[0]


def check_object_info(wf, info):
    sg_ids = {s["id"] for s in W.subgraphs(wf)}
    for n in W.all_nodes(wf):
        assert n["type"] in info or n["type"] in sg_ids or n["type"] in UI_ONLY, ("unknown node type", n["type"])
    assert M.UNET in options(info, "UNETLoader", "unet_name")
    assert M.CLIP in options(info, "CLIPLoader", "clip_name") and "moss_image" in options(info, "CLIPLoader", "type")
    assert M.VAE in options(info, "VAELoader", "vae_name")
    loras = options(info, "LoraLoaderModelOnly", "lora_name")
    for name in (M.LORA_IVAN, M.LORA_TURBO):
        assert name in loras, name
    if M.LORA_EDIT not in loras:
        print("WARNING: edit LoRA not installed:", M.LORA_EDIT)


def check_image_source(wf, root, folder):
    batch, manual = root.node("ImageBatch"), root.node("Ảnh tay")
    use_batch = root.node(lambda n: (n.get("title") or "").startswith("⚡"))
    pick = root.node("Ảnh: batch / tay")
    assert root.origin(pick, "switch") is use_batch and wv(use_batch, "value") is True
    assert root.origin(pick, "on_true") is batch and root.origin(pick, "on_false") is manual
    assert in_group(wf, "Ảnh + prompt nguồn (tay / folder)", pick)
    assert wv(batch, "folder_path") == wv(batch, "txt_folder_path") == str(folder) and wv(batch, "index") == 0
    return pick


def check_i2i(wf):
    root, pb, sampler = common(wf, "i2i")
    g, ks, neg = sampler_common(wf, "i2i", lambda g: "in:model")
    pick = check_image_source(wf, root, M.SRC_I2I)
    see, den = root.node("llm_see_image"), root.node("denoise")
    assert wv(see, "value") is False and wv(den, "value") == 0.6
    assert in_group(wf, "Switcher", see) and in_group(wf, "Switcher", den)
    assert root.origin(pb, "image") is pick and root.origin(pb, "llm_see_image") is see
    assert root.origin(pb, "prompt_txt") is root.node("ImageBatch")
    assert root.origin(sampler, "image") is pick and root.origin(sampler, "denoise") is den
    sc, enc = g.node("Scale ảnh (megapixels)"), g.node("VAE Encode ảnh gốc")
    assert (wv(sc, "upscale_method"), wv(sc, "megapixels"), wv(sc, "resolution_steps")) == ("lanczos", 1.0, 16)
    assert g.origin(sc, "image") == "in:image" and g.origin(enc, "pixels") is sc and g.origin(enc, "vae") == "in:vae"
    pos, negc = g.node("CLIP Encode positive"), g.node("CLIP Encode negative")
    assert g.origin(pos, "text") == "in:prompt" and g.origin(negc, "text") is neg
    for n in ks.values():
        assert g.origin(n, "latent_image") is enc and g.origin(n, "denoise") == "in:denoise"
        assert g.origin(n, "positive") is pos and g.origin(n, "negative") is negc


def check_edit(wf):
    root, pb, sampler = common(wf, "edit")
    g, ks, neg = sampler_common(wf, "edit", lambda g: g.node("Edit LoRA"))
    pick = check_image_source(wf, root, M.SRC_EDIT)
    edit = g.node("Edit LoRA")
    assert (wv(edit, "lora_name"), wv(edit, "strength_model")) == (M.LORA_EDIT, 1.0)
    assert g.origin(edit, "model") == "in:model"
    assert root.origin(sampler, "image") is pick and root.origin(pb, "prompt_txt") is root.node("ImageBatch")
    for name in ("image", "llm_see_image"):         # Edit: the LLM never sees the image
        assert next(i for i in pb["inputs"] if i["name"] == name)["link"] is None
    assert wv(pb, "llm_see_image") is False
    pbg = W.Graph(wf, next(s for s in W.subgraphs(wf) if s["name"] == M.PB_NAME))
    assert pbg.node(M.TITLE["S4"])["widgets_values_named"]["string_b"] == M.EDIT_S4
    assert wv(root.node("Prompt tay"), "value") == M.EDIT_SET[0][1]
    sc = g.node("Scale ảnh 1 MP")
    assert g.origin(sc, "image") == "in:image"
    encs = {k: g.node(f"Edit encode {k}") for k in ("positive", "negative")}
    for n in encs.values():
        assert n["type"] == "TextEncodeMOSSImageEdit"
        assert (wv(n, "edit_format"), wv(n, "image_strength")) == ("Moss-Image-Edit", 1)
        assert g.origin(n, "clip") == "in:clip" and g.origin(n, "vae") == "in:vae"
        assert g.origin(n, "images.image_0") is sc
    assert g.origin(encs["positive"], "prompt") == "in:prompt" and g.origin(encs["negative"], "prompt") is neg
    size, lat = g.node("Kích thước ảnh"), g.node("Empty Flux2 latent")
    assert g.origin(size, "image") is sc and g.origin(lat, "width") is size and g.origin(lat, "height") is size
    for n in ks.values():
        assert g.origin(n, "positive") is encs["positive"] and g.origin(n, "negative") is encs["negative"]
        assert g.origin(n, "latent_image") is lat and wv(n, "denoise") == 1
    cmp_ = root.node("So sánh: gốc | sửa")
    assert root.origin(cmp_, "image_a") is pick and root.origin(cmp_, "image_b") is sampler
    assert in_group(wf, "Sampler + Output", cmp_)


CHECKS = {"t2i": check_t2i, "i2i": check_i2i, "edit": check_edit}

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", nargs="?", default="all")
    ap.add_argument("--object-info")
    a = ap.parse_args()
    info = json.load(open(a.object_info, encoding="utf-8")) if a.object_info else None
    for kind in (list(CHECKS) if a.kind == "all" else [a.kind]):
        wf = W.load(MOSS_DIR / M.FILE[kind])
        print(kind, W.check(wf))
        CHECKS[kind](wf)
        if info:
            check_object_info(wf, info)
        print(kind, "ok")
