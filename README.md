# video-local

Làm lại video quảng cáo chạy hết trên máy, không cần API key.

Luồng: **video mẫu → Qwen viết kịch bản → FLUX vẽ ảnh → Wan làm clip → ghép lại**.

## Cài (một lần)

Cần: Windows, card NVIDIA 12GB trở lên, RAM 32GB, ổ trống khoảng 50GB (nên dùng SSD).

Bấm đúp `setup.bat` rồi chờ. Lỗi mạng giữa chừng thì chạy lại, file tải dở sẽ được tải tiếp.

- `setup.bat full`: tải thêm Wan 14B, chuyển động đẹp hơn, nặng thêm khoảng 31GB.

## Dùng

1. Bấm `start-comfyui.bat`, để cửa sổ đó chạy.
2. Bấm `open-terminal.bat` rồi gõ lệnh trong đó.

Thử máy (tạo 1 ảnh và 1 clip):

```
python tools\check_comfyui.py --run
```

Làm lại một video:

```
rea-video decompose video_mau.mp4 -o out\video1 --vlm
rea-video plan out\video1 --model local-wan-2.2 --generate all
python tools\make_first_frames.py out\video1 --ref nhanvat.png --ref sanpham.png --skip-source
rea-video remake-plan out\video1\breakdown.json
rea-video remake-run out\video1\remake\jobs.json
rea-video assemble out\video1\breakdown.json out\video1\remake\results.json -o out\video1\final
```

Video xong nằm ở `out\video1\final\remake.mp4`, **chưa có tiếng** (không lấy tiếng của video gốc).

## Thêm giọng đọc

Có hai loại giọng tiếng Việt, đều miễn phí:

- **Edge** (mặc định): giọng nữ HoaiMy và nam NamMinh. Cần mạng.
- **VieNeu**: 25 giọng, chạy ngay trên máy, không cần mạng. Lần đầu tự tải model khoảng 0.5GB.

```
python tools\make_voice.py out\video1
```

Lệnh này tạo `out\video1\remake\loi_thoai.txt`, mỗi dòng là thời điểm và chỗ để viết câu đọc. Câu gốc nằm ở dòng `# gốc:` để tham khảo. Viết câu mới, rồi chạy:

```
python tools\make_voice.py out\video1 --giong nu
```

Ra file `out\video1\final\remake_co_tieng.mp4`. Câu nào dài quá thì nó báo, sửa ngắn lại rồi chạy lại. Câu không đổi thì không phải đọc lại. Đổi sang giọng nam: `--giong nam`. Đọc nhanh hơn: `--toc-do +10%`.

Dùng VieNeu:

```
python tools\make_voice.py out\video1 --engine vieneu --giong "Hải Đăng"
```

`--giong nu` là Trúc Ly, `--giong nam` là Hải Đăng. Xem đủ 25 giọng: `vieneu\.venv\Scripts\python.exe tools\vieneu_say.py --list`

## Đổi nội dung

Sau bước `plan`, sửa `out\video1\remake\intent.yaml`:

```yaml
swaps:
  - from: cô gái trong video gốc
    to: người mẫu của mình
    image: D:/anh/nhanvat.png
notes: bối cảnh phòng khách, tông sáng
```

Chạy lại `plan` (thêm `--rewrite-prompts`), rồi chạy các bước sau. Bước `make_first_frames` thì thêm `--overwrite`.

Hoặc mở Claude Code hay Codex trong thư mục này rồi nói việc cần làm (hướng dẫn cho AI nằm trong `AGENTS.md`).

## Lưu ý

- Chưa có nhạc nền.
- Không đưa `.env`, `ComfyUI/`, `output/` lên git.
- Nguồn và giấy phép: `NOTICE.md`.
