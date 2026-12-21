"""Tests for tools/dung_code.py. HyperFrames itself is replaced by a fake, so Node is not needed.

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

import dung_code as dc  # noqa: E402
import make_voice as mv  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg not on PATH")
GSAP = "https://cdn.example/gsap@9/gsap.min.js"


def breakdown(labels: list[str], fps: float = 30, size=(576, 1024)) -> dict:
    """Shots of 30 frames each with the given labels."""
    shots = [{"index": i, "start_frame": (i - 1) * 30, "end_frame": i * 30, "start": (i - 1) * 30 / fps,
              "end": i * 30 / fps, "base": {"label": lab}} for i, lab in enumerate(labels, 1)]
    return {"source": {"width": size[0], "height": size[1], "fps": fps, "duration": len(labels) * 30 / fps}, "shots": shots}


def package(tmp_path: Path, b: dict) -> Path:
    pkg = tmp_path / "pkg"
    (pkg / "shots").mkdir(parents=True)
    (pkg / "breakdown.json").write_text(json.dumps(b), encoding="utf-8")
    (pkg / "shots" / "shot_001.jpg").write_bytes(b"jpg")
    (pkg / "VIDEO.md").write_text("# video", encoding="utf-8")
    return pkg


class FakeHF:
    """Stands in for the HyperFrames CLI: init makes a project, render writes a small video."""

    def __init__(self, render_seconds: float | None = None, size=(1080, 1920)):
        self.calls: list[tuple[list[str], Path]] = []
        self.render_seconds = render_seconds
        self.size = size

    def __call__(self, args, cwd, capture=False):
        self.calls.append((list(args), Path(cwd)))
        if args[0] == "init":
            proj = Path(cwd) / args[1]
            proj.mkdir()
            (proj / "index.html").write_text(f'<html><script src="{GSAP}"></script></html>', encoding="utf-8")
            (proj / "hyperframes.json").write_text("{}", encoding="utf-8")
        if args[0] == "render":
            out = Path(args[args.index("--output") + 1])
            w, h = self.size
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                            f"color=c=black:s={w // 10}x{h // 10}:r=30:d={self.render_seconds}",
                            "-vf", f"scale={w}:{h}", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)], check=True)
        return subprocess.CompletedProcess(args, 0, "", "")


@pytest.fixture
def fake(monkeypatch):
    f = FakeHF()
    monkeypatch.setattr(dc, "hf", f)
    return f


def finish(pkg: Path) -> None:
    """What the agent does: replace the scaffold with real scenes."""
    index = pkg / "code" / "hyperframes" / "index.html"
    index.write_text(index.read_text(encoding="utf-8").replace(dc.TODO_MARK, "xong"), encoding="utf-8")


# ------------------------------------------------------------------ numbers
@pytest.mark.parametrize("src,want", [((576, 1024), (1080, 1920)), ((1920, 1080), (1920, 1080)),
                                      ((720, 1280), (1080, 1920)), ((1000, 1000), (1080, 1080)),
                                      ((480, 854), (1080, 1922))])
def test_canvas_keeps_aspect_with_short_side_1080(src, want):
    w, h = dc.canvas(*src)
    assert (w, h) == want and w % 2 == 0 and h % 2 == 0


@pytest.mark.parametrize("fps,attr", [(30, "30"), (25.0, "25"), (29.97, "30000/1001"), (23.976, "24000/1001"),
                                      (59.94, "60000/1001")])
def test_fps_attr_round_trips(fps, attr):
    assert dc.fps_attr(fps) == attr
    assert dc.fps_value(attr) == pytest.approx(fps, abs=0.005)


def test_times_never_land_late():
    assert dc.at(239, 30) == 7.966666
    assert dc.at(239, 30) * 30 <= 239
    assert dc.at(1730, 30) == 57.666666


def test_odd_fps_falls_back_to_30():
    b = breakdown(["code_render"])
    b["source"]["fps"] = 0
    assert dc.fps_of(b) == 30.0


# ------------------------------------------------------------------ preparing the project and the brief
def test_prepare_builds_project_brief_and_script(tmp_path, fake):
    pkg = package(tmp_path, breakdown(["code_render", "wan", "code_render"]))
    cfg = dc.prepare(pkg, everything=False, chu_de="Cá kho", redo=False)

    assert cfg["code_shots"] == [1, 3] and not cfg["all"]
    assert (cfg["width"], cfg["height"], cfg["fps"], cfg["frames"]) == (1080, 1920, "30", 90)
    assert fake.calls[0][0][:2] == ["init", "hyperframes"]
    assert "--resolution" in fake.calls[0][0] and "portrait" in fake.calls[0][0]

    index = (pkg / "code" / "hyperframes" / "index.html").read_text(encoding="utf-8")
    assert dc.TODO_MARK in index and GSAP in index
    assert 'data-duration="3.0"' in index and 'data-width="1080"' in index and 'data-height="1920"' in index
    assert "<audio" not in index

    brief = (pkg / "code" / "DE_BAI.md").read_text(encoding="utf-8")
    assert "Cá kho" in brief
    assert "| 1 | 0 | 30 | 0.000000 | 1.000000 | code_render | CÓ |" in brief
    assert "| 2 | 30 | 60 | 1.000000 | 2.000000 | wan | không" in brief
    assert "Không dùng hình hay tiếng của video gốc" in brief and "thương hiệu" in brief
    assert "VIDEO.md" in brief and "--render" in brief
    assert "chưa viết" in brief  # placeholder lines: the agent must write them first

    assert (pkg / "remake" / mv.SCRIPT_NAME).is_file()
    saved = json.loads((pkg / "code" / "dung_code.json").read_text(encoding="utf-8"))
    assert saved["code_shots"] == [1, 3] and saved["chu_de"] == "Cá kho"


def test_brief_without_topic_tells_agent_to_ask(tmp_path, fake):
    pkg = package(tmp_path, breakdown(["code_render"]))
    dc.prepare(pkg, False, None, False)
    assert "hỏi người dùng" in (pkg / "code" / "DE_BAI.md").read_text(encoding="utf-8")


def test_brief_shows_written_lines(tmp_path, fake):
    pkg = package(tmp_path, breakdown(["code_render"]))
    script = pkg / "remake" / mv.SCRIPT_NAME
    script.parent.mkdir()
    script.write_text("# note\n0.00-1.50 | Xin chào các bạn\n", encoding="utf-8")
    dc.prepare(pkg, False, None, False)
    brief = (pkg / "code" / "DE_BAI.md").read_text(encoding="utf-8")
    assert "0.00-1.50 | Xin chào các bạn" in brief and "# note" not in brief
    assert script.read_text(encoding="utf-8").startswith("# note")  # not overwritten


def test_no_code_shots_suggests_tat_ca(tmp_path, fake):
    pkg = package(tmp_path, breakdown(["wan", "wan"]))
    with pytest.raises(RuntimeError, match="--tat-ca"):
        dc.prepare(pkg, False, None, False)
    cfg = dc.prepare(pkg, True, None, False)
    assert cfg["code_shots"] == [1, 2] and cfg["all"]


def test_rerun_keeps_project_and_topic_and_lam_lai_backs_up(tmp_path, fake):
    pkg = package(tmp_path, breakdown(["code_render"]))
    dc.prepare(pkg, False, "chủ đề A", False)
    finish(pkg)
    cfg = dc.prepare(pkg, False, None, False)
    assert len([c for c in fake.calls if c[0][0] == "init"]) == 1 and not cfg["made"]
    assert cfg["chu_de"] == "chủ đề A"
    assert dc.TODO_MARK not in (pkg / "code" / "hyperframes" / "index.html").read_text(encoding="utf-8")

    cfg = dc.prepare(pkg, False, None, True)
    assert cfg["made"]
    assert dc.TODO_MARK not in (pkg / "code" / "hyperframes.cu" / "index.html").read_text(encoding="utf-8")
    assert dc.TODO_MARK in (pkg / "code" / "hyperframes" / "index.html").read_text(encoding="utf-8")


def test_landscape_and_odd_sizes_pick_preset_only_when_it_fits(tmp_path, fake):
    pkg = package(tmp_path, breakdown(["code_render"], size=(1280, 720)))
    dc.prepare(pkg, False, None, False)
    assert fake.calls[0][0][-2:] == ["--resolution", "landscape"]

    fake.calls.clear()
    pkg2 = package(tmp_path / "b", breakdown(["code_render"], size=(480, 854)))
    dc.prepare(pkg2, False, None, False)
    assert "--resolution" not in fake.calls[0][0]


def test_missing_breakdown_is_a_clear_error(tmp_path, fake):
    with pytest.raises(RuntimeError, match="breakdown.json"):
        dc.prepare(tmp_path, False, None, False)


def test_missing_hyperframes_install(monkeypatch, tmp_path):
    monkeypatch.setattr(dc, "hf_bin", lambda: tmp_path / "nope.cmd")
    with pytest.raises(RuntimeError, match="setup.bat"):
        dc.hf(["check"], tmp_path)


def test_hf_runs_with_telemetry_off(monkeypatch, tmp_path):
    exe = tmp_path / "hf.cmd"
    exe.write_text("", encoding="utf-8")
    seen = {}
    monkeypatch.setattr(dc, "hf_bin", lambda: exe)
    monkeypatch.setattr(dc.subprocess, "run", lambda cmd, **kw: seen.update(cmd=cmd, **kw))
    dc.hf(["check"], tmp_path)
    assert seen["cmd"] == [str(exe), "check"]
    assert seen["env"]["HYPERFRAMES_NO_TELEMETRY"] == "1" and seen["env"]["DO_NOT_TRACK"] == "1"


# ------------------------------------------------------------------ command line passthrough
def test_blocked_commands_never_reach_hyperframes(tmp_path, fake, capsys):
    pkg = package(tmp_path, breakdown(["code_render"]))
    dc.prepare(pkg, False, None, False)
    fake.calls.clear()
    for cmd in ("reverse", "cloud", "usage", "events", "auth", "tts", "publish", "skills"):
        assert dc.main([str(pkg), "--hf", cmd, "x"]) == 2
    assert fake.calls == []
    assert "bị chặn" in capsys.readouterr().err


def test_passthrough_and_check_run_in_project(tmp_path, fake):
    pkg = package(tmp_path, breakdown(["code_render"]))
    dc.prepare(pkg, False, None, False)
    fake.calls.clear()
    assert dc.main([str(pkg), "--hf", "snapshot", "--at", "1.5"]) == 0
    assert dc.main([str(pkg), "--kiem-tra"]) == 0
    assert fake.calls == [(["snapshot", "--at", "1.5"], pkg / "code" / "hyperframes"),
                          (["check"], pkg / "code" / "hyperframes")]


def test_passthrough_needs_a_project(tmp_path, fake):
    pkg = package(tmp_path, breakdown(["code_render"]))
    assert dc.main([str(pkg), "--kiem-tra"]) == 2
    assert fake.calls == []


# ------------------------------------------------------------------ render
def test_render_refuses_untouched_scaffold(tmp_path, fake):
    pkg = package(tmp_path, breakdown(["code_render"]))
    dc.prepare(pkg, False, None, False)
    with pytest.raises(RuntimeError, match=dc.TODO_MARK):
        dc.render(pkg)
    assert not [c for c in fake.calls if c[0][0] == "render"]


@needs_ffmpeg
def test_render_all_code_goes_to_final_and_keeps_old(tmp_path, fake):
    pkg = package(tmp_path, breakdown(["code_render", "code_render"]))
    dc.prepare(pkg, False, None, False)
    finish(pkg)
    (pkg / "final").mkdir()
    (pkg / "final" / "remake.mp4").write_bytes(b"old final")
    (pkg / "code" / "remake.mp4").write_bytes(b"old code")
    fake.render_seconds = 2.0

    res = dc.render(pkg)
    assert res["size"] == (1080, 1920) and res["duration"] == pytest.approx(2.0, abs=0.05)
    assert res["final"] == pkg / "final" / "remake.mp4"
    assert (pkg / "final" / "remake.cu.mp4").read_bytes() == b"old final"
    assert (pkg / "code" / "remake.cu.mp4").read_bytes() == b"old code"
    assert (pkg / "final" / "remake.mp4").stat().st_size > 1000
    assert mv.find_video(pkg) == pkg / "final" / "remake.mp4"
    assert not (pkg / "code" / "remake.dang_render.mp4").exists()
    args = [c[0] for c in fake.calls if c[0][0] == "render"][0]
    assert "--strict" in args


@needs_ffmpeg
def test_render_mixed_points_to_assemble(tmp_path, fake, capsys):
    pkg = package(tmp_path, breakdown(["code_render", "wan"]))
    dc.prepare(pkg, False, None, False)
    finish(pkg)
    fake.render_seconds = 2.0
    assert dc.main([str(pkg), "--render"]) == 0
    assert (pkg / "code" / "remake.mp4").is_file() and not (pkg / "final").exists()
    assert "rea-video assemble" in capsys.readouterr().out


@needs_ffmpeg
def test_render_with_wrong_length_is_refused(tmp_path, fake):
    pkg = package(tmp_path, breakdown(["code_render", "code_render"]))
    dc.prepare(pkg, False, None, False)
    finish(pkg)
    (pkg / "code" / "remake.mp4").write_bytes(b"old code")
    fake.render_seconds = 1.0
    with pytest.raises(RuntimeError, match="data-duration"):
        dc.render(pkg)
    assert (pkg / "code" / "remake.mp4").read_bytes() == b"old code"  # the good old render stays
    assert not (pkg / "code" / "remake.dang_render.mp4").exists()
