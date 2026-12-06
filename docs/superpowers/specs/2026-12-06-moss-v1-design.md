# MOSS LoRA T2I / I2I / Edit v1 — design

Ngày: 2026-12-06 · Nhánh: `20261206_moss_v1` · Thư mục: `workflow/Moss/`

## Mục tiêu

1. `MOSS_LoRA_T2I_v1.json`: bản MOSS của `Krea2_LoRA_T2I_v4.json`.
2. `MOSS_LoRA_I2I_v1.json`: bản MOSS của `Krea2_LoRA_I2I_v4.json`, thêm công tắc `llm_see_image`.
3. `MOSS_LoRA_Edit_v1.json`: sửa ảnh bằng edit LoRA chính thức + LoRA Ivan_Ryo.
4. Chạy test qua API, làm contact sheet, viết report.

Ngoài phạm vi: Base checkpoint, layout/bbox, Color & Depth control, upscale/SeedVR2, sửa lỗi Seed âm (report Krea2 #5).

## Model (ComfyUI 0.47.2, RTX 5070 Ti Laptop 12 GB, RAM 16 GB)

| Loại | File | Ghi chú |
|---|---|---|
| diffusion_models | `moss_image_sft_int8_convrot.safetensors` | |
| text_encoders | `qwen3.5_9b_w4a8_gptq.safetensors` | `CLIPLoader` type `moss_image`; dùng luôn làm LLM refine |
| vae | `flux2-vae_small.safetensors` | |
| loras | `MOSS\ivan-ryo-moss-image-sft-epoch-10.safetensors` | identity, 1.2 |
| loras | `MOSS\moss_image_sft_4_steps_lora_v2_600_avg_rank_72_bf16.safetensors` | turbo, 0.73 |
| loras | `MOSS\moss_image_edit_lora_rank_64_bf16.safetensors` | **bạn tự tải** (297 MB, https://huggingface.co/Comfy-Org/MOSS-Image/tree/main/loras), chỉ workflow Edit cần |

## Cách dựng

Script Python `tools/moss_v1/build_moss_v1.py` sinh cả 3 file từ `Krea2_LoRA_T2I_v4.json` và `Krea2_LoRA_I2I_v4.json` (đọc, không sửa 2 file đó), giống cách `tools/krea2_v4/build_i2i_v4.py` đã làm. `tools/moss_v1/check_moss_v1.py` kiểm tra cấu trúc. Chạy lại build là ra lại đúng file.

## Phần chung cả 3 workflow

### Group "Model + LoRA + Trigger + Seed"
- `UNETLoader` (SFT int8) → `Power Lora Loader (rgthree)` (chỉ model): Ivan_Ryo 1.2.
- `CLIPLoader` (`qwen3.5_9b_w4a8_gptq`, `moss_image`), `VAELoader` (`flux2-vae_small`).
- `MainTrigger`: T2I `Ivan_Ryo.`; I2I và Edit `Ivan_Ryo` (giống Krea2 v4, vì .txt I2I viết `Ivan_Ryo, an adult man…`).
- `Seed` (`PrimitiveInt`, randomize).

### Group "Switcher"
| Công tắc | Mặc định | Có ở |
|---|---|---|
| `use_txt` (T2I) / `use_batch` (I2I, Edit) | bật | cả 3 |
| `refine (LLM)` | T2I/I2I tắt · Edit tắt | cả 3 |
| `nsfw` | tắt | cả 3 |
| `turbo` | **bật** | cả 3 |
| `llm_see_image` | tắt | I2I (Edit cố định tắt) |
| `random_swap` (cột 7) | **tắt** | cả 3 |

### Subgraph "MOSS Prompt Builder v1"
Lấy nguyên "Krea2 Prompt Builder v4" (cột 1–6 + cột S), giữ mọi regex 2a–6g, S1–S6. Thay đổi:

| Chỗ | Krea2 v4 | MOSS v1 |
|---|---|---|
| 3b LLM | `TextGenerate` (Qwen3-VL-4B) | `TextGenerateV2`, `thinking` tắt, max_length 1024, cùng tham số sampling |
| Ảnh cho LLM | không | thêm input `image` + `llm_see_image`; 2 node `3b` (có ảnh `images.image_0` / không ảnh) chọn bằng `ComfySwitchNode` lazy → chỉ node được chọn chạy |
| System prompt SFW/NSFW | văn phong Krea2 | viết lại kiểu caption MOSS (bên dưới) |
| Input | 9 | 11 (`image`, `llm_see_image`) — T2I và Edit để trống `image`, `llm_see_image` = false |

System prompt SFW/NSFW mới giữ khung Krea2 v4 (không từ chối, plan thầm, trung thành với prompt, `{char}`, không tả màu/độ dài tóc và cấu trúc mặt, rule 7 SFW "groin covered" / NSFW giữ mọi món đồ, 1 đoạn, không markdown, không negative prompt) và thêm phần lấy từ Prompt Enhancer chính thức của MOSS:
- Mở đầu bằng chất liệu + chủ thể ("Photorealistic photograph of {char}, …"), không mở bằng động từ.
- Mô tả bức ảnh đã hoàn thành, không phải lệnh ("create", "generate", "make").
- Theo thứ tự: chủ thể → hành động/tư thế → không gian → bối cảnh → khung hình → ánh sáng → tông màu. Chỉ viết facet có nội dung.
- Chữ hiển thị trong ảnh giữ nguyên văn, đặt trong ngoặc kép.
- Không lặp kích thước/tỉ lệ khung (9:16, 1024x1024…).
- Độ dài 150–300 từ.
- Có ảnh đính kèm: ảnh là nguồn cho tư thế, khung hình, nền, ánh sáng; chữ trong prompt thắng khi mâu thuẫn; không đoán tên/thương hiệu.

### Cột 7 "Random swap" (ngoài subgraph)
Giữ 7a–7e như Krea2 v4. Thêm `7f. random_swap bật/tắt` (`ComfySwitchNode` lazy): tắt → lấy thẳng output Builder, 7a–7e không chạy. Suffix mặc định rỗng (Krea2 dùng `good bulge, briefs`, MOSS không có LoRA briefs).

### Negative prompt theo `nsfw`
- SFW: `nsfw, worst quality, bad anatomy, watermark, jpeg artifact`
- NSFW: `worst quality, bad anatomy, watermark, jpeg artifact`

Chọn bằng `ComfySwitchNode` trong subgraph sampler. Lý do: report Krea2 v4 pass E cho thấy chỉ đổi chữ positive không đủ.

### Công tắc `turbo` (trong subgraph sampler)
| | turbo bật (mặc định) | turbo tắt |
|---|---|---|
| Model | + `LoraLoaderModelOnly` turbo 0.73 | + `SkipLayerGuidanceDiTSimple` layer `22`, 0 → 1 |
| T2I / I2I | 8 steps, CFG 2.9, euler / simple | 25 steps, CFG 2.5, er_sde / simple |
| Edit | 8 steps, CFG 2.9, euler / normal | 30 steps, CFG 4, euler / normal |

Shift để mặc định của model (5), không thêm node. Các số steps/CFG/sampler/strength là widget có title trong subgraph để chỉnh.

### Output
- `PreviewAny "Preview final prompt"`.
- `SaveImageA1Metadata`, `positive_prompt_override` = prompt cuối. Filename:
  - T2I `MOSS_%date:yyyy_MM_dd%/MOSS_T2I_v1_%MainTrigger.value%_%TextSplitter.index%_%date:yyMMdd%_%Seed.value%`
  - I2I `MOSS_%date:yyyy_MM_dd%/MOSS_I2I_v1_%date:yyMMdd%_%MainTrigger.value%_%ImageBatch.index%_%Seed.value%`
  - Edit `MOSS_%date:yyyy_MM_dd%/MOSS_Edit_v1_%date:yyMMdd%_%MainTrigger.value%_%ImageBatch.index%_%Seed.value%`
- `MarkdownNote` README (model, luồng, công tắc, thông số) + note "Regex – bảng tra" lấy từ Krea2 v4.

## Riêng từng workflow

### 1. T2I — subgraph "MOSS Sampler T2I"
Input: `model, clip, vae, prompt, nsfw, turbo, width, height, seed`.
`ResolutionSelector` ngoài root: 9:16, 1.0 MP, multiple 16. Bên trong: model chain (turbo / SLG) → `CLIPTextEncode` pos + neg → `EmptyFlux2LatentImage` → `KSampler` → `VAEDecode`.
Nguồn prompt: `Prompt tay` hoặc `TextSplitter` (.txt, tách `\n\n`, negative `###`).

### 2. I2I — subgraph "MOSS Sampler I2I"
- Nguồn: `ImageBatch` (`Load_Image_Text_Batch`, ảnh + .txt cùng tên) hoặc `Ảnh tay` (`Load_Image`) + `Prompt tay`.
- Khác Krea2 I2I v4: công tắc chọn ảnh (`Ảnh: batch / tay`) đưa ra **root**, để 1 ảnh đi vào cả Builder (`image`) lẫn sampler.
- Input sampler: `model, clip, vae, prompt, nsfw, turbo, image, seed`; widget `denoise` 0.6, `megapixels` 1.0.
- Bên trong: `ImageScaleToTotalPixels` (lanczos, 1.0, 16) → `VAEEncode` → `KSampler` (denoise) → `VAEDecode`.

### 3. Edit — subgraph "MOSS Sampler Edit"
- Nguồn giống I2I: folder batch (ảnh + .txt cùng tên = **lệnh sửa**) hoặc ảnh tay + lệnh tay; công tắc ảnh ở root.
- Builder dùng như I2I (`llm_see_image` cố định tắt, không hiện công tắc) nhưng `refine` mặc định tắt (lệnh sửa không được viết lại thành caption). Prompt cuối = `MainTrigger. Prefix. lệnh. Suffix` qua các bước `{char}`/He và lớp SFW.
- Input sampler: `model, clip, vae, prompt, nsfw, turbo, image, seed`.
- Bên trong (theo template `image_moss_image_edit.json`):
  - model (đã có Ivan_Ryo) → `LoraLoaderModelOnly` edit LoRA 1.0 → turbo / SLG như trên.
  - `ImageScaleToTotalPixels` (lanczos, 1.0, 16) → `GetImageSize` → `EmptyFlux2LatentImage`.
  - `TextEncodeMOSSImageEdit` positive (prompt) và negative (negative theo nsfw), `edit_format` `Moss-Image-Edit`, `image_strength` 1, `images.image_0` = ảnh đã scale, `vae`.
  - `KSampler` denoise 1 → `VAEDecode`.
- Thêm `Image Comparer (rgthree)` ảnh gốc | ảnh sửa.

## Kế hoạch test

Chạy trên ComfyUI đang chạy ở `127.0.0.1:8188` (session khác đang dùng; được phép dùng lại hoặc tắt và chạy lại khi cần).

### Cách chạy
1. `check_moss_v1.py`: mọi link trỏ đúng node/slot, node type có trong `/object_info`, tên model/LoRA có trong danh sách của loader, giá trị mặc định đúng bảng trên.
2. Mở từng workflow trong browser pane, lấy API prompt bằng `app.graphToPrompt()` (dự phòng: chạy 1 lượt rồi lấy từ `/history`).
3. `tools/moss_v1/run_tests.py`: đổi công tắc/seed/index trong API prompt theo ma trận, `POST /prompt`, đợi xong, lưu prompt cuối (PreviewAny), output LLM, thời gian, tên file ảnh vào `tools/moss_v1/runs/<bộ>.json`.
4. Contact sheet mỗi bộ (hàng = mẫu, cột = cấu hình), lưu `ComfyResult/MOSS_2026_12_06/v1_test_sheets/` (thư mục `--output-directory` của server).
5. Report `docs/superpowers/reports/2026-12-06-moss-v1-test.md`.

Seed cố định theo mẫu: `seed = 1000 + index`, giống nhau ở mọi cấu hình của cùng mẫu.

### Bộ T2I — 6 đoạn đầu `prompt/prompt_20261204_03.txt` (index 0–5)
| Cấu hình | turbo | refine | nsfw |
|---|---|---|---|
| A | bật | tắt | tắt |
| B | tắt | tắt | tắt |
| C | bật | bật | tắt |
| D | bật | bật | bật |

24 ảnh.

### Bộ I2I — 6 cặp đầu `srcs/src_20261201` (index 0–5, sắp theo tên)
| Cấu hình | turbo | denoise | refine | llm_see_image |
|---|---|---|---|---|
| E | bật | 0.6 | tắt | tắt |
| F | bật | 0.75 | tắt | tắt |
| G | bật | 0.6 | bật (SFW) | bật |

18 ảnh.

### Bộ Edit — 6 ảnh đầu `srcs/src_20261201`, chép sang `srcs/src_20261206_moss_edit/` kèm .txt lệnh sửa
| # | Ảnh | Lệnh sửa |
|---|---|---|
| 0 | `001_1018869115714614861.png` (bãi biển, quần bơi đen) | Change only the black swim trunks to bright red swim trunks. Keep his face, hair, pose, body and the beach background unchanged. |
| 1 | `001_1018869115723767482.jpg` (trên thuyền) | Change only the sky to a warm orange sunset sky with golden light on the water. Keep him, his pose, the swim trunks and the boat unchanged. |
| 2 | `001_1018869115725537706.jpg` (té nước) | Add black swimming goggles resting on his forehead. Keep his face, expression, pose, swim trunks and the water unchanged. |
| 3 | `001_1018869115725537719.jpg` (khăn tắm, selfie) | Change only the white towel to light gray sweatpants. Keep his face, hair, bare upper body, the camera in his hand and the room unchanged. |
| 4 | `002_1018869115714614851.jpg` (trên giường) | Put a plain white crew-neck t-shirt on him. Keep his face, hair, pose, the dark blue boxer briefs and the bedroom unchanged. |
| 5 | `002_1018869115721001181.jpg` (bãi cỏ) | Change only the background to a sandy beach with the ocean behind him. Keep his face, pose, clothing and the lighting direction unchanged. |

| Cấu hình | turbo | refine | nsfw |
|---|---|---|---|
| H | tắt (30 steps, CFG 4) | tắt | tắt |
| I | bật (8 steps, CFG 2.9) | tắt | tắt |

12 ảnh. Cần edit LoRA đã tải; chưa có thì bỏ qua bộ Edit và ghi vào report.

### Kiểm tra trong report
- **Chạy:** số lượt thành công / lỗi, thời gian trung bình mỗi cấu hình.
- **Prompt cuối** (mọi lượt): bắt đầu bằng MainTrigger; không còn `{char}`, `<think>`, `..`; khi `nsfw` tắt không còn chữ trong danh sách S1 và có câu che hông; khi `random_swap` tắt không có token `*_brief`.
- **Ảnh** (nhìn contact sheet): giữ identity Ivan_Ryo; bám prompt; turbo so với full; refine có làm tốt hơn không; I2I denoise 0.6 so với 0.75; `llm_see_image` có thêm gì; Edit chỉ đổi đúng phần được nói, phần còn lại giữ nguyên; turbo có dùng được với edit LoRA không.
- **Vấn đề phát hiện**: bảng như report Krea2 v4 (vấn đề, lượt, đề xuất).

## Rủi ro

- 12 GB VRAM: UNet 5.4 GB + text encoder 7.3 GB không vừa cùng lúc, ComfyUI sẽ offload; refine (LLM 9B) chậm. Ghi thời gian thật vào report.
- Turbo LoRA + edit LoRA chưa ai kiểm chứng; bộ Edit có cấu hình H (không turbo) làm mốc.
- `TextGenerateV2` với Qwen3.5 9B w4a8 chưa dùng cho SFW/NSFW trong repo này; cột 4f (từ chối/bình luận → prompt gốc) vẫn là lưới an toàn.
