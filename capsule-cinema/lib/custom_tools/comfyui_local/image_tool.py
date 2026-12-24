"""Local image engines through ComfyUI on this PC (video-local addition): FLUX.2 klein 4B, and Qwen-Image-Edit-2511.

Engine key: ``local-flux2-klein``. Text-to-image, and reference editing with 1-4 images
(keeps a face, an outfit or a product from the references). No API key, no cost per call.
"""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any, Optional, Type

from pydantic import BaseModel, Field

from custom_tools.audio_generation.base_tool_compat import BaseTool
from custom_tools.comfyui_local.client import ComfyUIClient, ComfyUIError
from custom_tools.comfyui_local.workflows import IMAGE_SIZES, flux2_klein_image, model_files, qwen_edit_image, size_for

ENGINE = "local-flux2-klein"
MAX_REFERENCES = 4


class LocalFlux2ImageSchema(BaseModel):
    prompt: str = Field(..., description="Image prompt (English or Vietnamese/Chinese both work; English is safest)")
    output_path: str = Field(..., description="Local output image path (.png)")
    aspect_ratio: str = Field("9:16", description="9:16, 16:9, 1:1, 4:3, 3:4, 2:3, 3:2, 21:9")
    reference_image_path: Optional[str] = Field(None, description="One reference image (face, outfit, product, layout)")
    reference_image_paths: Optional[list[str]] = Field(None, description="Up to 4 reference images")
    seed: Optional[int] = Field(None, description="Fixed seed to repeat a result")
    steps: int = Field(4, description="Sampling steps; 4 for the distilled klein model")


class LocalFlux2ImageGeneratorTool(BaseTool):
    name: str = "Local FLUX.2 klein image generator (ComfyUI)"
    description: str = "Generate or edit one image with FLUX.2 klein 4B in the local ComfyUI and save it."
    args_schema: Type[BaseModel] = LocalFlux2ImageSchema

    def _run(
        self,
        prompt: str,
        output_path: str,
        aspect_ratio: str = "9:16",
        reference_image_path: Optional[str] = None,
        reference_image_paths: Optional[list[str]] = None,
        seed: Optional[int] = None,
        steps: int = 4,
        quality: str = "high",
        **_: Any,
    ) -> dict[str, Any]:
        del quality
        if not (prompt or "").strip():
            return {"success": False, "error": "prompt must not be empty"}
        refs = [p for p in ([reference_image_path] if reference_image_path else []) + list(reference_image_paths or []) if p]
        refs = list(dict.fromkeys(refs))
        dropped = refs[MAX_REFERENCES:]
        refs = refs[:MAX_REFERENCES]
        width, height = size_for(aspect_ratio, IMAGE_SIZES)
        dest = Path(output_path).expanduser()
        if not dest.suffix:
            dest = dest.with_suffix(".png")
        t0 = time.time()
        client = ComfyUIClient()
        try:
            client.ping()
            names = [client.upload_image(p) for p in refs]
            wf, out_node = flux2_klein_image(prompt, width=width, height=height, reference_images=names,
                                             seed=seed, steps=steps)
            client.run(wf, out_node, dest, timeout=float(os.getenv("COMFYUI_IMAGE_TIMEOUT", "900")))
        except ComfyUIError as exc:
            return {"success": False, "engine": ENGINE, "error": str(exc)}
        result: dict[str, Any] = {
            "success": True, "engine": ENGINE, "provider": "comfyui_local", "model": model_files()["flux2_unet"],
            "output_path": str(dest), "image_path": str(dest), "width": width, "height": height,
            "mode": "reference_edit" if refs else "text_to_image", "reference_images": refs,
            "seconds": round(time.time() - t0, 1),
        }
        if dropped:
            result["warning"] = f"only the first {MAX_REFERENCES} reference images were used; dropped: {dropped}"
        return result


class LocalQwenImageEditTool(BaseTool):
    """Same call as the FLUX tool, but at least one reference image is required (the first 3 are used)."""

    name: str = "Local Qwen-Image-Edit-2511 (ComfyUI)"
    description: str = "Draw a new image that keeps the person or product of 1-3 reference images, and save it."
    args_schema: Type[BaseModel] = LocalFlux2ImageSchema

    def _run(self, prompt: str, output_path: str, aspect_ratio: str = "9:16", reference_image_paths: Optional[list[str]] = None,
             seed: Optional[int] = None, **_: Any) -> dict[str, Any]:
        engine = "local-qwen-image-edit"
        refs = list(dict.fromkeys(p for p in reference_image_paths or [] if p))[:3]
        if not (prompt or "").strip() or not refs:
            return {"success": False, "engine": engine, "error": "needs a prompt and at least one reference image"}
        # our prompts say "reference image 2"; this model knows its inputs as "Picture 2"
        prompt = re.sub(r"\b(?:reference )?image (\d)\b", r"Picture \1", prompt)
        width, height = size_for(aspect_ratio, IMAGE_SIZES)
        dest, t0, client = Path(output_path).expanduser(), time.time(), ComfyUIClient()
        try:
            client.ping()
            wf, out_node = qwen_edit_image(prompt, width=width, height=height, reference_images=[client.upload_image(p) for p in refs], seed=seed)
            client.run(wf, out_node, dest, timeout=float(os.getenv("COMFYUI_IMAGE_TIMEOUT", "900")))
        except ComfyUIError as exc:
            return {"success": False, "engine": engine, "error": str(exc)}
        return {"success": True, "engine": engine, "provider": "comfyui_local", "model": model_files()["qwen_edit_unet"],
                "output_path": str(dest), "image_path": str(dest), "width": width, "height": height, "reference_images": refs,
                "seconds": round(time.time() - t0, 1)}
