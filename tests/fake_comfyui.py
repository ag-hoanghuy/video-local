"""A tiny stand-in for ComfyUI's HTTP API, for tests without a GPU or models.

It accepts uploads, records every queued workflow, checks node class names against a known
list, and answers /history and /view with a small PNG or MP4.
"""

from __future__ import annotations

import io
import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

KNOWN_NODES = {
    "UNETLoader", "CLIPLoader", "VAELoader", "CLIPTextEncode", "ConditioningZeroOut", "LoadImage",
    "ImageScaleToTotalPixels", "VAEEncode", "ReferenceLatent", "EmptyFlux2LatentImage", "Flux2Scheduler",
    "KSamplerSelect", "RandomNoise", "CFGGuider", "SamplerCustomAdvanced", "VAEDecode", "SaveImage",
    "ModelSamplingSD3", "Wan22ImageToVideoLatent", "KSampler", "CreateVideo", "SaveVideo", "WanImageToVideo",
    "WanFirstLastFrameToVideo", "KSamplerAdvanced", "LoraLoaderModelOnly", "TextEncodeQwenImageEditPlus", "FluxKontextMultiReferenceLatentMethod",
    "CFGNorm", "ModelSamplingAuraFlow", "EmptySD3LatentImage",
}


def _png() -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (200, 100, 50)).save(buf, format="PNG")
    return buf.getvalue()


class FakeComfyUI:
    def __init__(self, mp4_bytes: bytes = b"\x00\x00\x00\x18ftypmp42fake", fail: str | None = None) -> None:
        self.uploads: list[str] = []
        self.prompts: dict[str, dict] = {}
        self.mp4 = mp4_bytes
        self.png = _png()
        self.fail = fail  # None | "reject" | "runtime"
        self.nut: dict[str, dict] = {}  # /object_info/<node>
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self.url = f"http://127.0.0.1:{self._server.server_address[1]}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self) -> "FakeComfyUI":
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self._server.shutdown()
        self._server.server_close()

    @property
    def last(self) -> dict:
        return list(self.prompts.values())[-1]

    def _handler(self):
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *args):  # quiet
                pass

            def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _json(self, code: int, data) -> None:
                self._send(code, json.dumps(data).encode())

            def do_GET(self):
                u = urlparse(self.path)
                if u.path == "/system_stats":
                    return self._json(200, {"system": {"comfyui_version": "fake"}, "devices": [{"name": "fake"}]})
                if u.path.startswith("/history/"):
                    pid = u.path.rsplit("/", 1)[1]
                    wf = fake.prompts.get(pid)
                    if wf is None:
                        return self._json(200, {})
                    if fake.fail == "runtime":
                        return self._json(200, {pid: {"outputs": {}, "status": {"status_str": "error", "completed": False,
                                                       "messages": [["execution_error", {"node_id": "unet", "node_type": "UNETLoader",
                                                                                        "exception_message": "out of memory"}]]}}})
                    outputs = {}
                    for nid, node in wf.items():
                        if node["class_type"] == "SaveImage":
                            outputs[nid] = {"images": [{"filename": f"{pid}.png", "subfolder": "video-local", "type": "output"}]}
                        if node["class_type"] == "SaveVideo":
                            outputs[nid] = {"images": [{"filename": f"{pid}.mp4", "subfolder": "video-local", "type": "output"}],
                                            "animated": [True]}
                    return self._json(200, {pid: {"outputs": outputs, "status": {"status_str": "success", "completed": True}}})
                if u.path.startswith("/object_info/") and u.path.rsplit("/", 1)[1] in fake.nut:
                    return self._json(200, fake.nut[u.path.rsplit("/", 1)[1]])
                if u.path == "/view":
                    name = parse_qs(u.query)["filename"][0]
                    return self._send(200, fake.mp4 if name.endswith(".mp4") else fake.png, "application/octet-stream")
                return self._json(404, {})

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n)
                u = urlparse(self.path)
                if u.path == "/upload/image":
                    name = body.split(b'filename="', 1)[1].split(b'"', 1)[0].decode()
                    fake.uploads.append(name)
                    return self._json(200, {"name": name, "subfolder": "", "type": "input"})
                if u.path == "/prompt":
                    wf = json.loads(body)["prompt"]
                    if fake.fail == "reject":
                        return self._json(400, {"error": {"message": "Prompt outputs failed validation"},
                                                "node_errors": {"unet": {"class_type": "UNETLoader", "errors": [
                                                    {"message": "Value not in list", "details": "unet_name: 'x' not in []"}]}}})
                    unknown = {v["class_type"] for v in wf.values()} - KNOWN_NODES
                    links = [x for v in wf.values() for x in v["inputs"].values() if isinstance(x, list) and len(x) == 2]
                    dangling = [x for x in links if isinstance(x[0], str) and x[0] not in wf]
                    if unknown or dangling:
                        return self._json(400, {"error": {"message": f"bad workflow {unknown} {dangling}"}, "node_errors": {}})
                    pid = uuid.uuid4().hex
                    fake.prompts[pid] = wf
                    return self._json(200, {"prompt_id": pid, "number": len(fake.prompts)})
                return self._json(404, {})

        return H


def tiny_mp4() -> bytes:
    """A real 25-frame h264 file made by ComfyUI (tests/data), so ffprobe-based checks pass."""
    p = Path(__file__).with_name("data") / "tiny.mp4"
    return p.read_bytes() if p.is_file() else b"\x00\x00\x00\x18ftypmp42fake"
