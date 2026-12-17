"""Small HTTP client for a ComfyUI server running on this PC (video-local addition).

Only the stable public routes are used: /system_stats, /upload/image, /prompt,
/history/<id>, /view. No API key, nothing leaves the machine.
"""

from __future__ import annotations

import mimetypes
import os
import time
import uuid
from pathlib import Path
from typing import Any, Iterable

import requests

DEFAULT_URL = "http://127.0.0.1:8188"


class ComfyUIError(RuntimeError):
    """A readable failure from ComfyUI (not running, bad workflow, node error, timeout)."""


def comfyui_url() -> str:
    return (os.getenv("COMFYUI_URL") or DEFAULT_URL).rstrip("/")


class ComfyUIClient:
    def __init__(self, base_url: str | None = None, *, poll_seconds: float = 2.0) -> None:
        self.base_url = (base_url or comfyui_url()).rstrip("/")
        self.poll_seconds = poll_seconds
        self.client_id = uuid.uuid4().hex

    # ------------------------------------------------------------------ basics
    def ping(self, timeout: float = 5.0) -> dict[str, Any]:
        try:
            r = requests.get(f"{self.base_url}/system_stats", timeout=timeout)
            r.raise_for_status()
            return r.json()
        except requests.RequestException as exc:
            raise ComfyUIError(
                f"ComfyUI is not running at {self.base_url} ({exc.__class__.__name__}). "
                "Start it with start-comfyui.bat, then try again."
            ) from exc

    def upload_image(self, path: str | Path) -> str:
        """Upload a local image to ComfyUI's input folder; returns the name LoadImage expects."""
        p = Path(path).expanduser()
        if not p.is_file():
            raise ComfyUIError(f"image not found: {p}")
        mime = mimetypes.guess_type(p.name)[0] or "image/png"
        name = f"vl_{uuid.uuid4().hex[:10]}{p.suffix.lower() or '.png'}"
        with p.open("rb") as fh:
            r = requests.post(
                f"{self.base_url}/upload/image",
                files={"image": (name, fh, mime)},
                data={"overwrite": "true", "type": "input"},
                timeout=120,
            )
        if r.status_code != 200:
            raise ComfyUIError(f"upload of {p.name} failed: HTTP {r.status_code} {r.text[:300]}")
        info = r.json()
        sub = info.get("subfolder") or ""
        return f"{sub}/{info['name']}" if sub else info["name"]

    def queue(self, workflow: dict[str, Any]) -> str:
        r = requests.post(f"{self.base_url}/prompt", json={"prompt": workflow, "client_id": self.client_id}, timeout=60)
        if r.status_code != 200:
            raise ComfyUIError(f"ComfyUI rejected the workflow: {_describe_rejection(r)}")
        return r.json()["prompt_id"]

    def wait(self, prompt_id: str, timeout: float) -> dict[str, Any]:
        """Poll /history until the prompt finishes; returns its outputs."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            r = requests.get(f"{self.base_url}/history/{prompt_id}", timeout=30)
            r.raise_for_status()
            entry = (r.json() or {}).get(prompt_id)
            if entry:
                status = entry.get("status") or {}
                if status.get("status_str") == "error":
                    raise ComfyUIError(f"ComfyUI failed while running: {_describe_error(status)}")
                if status.get("completed", True):
                    return entry.get("outputs") or {}
            time.sleep(self.poll_seconds)
        raise ComfyUIError(f"timed out after {int(timeout)} s waiting for ComfyUI (prompt {prompt_id})")

    def download(self, file_info: dict[str, Any], dest: str | Path) -> Path:
        dest = Path(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        params = {"filename": file_info["filename"], "subfolder": file_info.get("subfolder", ""),
                  "type": file_info.get("type", "output")}
        with requests.get(f"{self.base_url}/view", params=params, stream=True, timeout=300) as r:
            if r.status_code != 200:
                raise ComfyUIError(f"could not download {file_info['filename']}: HTTP {r.status_code}")
            tmp = dest.with_suffix(dest.suffix + ".part")
            with tmp.open("wb") as fh:
                for chunk in r.iter_content(chunk_size=1 << 20):
                    fh.write(chunk)
            tmp.replace(dest)
        return dest

    # ------------------------------------------------------------------ one call
    def run(self, workflow: dict[str, Any], output_node: str, dest: str | Path, *, timeout: float) -> Path:
        """Queue a workflow, wait, and save the first file the output node produced to ``dest``."""
        self.ping()
        prompt_id = self.queue(workflow)
        outputs = self.wait(prompt_id, timeout)
        files = list(_files(outputs.get(output_node) or {}))
        if not files:
            raise ComfyUIError(f"ComfyUI finished but node {output_node} saved no file")
        return self.download(files[0], dest)


def _files(node_output: dict[str, Any]) -> Iterable[dict[str, Any]]:
    for key in ("images", "videos", "gifs"):
        for item in node_output.get(key) or []:
            if isinstance(item, dict) and item.get("filename"):
                yield item


def _describe_rejection(r: requests.Response) -> str:
    try:
        body = r.json()
    except ValueError:
        return f"HTTP {r.status_code} {r.text[:300]}"
    parts = [str((body.get("error") or {}).get("message") or "")]
    for node_id, err in (body.get("node_errors") or {}).items():
        for e in err.get("errors") or []:
            parts.append(f"node {node_id} ({err.get('class_type')}): {e.get('message')} {e.get('details', '')}".strip())
    return "; ".join(p for p in parts if p) or f"HTTP {r.status_code}"


def _describe_error(status: dict[str, Any]) -> str:
    for kind, data in status.get("messages") or []:
        if kind == "execution_error" and isinstance(data, dict):
            return f"node {data.get('node_id')} ({data.get('node_type')}): {data.get('exception_message', '').strip()}"
    return "unknown error (see the ComfyUI window)"
