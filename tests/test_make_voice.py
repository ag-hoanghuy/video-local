"""Tests for tools/make_voice.py. Edge TTS is replaced by an ffmpeg tone, so no network is needed.

Run with capsule-cinema's Python:  capsule-cinema\\.venv\\Scripts\\python.exe -m pytest tests
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import make_voice as mv  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg not on PATH")


def streams(path: Path) -> list[str]:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True, check=True).stdout.split()
    return out


def silent_video(dest: Path, seconds: float = 4.0) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=gray:s=64x112:r=24:d={seconds}",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(dest)], check=True)
    return dest


def package(tmp_path: Path, breakdown: dict) -> Path:
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "breakdown.json").write_text(json.dumps(breakdown, ensure_ascii=False), encoding="utf-8")
    return pkg


# ------------------------------------------------------------------ where the times come from
def test_lines_prefer_speech_recognition():
    b = {"speech": {"ok": True, "lines": [{"start": 0.5, "end": 2.0, "text": "你好"}, {"start": 3, "end": 4, "text": " "}]},
         "packaging": {"text_cues": [{"kind": "subtitle", "t0": 0, "t1": 1, "text": "sub"}]}}
    lines, where = mv.original_lines(b)
    assert lines == [{"start": 0.5, "end": 2.0, "text": "你好"}]
    assert "giọng nói" in where


def test_lines_fall_back_to_subtitles_and_merge_repeats():
    cues = [{"kind": "subtitle", "t0": 2.0, "t1": 3.0, "text": "B"},
            {"kind": "subtitle", "t0": 0.0, "t1": 1.0, "text": "A"},
            {"kind": "subtitle", "t0": 1.1, "t1": 1.8, "text": "A"},
            {"kind": "title", "t0": 0.0, "t1": 9.0, "text": "not said"}]
    lines, where = mv.original_lines({"speech": {"ok": False}, "packaging": {"text_cues": cues}})
    assert lines == [{"start": 0.0, "end": 1.8, "text": "A"}, {"start": 2.0, "end": 3.0, "text": "B"}]
    assert "phụ đề" in where


def test_lines_fall_back_to_voice_times_then_nothing():
    lines, _ = mv.original_lines({"audio": {"voice": {"segments": [[0.0, 2.5], [3.0, 4.0]]}}})
    assert lines == [{"start": 0.0, "end": 2.5, "text": ""}, {"start": 3.0, "end": 4.0, "text": ""}]
    assert mv.original_lines({}) == ([], "video gốc không có giọng nói")


# ------------------------------------------------------------------ the script file
def test_script_roundtrip_needs_new_words(tmp_path):
    pkg = package(tmp_path, {"speech": {"ok": True, "lines": [{"start": 0.5, "end": 2.0, "text": "原文"}]}})
    path = pkg / "remake" / mv.SCRIPT_NAME
    n, _ = mv.write_script(pkg, path)
    text = path.read_text(encoding="utf-8")
    assert n == 1 and "# gốc: 原文" in text and "0.50-2.00 | " + mv.PLACEHOLDER in text
    with pytest.raises(ValueError, match="chưa viết"):
        mv.read_script(path)
    path.write_text(text.replace(mv.PLACEHOLDER, "Chào cả nhà"), encoding="utf-8")
    assert mv.read_script(path) == [{"start": 0.5, "end": 2.0, "text": "Chào cả nhà", "line_no": 7}]


def test_read_script_formats_and_errors(tmp_path):
    p = tmp_path / "s.txt"
    p.write_text("# note\n3,5 | sau\n0.5-2 | trước\n4-5 |\n", encoding="utf-8")
    got = mv.read_script(p)
    assert [(x["start"], x["end"], x["text"]) for x in got] == [(0.5, 2.0, "trước"), (3.5, None, "sau")]
    p.write_text("abc\n", encoding="utf-8")
    with pytest.raises(ValueError, match="sai dạng"):
        mv.read_script(p)
    p.write_text("2-1 | x\n", encoding="utf-8")
    with pytest.raises(ValueError, match="lớn hơn"):
        mv.read_script(p)


def test_slots_and_fit():
    items = [{"start": 0.0, "end": None, "text": "a", "line_no": 1}, {"start": 2.0, "end": 3.0, "text": "b", "line_no": 2},
             {"start": 5.0, "end": None, "text": "c", "line_no": 3}]
    assert [round(x["slot"], 2) for x in mv.plan_slots(items, 6.0)] == [2.0, 1.0, 1.0]
    assert mv.fit(1.0, 2.0) == (1.0, False)
    speed, too_long = mv.fit(2.4, 2.0)
    assert speed == pytest.approx(1.2) and not too_long
    assert mv.fit(4.0, 2.0) == (mv.MAX_SPEEDUP, True)


# ------------------------------------------------------------------ the whole run
@needs_ffmpeg
def test_two_runs_write_script_then_voiced_video(tmp_path, monkeypatch, capsys):
    pkg = package(tmp_path, {"speech": {"ok": True, "lines": [{"start": 0.3, "end": 1.5, "text": "一"},
                                                              {"start": 2.0, "end": 2.6, "text": "二"}]}})
    (pkg / "final").mkdir()
    video = silent_video(pkg / "final" / "remake.mp4")
    calls = []

    def fake_synth(text, voice, rate, dest):
        calls.append((text, voice, rate))
        if len(calls) == 1:
            raise ConnectionError("service closed the connection")  # the Edge hiccup: retried
        # 1 s of tone: fits the first line's 1.2 s slot, not the second line's 0.6 s
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                        "-c:a", "libmp3lame", str(dest)], check=True)

    monkeypatch.setattr(mv, "synth", fake_synth)
    monkeypatch.setattr(mv.time, "sleep", lambda s: None)

    assert mv.main([str(pkg)]) == 0
    script = pkg / "remake" / mv.SCRIPT_NAME
    assert script.is_file() and not calls
    assert mv.main([str(pkg), "--giong", "nam"]) == 2  # placeholders left: refuses
    new = iter(["Câu một", "Câu hai"])
    lines = [ln.replace(mv.PLACEHOLDER, next(new)) if mv.PLACEHOLDER in ln and not ln.startswith("#") else ln
             for ln in script.read_text(encoding="utf-8").splitlines()]
    script.write_text("\n".join(lines) + "\n", encoding="utf-8")

    assert mv.main([str(pkg), "--giong", "nam", "--toc-do", "+5%"]) == 0
    out = pkg / "final" / "remake_co_tieng.mp4"
    assert sorted(streams(out)) == ["audio", "video"]
    assert mv.duration(out) == pytest.approx(4.0, abs=0.1)
    assert [c[0] for c in calls] == ["Câu một", "Câu một", "Câu hai"]
    assert {c[1] for c in calls} == {"vi-VN-NamMinhNeural"} and {c[2] for c in calls} == {"+5%"}
    log = json.loads((pkg / "remake" / "voice" / "voice_log.json").read_text(encoding="utf-8"))
    assert [ln["speed"] for ln in log["lines"]] == [1.0, mv.MAX_SPEEDUP]
    assert any("viết ngắn lại" in w for w in log["warnings"])
    assert streams(video) == ["video"]  # the silent remake itself is left as it was
    calls.clear()  # a second run with the same lines reuses the clips already made
    assert mv.main([str(pkg), "--giong", "nam", "--toc-do", "+5%"]) == 0 and calls == []
    assert mv.main([str(pkg), "--giong", "nu", "--toc-do", "+5%"]) == 0  # other voice: new clips
    assert {c[0] for c in calls} == {"Câu một", "Câu hai"} and {c[1] for c in calls} == {"vi-VN-HoaiMyNeural"}


@needs_ffmpeg
def test_a_long_line_pushes_the_next_one_back(tmp_path, monkeypatch):
    pkg = package(tmp_path, {})
    (pkg / "final").mkdir()
    silent_video(pkg / "final" / "remake.mp4", 3.0)
    (pkg / "remake").mkdir()
    (pkg / "remake" / mv.SCRIPT_NAME).write_text("0-0.5 | một\n0.6 | hai\n", encoding="utf-8")

    def tone(text, voice, rate, dest):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                        "-c:a", "libmp3lame", str(dest)], check=True)

    monkeypatch.setattr(mv, "synth", tone)
    assert mv.main([str(pkg), "--giong", "nu"]) == 0
    log = json.loads((pkg / "remake" / "voice" / "voice_log.json").read_text(encoding="utf-8"))
    first, second = log["lines"]
    assert first["start"] == 0.0 and first["speed"] == mv.MAX_SPEEDUP
    end_first = mv.duration(pkg / "remake" / "voice" / first["file"]) / mv.MAX_SPEEDUP
    assert second["start"] == pytest.approx(end_first + mv.GAP, abs=0.01)
    assert any("lùi từ giây 0.60" in w for w in log["warnings"])

    # pushed past the end of the video: the line is left out and said so
    (pkg / "remake" / mv.SCRIPT_NAME).write_text("0-0.3 | một\n0.4 | hai\n0.5 | ba\n", encoding="utf-8")
    silent_video(pkg / "final" / "remake.mp4", 1.2)
    assert mv.main([str(pkg), "--giong", "nu"]) == 0
    log = json.loads((pkg / "remake" / "voice" / "voice_log.json").read_text(encoding="utf-8"))
    assert len(log["lines"]) == 2 and any("dòng 3: BỊ BỎ" in w for w in log["warnings"])
    assert mv.duration(pkg / "final" / "remake_co_tieng.mp4") == pytest.approx(1.2, abs=0.1)


@needs_ffmpeg
def test_silence_around_a_line_is_cut(tmp_path):
    src = tmp_path / "padded.mp3"  # 0.7 s silence, 0.5 s voice, 0.8 s silence: how Edge pads a short line
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono:d=0.7",
                    "-f", "lavfi", "-i", "sine=frequency=300:duration=0.5:sample_rate=24000",
                    "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono:d=0.8",
                    "-filter_complex", "[0][1][2]concat=n=3:v=0:a=1", "-c:a", "libmp3lame", str(src)], check=True)
    assert mv.duration(mv.trim_silence(src)) == pytest.approx(0.5, abs=0.08)
    silent = tmp_path / "silent.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono:d=1",
                    "-c:a", "libmp3lame", str(silent)], check=True)
    assert mv.trim_silence(silent) == silent  # nothing left after cutting: keep the file as it was


@needs_ffmpeg
def test_line_after_the_end_is_refused(tmp_path, monkeypatch):
    pkg = package(tmp_path, {})
    (pkg / "final").mkdir()
    silent_video(pkg / "final" / "remake.mp4", 2.0)
    (pkg / "remake").mkdir()
    (pkg / "remake" / mv.SCRIPT_NAME).write_text("5.0 | quá muộn\n", encoding="utf-8")
    monkeypatch.setattr(mv, "synth", lambda *a: pytest.fail("should not synthesise"))
    assert mv.main([str(pkg), "--giong", "nu"]) == 2


# ------------------------------------------------------------------ VieNeu (local voices)
@needs_ffmpeg
def test_vieneu_reads_missing_lines_in_one_run_and_applies_the_rate_afterwards(tmp_path, monkeypatch):
    pkg = package(tmp_path, {})
    (pkg / "final").mkdir()
    silent_video(pkg / "final" / "remake.mp4", 4.0)
    (pkg / "remake").mkdir()
    (pkg / "remake" / mv.SCRIPT_NAME).write_text("0.2-2.0 | một\n2.2-3.9 | hai\n", encoding="utf-8")
    runs = []

    def fake_vieneu(jobs, voice, work):
        runs.append((voice, [t for t, _ in jobs]))
        for _, dest in jobs:
            assert dest.suffix == ".wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                            str(dest)], check=True)

    monkeypatch.setattr(mv, "synth_vieneu", fake_vieneu)
    monkeypatch.setattr(mv, "synth", lambda *a: pytest.fail("Edge must not be used"))
    assert mv.main([str(pkg), "--engine", "vieneu", "--giong", "nam"]) == 0
    assert runs == [("Hải Đăng", ["một", "hai"])]
    log = json.loads((pkg / "remake" / "voice" / "voice_log.json").read_text(encoding="utf-8"))
    assert log["engine"] == "vieneu" and log["voice"] == "Hải Đăng"
    assert sorted(streams(pkg / "final" / "remake_co_tieng.mp4")) == ["audio", "video"]

    runs.clear()  # a new rate reuses the read lines: only ffmpeg changes the speed
    assert mv.main([str(pkg), "--engine", "vieneu", "--giong", "nam", "--toc-do", "+25%"]) == 0 and runs == []
    log = json.loads((pkg / "remake" / "voice" / "voice_log.json").read_text(encoding="utf-8"))
    first = pkg / "remake" / "voice" / log["lines"][0]["file"]
    assert ".rate+25" in first.name and mv.duration(first) == pytest.approx(0.8, abs=0.05)

    (pkg / "remake" / mv.SCRIPT_NAME).write_text("0.2-2.0 | một\n2.2-3.9 | ba\n", encoding="utf-8")
    assert mv.main([str(pkg), "--engine", "vieneu", "--giong", "Ngọc Linh"]) == 0  # a voice by name
    assert runs == [("Ngọc Linh", ["một", "ba"])]


def test_voice_names_go_with_their_engine(tmp_path, monkeypatch):
    pkg = package(tmp_path, {})
    (pkg / "remake").mkdir()
    (pkg / "remake" / mv.SCRIPT_NAME).write_text("0.2 | một\n", encoding="utf-8")
    assert mv.main([str(pkg), "--giong", "Hải Đăng"]) == 2  # a VieNeu voice without --engine vieneu
    assert mv.main([str(pkg), "--engine", "vieneu", "--voice", "vi-VN-NamMinhNeural"]) == 2


@needs_ffmpeg
def test_vieneu_not_installed_says_so(tmp_path, monkeypatch, capsys):
    pkg = package(tmp_path, {})
    (pkg / "final").mkdir()
    silent_video(pkg / "final" / "remake.mp4", 2.0)
    (pkg / "remake").mkdir()
    (pkg / "remake" / mv.SCRIPT_NAME).write_text("0.2 | một\n", encoding="utf-8")
    monkeypatch.setattr(mv, "vieneu_python", lambda: tmp_path / "missing" / "python.exe")
    assert mv.main([str(pkg), "--engine", "vieneu", "--giong", "nu"]) == 1
    assert "chưa cài VieNeu" in capsys.readouterr().err
