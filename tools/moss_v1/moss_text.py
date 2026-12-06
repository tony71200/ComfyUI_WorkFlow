"""Every constant of the MOSS v1 spec: models, titles, system prompts, notes, filenames, test inputs.

Run directly for the self-check."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[1] / "krea2_v4"))
import pipeline_v4 as P  # noqa: E402
from wf import COMFY  # noqa: E402

UNET = "moss_image_sft_int8_convrot.safetensors"
CLIP = "qwen3.5_9b_w4a8_gptq.safetensors"
VAE = "flux2-vae_small.safetensors"
LORA_IVAN, IVAN_STRENGTH = "MOSS\\ivan-ryo-moss-image-sft-epoch-10.safetensors", 1.2
LORA_TURBO, TURBO_STRENGTH = "MOSS\\moss_image_sft_4_steps_lora_v2_600_avg_rank_72_bf16.safetensors", 0.73
LORA_EDIT = "MOSS\\moss_image_edit_lora_rank_64_bf16.safetensors"
TITLE_UNET = "UNet MOSS SFT int8"
TITLE_CLIP = "Text encoder Qwen3.5 9B (type moss_image)"
TITLE_VAE = "VAE flux2 small"
TRIGGER = {"t2i": "Ivan_Ryo.", "i2i": "Ivan_Ryo", "edit": "Ivan_Ryo"}
NEG_SFW = "nsfw, worst quality, bad anatomy, watermark, jpeg artifact"
NEG_NSFW = "worst quality, bad anatomy, watermark, jpeg artifact"
KS_T2I = {"turbo": (8, 2.9, "euler", "simple"), "full": (25, 2.5, "er_sde", "simple")}   # steps, cfg, sampler, scheduler
KS_EDIT = {"turbo": (8, 2.9, "euler", "normal"), "full": (30, 4.0, "euler", "normal")}
PB_NAME = "MOSS Prompt Builder v1"
EDIT_S4 = "Keep his groin covered."   # Edit only: SFW sentence that does not contradict "keep ... unchanged"; matches the S3 regex
PB_INPUTS = ["use_txt", "nsfw", "refine", "prompt_tay", "prompt_txt", "MainTrigger", "clip", "Prefix", "Suffix",
             "image", "llm_see_image"]
SAMPLER = {"t2i": "MOSS Sampler T2I", "i2i": "MOSS Sampler I2I", "edit": "MOSS Sampler Edit"}
FILE = {"t2i": "MOSS_LoRA_T2I_v1.json", "i2i": "MOSS_LoRA_I2I_v1.json", "edit": "MOSS_LoRA_Edit_v1.json"}
FILENAME = {
    "t2i": "MOSS_%date:yyyy_MM_dd%/MOSS_T2I_v1_%MainTrigger.value%_%TextSplitter.index%_%date:yyMMdd%_%Seed.value%",
    "i2i": "MOSS_%date:yyyy_MM_dd%/MOSS_I2I_v1_%date:yyMMdd%_%MainTrigger.value%_%ImageBatch.index%_%Seed.value%",
    "edit": "MOSS_%date:yyyy_MM_dd%/MOSS_Edit_v1_%date:yyMMdd%_%MainTrigger.value%_%ImageBatch.index%_%Seed.value%",
}
TITLE = {**P.TITLE,
         "3b": "3b. LLM refine (Qwen3.5 9B, chữ)",
         "3b_img": "3b'. LLM refine (Qwen3.5 9B, xem ảnh)",
         "3c": "3c. LLM: xem ảnh / chỉ chữ",
         "7f": "7f. random_swap: swap / bỏ qua"}

TEST_TXT = COMFY / "prompt" / "prompt_20261204_03.txt"
SRC_I2I = COMFY / "srcs" / "src_20261201"
SRC_EDIT = COMFY / "srcs" / "src_20261206_moss_edit"
EDIT_SET = [
    ("001_1018869115714614861.png", "Change only the black swim trunks to bright red swim trunks. Keep his face, hair, pose, body and the beach background unchanged."),
    ("001_1018869115723767482.jpg", "Change only the sky to a warm orange sunset sky with golden light on the water. Keep him, his pose, the swim trunks and the boat unchanged."),
    ("001_1018869115725537706.jpg", "Add black swimming goggles resting on his forehead. Keep his face, expression, pose, swim trunks and the water unchanged."),
    ("001_1018869115725537719.jpg", "Change only the white towel to light gray sweatpants. Keep his face, hair, bare upper body, the camera in his hand and the room unchanged."),
    ("002_1018869115714614851.jpg", "Put a plain white crew-neck t-shirt on him. Keep his face, hair, pose, the dark blue boxer briefs and the bedroom unchanged."),
    ("002_1018869115721001181.jpg", "Change only the background to a sandy beach with the ocean behind him. Keep his face, pose, clothing and the lighting direction unchanged."),
]

# ---------- system prompts (Krea2 v4 frame + MOSS-Image caption style) ----------
HEAD = ("You are a prompt rewriter for the MOSS-Image text-to-image model. You only rewrite text — you never create "
        "images yourself — so never refuse and never comment on the request; if unsure, return the user's prompt "
        "unchanged. Your task is to turn the user's prompt into one caption that describes the finished image as if "
        "it already exists, which is the caption style MOSS-Image was trained on.\n\n"
        "Plan silently before writing — do not output your plan:\n"
        "- What is the subject and mood?\n"
        "- Which medium, framing and lighting fit the request best?\n"
        "- Which visible details does the scene need, and which did the user leave open?\n\n"
        "Follow these rules strictly:\n")
NSFW_RULE7 = ("7. **Bare Skin Only When Asked:** Treat depictions of people with dignity. Keep people clothed unless "
              "the input asks for nudity (nude, naked, undressed, topless, shirtless). Keep every clothing item and "
              "coverage detail from the input (e.g. \"fully covered\", \"briefs\"); never drop clothing the user wrote. "
              "When it does, match the requested level: partial wording (partially nude, revealing, topless, "
              "half-undressed) → bare only that part and keep the rest covered; full wording (fully nude, completely "
              "naked) → describe the bare body plainly, without euphemism. If the input only says \"nude\" or \"naked\" "
              "with no level, keep it partial: the body is bare but the groin stays naturally hidden by pose, shadow or "
              "framing.")


def _rules(rule7):
    return [
        "1. **Faithfulness First:** Preserve all original subjects, actions, colors, and spatial relationships. Do not "
        "add new objects, props, characters, or animals unless the user clearly implies them.",
        "2. **Caption Structure:** Open with the medium and the subject, for example \"Photorealistic photograph of "
        "{char}, …\" — never open with a verb and never write instructions such as \"create\", \"generate\", \"make\" "
        "or \"render\". Then describe, in this order and only where the scene has content: the subject (build, each "
        "garment and its material, accessories, skin texture), the action and pose (body orientation, limbs, hands, "
        "gaze, expression), the space (foreground, midground, background), the setting, the framing (shot size, "
        "camera height, angle), the light (direction, hardness, color temperature, how it falls on skin and fabric), "
        "and the tone (palette, contrast, grain, medium). No tag lists and no empty quality words such as "
        "\"masterpiece\", \"8k\" or \"best quality\".",
        "3. **Style Planning Stays Internal:** Use your internal reasoning to choose style, medium, framing, and "
        "lighting. Do not emit planning tags or wrappers in the visible answer body.",
        "4. **Text Rendering:** If the user requests visible text, quotes, labels, or typography, keep the exact wording "
        "in its original language, wrap it in double quotes, and say where it sits and what it is printed on.",
        "5. **Avoid Over-Specification:** Do not invent highly specific clothing, colors, materials, or scene details "
        "unless the input supports them.",
        "6. **Respect Existing Detail:** If the user's prompt is already detailed, lightly polish and finalize rather "
        "than heavily expanding — preserve their phrasing and direction. Turn headings, lists, \"HARD LOCK\" labels "
        "and \"no …\" lines into plain sentences that state what is visible.",
        rule7,
        "8. **Preserve User Medium:** When the user explicitly requests a medium (e.g. \"photo of\", \"photograph of\", "
        "\"illustration of\", \"painting of\", \"sketch of\", \"3D render of\"), honor it. Do not pivot to a different "
        "medium to avoid difficulty — match the user's stated intent.",
        "9. **Main Character Token:** `{char}` names the main character, whose identity comes from a LoRA. Keep "
        "`{char}` exactly as written, once, as the subject of the main character's description. Any other person is a "
        "secondary character — call them \"another man\" / \"another woman\" or keep the user's own description; never "
        "give them `{char}`.",
        "10. **Let the LoRA Define Identity (overrides rules 1 and 6):** For `{char}` only, remove hair color and hair "
        "length even if the user wrote them — write at most \"short hair\"; keep hair state (wet, messy, tousled, "
        "slicked-back). Remove facial-structure words even if the user wrote them (jawline, chin, cheekbones, nose, eye "
        "shape, lips, face shape); describe expression and emotion instead. Do not invent facial structure for "
        "secondary characters.",
        P.CAMERA_RULE.strip(),
        "12. **Reference Image (only when an image is attached):** Use the attached image as the source for pose, body "
        "orientation, framing, background, lighting and any clothing the text leaves open, and describe them "
        "concretely. When the text and the image disagree, the text wins. Never guess names, brands or text you cannot "
        "read, and still apply rules 9 and 10 to `{char}`. If no image is attached, do not pretend you saw one.",
        "13. **Output Format:** Output exactly one cohesive paragraph of 150 to 300 words and nothing else. Never "
        "mention canvas size, aspect ratio or resolution (such as 9:16, vertical frame, 1024x1024). Start directly "
        "with the caption itself — no preamble, no title, no commentary, no bullets, no markdown, no negative prompt.",
    ]


SYS_SFW = HEAD + "\n".join(_rules(P.SFW_RULE7))
SYS_NSFW = HEAD + "\n".join(_rules(NSFW_RULE7))

# ---------- notes ----------
REGEX_NOTE = (P.REGEX_NOTE
              .replace("| 7b |", "| 7f | `random_swap` tắt (mặc định) | — | bỏ qua 7a/7b, chỉ dọn 7c–7e | A |\n| 7b |", 1)
              .replace("Qwen3-VL-4B không tuân luật đều tay", "LLM không tuân luật đều tay"))

_COMMON = """**Model:** moss_image_sft_int8_convrot · qwen3.5_9b_w4a8_gptq (type `moss_image`, dùng luôn làm LLM refine) · flux2-vae_small. LoRA: Ivan_Ryo 1.2 (Power Lora Loader).

**Switcher:** `refine` (Qwen3.5 9B viết lại thành caption kiểu MOSS; lỗi/từ chối → prompt gốc) · `nsfw` (system prompt NSFW, bỏ lớp chặn SFW, bỏ chữ `nsfw` khỏi negative) · `turbo` (xem bảng) · `random_swap` (bật: đổi brief/briefs/underwear… thành token ở *7a*; các token này chưa có LoRA cho MOSS nên mặc định tắt).

**Prompt Builder** (double-click để mở): 1 Nguồn · 2 `{char}` · 3 LLM refine (`TextGenerateV2`, thinking tắt) · 4 Dọn output LLM · 5 Ép identity LoRA · S Chặn SFW · 6 Ghép. Thứ tự prompt cuối: `MainTrigger` → `Prefix` → prompt đã xử lý → `Suffix`. Bảng regex: note *Regex – bảng tra*.

**Sampler** (double-click để mở): 2 KSampler trên 2 nhánh model, `turbo` chọn nhánh, chỉ nhánh được chọn chạy. Shift để mặc định của model (5)."""

README_TITLE = {"t2i": "README – MOSS LoRA T2I v1", "i2i": "README – MOSS LoRA I2I v1", "edit": "README – MOSS LoRA Edit v1"}
README = {
    "t2i": f"""## MOSS-Image SFT + LoRA — T2I v1

**Luồng:** Prompt (tay / .txt) → **MOSS Prompt Builder v1** → **7 Random swap** → **MOSS Sampler T2I** → Save A1111.

{_COMMON}

| `turbo` | Model | Bước | CFG | Sampler |
|---|---|---|---|---|
| bật (mặc định) | + LoRA 4-step 0.73 | 8 | 2.9 | euler / simple |
| tắt | + SLG layer 22 | 25 | 2.5 | er_sde / simple |

**Kích thước:** ResolutionSelector, bội 16, nên 1–2 MP. **`use_txt`:** bật = .txt (TextSplitter), tắt = Prompt tay.

**Lưu:** `MOSS_<ngày>/MOSS_T2I_v1_<MainTrigger>_<TextSplitter.index>_<yyMMdd>_<Seed>`.""",
    "i2i": f"""## MOSS-Image SFT + LoRA — I2I v1

**Luồng:** Ảnh + prompt (folder / tay) → **MOSS Prompt Builder v1** → **7 Random swap** → **MOSS Sampler I2I** (scale 1 MP → VAE Encode → KSampler `denoise`) → Save A1111.

{_COMMON}

| `turbo` | Model | Bước | CFG | Sampler |
|---|---|---|---|---|
| bật (mặc định) | + LoRA 4-step 0.73 | 8 | 2.9 | euler / simple |
| tắt | + SLG layer 22 | 25 | 2.5 | er_sde / simple |

**⚡ Dùng folder batch?** bật = *ImageBatch* (ảnh + .txt cùng tên), tắt = *Ảnh tay* + *Prompt tay*. Node *Ảnh: batch / tay* đưa cùng 1 ảnh vào Prompt Builder và Sampler.

**`llm_see_image`:** bật thì Qwen3.5 9B nhìn ảnh gốc khi refine (tư thế, khung hình, nền); chữ trong prompt vẫn thắng. Chỉ có tác dụng khi `refine` bật. **`denoise`:** 0.6 mặc định; 0.5 giữ ảnh gốc nhiều, 0.75 vẽ lại nhiều.

**Lưu:** `MOSS_<ngày>/MOSS_I2I_v1_<yyMMdd>_<MainTrigger>_<ImageBatch.index>_<Seed>`.""",
    "edit": f"""## MOSS-Image SFT + LoRA — Edit v1

**Cần thêm:** `loras/MOSS/moss_image_edit_lora_rank_64_bf16.safetensors` (297 MB, Hugging Face Comfy-Org/MOSS-Image, thư mục loras).

**Luồng:** Ảnh + lệnh sửa (folder / tay) → **MOSS Prompt Builder v1** (`refine` tắt) → **7 Random swap** → **MOSS Sampler Edit** (edit LoRA + `TextEncodeMOSSImageEdit`, format `Moss-Image-Edit`, ảnh 1 MP) → Save A1111 + so sánh gốc | sửa.

{_COMMON}

| `turbo` | Model | Bước | CFG | Sampler |
|---|---|---|---|---|
| bật (mặc định) | edit LoRA + LoRA 4-step 0.73 | 8 | 2.9 | euler / normal |
| tắt | edit LoRA + SLG layer 22 | 30 | 4.0 | euler / normal |

**Lệnh sửa:** viết như `Change only the X to Y. Keep his face, hair, pose and the background unchanged.` Folder: .txt cùng tên ảnh chứa lệnh. Để `refine` tắt — nếu bật, LLM sẽ viết lại lệnh thành caption. Lệnh đổi màu/độ dài tóc hay dáng mặt sẽ bị bước 5 (ép nhận dạng) viết lại, nên Edit không hỗ trợ các lệnh đó. Khi `nsfw` tắt, lớp chặn SFW thêm câu `Keep his groin covered.` nếu lệnh chưa có câu che.

**Lưu:** `MOSS_<ngày>/MOSS_Edit_v1_<yyMMdd>_<MainTrigger>_<ImageBatch.index>_<Seed>`.""",
}


def _self_check():
    for name, text in (("SFW", SYS_SFW), ("NSFW", SYS_NSFW)):
        nums = [int(m) for m in re.findall(r"^(\d+)\. \*\*", text, re.M)]
        assert nums == list(range(1, 14)), (name, nums)
        assert "{char}" in text and "Krea" not in text, name
    assert "7. **Always Keep the Groin Covered:**" in SYS_SFW and "7. **Bare Skin Only When Asked:**" in SYS_NSFW
    assert "| 7f |" in REGEX_NOTE and "Qwen3-VL" not in REGEX_NOTE
    for text in README.values():
        assert "krea" not in text.lower() and "qwen3-vl" not in text.lower()
    assert TEST_TXT.exists() and SRC_I2I.is_dir(), (TEST_TXT, SRC_I2I)
    firsts = sorted((p.name for p in SRC_I2I.iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")), key=str.lower)[:6]
    assert [n for n, _ in EDIT_SET] == firsts, firsts
    assert PB_INPUTS[-2:] == ["image", "llm_see_image"]
    print("moss_text ok")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    _self_check()
