"""Tests for the local ComfyUI engines, against a fake ComfyUI (no GPU, no models).

Run with capsule-cinema's Python:  capsule-cinema\\.venv\\Scripts\\python.exe -m pytest tests
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "capsule-cinema"
sys.path[:0] = [str(CAP / "lib"), str(CAP / "scripts"), str(Path(__file__).parent)]

from fake_comfyui import FakeComfyUI, tiny_mp4  # noqa: E402


@pytest.fixture()
def comfy(monkeypatch):
    with FakeComfyUI(mp4_bytes=tiny_mp4()) as fake:
        monkeypatch.setenv("COMFYUI_URL", fake.url)
        yield fake


@pytest.fixture()
def img(tmp_path):
    from PIL import Image

    p = tmp_path / "ref.png"
    Image.new("RGB", (64, 112), (10, 20, 30)).save(p)
    return p


def classes(wf: dict) -> list[str]:
    return [n["class_type"] for n in wf.values()]


# ----------------------------------------------------------------------------- image
def test_image_text_to_image(comfy, tmp_path):
    from custom_tools.comfyui_local.image_tool import LocalFlux2ImageGeneratorTool

    out = tmp_path / "a.png"
    res = LocalFlux2ImageGeneratorTool()._run(prompt="a cup", output_path=str(out), aspect_ratio="9:16")
    assert res["success"] and out.is_file() and out.read_bytes() == comfy.png
    assert res["mode"] == "text_to_image" and (res["width"], res["height"]) == (720, 1280)
    assert "ReferenceLatent" not in classes(comfy.last) and comfy.uploads == []
    assert comfy.last["pos"]["inputs"]["text"] == "a cup"


def test_image_reference_edit_keeps_order_and_limit(comfy, tmp_path, img):
    from custom_tools.comfyui_local.image_tool import LocalFlux2ImageGeneratorTool

    refs = [str(img)] * 1 + [str(tmp_path / f"r{i}.png") for i in range(5)]
    for p in refs[1:]:
        Path(p).write_bytes(img.read_bytes())
    res = LocalFlux2ImageGeneratorTool()._run(prompt="same woman", output_path=str(tmp_path / "b"), aspect_ratio="1:1",
                                             reference_image_paths=refs)
    assert res["success"] and res["mode"] == "reference_edit"
    assert res["output_path"].endswith("b.png") and len(comfy.uploads) == 4 and "warning" in res
    assert classes(comfy.last).count("ReferenceLatent") == 8  # positive + negative for each of 4 refs
    assert comfy.last["guider"]["inputs"]["positive"] == ["ref3_pos", 0]


def test_image_tool_reports_comfyui_down(monkeypatch, tmp_path):
    from custom_tools.comfyui_local.image_tool import LocalFlux2ImageGeneratorTool

    monkeypatch.setenv("COMFYUI_URL", "http://127.0.0.1:9")
    res = LocalFlux2ImageGeneratorTool()._run(prompt="x", output_path=str(tmp_path / "x.png"))
    assert res["success"] is False and "start-comfyui.bat" in res["error"]


def test_rejected_workflow_names_the_node(monkeypatch, tmp_path):
    from custom_tools.comfyui_local.image_tool import LocalFlux2ImageGeneratorTool

    with FakeComfyUI(fail="reject") as fake:
        monkeypatch.setenv("COMFYUI_URL", fake.url)
        res = LocalFlux2ImageGeneratorTool()._run(prompt="x", output_path=str(tmp_path / "x.png"))
    assert res["success"] is False and "UNETLoader" in res["error"] and "not in list" in res["error"].lower()


def test_runtime_error_is_reported(monkeypatch, tmp_path):
    from custom_tools.comfyui_local.video_tool import LocalWan22VideoGeneratorTool

    with FakeComfyUI(fail="runtime") as fake:
        monkeypatch.setenv("COMFYUI_URL", fake.url)
        res = LocalWan22VideoGeneratorTool()._run(prompt="x", output_dir=str(tmp_path), generation_type="text_to_video")
    assert res["success"] is False and "out of memory" in res["error"]


# ----------------------------------------------------------------------------- video
def test_qwen_edit_uses_references_as_pictures(comfy, tmp_path, img):
    from custom_tools.comfyui_local.image_tool import LocalQwenImageEditTool

    r = LocalQwenImageEditTool()._run(prompt="the cup of reference image 2 held by the man of image 1", output_path=str(tmp_path / "o.png"),
                                      reference_image_paths=[str(img)])
    assert r["success"], r
    wf = comfy.last
    assert wf["pos_enc"]["inputs"]["prompt"] == "the cup of Picture 2 held by the man of Picture 1"
    assert wf["pos_enc"]["inputs"]["image1"] == ["ref1", 0] and wf["sample"]["inputs"]["steps"] == 4
    assert not LocalQwenImageEditTool()._run(prompt="x", output_path=str(tmp_path / "p.png"))["success"]


def test_wan5b_image_to_video(comfy, tmp_path, img):
    from custom_tools.comfyui_local.video_tool import LocalWan22VideoGeneratorTool

    res = LocalWan22VideoGeneratorTool()._run(prompt="she waves", output_dir=str(tmp_path), image_path=str(img),
                                              duration=3, aspect_ratio="9:16")
    assert res["success"] and Path(res["output_path"]).read_bytes() == tiny_mp4()
    wf = comfy.last
    assert wf["latent"]["inputs"]["length"] == 73 and wf["latent"]["inputs"]["start_image"] == ["start", 0]
    assert (wf["latent"]["inputs"]["width"], wf["latent"]["inputs"]["height"]) == (704, 1280)
    assert wf["video"]["inputs"]["fps"] == 24.0 and res["duration"] == 3.0 and res["has_audio"] is False


def test_wan5b_text_to_video_caps_length(comfy, tmp_path, img):
    from custom_tools.comfyui_local.video_tool import LocalWan22VideoGeneratorTool

    res = LocalWan22VideoGeneratorTool()._run(prompt="city at night", output_dir=str(tmp_path), duration=12,
                                              generation_type="text_to_video", image_path=str(img))
    assert res["success"] and "start" not in comfy.last and comfy.uploads == []
    assert comfy.last["latent"]["inputs"]["length"] == 121 and "capped" in res["warning"]


def test_wan5b_refuses_reference_video(comfy, tmp_path):
    from custom_tools.comfyui_local.video_tool import LocalWan22VideoGeneratorTool

    res = LocalWan22VideoGeneratorTool()._run(prompt="x", output_dir=str(tmp_path), video_paths=["a.mp4"])
    assert res["success"] is False and "reference videos" in res["error"] and comfy.prompts == {}


def test_wan5b_ignores_last_frame_with_warning(comfy, tmp_path, img):
    from custom_tools.comfyui_local.video_tool import LocalWan22VideoGeneratorTool

    res = LocalWan22VideoGeneratorTool()._run(prompt="x", output_dir=str(tmp_path), generation_type="first_last_frame",
                                              start_image_path=str(img), end_image_path=str(img))
    assert res["success"] and "last frame" in res["warning"] and len(comfy.uploads) == 1


def test_wan14b_first_last_frame(comfy, tmp_path, img):
    from custom_tools.comfyui_local.video_tool import LocalWan22_14BVideoGeneratorTool

    out = tmp_path / "x.mp4"
    res = LocalWan22_14BVideoGeneratorTool()._run(prompt="x", output_dir=str(tmp_path), start_image_path=str(img),
                                                  end_image_path=str(img), duration=5, output_path=str(out))
    assert res["success"] and out.is_file() and len(comfy.uploads) == 2
    assert "WanFirstLastFrameToVideo" in classes(comfy.last) and comfy.last["cond"]["inputs"]["length"] == 81
    assert comfy.last["pass1"]["inputs"]["end_at_step"] == comfy.last["pass2"]["inputs"]["start_at_step"] == 2


def test_wan14b_needs_first_frame(comfy, tmp_path):
    from custom_tools.comfyui_local.video_tool import LocalWan22_14BVideoGeneratorTool

    res = LocalWan22_14BVideoGeneratorTool()._run(prompt="x", output_dir=str(tmp_path), generation_type="text_to_video")
    assert res["success"] is False and "first frame" in res["error"]


@pytest.mark.parametrize("seconds,frames", [(1, 25), (2, 49), (5, 121), (0.5, 13), (None, 121)])
def test_wan_length_is_4k_plus_1(seconds, frames):
    from custom_tools.comfyui_local.workflows import wan_length

    assert wan_length(seconds, 24, 121) == frames and (frames - 1) % 4 == 0


# ----------------------------------------------------------------------------- capsule-cinema wiring
def test_capsule_registry_sees_local_engines():
    from custom_tools.video_generation import video_generation_tool as vgt
    from src.video_engines import get_engine_spec, normalize_engine_name

    engines = vgt.registered_video_engines()
    assert engines["local-wan-2.2"] == "LocalWan22VideoGeneratorTool"
    assert engines["local-wan-2.2-14b"] == "LocalWan22_14BVideoGeneratorTool"
    assert type(vgt.resolve_video_tool("local-wan-2.2")).__name__ == "LocalWan22VideoGeneratorTool"
    assert normalize_engine_name("local_wan22") == "local-wan-2.2"
    spec = get_engine_spec("local-wan-2.2")
    assert spec.duration_range == (1, 5) and spec.prompt_language == "en"
    assert "seedance2.0" in engines  # the paid engines are still there


def test_capsule_image_dispatch_uses_local_default(comfy, tmp_path, monkeypatch):
    monkeypatch.setenv("CAPSULE_CINEMA_DEFAULT_IMAGE_ENGINE", "local-flux2-klein")
    from custom_tools.image_generation import image_generation_tool as igt
    from src.video_generation_config import get_default_image_engine

    assert get_default_image_engine() == "local-flux2-klein"
    tool = igt._tool_for_engine("local-flux2-klein")
    assert type(tool).__name__ == "LocalFlux2ImageGeneratorTool"
    res = tool._run(prompt="x", output_path=str(tmp_path / "y.png"))
    assert res["success"]


def test_reference_image_tool_default_engine(monkeypatch):
    monkeypatch.setenv("CAPSULE_CINEMA_DEFAULT_IMAGE_ENGINE", "local-flux2-klein")
    from custom_tools.image_generation.reference_image_tool import ReferenceImageInput

    assert ReferenceImageInput(reference_design={}, output_dir="x").engine == "local-flux2-klein"


def test_run_video_engine_wraps_result(comfy, tmp_path, img):
    from custom_tools.video_generation import video_generation_tool as vgt

    res = vgt.run_video_engine("local-wan-2.2", "image_to_video", prompt="x", output_dir=str(tmp_path),
                               image_path=str(img), duration=2, aspect_ratio="9:16")
    assert res["success"] and Path(res["output_path"]).is_file()


def test_remake_runner_runs_a_local_unit_job(comfy, tmp_path, img):
    """The job shape rea-video's build_remake_jobs writes, run by capsule-cinema's remake runner."""
    from src import remake_runner

    run_dir = CAP / "output" / "pytest_local_remake"
    jobs = {"breakdown": str(tmp_path / "breakdown.json"), "capsule_root": str(CAP), "run_dir": str(run_dir),
            "engine": "local-wan-2.2", "strategy": "frames",
            "jobs": [{"shot": 1, "id": "G1", "unit": "G1", "part": 1, "parts": 1, "shots": [1],
                      "executor": "capsule_cinema", "label": "ai", "strategy": "frames", "bookend": False, "images": [],
                      "params": {"prompt": "she waves", "output_dir": str(run_dir / "G1"),
                                 "generation_type": "image_to_video", "engine": "local-wan-2.2",
                                 "aspect_ratio": "9:16", "duration": 3, "image_path": str(img)},
                      "trim_to": 2.8, "prompt_source": "final"}]}
    jf = tmp_path / "jobs.json"
    jf.write_text(json.dumps(jobs), encoding="utf-8")
    try:
        failed = remake_runner.run_jobs(jf, CAP)
        results = json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))
        assert failed == 0 and Path(results["results"]["G1"]["video"]).is_file()
        assert results["results"]["G1"]["video"].endswith("G1.mp4")
    finally:
        import shutil

        shutil.rmtree(run_dir, ignore_errors=True)


def test_rea_video_knows_local_models():
    import yaml

    doc = yaml.safe_load((ROOT / "rea-video/rea_video/capabilities/models/local-comfyui.yaml").read_text(encoding="utf-8"))
    ids = {m["id"]: m for m in doc["models"]}
    assert ids["local-wan-2.2"]["limits"]["duration_s"]["max"] == 5
    from src.video_engines import get_engine_spec

    for key in ids:  # every rea-video model id has a capsule-cinema engine of the same name
        assert get_engine_spec(key) is not None
