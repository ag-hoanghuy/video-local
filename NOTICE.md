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
- `rea-video/rea_video/speech.py` (kèm `util.py`, `cli.py`, `cli_en.py`, `memory.py`): thêm `--asr-lang vi` (nghe tiếng Việt bằng Whisper turbo), sửa cách đếm từ có dấu tiếng Việt.
- `rea-video/rea_video/vlm.py`, `pipeline.py`, `util.py`: hỏi Qwen qua API riêng của Ollama để đặt được bộ nhớ, hỏi lại cảnh bị sót, ghi thêm tên bước.
- `rea-video/rea_video/remake.py` và `capsule-cinema/lib/src/remake_assembly.py`: bước ghép không chép tiếng của video gốc vào `remake.mp4` nữa (video ra không có tiếng). `compare.mp4` vẫn giữ tiếng gốc để so sánh.

## Thư viện giọng đọc

- `tools/make_voice.py` dùng `edge-tts` (LGPL-3.0 / MIT, đã có trong thư viện của capsule-cinema), gọi dịch vụ đọc chữ của Microsoft Edge qua mạng.
  - Đây không phải API chính thức có hợp đồng: Microsoft có thể đổi hoặc chặn bất cứ lúc nào. Dùng cho quảng cáo thương mại thì tự kiểm tra điều khoản.
- `tools/make_voice.py --engine vieneu` dùng VieNeu-TTS v3 Turbo (`pip install vieneu`, https://github.com/pnnbao97/VieNeu-TTS), Apache-2.0.
  - Cài vào môi trường riêng `vieneu\.venv`; model tải từ https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo khi đọc lần đầu.
  - Theo trang model: giọng có sẵn và âm thanh tạo ra được dùng cho nội dung thương mại; không nhái giọng người thật khi chưa được người đó đồng ý.

## Dựng cảnh bằng code

- `tools/dung_code.py` dùng HyperFrames `0.10.58` (https://github.com/heygen-com/hyperframes), Apache-2.0.
  - Cài bằng npm vào `hyperframes/node_modules` (không đưa lên git), phiên bản ghim trong `hyperframes/package.json` và `package-lock.json`.
  - Trình duyệt để render (chrome-headless-shell của Google) tải vào `%USERPROFILE%\.cache\hyperframes`.
  - Chỉ dùng phần mã nguồn mở chạy trên máy. Không dùng các phần trả phí của HeyGen (Studio, reverse-any-video, render trên cloud, avatar, giọng đọc). Thống kê sử dụng luôn tắt.
- Cảnh dựng bằng code nạp GSAP (https://gsap.com, giấy phép GSAP "Standard No Charge", dùng thương mại được) và font Google Fonts từ mạng khi render.

## Giao diện Studio

- `studio/web/assets` là bản đóng gói từ `studio/giao_dien`, có kèm:
  - React `19.3.1` (https://react.dev), MIT.
  - Ant Design `6.7.5` và `@ant-design/icons` `6.3.4` (https://ant.design), MIT.
  - Font Be Vietnam Pro (https://github.com/bettergui/BeVietnamPro, lấy qua `@fontsource/be-vietnam-pro`), SIL Open Font License 1.1.

## Tải về khi chạy setup (không nằm trong repo)

- Nhạc nền (20 bài trong `studio/nhac.yaml`): Kevin MacLeod, https://incompetech.com, CC BY 4.0. Dùng thương mại được, khi đăng video phải ghi nguồn; Studio có sẵn dòng để sao chép.
- ComfyUI `v0.49.0`, https://github.com/Comfy-Org/ComfyUI, GPL-3.0.
  - Repo này không sửa và không kèm theo ComfyUI, chỉ gọi nó qua HTTP.
- Model đọc video: Qwen3-VL 8B qua Ollama (`qwen3-vl:8b-instruct`), Apache-2.0.
- Model nghe tiếng Việt: OpenAI Whisper large-v3-turbo, MIT, bản onnx của sherpa-onnx (https://github.com/k2-fsa/sherpa-onnx, Apache-2.0).
  - Chỉ tải khi dùng `--asr-lang vi` lần đầu, vào `%USERPROFILE%\.cache\rea-video\models`.
- FLUX.2 klein 4B, Apache-2.0: https://huggingface.co/Comfy-Org/Flux-2-Klein-4B
  - Tải về ba file: model, text encoder Qwen3 4B, VAE.
- Wan 2.2 TI2V-5B và I2V-14B, Apache-2.0: https://huggingface.co/Comfy-Org/Wan-2.2
  - 14B đi kèm LoRA LightX2V 4 bước, cùng nằm trong repo trên.
- Phần mềm cài qua winget, mỗi cái theo giấy phép riêng: Git, Python 3.12, FFmpeg (bản Gyan), Ollama.

Workflow trong `workflows.py` được dựng lại theo template chính thức của ComfyUI (gói `comfyui-workflow-templates`).
