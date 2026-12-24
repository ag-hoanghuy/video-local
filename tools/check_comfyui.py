"""Check the local ComfyUI engines.

    python tools/check_comfyui.py             # send every workflow to ComfyUI and report if it is accepted
    python tools/check_comfyui.py --run       # also generate one test image and one short clip (needs the models)

Without --run nothing is generated beyond validation: ComfyUI checks node names, inputs and model
file names when a workflow is queued, and the queued test is cancelled right away.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "capsule-cinema" / "lib"))
sys.path.insert(0, str(ROOT / "capsule-cinema" / "scripts"))

import requests  # noqa: E402

from custom_tools.comfyui_local import workflows as W  # noqa: E402
from custom_tools.comfyui_local.client import ComfyUIClient, ComfyUIError  # noqa: E402


def _test_image(path: Path) -> Path:
    from PIL import Image

    Image.new("RGB", (512, 896), (180, 140, 100)).save(path)
    return path


def _cancel(client: ComfyUIClient, prompt_id: str) -> None:
    try:
        requests.post(f"{client.base_url}/queue", json={"delete": [prompt_id]}, timeout=10)
        requests.post(f"{client.base_url}/interrupt", json={"prompt_id": prompt_id}, timeout=10)
    except requests.RequestException:
        pass


def validate(client: ComfyUIClient, include_14b: bool, include_edit: bool = False) -> int:
    with tempfile.TemporaryDirectory() as tmp:
        img = client.upload_image(_test_image(Path(tmp) / "check.png"))
    cases = {
        "image: text-to-image (FLUX.2 klein)": W.flux2_klein_image("a red cup on a table", width=720, height=1280),
        "image: edit with 2 references": W.flux2_klein_image("same person, holding the cup", width=720, height=1280,
                                                             reference_images=[img, img]),
        "video: Wan 5B text-to-video": W.wan22_5b_video("a cat walks", width=704, height=1280, length=121),
        "video: Wan 5B image-to-video": W.wan22_5b_video("a cat walks", width=704, height=1280, length=49, start_image=img),
    }
    if include_14b:
        cases["video: Wan 14B image-to-video"] = W.wan22_14b_video("a cat walks", width=480, height=832, length=81,
                                                                    start_image=img)
        cases["video: Wan 14B first+last frame"] = W.wan22_14b_video("a cat walks", width=480, height=832, length=81,
                                                                      start_image=img, end_image=img)
    if include_edit:
        cases["image: Qwen Image Edit"] = W.qwen_edit_image("the cup of Picture 1 on a table", width=720, height=1280, reference_images=[img])
    bad = 0
    for label, (wf, _) in cases.items():
        try:
            pid = client.queue(wf)
            _cancel(client, pid)
            print(f"  OK   {label}")
        except ComfyUIError as exc:
            bad += 1
            print(f"  FAIL {label}: {exc}")
    return bad


def run_for_real() -> int:
    from custom_tools.comfyui_local.image_tool import LocalFlux2ImageGeneratorTool
    from custom_tools.comfyui_local.video_tool import LocalWan22VideoGeneratorTool

    out = ROOT / "output" / "check"
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    img = LocalFlux2ImageGeneratorTool()._run(prompt="A young woman in a white shirt smiles at the camera on a sunny balcony, photo",
                                              output_path=str(out / "check_image.png"))
    print(f"  image: {'OK ' + img['output_path'] if img.get('success') else 'FAIL ' + img.get('error', '')} ({time.time() - t0:.0f} s)")
    if not img.get("success"):
        return 1
    t0 = time.time()
    vid = LocalWan22VideoGeneratorTool()._run(prompt="She waves her hand slowly, gentle breeze, handheld camera",
                                              output_dir=str(out), image_path=img["output_path"], duration=2,
                                              output_path=str(out / "check_video.mp4"))
    print(f"  video: {'OK ' + vid['output_path'] if vid.get('success') else 'FAIL ' + vid.get('error', '')} ({time.time() - t0:.0f} s)")
    return 0 if vid.get("success") else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run", action="store_true", help="also generate one image and one 2 s clip")
    ap.add_argument("--with-14b", action="store_true", help="also check the optional Wan 14B workflows")
    ap.add_argument("--with-edit", action="store_true", help="also check the optional Qwen Image Edit workflow")
    args = ap.parse_args()
    try:
        from env_loader import load_video_agent_env

        load_video_agent_env(ROOT / "capsule-cinema")
    except ImportError:
        pass
    client = ComfyUIClient()
    try:
        stats = client.ping()
    except ComfyUIError as exc:
        print(exc)
        return 2
    dev = (stats.get("devices") or [{}])[0]
    print(f"ComfyUI {stats.get('system', {}).get('comfyui_version', '?')} at {client.base_url}, device: {dev.get('name', '?')}")
    bad = validate(client, args.with_14b, args.with_edit)
    if bad:
        print(f"{bad} workflow(s) rejected: usually a model file is missing (run setup.bat again)")
        return 1
    if args.run:
        return run_for_real()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
