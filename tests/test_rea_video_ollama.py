"""rea-video hỏi Qwen qua Ollama: đủ bộ nhớ, tắt suy nghĩ, và không bỏ sót cảnh khi vài câu bị lỗi."""

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
REA = ROOT / "rea-video/.venv/Scripts/rea-video.exe"


@pytest.fixture()
def ollama():
    hoi = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            x = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            hoi.append((self.path, x))
            hong = len(hoi) <= self.server.hong or x["model"] == self.server.model_hong
            b = json.dumps({"message": {"content": json.dumps({"label_probs": {"live_action": 1}, "description": "một cảnh"})}, "done_reason": "stop"}).encode()
            self.send_response(500 if hong else 200)
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

    sv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    sv.model_hong = ""
    sv.hong, sv.hoi, sv.url = 0, hoi, f"http://127.0.0.1:{sv.server_address[1]}"
    threading.Thread(target=sv.serve_forever, daemon=True).start()
    yield sv
    sv.shutdown()
    sv.server_close()


@pytest.mark.skipif(not REA.is_file(), reason="chưa cài rea-video")
def test_canh_loi_duoc_hoi_lai(ollama, tmp_path):
    """Bốn lần hỏi đầu lỗi: trước đây rea-video coi như Qwen hỏng và bỏ hết các cảnh còn lại."""
    ollama.hong = 4
    mau = tmp_path / "mau.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *[a for c in ("red", "blue", "green", "white") for a in ("-f", "lavfi", "-i", f"color={c}:size=320x568:rate=24:duration=1.5")],
                    "-filter_complex", "concat=n=4", "-pix_fmt", "yuv420p", str(mau)], check=True)
    env = {**os.environ, "PYTHONUTF8": "1", "REA_VLM_BASE_URL": ollama.url + "/v1", "REA_VLM_API_KEY": "x", "REA_VLM_MODEL": "qwen3-vl:8b",
           "REA_VLM_MEDIA": "frames", "REA_VLM_OLLAMA_CTX": "16384"}
    r = subprocess.run([str(REA), "decompose", str(mau), "-o", str(tmp_path / "ra"), "--vlm", "--lang", "en", "--workers", "1", "--no-whole",
                        "--no-moments", "--no-survey"], env=env, cwd=ROOT / "rea-video", capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=170)
    assert r.returncode == 0, r.stderr[-1500:]
    b = json.loads((tmp_path / "ra/breakdown.json").read_text(encoding="utf-8"))
    assert len(b["shots"]) == 4 and all(s.get("vlm") for s in b["shots"])
    assert b["analysis"]["vlm"]["status"] == "ok" and not b["analysis"]["vlm"]["errors"]
    duong, x = ollama.hoi[-1]
    assert duong == "/api/chat" and x["think"] is False and x["options"]["num_ctx"] == 16384
    anh = x["messages"][0]["images"]
    assert len(anh) == 3 and not any(a.startswith("data:") for a in anh)


@pytest.mark.skipif(not REA.is_file(), reason="chưa cài rea-video")
def test_model_lon_loi_thi_model_nho_xem_thay(ollama, tmp_path):
    """Studio đưa hai tên model: tên trước lỗi thì tên sau xem, và breakdown ghi model nào đã xem."""
    ollama.model_hong = "lon"
    mau = tmp_path / "mau.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *[a for c in ("red", "blue") for a in ("-f", "lavfi", "-i", f"color={c}:size=320x568:rate=24:duration=1.5")],
                    "-filter_complex", "concat=n=2", "-pix_fmt", "yuv420p", str(mau)], check=True)
    env = {**os.environ, "PYTHONUTF8": "1", "REA_VLM_BASE_URL": ollama.url + "/v1", "REA_VLM_API_KEY": "x", "REA_VLM_MODEL": "lon,nho",
           "REA_VLM_MEDIA": "frames", "REA_VLM_OLLAMA_CTX": "16384"}
    r = subprocess.run([str(REA), "decompose", str(mau), "-o", str(tmp_path / "ra"), "--vlm", "--lang", "en", "--workers", "1", "--no-whole",
                        "--no-moments", "--no-survey"], env=env, cwd=ROOT / "rea-video", capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=170)
    assert r.returncode == 0, r.stderr[-1500:]
    b = json.loads((tmp_path / "ra/breakdown.json").read_text(encoding="utf-8"))
    assert len(b["shots"]) == 2 and {s["vlm"]["_model"] for s in b["shots"]} == {"nho"}
    assert ollama.hoi[0][1]["model"] == "lon"
