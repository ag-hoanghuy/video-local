# video-local

Làm lại video quảng cáo **chạy hết trên máy công ty**. Không cần API key, không mất tiền mỗi lần tạo.

| Việc | Dùng gì | Chạy ở đâu |
|---|---|---|
| Xem video mẫu, viết prompt | rea-video + Qwen3-VL 8B | Ollama trên máy |
| Tạo ảnh (nhân vật, khung đầu) | FLUX.2 klein 4B | ComfyUI trên máy |
| Tạo video từ ảnh | Wan 2.2 5B (thêm 14B nếu muốn đẹp hơn) | ComfyUI trên máy |
| Ghép clip, giọng, nhạc | capsule-cinema + FFmpeg | trên máy |

**Không cần Docker, database hay R2.** Mọi file nằm trong thư mục này.

## Máy cần có

- Windows 10/11, card NVIDIA **12 GB trở lên** (16 GB tốt hơn), RAM 32 GB.
- Ổ đĩa trống khoảng **50 GB** (bản `full` khoảng 85 GB).
- Mạng để tải lần đầu (khoảng 40 GB).

## Cài (chỉ làm một lần)

1. Tải repo này về máy (git clone hoặc tải zip rồi giải nén).
2. **Bấm đúp `setup.bat`**, nhấn Enter, rồi chờ. Nó tự làm hết:
   - cài Git, Python 3.12, FFmpeg, Ollama nếu máy chưa có;
   - tải ComfyUI và các model;
   - ghi cấu hình rồi tự kiểm tra.
3. Lỗi mạng giữa chừng thì cứ chạy lại `setup.bat`: file nào tải dở sẽ được tải tiếp.

Cách chạy khác:
- `setup.bat full`: tải thêm Wan 2.2 14B (video đẹp hơn, nặng hơn khoảng 31 GB).
- `setup.bat nomodels`: chỉ cài phần mềm, không tải model.

## Dùng hằng ngày

1. Bấm `start-comfyui.bat` và **để cửa sổ đó chạy** trong lúc làm.
2. Bấm `open-terminal.bat`. Cửa sổ lệnh mở ra đã có sẵn `rea-video` và `python`.
3. Thử nhanh xem máy chạy được chưa (tạo 1 ảnh và 1 clip 2 giây):

```
python tools\check_comfyui.py --run
```

## Làm lại một video (5 bước)

```
rea-video decompose video_mau.mp4 -o out\video1 --vlm
rea-video plan out\video1 --model local-wan-2.2 --generate all
python tools\make_first_frames.py out\video1 --ref nhanvat.png --ref sanpham.png --skip-source
rea-video remake-plan out\video1\breakdown.json
rea-video remake-run out\video1\remake\jobs.json
rea-video assemble out\video1\breakdown.json out\video1\remake\results.json -o out\video1\final
```

1. **decompose**: Qwen3-VL xem video mẫu, chia cảnh và viết prompt.
2. **plan**: lên kế hoạch làm lại bằng Wan 2.2 chạy trên máy.
3. **make_first_frames**: FLUX.2 vẽ ảnh đầu cho từng cảnh.
   - `--ref` là ảnh nhân vật hoặc sản phẩm của mình, giúp giữ đúng mặt và đồ.
   - `--skip-source` để không lấy hình nào từ video gốc.
4. **remake-plan, remake-run**: Wan 2.2 biến từng ảnh thành clip (tối đa 5 giây mỗi clip, chưa có tiếng).
5. **assemble**: ghép lại thành video hoàn chỉnh.

Muốn video đẹp hơn (phải cài bằng `setup.bat full` trước) thì đổi model ở bước 2:

```
rea-video plan out\video1 --model local-wan-2.2-14b --generate all
```

Có thể không gõ lệnh: mở Claude Code hoặc Codex trong thư mục này rồi nhờ nó làm. Hướng dẫn cho AI nằm trong `CLAUDE.md`.

## Mỗi file để làm gì

- `setup.bat`, `setup.ps1`: cài đặt.
- `start-comfyui.bat`: bật ComfyUI.
- `open-terminal.bat`: mở cửa sổ lệnh có sẵn môi trường.
- `config/models.json`: danh sách model, có kích thước và mã sha256 để kiểm tra file tải về.
- `tools/check_comfyui.py`: kiểm tra ComfyUI và các workflow.
- `tools/make_first_frames.py`: vẽ ảnh đầu cho các cảnh.
- `capsule-cinema/lib/custom_tools/comfyui_local/`: phần nối capsule-cinema với ComfyUI (ảnh, video, workflow).
- `capsule-cinema/local-channels/`: đăng ký các engine local.
- `rea-video/rea_video/capabilities/models/local-comfyui.yaml`: khai báo model local cho rea-video.
- `tests/`: test với ComfyUI giả, không cần card. Chạy bằng lệnh:

```
capsule-cinema\.venv\Scripts\python.exe -m pytest tests
```

## Lưu ý

- **Không** push các thư mục `ComfyUI/`, `.venv/`, `.env`, `output/`. Chúng đã nằm trong `.gitignore`.
- Các file `.env` do setup tạo chỉ chứa địa chỉ máy local, không có key. Muốn dùng thêm engine trả phí (Seedance, Kling...) thì tự thêm key của mình vào `capsule-cinema/.env`. Đừng đưa key lên git.
- Wan 2.2 chưa tạo tiếng. Giọng đọc và nhạc được thêm ở bước ghép.
- Tốc độ và chất lượng thật chỉ biết khi chạy trên máy công ty. Repo này mới được kiểm tra trên máy không có card mạnh: workflow chạy được trên ComfyUI thật ở chế độ CPU, còn cả luồng làm lại video thì chạy với ComfyUI giả.
- Nguồn gốc và giấy phép của từng phần: xem `NOTICE.md`.
