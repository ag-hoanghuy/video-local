# video-local: guide for coding agents

Everything runs on this PC: Ollama (Qwen3-VL 8B) for reading videos, ComfyUI for images and video.
Use only the local engines unless the user asks for a paid one.

- Engines:
  - `local-flux2-klein` for images: text-to-image, or editing with up to 4 reference images.
  - `local-wan-2.2` for video: text or first frame, up to 5 s, 720p.
  - `local-wan-2.2-14b` for video, optional: first frame or first + last frame, up to 5 s, 480p. Only present if `setup.bat full` was run.
- ComfyUI must be running. Check it with `python tools\check_comfyui.py`. If it is not running, ask the user to run `start-comfyui.bat`.
- Open a terminal with `open-terminal.bat`. It puts `rea-video` and capsule-cinema's `python` on PATH.

## Remake flow

Run these commands in order:

1. `rea-video decompose <video> -o out\<name> --vlm`
2. `rea-video plan out\<name> --model local-wan-2.2 --generate all`
   - Write the final prompts into `out\<name>\remake\prompts.json`. Wan prompts are in English.
3. `python tools\make_first_frames.py out\<name> --ref <character.png> --ref <product.png> --skip-source`
   - This writes `remake\redrawn\shotNNN.png`.
   - Look at every frame before going on.
4. `rea-video remake-plan out\<name>\breakdown.json`, then `rea-video remake-run out\<name>\remake\jobs.json`
5. `rea-video assemble out\<name>\breakdown.json out\<name>\remake\results.json -o out\<name>\final`
   - `final\remake.mp4` has no sound: the original voice and music are never copied.
6. Voice-over (Vietnamese, Edge TTS, needs internet):
   - `python tools\make_voice.py out\<name>` writes `remake\loi_thoai.txt` (one `start-end | line` per spoken line, original words as `# gốc:` comments).
   - Write the user's new lines there (short enough for each slot), then `python tools\make_voice.py out\<name> --giong nu` (or `nam`).
   - Output: `final\remake_co_tieng.mp4`. Read the warnings: a line longer than its slot pushes the next ones back.
   - No background music yet.

One image or clip on its own (output paths are relative to capsule-cinema and must be under capsule-cinema/output):

```
python capsule-cinema\scripts\run_tool.py --tool LocalFlux2ImageGeneratorTool --params "{\"prompt\": \"...\", \"output_path\": \"output/x.png\", \"reference_image_paths\": [\"...\"]}"
```

## Rules

- Do not reuse the original video's people, images or audio.
  - Keep `--skip-source`, and redraw people from the user's own references.
- Do not replace a moving shot with a zoom or pan over a still image.
- Never write API keys into files, chat or reports. Never open `.env` files to read their values.
