"""Build workflow/Moss/MOSS_LoRA_{T2I,I2I,Edit}_v1.json from the Krea2 v4 files (spec 2026-12-06-moss-v1-design).

usage: build_moss_v1.py [t2i|i2i|edit|all]  (default all). Inputs are only read. Each output is also copied to
ComfyUI/user/default/workflows/ so it shows in the ComfyUI workflow list.
Rebuilding needs the reference workflows in Moss/ (git-ignored) and the ComfyUI .venv edit template; a fresh clone cannot rebuild."""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import moss_text as M  # noqa: E402
import wf as W  # noqa: E402

KREA_T2I = W.ROOT / "Krea2_LoRA_T2I_v4.json"
KREA_I2I = W.ROOT / "Krea2_LoRA_I2I_v4.json"
MOSS_DIR = W.ROOT / "Moss"
EDIT_TEMPLATE = W.COMFY / ".venv/Lib/site-packages/comfyui_workflow_templates_json/templates/image_moss_image_edit.json"
USER_WF = W.COMFY / "ComfyUI/user/default/workflows"
KREA_PB = "Krea2 Prompt Builder v4"

# template nodes: (file, subgraph name or None for the root, node id); the node type must equal the key
TPL_SRC = {
    "TextGenerateV2": (MOSS_DIR / "gladas_MOSS_Image_v2.json", None, 42),
    "EmptyFlux2LatentImage": (MOSS_DIR / "moss-image-text-to-image_base.json", None, 6),
    "PrimitiveFloat": (MOSS_DIR / "moss-image-text-to-image_base.json", None, 90),
    "LoraLoaderModelOnly": (MOSS_DIR / "Collection of Moss Image Generation Workflows.json", None, 800),
    "SkipLayerGuidanceDiTSimple": (MOSS_DIR / "image_moss_image_t2i_TextBox_Magazine.json", "Text to Image (MOSS-Image)", 15),
    "Image Comparer (rgthree)": (MOSS_DIR / "gladas_MOSS_Image_v2.json", None, 66),
    "TextEncodeMOSSImageEdit": (EDIT_TEMPLATE, None, 39),
    "GetImageSize": (EDIT_TEMPLATE, None, 27),
    "ComfySwitchNode": (KREA_I2I, KREA_PB, 111),
    "PrimitiveString": (KREA_I2I, None, 45),
    "PrimitiveBoolean": (KREA_I2I, None, 109),
    "CLIPTextEncode": (KREA_I2I, "Krea2 Sampler I2I", 33),
    "KSampler": (KREA_I2I, "Krea2 Sampler I2I", 40),
    "VAEDecode": (KREA_I2I, "Krea2 Sampler I2I", 35),
    "VAEEncode": (KREA_I2I, "Krea2 Sampler I2I", 39),
    "ImageScaleToTotalPixels": (KREA_I2I, "Krea2 Sampler I2I", 38),
}


def templates():
    cache, out = {}, {}
    for key, (path, sg_name, nid) in TPL_SRC.items():
        wf = cache.setdefault(path, W.load(path))
        nodes = wf["nodes"] if sg_name is None else next(s for s in W.subgraphs(wf) if s["name"] == sg_name)["nodes"]
        n = next(n for n in nodes if n["id"] == nid)
        assert n["type"] == key, (key, path.name, nid, n["type"])
        out[key] = n
    return out


T = templates()


def sw_types(t):
    return dict.fromkeys(("on_false", "on_true", "output"), t)


def set_loras(node, loras):
    """Power Lora Loader rows: keep header / divider / add-button widgets, replace the LoRA rows."""
    rows = {f"lora_{k + 1}": {"on": True, "lora": name, "strength": s, "strengthTwo": None}
            for k, (name, s) in enumerate(loras)}
    node["widgets_values_named"] = {"divider": {}, "PowerLoraLoaderHeaderWidget": {"type": "PowerLoraLoaderHeaderWidget"},
                                    **rows, "divider#1": {}, "➕ Add Lora": ""}
    node["widgets_values"] = list(node["widgets_values_named"].values())


def convert_builder(wf):
    """Krea2 Prompt Builder v4 -> MOSS Prompt Builder v1: fresh id and name, 3b -> two TextGenerateV2 (text only /
    with image) + lazy switch 3c, MOSS system prompts, new inputs image + llm_see_image."""
    sg = next(s for s in W.subgraphs(wf) if s["name"] == KREA_PB)
    W.rename_subgraph(wf, sg, M.PB_NAME)
    W.add_sg_input(wf, sg, "image", "IMAGE")
    W.add_sg_input(wf, sg, "llm_see_image", "BOOLEAN")
    g = W.Graph(wf, sg)
    old = g.node(lambda n: n["type"] == "TextGenerate")
    system, prompt_src, four_a = g.node(M.TITLE["3a"]), g.origin(old, "prompt"), g.node(M.TITLE["4a"])
    x, y = old["pos"]
    llm = {}
    for key, dy in (("3b", 0), ("3b_img", 520)):
        n = g.add(T["TextGenerateV2"], M.TITLE[key], (x, y + dy),
                  widgets={"max_length": 1024, "sampling_mode.repetition_penalty": 1.05, "sampling_mode.seed": 0,
                           "thinking": False})
        g.link("clip", None, n, "clip")
        g.link(system, "output", n, "system_prompt")
        g.link(prompt_src, "output", n, "prompt")
        llm[key] = n
    g.link("image", None, llm["3b_img"], "images.image1")
    pick = g.add(T["ComfySwitchNode"], M.TITLE["3c"], (x, y + 1040), types=sw_types("STRING"))
    g.link(llm["3b_img"], "generated_text", pick, "on_true")
    g.link(llm["3b"], "generated_text", pick, "on_false")
    g.link("llm_see_image", None, pick, "switch")
    g.remove(old)
    g.link(pick, "output", four_a, "string")
    W.set_w(g.node("System prompt SFW"), "value", M.SYS_SFW)
    W.set_w(g.node("System prompt NSFW"), "value", M.SYS_NSFW)
    W.fit_group(sg, "3. ", [llm["3b"], llm["3b_img"], pick])
    return sg


def common(wf, kind):
    """Models, LoRA, trigger, Prefix/Suffix, Prompt Builder v1, column 7f, turbo + random_swap switches."""
    root = W.Graph(wf)
    for typ, title, widgets in (("UNETLoader", M.TITLE_UNET, {"unet_name": M.UNET, "weight_dtype": "default"}),
                                ("CLIPLoader", M.TITLE_CLIP, {"clip_name": M.CLIP, "type": "moss_image"}),
                                ("VAELoader", M.TITLE_VAE, {"vae_name": M.VAE})):
        n = root.node(lambda n, typ=typ: n["type"] == typ)
        n["title"] = title
        for k, v in widgets.items():
            W.set_w(n, k, v)
    set_loras(root.node("Power Lora Loader"), [(M.LORA_IVAN, M.IVAN_STRENGTH)])
    for title, v in (("MainTrigger", M.TRIGGER[kind]), ("Prefix", ""), ("Suffix", ""), ("refine (LLM)", False),
                     ("nsfw", False)):
        W.set_w(root.node(title), "value", v)
    sg = convert_builder(wf)
    pb = root.node(lambda n: n["type"] == sg["id"])

    s7b, s7c, s7e = (root.node(M.TITLE[k]) for k in ("7b", "7c", "7e"))
    f = root.add(T["ComfySwitchNode"], M.TITLE["7f"], (s7e["pos"][0], s7e["pos"][1] + s7e["size"][1] + 60),
                 types=sw_types("STRING"))
    root.link(pb, "prompt", f, "on_false")
    root.link(s7b, 0, f, "on_true")
    root.link(f, "output", s7c, "string")
    W.fit_group(wf, "7. ", [f])
    swap = root.add(T["PrimitiveBoolean"], "random_swap", widgets={"value": False})
    turbo = root.add(T["PrimitiveBoolean"], "turbo", widgets={"value": True})
    root.link(swap, 0, f, "switch")
    W.place_in_group(wf, "Switcher", [turbo, swap])
    return root, pb


def sampler(wf, kind, inputs, model_src, encode, latent):
    """MOSS sampler subgraph: negative chosen by nsfw, turbo LoRA / SLG model branches, one KSampler per branch,
    lazy latent switch on turbo (only the chosen branch runs), decode. model_src(g) -> "model" or a node;
    encode(g, neg) -> (positive, negative) conditioning nodes; latent(g) -> latent node."""
    g = W.new_subgraph(wf, M.SAMPLER[kind], inputs, [("IMAGE", "IMAGE")])
    neg_sfw = g.add(T["PrimitiveString"], "Negative SFW", (0, 600), widgets={"value": M.NEG_SFW})
    neg_nsfw = g.add(T["PrimitiveString"], "Negative NSFW", (0, 720), widgets={"value": M.NEG_NSFW})
    neg = g.add(T["ComfySwitchNode"], "Negative: SFW / NSFW", (340, 640), types=sw_types("STRING"))
    g.link(neg_sfw, 0, neg, "on_false")
    g.link(neg_nsfw, 0, neg, "on_true")
    g.link("nsfw", None, neg, "switch")
    base = model_src(g)
    turbo = g.add(T["LoraLoaderModelOnly"], "Turbo LoRA", (340, 0),
                  widgets={"lora_name": M.LORA_TURBO, "strength_model": M.TURBO_STRENGTH})
    slg = g.add(T["SkipLayerGuidanceDiTSimple"], "SLG (full)", (340, 200),
                widgets={"double_layers": "", "single_layers": "22", "start_percent": 0, "end_percent": 1})
    for n in (turbo, slg):
        g.link(base, 0, n, "model")
    pos, negc = encode(g, neg)
    lat = latent(g)
    table = M.KS_EDIT if kind == "edit" else M.KS_T2I
    ks = {}
    for k, model, y in (("turbo", turbo, 0), ("full", slg, 420)):
        steps, cfg, smp, sch = table[k]
        n = g.add(T["KSampler"], f"KSampler {k}", (1100, y),
                  widgets={"seed": 0, "control_after_generate": "fixed", "steps": steps, "cfg": cfg,
                           "sampler_name": smp, "scheduler": sch, "denoise": 1})
        g.link(model, 0, n, "model")
        g.link(pos, 0, n, "positive")
        g.link(negc, 0, n, "negative")
        g.link(lat, 0, n, "latent_image")
        g.link("seed", None, n, "seed")
        ks[k] = n
    pick = g.add(T["ComfySwitchNode"], "Latent: turbo / full", (1560, 200), types=sw_types("LATENT"))
    g.link(ks["turbo"], 0, pick, "on_true")
    g.link(ks["full"], 0, pick, "on_false")
    g.link("turbo", None, pick, "switch")
    dec = g.add(T["VAEDecode"], "VAE Decode", (1560, 420))
    g.link(pick, "output", dec, "samples")
    g.link("vae", None, dec, "vae")
    g.link(dec, 0, "IMAGE", None)
    return g, ks


def clip_encode(g, neg):
    pos = g.add(T["CLIPTextEncode"], "CLIP Encode positive", (700, 0))
    g.link("clip", None, pos, "clip")
    g.link("prompt", None, pos, "text")
    negc = g.add(T["CLIPTextEncode"], "CLIP Encode negative", (700, 300))
    g.link("clip", None, negc, "clip")
    g.link(neg, "output", negc, "text")
    return pos, negc


def empty_latent(g):
    n = g.add(T["EmptyFlux2LatentImage"], "Empty Flux2 latent", (700, 600), widgets={"batch_size": 1})
    g.link("width", None, n, "width")
    g.link("height", None, n, "height")
    return n


def replace_sampler(wf, root, g):
    """Remove the Krea2 sampler subgraph (definition + instance) and put a MOSS instance where it was."""
    old_sg = next(s for s in W.subgraphs(wf) if s["name"].startswith("Krea2 Sampler"))
    pos = list(root.node(lambda n: n["type"] == old_sg["id"])["pos"])
    W.remove_subgraph(wf, old_sg)
    return W.add_instance(wf, g.sg, pos)


def wire_sampler(root, inst):
    for src, name in ((root.node("Power Lora Loader"), "model"), (root.node(M.TITLE_CLIP), "clip"),
                      (root.node(M.TITLE_VAE), "vae"), (root.node(M.TITLE["7e"]), "prompt"),
                      (root.node("nsfw"), "nsfw"), (root.node("turbo"), "turbo"), (root.node("Seed"), "seed")):
        root.link(src, 0, inst, name)


def finish(wf, root, inst, kind):
    save = root.node("Save (A1111 metadata)")
    root.link(inst, "IMAGE", save, "images")
    W.set_w(save, "filename_prefix", M.FILENAME[kind])
    readme = root.node(lambda n: (n.get("title") or "").startswith("README"))
    readme["title"] = M.README_TITLE[kind]
    W.set_w(readme, "text", M.README[kind])
    W.set_w(root.node("Regex – bảng tra"), "text", M.REGEX_NOTE)


T2I_IN = [("model", "MODEL"), ("clip", "CLIP"), ("vae", "VAE"), ("prompt", "STRING"), ("nsfw", "BOOLEAN"),
          ("turbo", "BOOLEAN"), ("width", "INT"), ("height", "INT"), ("seed", "INT")]


def build_t2i():
    wf = W.load(KREA_T2I)
    root, pb = common(wf, "t2i")
    res = root.node("Kích thước")
    for k, v in (("aspect_ratio", "9:16 (Portrait Widescreen)"), ("megapixels", 1.0), ("multiple", 16)):
        W.set_w(res, k, v)
    ts = root.node("TextSplitter")
    W.set_w(ts, "txt_path", str(M.TEST_TXT))
    W.set_w(ts, "index", 0)
    g, _ = sampler(wf, "t2i", T2I_IN, lambda g: "model", clip_encode, empty_latent)
    inst = replace_sampler(wf, root, g)
    wire_sampler(root, inst)
    root.link(res, "width", inst, "width")
    root.link(res, "height", inst, "height")
    finish(wf, root, inst, "t2i")
    return wf


SOURCE_GROUP = "Ảnh + prompt nguồn (tay / folder)"


def image_switch(wf, root):
    """Root switch ImageBatch / Ảnh tay on the folder toggle: one image goes to the Prompt Builder and the sampler."""
    batch, manual = root.node("ImageBatch"), root.node("Ảnh tay")
    use_batch = root.node(lambda n: (n.get("title") or "").startswith("⚡"))
    pick = root.add(T["ComfySwitchNode"], "Ảnh: batch / tay", types=sw_types("IMAGE"))
    root.link(batch, "image", pick, "on_true")
    root.link(manual, "image", pick, "on_false")
    root.link(use_batch, 0, pick, "switch")
    W.set_w(use_batch, "value", True)
    W.place_in_group(wf, SOURCE_GROUP, [pick])
    return pick


def set_batch_folder(root, folder):
    batch = root.node("ImageBatch")
    for k, v in (("folder_path", str(folder)), ("txt_folder_path", str(folder)), ("index", 0)):
        W.set_w(batch, k, v)


def encode_latent(g):
    sc = g.add(T["ImageScaleToTotalPixels"], "Scale ảnh (megapixels)", (0, 900),
               widgets={"upscale_method": "lanczos", "megapixels": 1.0, "resolution_steps": 16})
    g.link("image", None, sc, "image")
    enc = g.add(T["VAEEncode"], "VAE Encode ảnh gốc", (340, 900))
    g.link(sc, 0, enc, "pixels")
    g.link("vae", None, enc, "vae")
    return enc


I2I_IN = [("model", "MODEL"), ("clip", "CLIP"), ("vae", "VAE"), ("prompt", "STRING"), ("nsfw", "BOOLEAN"),
          ("turbo", "BOOLEAN"), ("image", "IMAGE"), ("seed", "INT"), ("denoise", "FLOAT")]


def build_i2i():
    wf = W.load(KREA_I2I)
    root, pb = common(wf, "i2i")
    set_batch_folder(root, M.SRC_I2I)
    pick = image_switch(wf, root)
    see = root.add(T["PrimitiveBoolean"], "llm_see_image", widgets={"value": False})
    den = root.add(T["PrimitiveFloat"], "denoise", widgets={"value": 0.6})
    W.place_in_group(wf, "Switcher", [see, den])
    root.link(pick, "output", pb, "image")
    root.link(see, 0, pb, "llm_see_image")
    g, ks = sampler(wf, "i2i", I2I_IN, lambda g: "model", clip_encode, encode_latent)
    for n in ks.values():
        g.link("denoise", None, n, "denoise")
    inst = replace_sampler(wf, root, g)
    wire_sampler(root, inst)
    root.link(pick, "output", inst, "image")
    root.link(den, 0, inst, "denoise")
    finish(wf, root, inst, "i2i")
    return wf


def edit_model(g):
    n = g.add(T["LoraLoaderModelOnly"], "Edit LoRA", (0, 0), widgets={"lora_name": M.LORA_EDIT, "strength_model": 1.0})
    g.link("model", None, n, "model")
    return n


def edit_encode(g, neg):
    """TextEncodeMOSSImageEdit for positive (the edit instruction) and negative, both seeing the 1 MP image."""
    sc = g.add(T["ImageScaleToTotalPixels"], "Scale ảnh 1 MP", (0, 900),
               widgets={"upscale_method": "lanczos", "megapixels": 1.0, "resolution_steps": 16})
    g.link("image", None, sc, "image")
    out = []
    for title, text_src, y in (("Edit encode positive", "prompt", 0), ("Edit encode negative", neg, 320)):
        n = g.add(T["TextEncodeMOSSImageEdit"], title, (700, y),
                  widgets={"edit_format": "Moss-Image-Edit", "image_strength": 1})
        g.link("clip", None, n, "clip")
        g.link(text_src, "output", n, "prompt")
        g.link(sc, 0, n, "images.image_0")
        g.link("vae", None, n, "vae")
        out.append(n)
    return out[0], out[1]


def edit_latent(g):
    sc = g.node("Scale ảnh 1 MP")
    size = g.add(T["GetImageSize"], "Kích thước ảnh", (340, 1100))
    g.link(sc, 0, size, "image")
    lat = g.add(T["EmptyFlux2LatentImage"], "Empty Flux2 latent", (700, 640), widgets={"batch_size": 1})
    g.link(size, "width", lat, "width")
    g.link(size, "height", lat, "height")
    return lat


EDIT_IN = [("model", "MODEL"), ("clip", "CLIP"), ("vae", "VAE"), ("prompt", "STRING"), ("nsfw", "BOOLEAN"),
           ("turbo", "BOOLEAN"), ("image", "IMAGE"), ("seed", "INT")]


def build_edit():
    wf = W.load(KREA_I2I)
    root, pb = common(wf, "edit")
    set_batch_folder(root, M.SRC_EDIT)
    W.set_w(root.node("Prompt tay"), "value", M.EDIT_SET[0][1])
    pick = image_switch(wf, root)
    sg = next(s for s in W.subgraphs(wf) if s["name"] == M.PB_NAME)   # edit-safe SFW sentence (matches S3's regex)
    W.set_w(W.Graph(wf, sg).node(M.TITLE["S4"]), "string_b", M.EDIT_S4)
    g, _ = sampler(wf, "edit", EDIT_IN, edit_model, edit_encode, edit_latent)
    inst = replace_sampler(wf, root, g)
    wire_sampler(root, inst)
    root.link(pick, "output", inst, "image")
    save = root.node("Save (A1111 metadata)")
    cmp_ = root.add(T["Image Comparer (rgthree)"], "So sánh: gốc | sửa",
                    (save["pos"][0], save["pos"][1] + save["size"][1] + 60),
                    widgets={"rgthree_comparer": {"images": []}})
    root.link(pick, "output", cmp_, "image_a")
    root.link(inst, "IMAGE", cmp_, "image_b")
    W.fit_group(wf, "Sampler + Output", [cmp_])
    finish(wf, root, inst, "edit")
    return wf


BUILDERS = {"t2i": build_t2i, "i2i": build_i2i, "edit": build_edit}

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    kinds = list(BUILDERS) if len(sys.argv) < 2 or sys.argv[1] == "all" else [sys.argv[1]]
    for kind in kinds:
        wf = BUILDERS[kind]()
        counts = W.check(wf)
        out = MOSS_DIR / M.FILE[kind]
        W.save(wf, out)
        shutil.copy2(out, USER_WF / out.name)
        print("built", out.name, counts)
