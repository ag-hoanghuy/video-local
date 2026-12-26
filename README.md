# video-local

Làm lại video quảng cáo trên máy của bạn, không cần API key.

Luồng: **video mẫu → Codex xem hình, viết kịch bản, viết code cảnh 2D → FLUX, Qwen Image Edit vẽ ảnh → Wan làm clip → ghép lại**. Không có Codex thì Qwen trên máy làm thay.

## Cài (một lần)

Cần: Windows, card NVIDIA 12GB trở lên, RAM 32GB, ổ trống khoảng 50GB (nên dùng SSD).

Bấm đúp `setup.bat` rồi chờ. Lỗi mạng giữa chừng thì chạy lại, file tải dở sẽ được tải tiếp.

- `setup.bat full`: tải thêm Wan 14B (31GB, chuyển động đẹp hơn), Qwen 35B (23GB, để viết kịch bản, xem hình thì bật trong Cài đặt) và Qwen Image Edit (30GB, giữ đúng nhân vật, sản phẩm theo ảnh mẫu). Có rồi thì Studio tự dùng, đổi được trong Cài đặt.
- `setup.bat edit`: chỉ tải thêm Qwen Image Edit.

### Codex (nên có)

Dùng gói ChatGPT của bạn, không cần API key. Làm một lần trong PowerShell:

```
npm i -g @openai/codex
codex login
```

- Codex xem hình, viết kịch bản, chấm ảnh và viết code cho cảnh 2D. Người, sản phẩm và clip vẫn do AI trên máy làm.
- Cảnh nào cũng là 2D thì **dựng liền**: Codex viết một bộ code cho cả video, hình canh theo giọng. Có cảnh quay hoặc clip tải lên thì dựng từng cảnh rồi ghép. Bước Duyệt lời ghi rõ video đang theo cách nào.
- Ảnh bạn gửi được đặt nguyên vào video 2D. Ảnh người thì Qwen Image Edit làm thêm vài dáng theo ảnh đó; không chạy được thì dùng ảnh gốc. Ảnh PNG nền trong suốt đẹp nhất.
- **Cài đặt** trong Studio chọn được model và effort cho từng việc, hoặc đổi hẳn sang Qwen.
- Yêu cầu ghi "hoạt hình 2D" thì cảnh có người cũng dựng bằng code, không cần Wan.
- Hết lượt, mất mạng hay chưa đăng nhập thì Qwen làm tiếp, có báo ở cuối.
- Khung hình video mẫu, ảnh bạn tải lên, ảnh máy vẽ và nội dung được gửi tới OpenAI. Không muốn gửi thì chọn Qwen trong Cài đặt.
- Codex chỉ trả chữ về, không được sửa file hay chạy lệnh trên máy.

## Studio (dễ nhất)

Bấm đúp `start-studio.bat`, trình duyệt tự mở. Bấm **Tạo video mới**, rồi:

1. **Chuẩn bị:** thả video mẫu và ảnh sản phẩm vào, ghi muốn làm video về gì, bấm **Viết lời**. Máy xem video rồi viết lời luôn.
2. **Duyệt lời:** nghe từng câu hoặc cả bài, sửa thẳng vào ô, bấm **Viết câu khác** nếu chưa ưng. Đổi được giọng, ảnh và cách làm từng cảnh ở đây. Rồi bấm **Duyệt lời, làm video**.
3. **Xem và sửa:** bấm cảnh nào thì xem và sửa ngay cảnh đó: lời, chữ, ghi muốn đổi hình thế nào. Sửa xong hết rồi bấm **Cập nhật video**, cảnh không sửa giữ nguyên. Tải MP4 hoặc mở thư mục cho CapCut.

- **Ảnh nên có** (bước 1 và 2): ghi nội dung xong bấm **Gợi ý ảnh**, máy nói video cần ảnh nhân vật, bối cảnh hay sản phẩm nào, kèm prompt để chép sang công cụ tạo ảnh. Tạo xong bấm **Tải lên** ở đúng ô đó. Không có ảnh thì máy tự vẽ. Sản phẩm thật thì nên dùng ảnh chụp.
- **Đổi ảnh, giữ lời:** bấm **Đổi ảnh** ở bước 2 hoặc 3, thay ảnh, chọn ảnh mới là món nào (sản phẩm cũ, khác màu hoặc kiểu, người khác, logo). Máy chỉ làm lại cảnh có thứ đó.
- **Lời đọc** đi theo câu của video mẫu: mẫu nói một câu qua ba cảnh thì mình cũng một câu qua ba cảnh đó. Số cảnh và độ dài cảnh giữ nguyên. Báo thiếu thông tin thì viết thêm vào ô nội dung rồi viết lại lời.
- **Cần bạn tải lên:** cảnh mẫu có ảnh chụp màn hình, ảnh hoặc clip thật thì Studio liệt kê ra. Bấm **Tải lên**, hoặc **Không cần** để máy vẽ thay. Máy làm các cảnh khác trước, tải xong thì bấm **Tiếp tục**.
- Bấm vào cảnh để xem đúng đoạn đó trong video mẫu, so với bản mới, tải ảnh thật, hoặc đổi **Kiểu dựng** (các bước, dòng thời gian, số lớn, hỏi đáp, danh sách, sơ đồ, lệnh, so sánh...).
- **Cài đặt** (góc phải trên): bật **Tự làm đến khi ra video** thì ở bước 1 bấm **Làm video**, máy chạy một mạch tới khi ra video, không dừng cho duyệt lời. Cảnh nào làm mãi chưa đúng thì dùng tạm bản tốt nhất, cảnh cần ảnh thật mà bạn chưa gửi thì máy tự làm hình thay, đều báo ở cuối.
- Kịch bản sai (dài, ngắn, số lạ, chữ chung chung) thì máy tự sửa từng câu, từng cảnh, tối đa 5 lần mới báo đỏ.
- Thêm ảnh nhân vật, sản phẩm để giữ đúng mặt và đồ. File tên có chữ `logo` thì được đặt vào cảnh logo.
- Mỗi cảnh AI vẽ 3 ảnh (đổi được trong Cài đặt) rồi tự chọn ảnh tốt nhất. Studio tự xem lại từng ảnh, từng clip. Sai yêu cầu thì tự làm lại, vẫn sai thì báo đỏ kèm lý do: bấm **Vẫn dùng**, hoặc bấm vào cảnh, ghi muốn đổi gì rồi **Cập nhật video**.
- Bán sản phẩm thật thì nên **Thêm ảnh** của nó, máy tự vẽ dễ sai hình dáng. Ảnh này cũng hiện trên bảng chữ và cảnh kết.
- **Giọng đọc:** 25 giọng VieNeu, gõ để tìm, bấm **Nghe thử**. Chọn **Tắt lời** nếu không cần.
- Nhiều dự án thì xếp hàng chạy lần lượt. Nhân bản để thử hướng khác mà không mất bản cũ.
- Video mẫu dài vẫn gửi nguyên, Studio tự chia đợt rồi ghép lại. Video 5 phút phải chờ lâu, nên để máy chạy qua đêm.
- Bấm Ctrl+C ở cửa sổ đen để tắt. Tắt giữa chừng thì mở lại, chọn dự án, bấm **Tiếp tục**.
- Mỗi dự án nằm ở `out\studio\<mã>`. Lỗi thì xem `nhat_ky.txt` trong đó.
- So FLUX với Qwen Image Edit trên cùng một cảnh: `capsule-cinema\.venv\Scripts\python.exe tools\so_sanh_ve.py <mã> <số cảnh>`.
- **Nhạc nền** (bước Xem và sửa): chọn trong 20 bài có sẵn hoặc thêm nhạc của bạn, bấm **Cả video** để nghe thử, ưng thì bấm **Cập nhật video**. Nhạc tự nhỏ khi có lời, các cảnh giữ nguyên. Máy gợi ý 3 bài hợp nội dung, chế độ tự động dùng luôn bài đầu. Chưa có nhạc thì bấm nút tải ngay cạnh đó (130MB). Nhạc có sẵn của Kevin MacLeod (CC BY 4.0): khi đăng bấm **Chép nguồn nhạc** rồi dán vào phần mô tả.
- Giao diện nằm ở `studio/giao_dien` (React, Ant Design), bản đóng gói sẵn ở `studio/web` nên chỉ cần kéo code về. Sửa giao diện thì chạy `npm install` rồi `npm run build` trong thư mục đó.
- Chưa có: khớp miệng, bắt chước động tác, quay web, 3D.

Muốn tự gõ từng lệnh thì xem tiếp bên dưới.

## Dùng bằng lệnh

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

## Video mẫu nói tiếng Việt

Thêm `--asr-lang vi` vào lệnh phân tích để lấy được lời gốc (không thêm thì ra chữ sai):

```
rea-video decompose video_mau.mp4 -o out\video1 --vlm --asr-lang vi
```

Lần đầu tự tải model nghe (Whisper turbo) khoảng 560MB, chạy bằng CPU. Máy vẫn nghe nhầm vài từ, nên đọc lại lời gốc trước khi dùng.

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

## Video chữ + đồ họa (không cần Wan)

Video mẫu chỉ có chữ, thẻ, biểu tượng (kiểu hướng dẫn, mẹo, danh sách) thì dựng lại bằng code với HyperFrames, nhanh và chữ không bị méo. Cần Node.js 22.19 trở lên (setup tự cài phần còn lại).

```
rea-video decompose video_mau.mp4 -o out\video2
python tools\dung_code.py out\video2 --chu-de "Làm cá kho làng Vũ Đại 3 bước"
```

Rồi mở Claude Code hoặc Codex ở thư mục này, gõ: `Đọc out\video2\code\DE_BAI.md và làm theo.` AI sẽ viết lời đọc vào `loi_thoai.txt`, dựng các cảnh và render. Xong thì lồng giọng:

```
python tools\make_voice.py out\video2 --engine vieneu --giong nam
```

- Thêm `--tat-ca` nếu muốn dựng cả video bằng code (khi rea-video không nhận ra là video chữ).
- Video có cả cảnh người thật: các cảnh chữ dựng bằng code, cảnh người đi Wan, rồi `rea-video assemble` tự ghép.
- Render cần mạng (tải GSAP và font). Video 1 phút render khoảng 1 phút.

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

- Nhạc nền mới có trong Studio, dùng bằng lệnh thì chưa.
- Không đưa `.env`, `ComfyUI/`, `output/` lên git.
- Nguồn và giấy phép: `NOTICE.md`.
