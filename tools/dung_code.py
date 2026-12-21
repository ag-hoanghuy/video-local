"""Rebuild the text-and-graphics shots of a video in code with HyperFrames (HTML rendered to MP4).

rea-video marks shots made of text, cards, icons and charts as "code_render". A video model draws those badly
(garbled letters), so this rebuilds them as HTML instead: you, or a coding agent (Claude Code, Codex), write the
scenes from the analysis, and HyperFrames renders them on this PC for free.

  1. python tools/dung_code.py <package dir> [--chu-de "new topic"]
     creates <package>/code/hyperframes/ (an empty HyperFrames project of the right size, fps and length) and
     <package>/code/DE_BAI.md (the brief: shot table with frame numbers, which files to read, the new lines,
     the rules). Then tell the agent: "Đọc out\\video2\\code\\DE_BAI.md và làm theo."
  2. python tools/dung_code.py <package dir> --render
     renders <package>/code/remake.mp4, which `rea-video assemble` cuts in for the code shots. When every shot
     is a code shot it also writes <package>/final/remake.mp4, ready for tools/make_voice.py.

Other options:
  --tat-ca          build every shot in code, not only the ones marked code_render
  --lam-lai         start the project again (the old one is kept as code/hyperframes.cu)
  --kiem-tra        run HyperFrames' check on the project
  --hf ARGS...      run another HyperFrames command in the project, e.g. --hf snapshot --at 1.5,7
                    (paid / cloud / account commands are refused; telemetry is always off)

HyperFrames' own paid parts (Studio, reverse-any-video, cloud render, HeyGen avatars and voices) are never used.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

import make_voice  # noqa: E402  (loi_thoai.txt is shared with the voice step)

TODO_MARK = "CHUA_LAM"
SHORT_SIDE = 1080
FRAME_TOL = 1.5  # frames of length difference allowed between the render and the original
PRESETS = {(1080, 1920): "portrait", (1920, 1080): "landscape", (1080, 1080): "square"}
NO_TELEMETRY = {"HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1", "HYPERFRAMES_SKIP_SKILLS": "1"}
# account, cloud, paid, publishing and skill-install commands: never from here
BLOCKED = {"auth", "billing", "catch-up", "cloud", "cloudrun", "events", "feedback", "figma", "lambda", "media-use",
           "open", "publish", "reverse", "share", "skills", "templates", "tts", "update", "upgrade", "usage"}
GSAP_FALLBACK = "https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"


# ------------------------------------------------------------------ HyperFrames CLI
def hf_bin() -> Path:
    name = "hyperframes.cmd" if os.name == "nt" else "hyperframes"
    return ROOT / "hyperframes" / "node_modules" / ".bin" / name


def hf(args: list[str], cwd: Path, capture: bool = False) -> subprocess.CompletedProcess:
    exe = hf_bin()
    if not exe.is_file():
        raise RuntimeError("chưa cài HyperFrames (không thấy hyperframes\\node_modules). Chạy lại setup.bat.")
    env = {**os.environ, **NO_TELEMETRY}
    return subprocess.run([str(exe), *args], cwd=cwd, env=env, text=True, encoding="utf-8", errors="replace",
                          capture_output=capture)


# ------------------------------------------------------------------ numbers
def canvas(w: int, h: int) -> tuple[int, int]:
    """The original's aspect with the short side at 1080 (even sizes)."""
    if w <= h:
        return SHORT_SIDE, int(round(h * SHORT_SIDE / w / 2)) * 2
    return int(round(w * SHORT_SIDE / h / 2)) * 2, SHORT_SIDE


def fps_of(b: dict) -> float:
    f = float(b["source"].get("fps") or 0)
    return f if 0 < f <= 60 else 30.0


def fps_attr(f: float) -> str:
    for ntsc in (24000, 30000, 60000):
        if abs(f - ntsc / 1001) < 0.005:
            return f"{ntsc}/1001"
    return str(int(round(f))) if abs(f - round(f)) < 0.001 else f"{f:.3f}"


def fps_value(attr: str) -> float:
    if "/" in attr:
        n, d = attr.split("/", 1)
        return int(n) / int(d)
    return float(attr)


def at(frame: int, f: float) -> float:
    """Frame number to seconds, rounded down to 6 decimals, so a time never lands a frame late."""
    return math.floor(frame / f * 1e6) / 1e6


def total_frames(b: dict) -> int:
    f = fps_of(b)
    ends = [int(s["end_frame"]) for s in b["shots"] if s.get("end_frame") is not None]
    return max(ends) if ends else int(round(float(b["source"]["duration"]) * f))


def code_shots(b: dict, everything: bool) -> list[int]:
    return [int(s["index"]) for s in b["shots"] if everything or (s.get("base") or {}).get("label") == "code_render"]


def shown(p: Path) -> str:
    """A path as the agent should type it: relative to the repo when inside it."""
    try:
        return str(p.resolve().relative_to(ROOT))
    except ValueError:
        return str(p.resolve())


# ------------------------------------------------------------------ project
def scaffold(w: int, h: int, fps: str, dur: float, gsap_src: str) -> str:
    return f"""<!doctype html>
<html lang="vi">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={w}, height={h}" />
    <script src="{gsap_src}"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ margin: 0; width: {w}px; height: {h}px; overflow: hidden; background: #000; }}
    </style>
  </head>
  <body>
    <!-- {TODO_MARK}: khung trống do tools/dung_code.py tạo. Đọc ../DE_BAI.md, dựng các cảnh, rồi xóa dòng này. -->
    <div id="root" data-composition-id="main" data-start="0" data-duration="{dur}" data-fps="{fps}"
         data-width="{w}" data-height="{h}"></div>
    <script>
      const tl = gsap.timeline({{ paused: true }});
      window.__timelines["main"] = tl;
    </script>
  </body>
</html>
"""


def gsap_from(index_html: Path) -> str:
    if index_html.is_file():
        m = re.search(r'<script src="([^"]*gsap[^"]*)"', index_html.read_text(encoding="utf-8"))
        if m:
            return m.group(1)
    return GSAP_FALLBACK


def make_project(code_dir: Path, w: int, h: int, fps: str, dur: float) -> Path:
    proj = code_dir / "hyperframes"
    code_dir.mkdir(parents=True, exist_ok=True)
    args = ["init", proj.name, "--non-interactive", "--skip-skills", "--skip-transcribe"]
    if (w, h) in PRESETS:
        args += ["--resolution", PRESETS[(w, h)]]
    r = hf(args, code_dir, capture=True)
    if r.returncode != 0 or not proj.is_dir():
        raise RuntimeError("HyperFrames không tạo được project:\n" + (r.stdout or "") + (r.stderr or ""))
    index = proj / "index.html"
    index.write_text(scaffold(w, h, fps, dur, gsap_from(index)), encoding="utf-8")
    return proj


# ------------------------------------------------------------------ the brief
def new_lines(script: Path) -> tuple[list[str], bool]:
    """Non-comment lines of loi_thoai.txt, and whether they are still the placeholder."""
    rows = [ln.strip() for ln in script.read_text(encoding="utf-8-sig").splitlines() if ln.strip() and not ln.strip().startswith("#")]
    todo = not rows or any(make_voice.PLACEHOLDER.lower() in r.lower() for r in rows)
    return rows, todo


def brief(pkg: Path, b: dict, cfg: dict, chu_de: str | None) -> str:
    f = fps_of(b)
    w, h, fa, dur = cfg["width"], cfg["height"], cfg["fps"], cfg["duration"]
    code = set(cfg["code_shots"])
    script = pkg / "remake" / make_voice.SCRIPT_NAME
    rows, todo = new_lines(script)
    proj = pkg / "code" / "hyperframes"
    tool = f"python tools\\dung_code.py {shown(pkg)}"

    shot_rows = []
    for s in b["shots"]:
        i = int(s["index"])
        f0, f1 = int(s["start_frame"]), int(s["end_frame"])
        img = pkg / "shots" / f"shot_{i:03d}.jpg"
        note = pkg / "video" / "shots" / f"{i:02d}.md"
        shot_rows.append(f"| {i} | {f0} | {f1} | {at(f0, f):.6f} | {at(f1, f):.6f} | {(s.get('base') or {}).get('label', '?')} | "
                         f"{'CÓ' if i in code else 'không (để trống, nền đen)'} | {shown(img) if img.is_file() else '-'} | "
                         f"{shown(note) if note.is_file() else '-'} |")

    reads = [(pkg / "VIDEO.md", "tổng quan video gốc"),
             (pkg / "video" / "rhythm.md", "khung chính của từng cảnh: lúc nào cái gì đổi, theo số khung (@)"),
             (pkg / "video" / "timeline.md", "dòng thời gian"),
             (pkg / "video" / "content.md", "nội dung, chữ trên màn hình"),
             (pkg / "video" / "packaging.md", "phụ đề, chữ trang trí: vị trí, cỡ, màu"),
             (pkg / "packaging" / "timeline.json", "phụ đề và chữ trang trí, dạng máy đọc"),
             (pkg / "frames", "ảnh cỡ thật đầu / giữa / cuối từng đoạn (scene_XX_start|mid|end.jpg)"),
             (pkg / "storyboard.jpg", "cả video trên một ảnh")]
    read_lines = [f"- `{shown(p)}`: {why}" for p, why in reads if p.exists()]

    if todo and chu_de:
        words = (f"Lời mới **chưa viết**. Viết lời tiếng Việt theo chủ đề ở trên vào `{shown(script)}` trước: giữ số giây "
                 "của từng dòng, mỗi dòng ngắn vừa đủ đọc trong khoảng đó (khoảng 3-4 chữ mỗi giây), thay hết chữ "
                 f"`{make_voice.PLACEHOLDER}`. Rồi dựng chữ trên màn hình theo đúng lời đó.")
    elif todo:
        words = (f"Lời mới **chưa viết** và chưa có chủ đề. Dừng lại, hỏi người dùng chủ đề mới (hoặc bảo họ chạy lại "
                 f"`{tool} --chu-de \"...\"`), đừng tự bịa chủ đề.")
    else:
        words = "Lời đọc mới (giây | câu), chữ trên màn hình phải khớp với lời này:\n\n```\n" + "\n".join(rows) + "\n```"

    return f"""# Đề bài: dựng lại bằng code (HyperFrames)

Tạo bởi `tools/dung_code.py`. Chạy lại lệnh đó thì file này được viết lại, project thì giữ nguyên.

## Việc cần làm

Dựng lại các cảnh có ghi **CÓ** trong bảng dưới thành HTML trong project HyperFrames `{shown(proj)}`:
**cùng nhịp, cùng bố cục, cùng kiểu chuyển động** với video gốc, nhưng **nội dung mới**. Không cần giống từng
pixel; cần giống nhịp cắt cảnh, vị trí các khối, kiểu chữ, màu và cách các thứ xuất hiện.

## Chủ đề mới

{chu_de or "(không ghi: lấy theo lời đọc mới bên dưới)"}

## Lời đọc mới

{words}

## Thông số (không đổi)

- Khung: {w}x{h} (video gốc {b['source']['width']}x{b['source']['height']}, cùng tỉ lệ), {fa} khung/giây.
- Dài đúng **{dur} giây** ({cfg['frames']} khung): `data-duration` của `#root` giữ nguyên số này.
- Mỗi cảnh bắt đầu và kết thúc đúng số khung trong bảng (giây đã tính sẵn, làm tròn xuống). Nhìn
  `video/rhythm.md` để đặt các lúc đổi bên trong cảnh theo số khung @.

| # | từ khung | tới khung | từ giây | tới giây | nhãn | dựng bằng code | ảnh cảnh | ghi chú cảnh |
|---|---|---|---|---|---|---|---|---|
{chr(10).join(shot_rows)}

## Đọc trước khi viết

{chr(10).join(read_lines)}
- Ảnh trong `shots/` và `frames/` chỉ để **nhìn**. Mở ảnh ra xem bố cục, màu, cỡ chữ.

## Luật

1. **Không dùng hình hay tiếng của video gốc**: không đưa video gốc, ảnh trong `shots/`, `frames/`, `packaging/`
   hay bất kỳ ảnh cắt từ video gốc vào HTML. Vẽ lại bằng HTML/CSS/SVG.
2. **Không chép tên, logo, thương hiệu, watermark** của người làm video gốc (ví dụ dòng tên người chia sẻ, tên
   công ty, tên kênh). Chỗ đó để trống hoặc thay bằng chữ trung tính theo chủ đề mới.
3. Chữ tiếng Việt phải **đủ dấu**: dùng font có tiếng Việt (Inter, Roboto, Montserrat, Open Sans, Be Vietnam Pro
   qua `@font-face` với file trong `assets/fonts/`...). Xem ảnh chụp thử để chắc dấu không vỡ.
4. **Không thêm `<audio>`** và không lấy tiếng gì: giọng đọc lồng sau bằng `tools/make_voice.py`, nhạc chọn sau.
5. Phụ đề (nếu video gốc có) chạy theo đúng giây của lời đọc mới.
6. Cảnh ghi "không" thì để trống: chúng được lấp bằng video từ Wan khi ghép.
7. Không bịa số liệu, giá, tên người thật. Chủ đề cần số thì dùng số chung chung hoặc hỏi người dùng.

## Cách viết project HyperFrames

- Nếu máy có skill `/hyperframes` thì đọc nó trước. Không có thì đọc tài liệu: `{tool} --hf docs compositions`.
- Gốc là `index.html`: `#root` giữ nguyên kích thước, fps, độ dài; mỗi cảnh một file trong `compositions/`
  gắn vào gốc với `data-composition-src`, `data-start`, `data-duration` theo bảng trên. Thứ gì có thời gian thì
  có `class="clip"`, `data-start`, `data-duration`. Mỗi cảnh một timeline GSAP dừng sẵn, đăng ký vào
  `window.__timelines["<id cảnh>"]`. Không dùng `Date.now()`, `Math.random()` không seed, timer, tải mạng.
- Thứ lặp lại suốt video (tiêu đề cố định, khung nền) có thể làm một lớp chung đè lên các cảnh.
- Xóa dòng chú thích `{TODO_MARK}` trong `index.html` khi bắt đầu dựng (còn dòng đó thì không render).

## Lệnh

Luôn chạy HyperFrames qua `tools/dung_code.py` (nó tắt gửi thống kê và chặn lệnh trả phí):

- Kiểm tra lỗi: `{tool} --kiem-tra`
- Chụp thử vài lúc để xem: `{tool} --hf snapshot --at 1.5,8.2,20`
- Xem thứ tự các clip: `{tool} --hf timeline --json`
- Render khi đã ổn: `{tool} --render`

**Không chạy**: `reverse`, `cloud`, `usage`, `events`, `auth`, `tts`, `media-use`, `publish`, `share`, `skills`
(trả phí, cần tài khoản HeyGen, hoặc gửi dữ liệu ra ngoài).

## Xong khi

- `--kiem-tra` không còn lỗi, `--render` chạy xong và báo đúng độ dài.
- Đã chụp và tự xem lại ảnh vài lúc: chữ đủ dấu, không tràn, không đè nhau, bố cục giống video gốc.
- Báo người dùng bước tiếp: lồng giọng bằng `python tools\\make_voice.py {shown(pkg)} --engine vieneu --giong nam`.
"""


# ------------------------------------------------------------------ steps
def load(pkg: Path) -> dict:
    p = pkg / "breakdown.json"
    if not p.is_file():
        raise RuntimeError(f"{pkg} không có breakdown.json (chạy rea-video decompose trước)")
    return json.loads(p.read_text(encoding="utf-8"))


def prepare(pkg: Path, everything: bool, chu_de: str | None, redo: bool) -> dict:
    b = load(pkg)
    code_dir = pkg / "code"
    cfg_path = code_dir / "dung_code.json"
    old = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.is_file() else {}
    shots = code_shots(b, everything or (bool(old.get("all")) and not redo))
    if not shots:
        raise RuntimeError("không có cảnh nào được nhận là dựng bằng code (code_render). "
                           "Muốn dựng cả video bằng code thì thêm --tat-ca.")
    f = fps_of(b)
    w, h = canvas(int(b["source"]["width"]), int(b["source"]["height"]))
    frames = total_frames(b)
    cfg = {"width": w, "height": h, "fps": fps_attr(f), "frames": frames, "duration": at(frames, f),
           "code_shots": shots, "all": len(shots) == len(b["shots"]) or everything,
           "chu_de": chu_de if chu_de is not None else old.get("chu_de")}

    script = pkg / "remake" / make_voice.SCRIPT_NAME
    if not script.is_file():
        make_voice.write_script(pkg, script)

    proj = code_dir / "hyperframes"
    if proj.is_dir() and redo:
        backup = code_dir / "hyperframes.cu"
        if backup.exists():
            shutil.rmtree(backup)
        proj.rename(backup)
    made = False
    if not proj.is_dir():
        make_project(code_dir, w, h, cfg["fps"], cfg["duration"])
        made = True
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    (code_dir / "DE_BAI.md").write_text(brief(pkg, b, cfg, cfg["chu_de"]), encoding="utf-8")
    cfg["made"] = made
    return cfg


def probe(path: Path) -> tuple[float, int, int]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height:format=duration", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True).stdout
    j = json.loads(out)
    st = j["streams"][0]
    return float(j["format"]["duration"]), int(st["width"]), int(st["height"])


def keep_old(path: Path) -> None:
    if path.is_file():
        path.replace(path.with_name(path.stem + ".cu" + path.suffix))


def render(pkg: Path) -> dict:
    code_dir = pkg / "code"
    proj = code_dir / "hyperframes"
    cfg_path = code_dir / "dung_code.json"
    if not (proj / "index.html").is_file() or not cfg_path.is_file():
        raise RuntimeError(f"chưa có project: chạy python tools\\dung_code.py {shown(pkg)} trước")
    if TODO_MARK in (proj / "index.html").read_text(encoding="utf-8"):
        raise RuntimeError(f"index.html vẫn còn dòng {TODO_MARK}: các cảnh chưa được dựng (xem code\\DE_BAI.md)")
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    out = code_dir / "remake.mp4"
    tmp = code_dir / "remake.dang_render.mp4"
    tmp.unlink(missing_ok=True)
    r = hf(["render", "--strict", "--quality", "high", "--output", str(tmp)], proj)
    if r.returncode != 0 or not tmp.is_file():
        raise RuntimeError("HyperFrames render lỗi (xem thông báo ở trên)")
    dur, w, h = probe(tmp)
    if abs(dur - cfg["duration"]) > FRAME_TOL / fps_value(cfg["fps"]):
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"video render dài {dur:.3f} giây, video gốc {cfg['duration']:.3f} giây: "
                           "kiểm tra data-duration của #root")
    keep_old(out)
    tmp.replace(out)
    res = {"video": out, "duration": dur, "size": (w, h), "final": None}
    if cfg.get("all"):
        final = pkg / "final" / "remake.mp4"
        final.parent.mkdir(parents=True, exist_ok=True)
        keep_old(final)
        shutil.copyfile(out, final)
        res["final"] = final
    return res


# ------------------------------------------------------------------ main
def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("package", help="thư mục rea-video (có breakdown.json), ví dụ out\\video2")
    ap.add_argument("--chu-de", help="chủ đề mới, ghi vào đề bài cho AI")
    ap.add_argument("--tat-ca", action="store_true", help="dựng mọi cảnh bằng code, không chỉ cảnh code_render")
    ap.add_argument("--lam-lai", action="store_true", help="tạo lại project (project cũ giữ ở code\\hyperframes.cu)")
    ap.add_argument("--render", action="store_true", help="render project ra code\\remake.mp4")
    ap.add_argument("--kiem-tra", action="store_true", help="chạy hyperframes check trên project")
    ap.add_argument("--hf", nargs=argparse.REMAINDER, help="chạy một lệnh HyperFrames khác trong project")
    a = ap.parse_args(argv)
    pkg = Path(a.package).resolve()
    try:
        if a.hf is not None or a.kiem_tra:
            proj = pkg / "code" / "hyperframes"
            if not proj.is_dir():
                raise RuntimeError(f"chưa có project: chạy python tools\\dung_code.py {shown(pkg)} trước")
            args = ["check"] if a.kiem_tra else a.hf
            if not args:
                raise RuntimeError("--hf cần một lệnh, ví dụ --hf snapshot --at 1.5")
            if args[0] in BLOCKED:
                raise RuntimeError(f"lệnh '{args[0]}' bị chặn ở đây (trả phí, cần tài khoản hoặc gửi dữ liệu ra ngoài)")
            return hf(args, proj).returncode
        if a.render:
            res = render(pkg)
            w, h = res["size"]
            print(f"Xong: {shown(res['video'])} ({w}x{h}, {res['duration']:.2f} giây)")
            if res["final"]:
                print(f"Cả video dựng bằng code nên đã chép sang {shown(res['final'])}.")
                print(f"Lồng giọng: python tools\\make_voice.py {shown(pkg)} --engine vieneu --giong nam")
            else:
                print("Video có cả cảnh đi Wan. Ghép lại (tự lấy code\\remake.mp4 cho các cảnh code):")
                print(f"  rea-video assemble {shown(pkg / 'breakdown.json')} {shown(pkg / 'remake' / 'results.json')} "
                      f"-o {shown(pkg / 'final')}")
            return 0
        cfg = prepare(pkg, a.tat_ca, a.chu_de, a.lam_lai)
        n, total = len(cfg["code_shots"]), len(load(pkg)["shots"])
        print(f"{'Đã tạo' if cfg['made'] else 'Giữ nguyên'} project: {shown(pkg / 'code' / 'hyperframes')} "
              f"({cfg['width']}x{cfg['height']}, {cfg['fps']} khung/giây, {cfg['duration']} giây)")
        print(f"Dựng bằng code {n}/{total} cảnh: {', '.join(map(str, cfg['code_shots']))}")
        print(f"Đề bài: {shown(pkg / 'code' / 'DE_BAI.md')}")
        print()
        print("Mở Claude Code hoặc Codex ở thư mục video-local rồi gõ:")
        print(f"  Đọc {shown(pkg / 'code' / 'DE_BAI.md')} và làm theo.")
        return 0
    except (RuntimeError, ValueError) as e:
        print(f"LỖI: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
