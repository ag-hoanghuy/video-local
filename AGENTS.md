# video-local: guide for coding agents (Codex, Claude Code, ...)

Everything runs on this PC: Ollama (Qwen3-VL 8B) for reading videos, ComfyUI for images and video.
Use only the local engines unless the user asks for a paid one. The user writes Vietnamese: answer in simple Vietnamese.

- Engines:
  - `local-flux2-klein` for images: text-to-image, or editing with up to 4 reference images.
  - `local-wan-2.2` for video: text or first frame, up to 5 s, 720p.
  - `local-wan-2.2-14b` for video, optional: first frame or first + last frame, up to 5 s, 480p. Only present if `setup.bat full` was run.
  - `LocalQwenImageEditTool` (Qwen-Image-Edit-2511, 4 steps) for images that must match 1-3 reference images. Optional: `setup.bat edit`.
- ComfyUI must be running. Check it with `python tools\check_comfyui.py`. If it is not running, ask the user to run `start-comfyui.bat`.

## Shell setup

`open-terminal.bat` sets this up for a person. In your own shell (PowerShell), run this first, from the repo root:

```
$env:PATH = "$PWD\capsule-cinema\.venv\Scripts;$PWD\rea-video\.venv\Scripts;$env:PATH"; $env:PYTHONUTF8 = "1"
```

Then `python` is capsule-cinema's Python and `rea-video` is on PATH (the remake commands need both).

The commands reach local services: ComfyUI at http://127.0.0.1:8188 and Ollama at http://localhost:11434.
`tools\make_voice.py` also needs the internet (Edge TTS). If your sandbox blocks network access, these commands fail
with connection errors: ask the user to allow network access, or to run the command themselves.

## Remake flow

Run these commands in order. Show the user the result of each step before the slow ones (3 and 4).

1. `rea-video decompose <video> -o out\<name> --vlm`
   - Add `--asr-lang vi` when the original is spoken in Vietnamese: the default recognizer does not know Vietnamese and
     writes nonsense in other languages. First use downloads Whisper turbo (about 560 MB, runs on the CPU). It still
     mishears some words: check the lines with the user.
   - Read `out\<name>\report.md` (or `rea-video summary out\<name>`) to see the shots, people and products.
2. `rea-video plan out\<name> --model local-wan-2.2 --generate all`
   - To change the content (new person, product, story): edit `out\<name>\remake\intent.yaml` first:
     `swaps:` items with `from` (what is in the original), `to` (in English) and `image` (a reference file), and `notes:`
     for the whole story. Keep the lines already there. Then run plan again with `--rewrite-prompts`.
   - Write or fix the final prompts in `out\<name>\remake\prompts.json` (`{"G1": "..."}`). Wan prompts are in English.
     The remake keeps the original's shots, timing and camera: check that every prompt fits the new story.
3. `python tools\make_first_frames.py out\<name> --ref <character.png> --ref <product.png> --skip-source --overwrite`
   - This writes `remake\redrawn\shotNNN.png`. Look at every frame and show them to the user before going on.
   - Without `--ref`, every shot gets a different face. If the user has no reference images, draw them first
     (see "One image" below), let the user pick, then use them as `--ref` and as `image:` in intent.yaml.
4. `rea-video remake-plan out\<name>\breakdown.json`, then `rea-video remake-run out\<name>\remake\jobs.json`
   - About 2 to 4 minutes per clip on a 16 GB card: run it in the background or with a long timeout.
5. `rea-video assemble out\<name>\breakdown.json out\<name>\remake\results.json -o out\<name>\final`
   - `final\remake.mp4` has no sound: the original voice and music are never copied.
6. Voice-over (Vietnamese): Edge TTS (default, needs internet) or VieNeu (`--engine vieneu`, local CPU, 25 voices):
   - `python tools\make_voice.py out\<name>` writes `remake\loi_thoai.txt` (one `start-end | line` per spoken line, original words as `# gốc:` comments).
   - Write the user's new lines there (short enough for each slot), then `python tools\make_voice.py out\<name> --giong nu` (or `nam`).
   - VieNeu: `python tools\make_voice.py out\<name> --engine vieneu --giong "Hải Đăng"` (a voice name, or `nu` / `nam`).
     List the voices with `vieneu\.venv\Scripts\python.exe tools\vieneu_say.py --list`. Never clone a real person's voice without their consent.
   - Output: `final\remake_co_tieng.mp4`. Read the warnings: a line longer than its slot pushes the next ones back.
   - No background music here; only Studio adds it.

## Studio (local web app)

`start-studio.bat` runs `python -m studio.server` in capsule-cinema's venv on 127.0.0.1:8190 only. It wraps the same
engines; the commands above keep working without it.

- `studio/quy_tac.yaml`: rea-video label -> tools in order of preference. The table picks the default tool; a scene keeps the
  sample's type (picture or text) and only the user can change it (on the page, or by
  asking for an all-text video).
- `studio/cong_cu/<id>.yaml` + `.py`: one tool each. No `code:` line means "not connected yet" (greyed out on the page).
  To add one: write both files (`lam(canh, nc)`, optional `chuan_bi(canh, nc, so)` drawing `so` first frames) and list the id in `quy_tac.yaml`.
- `studio/cau_doc.py`: narration follows the sample's sentences: one new sentence runs over the same scenes as the sample's (`da["cau"]`; no speech in the sample: scenes are
  grouped to about 3 s). Scene count and durations never change. `c["loi"]` is only the part being read during that scene; change speech through `cau_doc.dat`. Old projects: one sentence per scene.
- `studio/ke_hoach.py`: brief (`chot`, editable on the page) -> shared look (`chung`) -> outline -> narration (`viet_bai`: write, `loi_loi` checks, `soat` reads the whole
  script for repeats and broken sentences, a VieNeu trial reading shortens what does not fit) -> pictures and titles per scene (`viet`).
  More than 10 scenes: one more call splits the story into batches, then one outline call per batch. The
  writers never see the sample's words, so they cannot copy them. A failed sentence (`sua_loi`) or scene (`loi_canh`, `sua_canh`) is rewritten
  on its own, up to 5 times, keeping the best version.
- `studio/doan.py`: a request with ordered items ("7 level", "Bước 1: ... Bước 2: ...") is split by code into opening, items and ending; Qwen writes one
  section at a time and sees only that section's request. Framing from the sample is a fixed word list (`khung_canh`), so its objects and text cannot leak.
- `studio/kiem_hinh.py`: Qwen3-VL looks at every image and clip and compares it with the brief. Each scene gets 3 first frames and Qwen keeps
  the best (`dieu_phoi.chon_anh`). Failed ones are redone; still wrong
  means the job stops with the reason (`chua_dat`) and the user picks "Vẫn dùng" or several scenes to redo in one run (`chi_lam`). Real-model check list: `tests/YEU_CAU_THU.md`.
- `studio/canh_chu.py` + `cong_cu/code.py`: text scenes. Qwen cannot draw usable SVG, so it only picks 1-2 pictures (avoiding earlier ones; the main character at most every third); FLUX draws each on a flat green or
  magenta background; code cuts them out, picks one of 4 layouts and animates with GSAP. All pictures are chosen, then drawn, before any clip
  (`code.chuan_bi_hinh`), then Qwen 8B checks each one (`kiem_hinh.cham_ve`: arms, stray text, missing objects) and bad ones are redrawn twice. A scene
  over 8 s is cut into beats along its narration (`tach_nhip`), each with its own picture and title. No picture after 3 tries: text-only template (`du_phong`) and a note. "nền ..., chữ ..." in the request sets the colours.
- `studio/that.py`: real screenshots, photos and clips. `tim` asks Qwen 8B which sample scenes contain real media (`can_tai`); the user uploads to `canh/NN/that/`, shown unmodified. Scenes still
  missing media are left for last and the job ends in state `cho_tai`, which is not an error (`dieu_phoi.tao`).
- `studio/bo_trang.py` splits a text scene into pages: real media, a ready-made template, or drawn pictures. `studio/mau_dung/<id>.py`: 10 templates (`TEN`, `KHI`, `MUC`, `IT`/`NHIEU`, `ANH`, `KIEU`);
  a new file listed in `THU_TU` is a new template. `studio/chon_mau.py`: Qwen picks one and fills it, code rejects invented words and numbers. "chưa có mẫu cho" in `nhat_ky.txt` shows what is missing.
- `studio/khung_kenh.py`: the channel frame and word-by-word captions, a transparent HyperFrames layer put over each clip in `ghep`. Word times are estimated from text length, not from the audio.
- `studio/nhac.py` + `nhac.yaml`: background music. Files live in `nhac/` (not in git; `python -m studio.nhac` downloads them, the user's own go to `nhac/cua_toi/`). `goi_y` (Qwen, at the end of `lap`) suggests 3 tracks,
  `doan` is the keyword fallback. `da["nhac"]` = {bai, to, may}; missing = nobody chose, `bai: ""` = no music. `ghep` levels each track against the voice (LUFS) and lowers it while a sentence is read. `nghe_thu` renders a throwaway preview (`xuat/nghe_thu/`) with the same `ghep`; exports with music keep the voice alone in `ban_NN.loi.m4a` so tracks never stack. The tracks are CC BY 4.0: keep the credit line.
- `studio/may.py`: `viet_qwen` writes with `qwen3.6:35b-a3b` (setting `qwen_viet`, env `STUDIO_QWEN_VIET`); `xem_qwen` looks at pictures with the 8B, or the 35B when setting `qwen_xem` (env `STUDIO_QWEN_XEM`) says so; rea-video's analysis follows the same setting. Ask about pictures
  only through `xem_qwen`. If the 35B cannot run, or answers badly three times in a row, the 8B takes over and the page says so. `tu_lo=True` raises `QwenHong` to the caller instead: `viet_loi` numbers sentences 1, 2, 3, keeps the ones it got and asks again only for the missing ones.
- Narration order in `ke_hoach.lap`: outline per scene, `chia_y` (one idea per sentence for the whole script), `viet_bai` (write, `soat` and fix, read aloud and shorten), then `khop_y` and on-screen text. `viet_lai_cau` redoes one sentence plus its on-screen text. The 35B is larger than a 16 GB card, so part of it runs from RAM.
- `studio/cong_cu/wan.py`: clips use Wan 14B when ComfyUI lists its files (`co_14b`), else 5B; setting `wan`. Pictures with references use Qwen Edit when its files are there (`co_qwen_edit`, setting `ve`), FLUX otherwise or after an error. On the RTX 4070 Ti Super a 5 s clip took
  about 94 s with 14B (480x832, 4 steps) and 305 s with 5B (704x1280).
- `studio/cai_dat.py`: settings for all projects (`out/studio/cai_dat.json`), read at the start of each step. `tu_dong` runs analysis -> plan, stops once
  for the user to approve the narration, then makes the video; scenes that never pass use the best version (`tu_nhan`) and are listed at the end.
- Step 3 edits (`PATCH /canh/N/sua`) are only recorded (`cho_lam`, `sua`, `muon`); `ap_sua` applies them when the user exports, so the old version stays playable. `chua_xuat` says the video is behind the edits.
- `studio/dieu_phoi.py`: one job at a time; frees Qwen before ComfyUI and back; every step is on disk, so it resumes.
  Reading the sample asks Qwen one shot at a time through Ollama's native API (`REA_VLM_OLLAMA_CTX`): `/v1` gives a 16 GB card only 4096 tokens.
  Use `qwen3-vl:8b-instruct`: the plain `8b` tag is the thinking build, ignores `think: false` and can leave the answer empty.
- `studio/mau_canh/`: the 5 HyperFrames scene templates. Cards show the product picture when there is one (`code.anh_san_pham`). Projects live in `out/studio/<id>/`.
- Tests: `capsule-cinema\.venv\Scripts\python.exe -m pytest tests/test_studio.py tests/test_cau_doc.py tests/test_canh_chu.py tests/test_that_mau.py` (fake Qwen and ComfyUI, no GPU).

## Text-and-graphics shots in code (HyperFrames)

For videos made of text, cards, icons and charts (shots labeled `code_render` in `breakdown.json`), do not use Wan:

1. `rea-video decompose <video> -o out\<name>` (no `--vlm` needed for these).
2. `python tools\dung_code.py out\<name> --chu-de "<new topic>"` (add `--tat-ca` to build every shot in code).
   It creates the HyperFrames project `out\<name>\code\hyperframes\` and the brief `out\<name>\code\DE_BAI.md`.
3. Read `DE_BAI.md` and follow it: write the new lines, build the scenes, check with snapshots, render.
   Always run HyperFrames through `tools\dung_code.py` (`--kiem-tra`, `--hf <command>`, `--render`): it turns telemetry off
   and refuses paid or account commands (reverse, cloud, auth, tts, publish, ...).
4. All shots in code: `--render` also writes `final\remake.mp4`; then voice it with `tools\make_voice.py`.
   Mixed with Wan shots: run the Wan steps, then `rea-video assemble` uses `code\remake.mp4` for the code shots.

Never put the original's frames, audio, creator name, logo or brand into the HTML.

## One image

Output paths are relative to capsule-cinema and must be under `capsule-cinema/output`:

```
python capsule-cinema\scripts\run_tool.py --tool LocalFlux2ImageGeneratorTool --params "{\"prompt\": \"...\", \"output_path\": \"output/x.png\"}"
```

Add `\"reference_image_paths\": [\"...\"]` (up to 4) to edit from references. Each run gives a different picture.

## Rules

- Do not reuse the original video's people, images or audio.
  - Keep `--skip-source`, and redraw people from the user's own references.
- Do not replace a moving shot with a zoom or pan over a still image.
- Never write API keys into files, chat or reports. Never open `.env` files to read their values.
- Do not commit `out/`, `output/`, `ComfyUI/`, `.venv/` or `.env` files.
- Tests (no GPU needed): `capsule-cinema\.venv\Scripts\python.exe -m pytest tests`
