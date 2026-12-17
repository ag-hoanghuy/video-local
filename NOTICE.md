# Nguồn gốc và giấy phép

## Mã nguồn đi kèm (đã sửa một ít)

| Thư mục | Nguồn | Commit | Giấy phép |
|---|---|---|---|
| `rea-video/` | https://github.com/JuneYaooo/rea-video | 762fc6c62fdb504b6ae1a8956759c1f864d64120 | Apache-2.0 (xem `rea-video/LICENSE`) |
| `capsule-cinema/` | https://github.com/JuneYaooo/capsule-cinema | 26e4bf722bc0c1251916b05f3a9d0cf7dcc61532 | Apache-2.0 (xem `capsule-cinema/LICENSE`) |

Những chỗ video-local đã thay đổi (theo Apache-2.0 mục 4b):

- `capsule-cinema/lib/custom_tools/comfyui_local/` (mới): client ComfyUI, workflow FLUX.2 klein và Wan 2.2, tool ảnh và tool video.
- `capsule-cinema/local-channels/` (mới): đăng ký engine `local-flux2-klein`, `local-wan-2.2`, `local-wan-2.2-14b`.
- `capsule-cinema/.gitignore`: bỏ dòng `local-channels/` để thư mục overlay được đưa lên git.
- `capsule-cinema/lib/custom_tools/image_generation/reference_image_tool.py`: engine mặc định lấy từ `CAPSULE_CINEMA_DEFAULT_IMAGE_ENGINE`, không còn gắn cứng Seedream. Đã thêm `local-flux2-klein` vào nhóm prompt tiếng Anh.
- `rea-video/rea_video/capabilities/models/local-comfyui.yaml` (mới): khai báo model `local-wan-2.2` và `local-wan-2.2-14b`.

## Tải về khi chạy setup (không nằm trong repo)

- ComfyUI `v0.49.0`, https://github.com/Comfy-Org/ComfyUI, GPL-3.0.
  - Repo này không sửa và không kèm theo ComfyUI, chỉ gọi nó qua HTTP.
- Model đọc video: Qwen3-VL 8B qua Ollama (`qwen3-vl:8b`), Apache-2.0.
- FLUX.2 klein 4B, Apache-2.0: https://huggingface.co/Comfy-Org/Flux-2-Klein-4B
  - Tải về ba file: model, text encoder Qwen3 4B, VAE.
- Wan 2.2 TI2V-5B và I2V-14B, Apache-2.0: https://huggingface.co/Comfy-Org/Wan-2.2
  - 14B đi kèm LoRA LightX2V 4 bước, cùng nằm trong repo trên.
- Phần mềm cài qua winget, mỗi cái theo giấy phép riêng: Git, Python 3.12, FFmpeg (bản Gyan), Ollama.

Workflow trong `workflows.py` được dựng lại theo template chính thức của ComfyUI (gói `comfyui-workflow-templates`).
