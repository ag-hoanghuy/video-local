"""Vietnamese voice-over for a remake, with one of two voice engines:
  - Edge TTS (default): free, needs internet; voices HoaiMy = female, NamMinh = male.
  - VieNeu-TTS (--engine vieneu): runs on this PC (CPU), 25 voices, needs `vieneu\\.venv` from setup.bat.

The remake from `rea-video assemble` has no sound: the original voice and music are never reused.
This script adds a new voice in two runs:

  1. python tools/make_voice.py <package dir>
     writes <package>/remake/loi_thoai.txt: one line per thing said in the original, with its time.
     The original words (when rea-video found them) are kept as "# goc:" comments; you write the new line.
  2. python tools/make_voice.py <package dir> --giong nu        (or --giong nam)
     python tools/make_voice.py <package dir> --engine vieneu --giong "Hải Đăng"   (a VieNeu voice, or nu / nam)
     reads every line, synthesises it, fits it into its time slot and writes remake_co_tieng.mp4
     next to the remake video.

Line format in loi_thoai.txt (lines starting with # are ignored):
    2.50-6.00 | Câu sẽ được đọc từ giây 2,5 đến giây 6
    8.00 | Không ghi giây kết thúc thì được đọc tới câu sau

--video        the remake video (default: <package>/final/remake.mp4, else the newest remake.mp4 in the package)
--toc-do       speaking rate, e.g. +10% or -5% (default +0%)
--lam-lai-file write loi_thoai.txt again from the analysis (the old file is kept as loi_thoai.bak.txt)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

VOICES = {"nu": "vi-VN-HoaiMyNeural", "nam": "vi-VN-NamMinhNeural"}
VIENEU_VOICES = {"nu": "Trúc Ly", "nam": "Hải Đăng"}  # both Northern, natural style; any VieNeu voice name works too
ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER = "VIẾT CÂU ĐỌC Ở ĐÂY"
SCRIPT_NAME = "loi_thoai.txt"
MAX_SPEEDUP = 1.35  # faster than this sounds rushed: the line has to be shortened instead
GAP = 0.08  # pause kept between two lines when one has to wait for the other
LINE = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*(?:-\s*(\d+(?:[.,]\d+)?))?\s*\|\s*(.*?)\s*$")


# ------------------------------------------------------------------ script file
def original_lines(b: dict) -> tuple[list[dict], str]:
    """What was said in the original and when: speech recognition, else on-screen subtitles, else only the times
    a voice is heard. Returns ([{start, end, text}], where it came from)."""
    sp = b.get("speech") or {}
    lines = [ln for ln in sp.get("lines") or [] if str(ln.get("text") or "").strip()]
    if sp.get("ok") and lines:
        return [{"start": float(ln["start"]), "end": float(ln["end"]), "text": str(ln["text"]).strip()} for ln in lines], \
            "nhận dạng giọng nói trong video gốc"
    subs = [c for c in (b.get("packaging") or {}).get("text_cues") or [] if c.get("kind") == "subtitle" and str(c.get("text") or "").strip()]
    if subs:
        out: list[dict] = []
        for c in sorted(subs, key=lambda c: float(c["t0"])):
            text = str(c["text"]).strip()
            if out and out[-1]["text"] == text and float(c["t0"]) - out[-1]["end"] < 0.3:
                out[-1]["end"] = float(c["t1"])  # the same subtitle read twice in a row
                continue
            out.append({"start": float(c["t0"]), "end": float(c["t1"]), "text": text})
        return out, "phụ đề trên màn hình video gốc"
    segs = ((b.get("audio") or {}).get("voice") or {}).get("segments") or []
    if segs:
        return [{"start": float(s), "end": float(e), "text": ""} for s, e in segs], "chỉ có thời điểm có giọng nói (không lấy được chữ)"
    return [], "video gốc không có giọng nói"


def write_script(pkg: Path, path: Path) -> tuple[int, str]:
    b = json.loads((pkg / "breakdown.json").read_text(encoding="utf-8"))
    lines, where = original_lines(b)
    out = [
        "# Lời đọc cho video làm lại. Mỗi dòng: giây_bắt_đầu-giây_kết_thúc | câu đọc",
        "# Thay chữ '" + PLACEHOLDER + "' bằng câu của mình (tiếng Việt). Không cần đọc dòng nào thì xóa dòng đó.",
        "# Có thể thêm dòng mới, sửa số giây. Dòng bắt đầu bằng # không được đọc.",
        f"# Thời điểm lấy từ: {where}",
        "",
    ]
    for ln in lines:
        if ln["text"]:
            out.append(f"# gốc: {ln['text']}")
        out.append(f"{ln['start']:.2f}-{ln['end']:.2f} | {PLACEHOLDER}")
    if not lines:
        out.append(f"# ví dụ: 0.50-4.00 | {PLACEHOLDER}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return len(lines), where


def read_script(path: Path) -> list[dict]:
    """[{start, end or None, text, line_no}] in time order; raises ValueError on a line it cannot read."""
    items: list[dict] = []
    for no, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        m = LINE.match(s)
        if not m:
            raise ValueError(f"dòng {no} sai dạng (cần 'giây-giây | câu'): {s}")
        start = float(m.group(1).replace(",", "."))
        end = float(m.group(2).replace(",", ".")) if m.group(2) else None
        text = m.group(3).strip()
        if not text:
            continue
        if PLACEHOLDER.lower() in text.lower():
            raise ValueError(f"dòng {no} chưa viết câu đọc: {s}")
        if end is not None and end <= start:
            raise ValueError(f"dòng {no}: giây kết thúc phải lớn hơn giây bắt đầu: {s}")
        items.append({"start": start, "end": end, "text": text, "line_no": no})
    items.sort(key=lambda x: x["start"])
    return items


# ------------------------------------------------------------------ audio
def synth(text: str, voice: str, rate: str, dest: Path) -> None:
    """One line through Edge TTS into dest (mp3). Raises on failure."""
    import edge_tts

    async def go() -> None:
        await edge_tts.Communicate(text, voice, rate=rate).save(str(dest))

    asyncio.run(go())


def synth_retry(text: str, voice: str, rate: str, dest: Path, tries: int = 12) -> None:
    """The Edge service often closes the connection before any audio, sometimes several times in a row: wait and
    try again (about 1.5 minutes in all before giving up)."""
    last: Exception | None = None
    for i in range(tries):
        try:
            dest.unlink(missing_ok=True)
            synth(text, voice, rate, dest)
            if dest.is_file() and dest.stat().st_size > 0:
                return
            last = RuntimeError("Edge TTS trả về file rỗng")
        except Exception as exc:  # network / service errors
            last = exc
        dest.unlink(missing_ok=True)
        time.sleep(min(2 * (i + 1), 12))
    raise RuntimeError(f"không tạo được giọng sau {tries} lần thử (cần mạng; chạy lại lệnh, câu nào đã có sẽ được giữ): {last}")


def vieneu_python() -> Path:
    win = ROOT / "vieneu" / ".venv" / "Scripts" / "python.exe"
    return win if win.is_file() or sys.platform == "win32" else ROOT / "vieneu" / ".venv" / "bin" / "python"


def synth_vieneu(jobs: list[tuple[str, Path]], voice: str, work: Path) -> None:
    """Every missing line in one VieNeu run (loading the model takes a few seconds). Raises on failure."""
    py = vieneu_python()
    if not py.is_file():
        raise RuntimeError("chưa cài VieNeu (không thấy vieneu\\.venv). Chạy lại setup.bat, hoặc dùng giọng Edge (bỏ --engine vieneu).")
    job_file = work / "vieneu_jobs.json"
    job_file.write_text(json.dumps({"voice": voice, "items": [{"text": t, "dest": str(d)} for t, d in jobs]},
                                   ensure_ascii=False), encoding="utf-8")
    done = subprocess.run([str(py), "-X", "utf8", str(ROOT / "tools" / "vieneu_say.py"), str(job_file)])
    if done.returncode != 0:
        raise RuntimeError(f"VieNeu dừng với mã lỗi {done.returncode} (xem thông báo ở trên)")
    missing = [str(d) for _, d in jobs if not (d.is_file() and d.stat().st_size > 0)]
    if missing:
        raise RuntimeError(f"VieNeu không tạo ra {missing[0]}")


def clip_name(i: int, text: str, voice: str, rate: str, ext: str = ".mp3") -> str:
    """Same line, voice and rate -> same file, so a run that stopped half way picks up where it was."""
    import hashlib

    return f"line_{i:02d}_{hashlib.sha1(f'{voice}|{rate}|{text}'.encode('utf-8')).hexdigest()[:8]}{ext}"


TRIM = ("silenceremove=start_periods=1:start_threshold=-50dB,areverse,"
        "silenceremove=start_periods=1:start_threshold=-50dB,areverse")


def trim_silence(src: Path) -> Path:
    """Edge pads every line with silence (a short line can be 3/4 silence): cut it at both ends, so the line fits
    its slot and starts on time. Falls back to the untrimmed file if nothing is left."""
    out = src.with_suffix(".trim.wav")
    if not (out.is_file() and out.stat().st_size > 0):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", TRIM, str(out)], check=True)
    return out if duration(out) > 0.05 else src


def change_rate(src: Path, rate: str) -> Path:
    """VieNeu has no speaking-rate setting: speed the clip up or down with ffmpeg (pitch kept)."""
    factor = max(0.5, min(2.0, 1 + int(rate.rstrip("%")) / 100))
    if abs(factor - 1) < 1e-6:
        return src
    out = src.with_name(f"{src.stem}.rate{rate.rstrip('%')}.wav")
    if not (out.is_file() and out.stat().st_size > 0):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", f"atempo={factor:.4f}", str(out)], check=True)
    return out


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip()
    try:
        return float(out)
    except ValueError:  # "N/A": an empty file
        return 0.0


def plan_slots(items: list[dict], video_s: float) -> list[dict]:
    """Each line's slot ends at its own end time, else at the next line's start, else at the end of the video."""
    out = []
    for i, it in enumerate(items):
        nxt = items[i + 1]["start"] if i + 1 < len(items) else video_s
        end = it["end"] if it["end"] is not None else nxt
        out.append({**it, "slot": max(0.1, min(end, video_s) - it["start"])})
    return out


def fit(spoken_s: float, slot_s: float) -> tuple[float, bool]:
    """Speed-up factor for a line that runs past its slot (1.0 = as spoken), and whether it still does not fit."""
    if spoken_s <= slot_s + 0.05:
        return 1.0, False
    need = spoken_s / slot_s
    return (min(need, MAX_SPEEDUP), need > MAX_SPEEDUP)


def mix(video: Path, clips: list[dict], out: Path, video_s: float) -> None:
    """Put every clip at its start time over the silent remake and write out (video stream copied).
    The padding has a fixed length: an endless apad now and then left ffmpeg running forever."""
    args = ["ffmpeg", "-v", "error", "-y", "-i", str(video)]
    parts = []
    for i, c in enumerate(clips, 1):
        args += ["-i", str(c["file"])]
        ms = int(round(c["start"] * 1000))
        tempo = f"atempo={c['speed']:.4f}," if c["speed"] > 1.0 else ""
        parts.append(f"[{i}:a]aresample=48000,{tempo}adelay={ms}:all=1[a{i}]")
    labels = "".join(f"[a{i}]" for i in range(1, len(clips) + 1))
    parts.append(f"{labels}amix=inputs={len(clips)}:normalize=0:dropout_transition=0,"
                 f"apad=whole_dur={video_s:.3f},atrim=0:{video_s:.3f}[voice]")
    args += ["-filter_complex", ";".join(parts), "-map", "0:v", "-map", "[voice]", "-c:v", "copy",
             "-c:a", "aac", "-b:a", "192k", "-t", f"{video_s:.3f}", str(out)]
    subprocess.run(args, check=True)


def find_video(pkg: Path) -> Path | None:
    p = pkg / "final" / "remake.mp4"
    if p.is_file():
        return p
    found = sorted(pkg.rglob("remake.mp4"), key=lambda q: q.stat().st_mtime, reverse=True)
    return found[0] if found else None


# ------------------------------------------------------------------ main
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("package", help="thư mục rea-video (có breakdown.json), ví dụ out\\video1")
    ap.add_argument("--engine", choices=["edge", "vieneu"], default="edge",
                    help="edge (mặc định, cần mạng) hoặc vieneu (chạy trên máy, nhiều giọng hơn)")
    ap.add_argument("--giong", help="nu hoặc nam; với --engine vieneu thì được ghi tên giọng, ví dụ \"Hải Đăng\"")
    ap.add_argument("--voice", help="tên giọng Edge khác, ví dụ vi-VN-NamMinhNeural (thay cho --giong)")
    ap.add_argument("--toc-do", default="+0%", help="tốc độ đọc, ví dụ +10%% hoặc -5%%")
    ap.add_argument("--video", help="video làm lại (mặc định <package>/final/remake.mp4)")
    ap.add_argument("--out", help="file ra (mặc định remake_co_tieng.mp4 cạnh video)")
    ap.add_argument("--lam-lai-file", action="store_true", help="tạo lại loi_thoai.txt từ kết quả phân tích")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):  # Vietnamese text on a Windows console that is not UTF-8
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            print(f"LỖI: không thấy {tool}. Chạy lại setup.bat.", file=sys.stderr)
            return 2
    pkg = Path(a.package).resolve()
    if not (pkg / "breakdown.json").is_file():
        print(f"LỖI: {pkg} không có breakdown.json (chạy rea-video decompose trước)", file=sys.stderr)
        return 2
    script = pkg / "remake" / SCRIPT_NAME
    if not re.fullmatch(r"[+-]\d{1,3}%", a.toc_do):
        print("LỖI: --toc-do phải có dạng +10% hoặc -5%", file=sys.stderr)
        return 2

    if a.lam_lai_file or not script.is_file():
        if script.is_file():
            shutil.copyfile(script, script.with_name("loi_thoai.bak.txt"))
        n, where = write_script(pkg, script)
        print(f"Đã tạo {script} ({n} dòng, thời điểm lấy từ: {where}).")
        print("Mở file đó, viết câu đọc mới cho từng dòng, rồi chạy lại lệnh này với --giong nu hoặc --giong nam.")
        return 0

    if a.engine == "vieneu":
        if a.voice:
            print("LỖI: --voice chỉ dùng cho giọng Edge; với VieNeu hãy dùng --giong \"tên giọng\"", file=sys.stderr)
            return 2
        voice = VIENEU_VOICES.get(a.giong, a.giong) if a.giong else None
    else:
        if a.giong and a.giong not in VOICES:
            print(f"LỖI: giọng Edge chỉ có --giong nu hoặc nam (giọng '{a.giong}' thì thêm --engine vieneu)", file=sys.stderr)
            return 2
        voice = a.voice or (VOICES[a.giong] if a.giong else None)
    if not voice:
        print(f"Đã có {script}. Sửa xong thì chạy lại với --giong nu hoặc --giong nam để tạo giọng.")
        return 0
    try:
        items = read_script(script)
    except ValueError as exc:
        print(f"LỖI trong {script.name}: {exc}", file=sys.stderr)
        return 2
    if not items:
        print(f"LỖI: {script.name} chưa có dòng nào để đọc.", file=sys.stderr)
        return 2
    video = Path(a.video).resolve() if a.video else find_video(pkg)
    if not video or not video.is_file():
        print("LỖI: không thấy video làm lại (chạy rea-video assemble trước, hoặc chỉ rõ bằng --video).", file=sys.stderr)
        return 2
    video_s = duration(video)
    late = [it for it in items if it["start"] >= video_s]
    if late:
        print(f"LỖI: dòng {late[0]['line_no']} bắt đầu ở giây {late[0]['start']:.2f}, sau khi video kết thúc ({video_s:.2f} s).", file=sys.stderr)
        return 2

    work = pkg / "remake" / "voice"
    work.mkdir(parents=True, exist_ok=True)
    slots = plan_slots(items, video_s)
    if a.engine == "vieneu":  # the rate is applied afterwards, so the same words are not read again for a new rate
        files = [work / clip_name(i, it["text"], "vieneu:" + voice, "", ".wav") for i, it in enumerate(slots, 1)]
        todo = [(it["text"], f) for it, f in zip(slots, files) if not (f.is_file() and f.stat().st_size > 0)]
        if todo:
            print(f"  VieNeu ({voice}) đọc {len(todo)} câu, lần đầu phải tải model khoảng 0.5 GB...", flush=True)
            try:
                synth_vieneu(todo, voice, work)
            except RuntimeError as exc:
                print(f"LỖI: {exc}", file=sys.stderr)
                return 1
    else:
        files = [work / clip_name(i, it["text"], voice, a.toc_do) for i, it in enumerate(slots, 1)]
    clips = []
    warnings = []
    cursor = 0.0
    for i, (it, dest) in enumerate(zip(slots, files), 1):
        print(f"  [{i}/{len(items)}] {it['start']:.2f}s  {it['text']}")
        if not (dest.is_file() and dest.stat().st_size > 0):
            try:
                synth_retry(it["text"], voice, a.toc_do, dest)
            except RuntimeError as exc:
                print(f"LỖI ở dòng {it['line_no']}: {exc}", file=sys.stderr)
                return 1
        dest = trim_silence(dest)
        if a.engine == "vieneu":
            dest = change_rate(dest, a.toc_do)
        spoken = duration(dest)
        speed, too_long = fit(spoken, it["slot"])
        if too_long:
            warnings.append(f"dòng {it['line_no']}: câu đọc mất {spoken:.1f} s, chỗ trống chỉ {it['slot']:.1f} s; "
                            f"đã đọc nhanh {MAX_SPEEDUP}x mà vẫn dài hơn. Nên viết ngắn lại.")
        elif speed > 1.0:
            warnings.append(f"dòng {it['line_no']}: đọc nhanh {speed:.2f}x cho vừa {it['slot']:.1f} s")
        start = max(it["start"], cursor)  # never two lines at once: a line waits for the one before it
        if start >= video_s - 0.2:
            warnings.append(f"dòng {it['line_no']}: BỊ BỎ, các câu trước dài quá nên hết video trước khi tới câu này")
            continue
        if start > it["start"] + 0.01:
            warnings.append(f"dòng {it['line_no']}: lùi từ giây {it['start']:.2f} sang {start:.2f} để không đè câu trước")
        end = start + spoken / speed
        if end > video_s + 0.05:
            warnings.append(f"dòng {it['line_no']}: bị cắt mất {end - video_s:.1f} s ở cuối video")
        cursor = end + GAP
        clips.append({"file": dest, "start": start, "speed": speed})
    if not clips:
        print("LỖI: không còn câu nào đọc được trong thời lượng video.", file=sys.stderr)
        return 2
    out = Path(a.out).resolve() if a.out else video.with_name("remake_co_tieng.mp4")
    mix(video, clips, out, video_s)
    (work / "voice_log.json").write_text(json.dumps({
        "engine": a.engine, "voice": voice, "rate": a.toc_do, "video": str(video), "out": str(out),
        "lines": [{"start": c["start"], "speed": round(c["speed"], 3), "file": c["file"].name} for c in clips],
        "warnings": warnings}, ensure_ascii=False, indent=2), encoding="utf-8")
    for w in warnings:
        print("  chú ý: " + w)
    if any("lùi từ" in w or "BỊ BỎ" in w or "ngắn lại" in w for w in warnings):
        print("  Câu dài hơn chỗ trống sẽ đẩy các câu sau lùi lại. Viết câu ngắn hơn trong "
              f"{script.name} rồi chạy lại (câu không đổi sẽ không phải đọc lại).")
    print(f"XONG: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
