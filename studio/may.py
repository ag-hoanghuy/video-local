"""Các chương trình trên máy mà Studio gọi: rea-video, Ollama (Qwen), ComfyUI, HyperFrames, ffmpeg."""

from __future__ import annotations

import base64
import io
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import requests

GOC = Path(__file__).resolve().parent.parent
for _p in (GOC / "tools", GOC / "capsule-cinema" / "lib", GOC / "capsule-cinema" / "scripts"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import dung_code  # noqa: E402

KHONG_CUA_SO = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class LoiStudio(RuntimeError):
    """Lỗi có câu báo dễ hiểu cho người dùng."""


class DaDung(Exception):
    """Người dùng bấm Dừng."""


def ollama_url() -> str:
    return (os.getenv("STUDIO_OLLAMA_URL") or "http://127.0.0.1:11434").rstrip("/")


def model_qwen() -> str:
    return os.getenv("STUDIO_QWEN_MODEL") or "qwen3-vl:8b"


def comfy_url() -> str:
    return (os.getenv("COMFYUI_URL") or "http://127.0.0.1:8188").rstrip("/")


def co_hyperframes() -> bool:
    return dung_code.hf_bin().is_file()


def ollama_chay() -> bool:
    try:
        return requests.get(ollama_url() + "/api/version", timeout=3).ok
    except requests.RequestException:
        return False


def comfy_chay() -> bool:
    try:
        return requests.get(comfy_url() + "/system_stats", timeout=3).ok
    except requests.RequestException:
        return False


# ------------------------------------------------------------------ bộ nhớ card: mỗi lúc một bên dùng
def nha_ollama() -> None:
    try:
        requests.post(ollama_url() + "/api/generate", json={"model": model_qwen(), "keep_alive": 0}, timeout=30)
    except requests.RequestException:
        pass


def nha_comfy() -> None:
    try:
        requests.post(comfy_url() + "/free", json={"unload_models": True, "free_memory": True}, timeout=30)
    except requests.RequestException:
        pass


def ngat_comfy() -> None:
    try:
        requests.post(comfy_url() + "/interrupt", json={}, timeout=5)
    except requests.RequestException:
        pass


# ------------------------------------------------------------------ chạy lệnh, dừng được giữa chừng
def chay(lenh: list, nhat_ky: Path, dung=lambda: False, cwd: Path | None = None, env: dict | None = None,
         nhip=lambda: None) -> int:
    nhat_ky.parent.mkdir(parents=True, exist_ok=True)
    with nhat_ky.open("ab") as fh:
        p = subprocess.Popen([str(x) for x in lenh], stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             cwd=cwd, env={**os.environ, "PYTHONUTF8": "1", **(env or {})}, creationflags=KHONG_CUA_SO)
        try:
            while p.poll() is None:
                if dung():
                    raise DaDung
                nhip()
                time.sleep(0.4)
        finally:
            if p.poll() is None:  # tắt cả các tiến trình con do chính lệnh này mở
                if os.name == "nt":
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True,
                                   creationflags=KHONG_CUA_SO)
                else:
                    p.kill()
                p.wait()
    return p.returncode


def ffmpeg(*args) -> None:
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", *[str(a) for a in args]], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, creationflags=KHONG_CUA_SO)
    if r.returncode != 0:
        raise LoiStudio("ffmpeg lỗi: " + (r.stderr or "").strip()[-300:])


def thong_tin(video: Path) -> dict:
    """{dai, rong, cao} của một video; báo lỗi dễ hiểu nếu không phải video."""
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=width,height:format=duration", "-of", "json", str(video)],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, creationflags=KHONG_CUA_SO)
    try:
        j = json.loads(r.stdout or "{}")
        s = j["streams"][0]
        return {"dai": float(j["format"]["duration"]), "rong": int(s["width"]), "cao": int(s["height"])}
    except (KeyError, IndexError, ValueError):
        raise LoiStudio(f"không đọc được video {video.name}") from None


# ------------------------------------------------------------------ Qwen
def anh_nho(p: Path, canh: int = 768) -> str:
    """Ảnh thu nhỏ, mã base64 để gửi cho Qwen."""
    from PIL import Image

    with Image.open(p) as im:
        im = im.convert("RGB")
        im.thumbnail((canh, canh))
        b = io.BytesIO()
        im.save(b, "JPEG", quality=88)
    return base64.b64encode(b.getvalue()).decode()


def hoi_qwen(he_thong: str, cau: str, khuon: dict, kiem=lambda d: None, dung=lambda: False, lan: int = 3,
             anh: list[Path] = (), nong: float = 0.6) -> dict:
    """Hỏi Qwen, bắt trả JSON theo khuôn; `kiem` ném ValueError nếu nội dung chưa đạt thì hỏi lại."""
    loi, hinh = "", [anh_nho(p) for p in anh]
    for i in range(lan):
        if dung():
            raise DaDung
        tin = [{"role": "system", "content": he_thong}, {"role": "user", "content": cau, **({"images": hinh} if hinh else {})}]
        if loi:
            tin.append({"role": "user", "content": f"Lần trước sai: {loi}. Trả lại JSON đầy đủ, đúng yêu cầu."})
        try:
            r = requests.post(ollama_url() + "/api/chat", timeout=900, json={
                "model": model_qwen(), "messages": tin, "stream": False, "think": False, "format": khuon,
                "keep_alive": "5m", "options": {"num_ctx": 16384, "temperature": nong + 0.1 * i}})
        except requests.Timeout:
            raise LoiStudio("Qwen trả lời quá lâu. Thử lại.") from None
        except requests.RequestException:
            raise LoiStudio("Chưa bật Ollama. Chạy start-studio.bat rồi thử lại.") from None
        if r.status_code == 404:
            raise LoiStudio(f"Chưa có model {model_qwen()}. Chạy lại setup.bat.")
        if not r.ok:
            raise LoiStudio(f"Ollama báo lỗi: {r.text[:200]}")
        chu = re.sub(r"<think>.*?</think>", "", str((r.json().get("message") or {}).get("content") or ""), flags=re.S)
        try:
            d = json.loads(chu[chu.index("{"):chu.rindex("}") + 1])
            kiem(d)
            return d
        except (ValueError, KeyError, TypeError) as exc:
            loi = str(exc)[:200] or exc.__class__.__name__
    raise LoiStudio(f"Qwen viết chưa đúng sau {lan} lần ({loi}). Thử viết yêu cầu rõ hơn.")
