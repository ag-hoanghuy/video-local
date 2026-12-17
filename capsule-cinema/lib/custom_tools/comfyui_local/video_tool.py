"""Local video engines: Wan 2.2 through ComfyUI on this PC (video-local addition).

* ``local-wan-2.2``      Wan 2.2 TI2V-5B: text-to-video or first-frame image-to-video, 720p, up to 5 s (24 fps).
* ``local-wan-2.2-14b``  Wan 2.2 I2V-14B (fp8 + 4-step LoRA): first frame, or first + last frame, 480p, up to 5 s
                          (16 fps). Optional, heavier download; needs a start image.

Same ``_run`` contract as the paid engines, so capsule-cinema and rea-video's remake runner can call them.
No API key, no cost per call, no audio (the remake adds voice and music afterwards).
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any, Optional, Type

from pydantic import BaseModel, Field

from custom_tools.audio_generation.base_tool_compat import BaseTool
from custom_tools.comfyui_local.client import ComfyUIClient, ComfyUIError
from custom_tools.comfyui_local.workflows import (WAN5B_SIZES, WAN14B_SIZES, model_files, size_for, wan22_5b_video,
                                                  wan22_14b_video, wan_length)


class LocalWanVideoSchema(BaseModel):
    prompt: str = Field(..., description="Video prompt: subject, action, camera move")
    output_dir: str = Field(..., description="Output directory")
    generation_type: str = Field("image_to_video", description="text_to_video, image_to_video or first_last_frame")
    aspect_ratio: str = Field("9:16", description="9:16, 16:9, 1:1, 4:3, 3:4")
    image_path: Optional[str] = Field(None, description="First frame")
    start_image_path: Optional[str] = Field(None, description="First frame (alias)")
    end_image_path: Optional[str] = Field(None, description="Last frame (14B engine only)")
    duration: Optional[float] = Field(5, description="Seconds, 1-5")
    output_path: Optional[str] = Field(None, description="Exact output .mp4 path")
    seed: Optional[int] = Field(None, description="Fixed seed")


def _out_path(output_dir: str, output_path: Optional[str], engine: str) -> Path:
    if output_path:
        return Path(output_path).expanduser()
    return Path(output_dir).expanduser() / f"{engine}_{time.strftime('%Y%m%d_%H%M%S')}.mp4"


class _LocalWanBase(BaseTool):
    engine: str = ""
    fps: int = 24
    max_frames: int = 121

    def _run(
        self,
        prompt: str,
        output_dir: str = "output",
        generation_type: str = "image_to_video",
        aspect_ratio: str = "9:16",
        image_path: Optional[str] = None,
        start_image_path: Optional[str] = None,
        end_image_path: Optional[str] = None,
        duration: Optional[float] = 5,
        output_path: Optional[str] = None,
        seed: Optional[int] = None,
        video_paths: Optional[list[str]] = None,
        image_paths: Optional[list[str]] = None,
        images: Optional[list[str]] = None,
        **_: Any,
    ) -> dict[str, Any]:
        if not (prompt or "").strip():
            return {"success": False, "engine": self.engine, "error": "prompt must not be empty"}
        if video_paths:
            return {"success": False, "engine": self.engine,
                    "error": "local Wan engines cannot take reference videos; plan with --strategy frames or text"}
        start = start_image_path or image_path
        notes: list[str] = []
        if generation_type == "text_to_video":
            start, end_image_path = None, None
        if (image_paths or images) and not start:
            notes.append("reference images are not used by Wan; only a first frame is (make one with local-flux2-klein)")
        dest = _out_path(output_dir, output_path, self.engine)
        length = wan_length(duration, self.fps, self.max_frames)
        if duration and float(duration) * self.fps + 1 > self.max_frames:
            notes.append(f"clip capped at {(self.max_frames - 1) / self.fps:.1f} s (model limit)")
        t0 = time.time()
        client = ComfyUIClient()
        try:
            client.ping()
            wf, out_node, model = self._workflow(client, prompt, aspect_ratio, length, start, end_image_path, seed, notes)
            client.run(wf, out_node, dest, timeout=float(os.getenv("COMFYUI_VIDEO_TIMEOUT", "3600")))
        except (ComfyUIError, ValueError) as exc:
            return {"success": False, "engine": self.engine, "error": str(exc)}
        result: dict[str, Any] = {
            "success": True, "engine": self.engine, "provider": "comfyui_local", "model": model,
            "generation_type": generation_type, "output_path": str(dest), "video_path": str(dest),
            "frames": length, "fps": self.fps, "duration": round((length - 1) / self.fps, 2),
            "has_audio": False, "seconds": round(time.time() - t0, 1),
        }
        if notes:
            result["warning"] = "; ".join(notes)
        return result

    def _workflow(self, client, prompt, aspect_ratio, length, start, end, seed, notes):  # pragma: no cover - abstract
        raise NotImplementedError


class LocalWan22VideoGeneratorTool(_LocalWanBase):
    name: str = "Local Wan 2.2 TI2V-5B video generator (ComfyUI)"
    description: str = "Text-to-video or first-frame image-to-video with Wan 2.2 5B in the local ComfyUI."
    args_schema: Type[BaseModel] = LocalWanVideoSchema
    engine: str = "local-wan-2.2"
    fps: int = 24
    max_frames: int = 121

    def _workflow(self, client, prompt, aspect_ratio, length, start, end, seed, notes):
        width, height = size_for(aspect_ratio, WAN5B_SIZES)
        if end:
            notes.append("the 5B engine ignores the last frame; use local-wan-2.2-14b for first+last frame")
        name = client.upload_image(start) if start else None
        wf, out = wan22_5b_video(prompt, width=width, height=height, length=length, start_image=name, seed=seed)
        return wf, out, model_files()["wan5b_unet"]


class LocalWan22_14BVideoGeneratorTool(_LocalWanBase):
    name: str = "Local Wan 2.2 I2V-14B video generator (ComfyUI)"
    description: str = "First-frame or first+last-frame video with Wan 2.2 14B (fp8, 4-step LoRA) in the local ComfyUI."
    args_schema: Type[BaseModel] = LocalWanVideoSchema
    engine: str = "local-wan-2.2-14b"
    fps: int = 16
    max_frames: int = 81

    def _workflow(self, client, prompt, aspect_ratio, length, start, end, seed, notes):
        if not start:
            raise ValueError("local-wan-2.2-14b needs a first frame (image_path); for text-only use local-wan-2.2")
        width, height = size_for(aspect_ratio, WAN14B_SIZES)
        first = client.upload_image(start)
        last = client.upload_image(end) if end else None
        wf, out = wan22_14b_video(prompt, width=width, height=height, length=length, start_image=first,
                                  end_image=last, seed=seed)
        return wf, out, model_files()["wan14b_high"]
