"""ComfyUI API-format workflows used by the local engines (video-local addition).

Built from ComfyUI's own templates (comfyui-workflow-templates):
  * image_flux2_klein_text_to_image / image_flux2_klein_image_edit_4b_distilled
  * image_qwen_image_edit_2511 (4-step Lightning checkpoint)
  * video_wan2_2_5B_ti2v
  * video_wan2_2_14B_i2v (4-step LightX2V LoRAs)
Model file names can be changed with environment variables (see config/models.json).
"""

from __future__ import annotations

import os
import random
from typing import Any

Workflow = dict[str, dict[str, Any]]

WAN_NEGATIVE = ("色调艳丽，过曝，静态，细节模糊不清，字幕，风格，作品，画作，画面，静止，整体发灰，最差质量，低质量，JPEG压缩残留，"
                "丑陋的，残缺的，多余的手指，画得不好的手部，画得不好的脸部，畸形的，毁容的，形态畸形的肢体，手指融合，静止不动的画面，"
                "杂乱的背景，三条腿，背景人很多，倒着走")


def _env(name: str, default: str) -> str:
    return (os.getenv(name) or default).strip()


def model_files() -> dict[str, str]:
    return {
        "flux2_unet": _env("LOCAL_FLUX2_UNET", "flux-2-klein-4b.safetensors"),
        "flux2_text": _env("LOCAL_FLUX2_TEXT_ENCODER", "qwen_3_4b.safetensors"),
        "flux2_vae": _env("LOCAL_FLUX2_VAE", "flux2-vae.safetensors"),
        "qwen_edit_unet": _env("LOCAL_QWEN_EDIT_UNET", "qwen_image_edit_2511_fp8_e4m3fn_scaled_lightning_comfyui_4steps_v1.0.safetensors"),
        "qwen_edit_text": _env("LOCAL_QWEN_EDIT_TEXT_ENCODER", "qwen_2.5_vl_7b_fp8_scaled.safetensors"),
        "qwen_edit_vae": _env("LOCAL_QWEN_EDIT_VAE", "qwen_image_vae.safetensors"),
        "wan5b_unet": _env("LOCAL_WAN5B_UNET", "wan2.2_ti2v_5B_fp16.safetensors"),
        "wan_text": _env("LOCAL_WAN_TEXT_ENCODER", "umt5_xxl_fp8_e4m3fn_scaled.safetensors"),
        "wan22_vae": _env("LOCAL_WAN22_VAE", "wan2.2_vae.safetensors"),
        "wan21_vae": _env("LOCAL_WAN21_VAE", "wan_2.1_vae.safetensors"),
        "wan14b_high": _env("LOCAL_WAN14B_HIGH", "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors"),
        "wan14b_low": _env("LOCAL_WAN14B_LOW", "wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors"),
        "wan14b_lora_high": _env("LOCAL_WAN14B_LORA_HIGH", "wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors"),
        "wan14b_lora_low": _env("LOCAL_WAN14B_LORA_LOW", "wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors"),
    }


# ---------------------------------------------------------------------------- sizes
IMAGE_SIZES = {"9:16": (720, 1280), "16:9": (1280, 720), "1:1": (1024, 1024), "4:3": (1152, 864), "3:4": (864, 1152),
               "21:9": (1344, 576), "2:3": (832, 1248), "3:2": (1248, 832)}
WAN5B_SIZES = {"9:16": (704, 1280), "16:9": (1280, 704), "1:1": (960, 960), "4:3": (1088, 832), "3:4": (832, 1088)}
WAN14B_SIZES = {"9:16": (480, 832), "16:9": (832, 480), "1:1": (640, 640), "4:3": (736, 544), "3:4": (544, 736)}


def size_for(aspect_ratio: str | None, table: dict[str, tuple[int, int]], default: str = "9:16") -> tuple[int, int]:
    return table.get((aspect_ratio or default).strip(), table[default])


def wan_length(duration: float | int | None, fps: int, max_frames: int) -> int:
    """Frame count for a clip: Wan wants 4k+1 frames, capped at the model's native length."""
    seconds = float(duration or 5)
    frames = int(round(seconds * fps)) + 1
    frames = max(5, min(max_frames, frames))
    return (frames - 1) // 4 * 4 + 1


def new_seed() -> int:
    return random.randint(1, 2**48)


# ---------------------------------------------------------------------------- image: FLUX.2 klein 4B
def flux2_klein_image(prompt: str, *, width: int, height: int, reference_images: list[str] | None = None,
                      seed: int | None = None, steps: int = 4, prefix: str = "video-local/image") -> tuple[Workflow, str]:
    """Text-to-image, or reference edit when ``reference_images`` (names already uploaded) are given.

    Each reference is VAE-encoded and attached with ReferenceLatent to both the positive and the
    zeroed negative conditioning, exactly as the official klein edit template does.
    Returns (workflow, id of the SaveImage node).
    """
    m = model_files()
    wf: Workflow = {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": m["flux2_unet"], "weight_dtype": "default"}},
        "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": m["flux2_text"], "type": "flux2", "device": "default"}},
        "vae": {"class_type": "VAELoader", "inputs": {"vae_name": m["flux2_vae"]}},
        "pos": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["clip", 0]}},
        "neg": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["pos", 0]}},
    }
    pos, neg = ["pos", 0], ["neg", 0]
    for i, name in enumerate(reference_images or []):
        wf[f"ref{i}_load"] = {"class_type": "LoadImage", "inputs": {"image": name}}
        wf[f"ref{i}_scale"] = {"class_type": "ImageScaleToTotalPixels",
                               "inputs": {"image": [f"ref{i}_load", 0], "upscale_method": "nearest-exact",
                                          "megapixels": 1.0, "resolution_steps": 1}}
        wf[f"ref{i}_enc"] = {"class_type": "VAEEncode", "inputs": {"pixels": [f"ref{i}_scale", 0], "vae": ["vae", 0]}}
        wf[f"ref{i}_pos"] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": pos, "latent": [f"ref{i}_enc", 0]}}
        wf[f"ref{i}_neg"] = {"class_type": "ReferenceLatent", "inputs": {"conditioning": neg, "latent": [f"ref{i}_enc", 0]}}
        pos, neg = [f"ref{i}_pos", 0], [f"ref{i}_neg", 0]
    wf.update({
        "latent": {"class_type": "EmptyFlux2LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "sched": {"class_type": "Flux2Scheduler", "inputs": {"steps": steps, "width": width, "height": height}},
        "sampler": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "noise": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed or new_seed()}},
        "guider": {"class_type": "CFGGuider", "inputs": {"model": ["unet", 0], "positive": pos, "negative": neg, "cfg": 1.0}},
        "sample": {"class_type": "SamplerCustomAdvanced",
                   "inputs": {"noise": ["noise", 0], "guider": ["guider", 0], "sampler": ["sampler", 0],
                              "sigmas": ["sched", 0], "latent_image": ["latent", 0]}},
        "decode": {"class_type": "VAEDecode", "inputs": {"samples": ["sample", 0], "vae": ["vae", 0]}},
        "save": {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": prefix}},
    })
    return wf, "save"


# ---------------------------------------------------------------------------- image: Qwen-Image-Edit-2511
def qwen_edit_image(prompt: str, *, width: int, height: int, reference_images: list[str], seed: int | None = None,
                    steps: int = 4, prefix: str = "video-local/edit") -> tuple[Workflow, str]:
    """A new picture that keeps the people and objects of 1-3 reference images (names already uploaded).

    The references are called "Picture 1", "Picture 2"... in the prompt. The canvas starts empty at the wanted size,
    so the references guide identity, not framing.
    """
    m = model_files()
    wf: Workflow = {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": m["qwen_edit_unet"], "weight_dtype": "default"}},
        "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": m["qwen_edit_text"], "type": "qwen_image", "device": "default"}},
        "vae": {"class_type": "VAELoader", "inputs": {"vae_name": m["qwen_edit_vae"]}},
        "shift": {"class_type": "ModelSamplingAuraFlow", "inputs": {"model": ["unet", 0], "shift": 3.1}},
        "norm": {"class_type": "CFGNorm", "inputs": {"model": ["shift", 0], "strength": 1.0}},
    }
    refs = {}
    for i, name in enumerate(reference_images, 1):
        wf[f"ref{i}"] = {"class_type": "LoadImage", "inputs": {"image": name}}
        refs[f"image{i}"] = [f"ref{i}", 0]
    for key, text in (("pos", prompt), ("neg", "")):
        wf[f"{key}_enc"] = {"class_type": "TextEncodeQwenImageEditPlus",
                            "inputs": {"clip": ["clip", 0], "prompt": text, "vae": ["vae", 0], **refs}}
        wf[key] = {"class_type": "FluxKontextMultiReferenceLatentMethod",
                   "inputs": {"conditioning": [f"{key}_enc", 0], "reference_latents_method": "index_timestep_zero"}}
    wf.update({
        "latent": {"class_type": "EmptySD3LatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "sample": {"class_type": "KSampler",
                   "inputs": {"model": ["norm", 0], "seed": seed or new_seed(), "steps": steps, "cfg": 1.0,
                              "sampler_name": "euler", "scheduler": "simple", "positive": ["pos", 0], "negative": ["neg", 0],
                              "latent_image": ["latent", 0], "denoise": 1.0}},
        "decode": {"class_type": "VAEDecode", "inputs": {"samples": ["sample", 0], "vae": ["vae", 0]}},
        "save": {"class_type": "SaveImage", "inputs": {"images": ["decode", 0], "filename_prefix": prefix}},
    })
    return wf, "save"


# ---------------------------------------------------------------------------- video helpers
def _video_out(wf: Workflow, images: list[Any], fps: int, prefix: str) -> str:
    wf["video"] = {"class_type": "CreateVideo", "inputs": {"images": images, "fps": float(fps)}}
    wf["save"] = {"class_type": "SaveVideo",
                  "inputs": {"video": ["video", 0], "filename_prefix": prefix, "format": "mp4", "format.codec": "h264"}}
    return "save"


# ---------------------------------------------------------------------------- video: Wan 2.2 TI2V-5B
def wan22_5b_video(prompt: str, *, width: int, height: int, length: int, start_image: str | None = None,
                   negative: str = WAN_NEGATIVE, seed: int | None = None, steps: int = 20, cfg: float = 5.0,
                   fps: int = 24, prefix: str = "video-local/wan5b") -> tuple[Workflow, str]:
    """Text-to-video, or image-to-video when ``start_image`` (an uploaded name) is given."""
    m = model_files()
    wf: Workflow = {
        "unet": {"class_type": "UNETLoader", "inputs": {"unet_name": m["wan5b_unet"], "weight_dtype": "default"}},
        "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": m["wan_text"], "type": "wan", "device": "default"}},
        "vae": {"class_type": "VAELoader", "inputs": {"vae_name": m["wan22_vae"]}},
        "shift": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["unet", 0], "shift": 8.0}},
        "pos": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["clip", 0]}},
        "neg": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["clip", 0]}},
        "latent": {"class_type": "Wan22ImageToVideoLatent",
                   "inputs": {"vae": ["vae", 0], "width": width, "height": height, "length": length, "batch_size": 1}},
        "sample": {"class_type": "KSampler",
                   "inputs": {"model": ["shift", 0], "seed": seed or new_seed(), "steps": steps, "cfg": cfg,
                              "sampler_name": "uni_pc", "scheduler": "simple", "positive": ["pos", 0],
                              "negative": ["neg", 0], "latent_image": ["latent", 0], "denoise": 1.0}},
        "decode": {"class_type": "VAEDecode", "inputs": {"samples": ["sample", 0], "vae": ["vae", 0]}},
    }
    if start_image:
        wf["start"] = {"class_type": "LoadImage", "inputs": {"image": start_image}}
        wf["latent"]["inputs"]["start_image"] = ["start", 0]
    return wf, _video_out(wf, ["decode", 0], fps, prefix)


# ---------------------------------------------------------------------------- video: Wan 2.2 14B i2v (optional)
def wan22_14b_video(prompt: str, *, width: int, height: int, length: int, start_image: str,
                    end_image: str | None = None, negative: str = WAN_NEGATIVE, seed: int | None = None,
                    fps: int = 16, prefix: str = "video-local/wan14b") -> tuple[Workflow, str]:
    """Image-to-video (or first+last frame) with the 14B high/low-noise pair and 4-step LightX2V LoRAs."""
    m = model_files()
    seed = seed or new_seed()
    wf: Workflow = {
        "high": {"class_type": "UNETLoader", "inputs": {"unet_name": m["wan14b_high"], "weight_dtype": "default"}},
        "low": {"class_type": "UNETLoader", "inputs": {"unet_name": m["wan14b_low"], "weight_dtype": "default"}},
        "lora_high": {"class_type": "LoraLoaderModelOnly",
                      "inputs": {"model": ["high", 0], "lora_name": m["wan14b_lora_high"], "strength_model": 1.0}},
        "lora_low": {"class_type": "LoraLoaderModelOnly",
                     "inputs": {"model": ["low", 0], "lora_name": m["wan14b_lora_low"], "strength_model": 1.0}},
        "shift_high": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["lora_high", 0], "shift": 5.0}},
        "shift_low": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["lora_low", 0], "shift": 5.0}},
        "clip": {"class_type": "CLIPLoader", "inputs": {"clip_name": m["wan_text"], "type": "wan", "device": "default"}},
        "vae": {"class_type": "VAELoader", "inputs": {"vae_name": m["wan21_vae"]}},
        "pos": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["clip", 0]}},
        "neg": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["clip", 0]}},
        "start": {"class_type": "LoadImage", "inputs": {"image": start_image}},
    }
    cond_inputs = {"positive": ["pos", 0], "negative": ["neg", 0], "vae": ["vae", 0], "width": width,
                   "height": height, "length": length, "batch_size": 1, "start_image": ["start", 0]}
    if end_image:
        wf["end"] = {"class_type": "LoadImage", "inputs": {"image": end_image}}
        wf["cond"] = {"class_type": "WanFirstLastFrameToVideo", "inputs": {**cond_inputs, "end_image": ["end", 0]}}
    else:
        wf["cond"] = {"class_type": "WanImageToVideo", "inputs": cond_inputs}
    common = {"cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "steps": 4,
              "positive": ["cond", 0], "negative": ["cond", 1]}
    wf["pass1"] = {"class_type": "KSamplerAdvanced",
                   "inputs": {**common, "model": ["shift_high", 0], "add_noise": "enable", "noise_seed": seed,
                              "latent_image": ["cond", 2], "start_at_step": 0, "end_at_step": 2,
                              "return_with_leftover_noise": "enable"}}
    wf["pass2"] = {"class_type": "KSamplerAdvanced",
                   "inputs": {**common, "model": ["shift_low", 0], "add_noise": "disable", "noise_seed": 0,
                              "latent_image": ["pass1", 0], "start_at_step": 2, "end_at_step": 10000,
                              "return_with_leftover_noise": "disable"}}
    wf["decode"] = {"class_type": "VAEDecode", "inputs": {"samples": ["pass2", 0], "vae": ["vae", 0]}}
    return wf, _video_out(wf, ["decode", 0], fps, prefix)
