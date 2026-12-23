"""Các chương trình trên máy mà Studio gọi: rea-video, Ollama (Qwen), ComfyUI, HyperFrames, ffmpeg."""

from __future__ import annotations

import base64
import contextlib
import ctypes
import hashlib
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


class QwenHong(LoiStudio):
    """Ollama vẫn chạy nhưng câu trả lời không dùng được. `dut`: đoạn chữ đã viết khi bị cắt giữa chừng."""

    def __init__(self, cau: str, dut: str = ""):
        super().__init__(cau)
        self.dut = dut


class SaiModel(LoiStudio):
    """Thiếu model, hoặc model chỉ suy nghĩ mà không trả lời: hỏi lại hay làm cảnh khác cũng hỏng y vậy."""


class DaDung(Exception):
    """Người dùng bấm Dừng."""


def ollama_url() -> str:
    return (os.getenv("STUDIO_OLLAMA_URL") or "http://127.0.0.1:11434").rstrip("/")


def model_qwen() -> str:
    return os.getenv("STUDIO_QWEN_MODEL") or "qwen3-vl:8b-instruct"  # tên qwen3-vl:8b là bản thinking: suy nghĩ hết lượt, bỏ trống câu trả lời


def comfy_url() -> str:
    return (os.getenv("COMFYUI_URL") or "http://127.0.0.1:8188").rstrip("/")


def co_hyperframes() -> bool:
    return dung_code.hf_bin().is_file()


def ollama_chay() -> bool:
    try:
        return requests.get(ollama_url() + "/api/version", timeout=3).ok
    except requests.RequestException:
        return False


def kiem_model() -> None:
    """Báo ngay khi máy chưa tải model Qwen, khỏi chạy cả buổi mới lỗi. Ollama chưa bật thì bước sau tự báo."""
    ten = model_qwen() if ":" in model_qwen() else model_qwen() + ":latest"
    try:
        r = requests.get(ollama_url() + "/api/tags", timeout=5)
        co = [m["name"] for m in r.json()["models"]] if r.ok else [ten]
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return
    if ten not in co:
        raise SaiModel(thieu_model())


def thieu_model() -> str:
    return f"Chưa có model {model_qwen()}. Mở PowerShell chạy: ollama pull {model_qwen()} rồi bấm Tiếp tục."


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
_nhom = None


def _tat_theo_studio(p: subprocess.Popen) -> None:
    """Windows: đóng ngang cửa sổ Studio thì chương trình này tắt theo, không chạy ngầm."""
    global _nhom
    if os.name != "nt":
        return
    from ctypes import wintypes

    class Goc(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("co", wintypes.DWORD), ("c", ctypes.c_size_t), ("d", ctypes.c_size_t),
                    ("e", wintypes.DWORD), ("f", ctypes.c_size_t), ("g", wintypes.DWORD), ("h", wintypes.DWORD)]

    class GioiHan(ctypes.Structure):
        _fields_ = [("goc", Goc), ("io", ctypes.c_uint64 * 6), ("m", ctypes.c_size_t * 4)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    if _nhom is None:
        nhom, g = k.CreateJobObjectW(None, None), GioiHan()
        g.goc.co = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not nhom or not k.SetInformationJobObject(nhom, 9, ctypes.byref(g), ctypes.sizeof(g)):
            return
        _nhom = nhom  # giữ đến khi Studio tắt
    k.AssignProcessToJobObject(_nhom, int(p._handle))


def chay(lenh: list, nhat_ky: Path, dung=lambda: False, cwd: Path | None = None, env: dict | None = None,
         nhip=lambda: None) -> int:
    nhat_ky.parent.mkdir(parents=True, exist_ok=True)
    with nhat_ky.open("ab") as fh:
        p = subprocess.Popen([str(x) for x in lenh], stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                             cwd=cwd, env={**os.environ, "PYTHONUTF8": "1", **(env or {})}, creationflags=KHONG_CUA_SO)
        _tat_theo_studio(p)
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


NHO = 16384  # số token Qwen nhớ được mỗi lần hỏi; để Ollama tự chọn thì card dưới 24GB chỉ được 4096
_so_tay: tuple[Path, dict, dict] | None = None  # (file, câu trả lời của lần chạy dở trước, câu trả lời lần này)


@contextlib.contextmanager
def nho_cau_tra_loi(file: Path):
    """Trong khối này, câu Qwen trả lời đạt được ghi ra file. Bị lỗi hay dừng thì lần sau dùng lại, xong hết thì xóa."""
    global _so_tay
    try:
        cu = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cu = {}
    _so_tay = (file, cu, dict(cu))
    try:
        yield
        file.unlink(missing_ok=True)
    finally:
        _so_tay = None


def hoi_qwen(he_thong: str, cau: str, khuon: dict, kiem=lambda d: None, dung=lambda: False, lan: int = 3,
             anh: list[Path] = (), nong: float = 0.6, toi_da: int = 0) -> dict:
    """Hỏi Qwen, bắt trả JSON theo khuôn; `kiem` ném ValueError nếu nội dung chưa đạt thì hỏi lại. `toi_da`: cắt khi viết quá số token này."""
    khoa = hashlib.sha1(json.dumps([model_qwen(), he_thong, cau, khuon], ensure_ascii=False).encode()).hexdigest()
    if _so_tay and not anh and khoa in _so_tay[1]:
        d = _so_tay[1].pop(khoa)  # chỉ dùng một lần: hỏi lại y câu này là vì cần câu trả lời khác
        try:
            kiem(d)
            return d
        except (ValueError, KeyError, TypeError):
            pass
    loi, dut, hinh = "", False, [anh_nho(p) for p in anh]
    for i in range(lan):
        if dung():
            raise DaDung
        tin = [{"role": "system", "content": he_thong}, {"role": "user", "content": cau, **({"images": hinh} if hinh else {})}]
        if loi:
            tin.append({"role": "user", "content": f"Lần trước sai: {loi}. Trả lại JSON đầy đủ, đúng yêu cầu."})
        try:
            r = requests.post(ollama_url() + "/api/chat", timeout=900, json={
                "model": model_qwen(), "messages": tin, "stream": False, "think": False, "format": khuon,
                "keep_alive": "5m", "options": {"num_ctx": NHO, "temperature": nong + 0.1 * i, **({"num_predict": toi_da} if toi_da else {})}})
        except requests.Timeout:
            raise LoiStudio("Qwen trả lời quá lâu. Thử lại.") from None
        except requests.RequestException:
            raise LoiStudio("Chưa bật Ollama. Chạy start-studio.bat rồi thử lại.") from None
        if r.status_code == 404:
            raise SaiModel(thieu_model())
        if not r.ok:
            raise LoiStudio(f"Ollama báo lỗi: {r.text[:200]}")
        tra = r.json()
        chu = re.sub(r"<think>.*?</think>", "", str((tra.get("message") or {}).get("content") or ""), flags=re.S)
        if not chu.strip() and (tra.get("message") or {}).get("thinking"):
            raise SaiModel(f"Model {model_qwen()} chỉ suy nghĩ mà không trả lời. Hãy dùng bản instruct, ví dụ qwen3-vl:8b-instruct.")
        dut = True
        try:
            d = json.loads(chu[chu.index("{"):chu.rindex("}") + 1])
            dut = False
            kiem(d)
            if _so_tay and not anh:
                _so_tay[2][khoa] = d
                _so_tay[0].write_text(json.dumps(_so_tay[2], ensure_ascii=False), encoding="utf-8")
            return d
        except (ValueError, KeyError, TypeError) as exc:
            loi = "câu trả lời bị đứt vì quá dài, viết ngắn lại" if tra.get("done_reason") == "length" else str(exc)[:200] or exc.__class__.__name__
    if dut:
        raise QwenHong(f"Qwen trả lời bị đứt giữa chừng sau {lan} lần, không phải do yêu cầu của bạn. Bấm Tiếp tục để chạy lại từ đoạn này.", chu)
    raise QwenHong(f"Qwen viết chưa đạt sau {lan} lần ({loi}). Bấm Tiếp tục để thử lại, hoặc sửa yêu cầu rồi lập lại.")
