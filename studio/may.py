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


VIET = {"35b": "qwen3.6:35b-a3b"}  # model lớn, chọn được cho việc viết và việc xem hình; hỏng thì về model_qwen()
_viet_hong: list[str] = []  # lý do model viết không dùng được trong lần chạy này; có lý do nghĩa là đã về model_qwen()
_viet_sai: list[str] = []  # các câu liền nhau model viết trả lời chưa đạt; ba câu thì thôi dùng
_xem_hong: list[str] = []  # như trên, cho model xem hình
_xem_sai: list[str] = []
_codex_hong: list[str] = []  # lý do thôi dùng Codex trong bước này: Qwen làm tiếp
_ollama_ban = [False]  # Ollama đang giữ model trên card; chỉ hỏi Codex thì khỏi phải nhả


# ------------------------------------------------------------------ Codex trước, Qwen làm tiếp khi Codex hỏng
def chon_codex() -> bool:
    """Người dùng chọn Codex trong Cài đặt (mặc định)."""
    from studio import cai_dat

    return os.getenv("STUDIO_CODEX") != "tat" and cai_dat.doc()["bo_nao"] == "codex"


def bat_dau_codex() -> None:
    """Gọi đầu mỗi bước: thử lại Codex từ đầu."""
    from studio import codex

    _codex_hong.clear()
    if chon_codex() and (ly_do := codex.vuong()):
        _codex_hong.append(ly_do)


def dung_codex() -> bool:
    return chon_codex() and not _codex_hong


def thoi_codex(ly_do: str) -> None:
    _codex_hong.append(ly_do)


def codex_hong() -> str:
    return _codex_hong[0] if _codex_hong and chon_codex() else ""


def hoi_duoc() -> bool:
    """Có Codex hoặc Qwen để hỏi."""
    return dung_codex() or ollama_chay()


def can_hoi(viec: str = "bấm Tiếp tục") -> None:
    if not hoi_duoc():
        raise LoiStudio(_chua_co(viec))


def _chua_co(viec: str) -> str:
    dau = f"Không dùng được Codex: {codex_hong()}. " if codex_hong() else ""
    return f"{dau}Chưa bật Ollama. Chạy start-studio.bat rồi {viec}."


def danh_dau_ollama() -> None:
    _ollama_ban[0] = True


def nhuong_card() -> None:
    """Trước khi hỏi: Qwen cần card nên ComfyUI phải nhả, Codex thì không."""
    if not dung_codex():
        nha_comfy()


def _hoi_codex(viec: str, he_thong: str, cau: str, khuon: dict, *a, tu_lo: bool = False, anh: list[Path] = (), **k) -> dict | None:
    """None: Codex không trả lời được, để Qwen làm câu này."""
    from studio import codex

    dung = k.get("dung") or next((x for x in a[1:2]), lambda: False)
    hinh = [base64.b64decode(anh_nho(p)) for p in anh]
    gui = lambda loi: codex.hoi(viec, he_thong, cau + (f"\n\nLần trước sai: {loi}. Trả lại JSON đầy đủ, đúng yêu cầu." if loi else ""), khuon, hinh, dung)
    try:
        return hoi_qwen(he_thong, cau, khuon, *a, model=codex.ten(viec), gui=gui, anh=anh, **k)
    except codex.CodexHong as exc:
        thoi_codex(str(exc))
        if not ollama_chay():
            raise LoiStudio(_chua_co("bấm Tiếp tục")) from None
    except QwenHong:
        if tu_lo or not ollama_chay():
            raise
    nha_comfy()  # tới lượt Qwen dùng card
    return None


def ten_viet() -> str:
    """Model viết người dùng chọn, rỗng nếu viết luôn bằng model xem hình."""
    from studio import cai_dat

    return os.getenv("STUDIO_QWEN_VIET") or VIET.get(cai_dat.doc()["qwen_viet"], "")


def bat_dau_viet() -> str:
    """Gọi trước mỗi lượt viết: thử lại model viết từ đầu. Trả tên model sẽ dùng."""
    _viet_hong.clear()
    _viet_sai.clear()
    if dung_codex():
        return "codex"
    ten = ten_viet()
    if ten and ten != model_qwen() and co_model(ten) is False:
        _viet_hong.append(f"chưa tải {ten}")
    if model_viet() != model_xem():
        nha_ollama()  # model xem hình còn nằm trên card thì model lớn bị đẩy ra RAM nhiều hơn
    return model_viet()


def model_viet() -> str:
    return model_qwen() if _viet_hong else ten_viet() or model_qwen()


def viet_hong() -> str:
    return _viet_hong[0] if _viet_hong else ""


def ten_xem() -> str:
    """Model xem hình lớn người dùng chọn, rỗng nếu dùng model_qwen()."""
    from studio import cai_dat

    return os.getenv("STUDIO_QWEN_XEM") or VIET.get(cai_dat.doc()["qwen_xem"], "")


def bat_dau_xem() -> None:
    """Gọi đầu mỗi bước: thử lại model xem hình từ đầu."""
    _xem_hong.clear()
    _xem_sai.clear()
    ten = "" if dung_codex() else ten_xem()
    if ten and ten != model_qwen() and co_model(ten) is False:
        _xem_hong.append(f"chưa tải {ten}")


def thoi_xem(ly_do: str) -> None:
    """Từ đây đến hết bước, xem hình bằng model_qwen()."""
    _xem_hong.append(ly_do)


def model_xem() -> str:
    return model_qwen() if _xem_hong else ten_xem() or model_qwen()


def xem_hong() -> str:
    return _xem_hong[0] if _xem_hong else ""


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
    """Báo ngay khi máy chưa tải model Qwen, khỏi chạy cả buổi mới lỗi. Ollama chưa bật thì bước sau tự báo. Có Codex thì không cần Qwen."""
    if dung_codex():
        return
    if co_model(model_qwen()) is False:
        raise SaiModel(thieu_model(model_qwen()))


def co_model(ten: str) -> bool | None:
    """Ollama đã tải model này chưa; None nếu không hỏi được."""
    try:
        r = requests.get(ollama_url() + "/api/tags", timeout=5)
        return (ten if ":" in ten else ten + ":latest") in [m["name"] for m in r.json()["models"]] if r.ok else None
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return None


def thieu_model(ten: str) -> str:
    return f"Chưa có model {ten}. Mở PowerShell chạy: ollama pull {ten} rồi bấm Tiếp tục."


def comfy_chay() -> bool:
    try:
        return requests.get(comfy_url() + "/system_stats", timeout=3).ok
    except requests.RequestException:
        return False


# ------------------------------------------------------------------ bộ nhớ card: mỗi lúc một bên dùng
def nha_ollama() -> None:
    if chon_codex() and not _ollama_ban[0]:
        return
    _ollama_ban[0] = False
    for ten in dict.fromkeys([model_qwen(), ten_viet() or model_qwen(), ten_xem() or model_qwen()]):
        try:
            requests.post(ollama_url() + "/api/generate", json={"model": ten, "keep_alive": 0}, timeout=30)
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


def tat_cay(p: subprocess.Popen) -> None:
    """Tắt cả các tiến trình con do chính lệnh này mở."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=KHONG_CUA_SO)
    else:
        p.kill()
    p.wait()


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
            if p.poll() is None:
                tat_cay(p)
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


def viet_qwen(he_thong: str, cau: str, khuon: dict, *a, **k) -> dict:
    """Như hoi_qwen nhưng dùng model viết. Câu nào model đó trả lời sai thì model_qwen() viết thay đúng câu đó;
    model không chạy được, hoặc sai ba câu liền, thì model_qwen() viết hết phần còn lại."""
    if dung_codex() and (d := _hoi_codex("viet", he_thong, cau, khuon, *a, **k)) is not None:
        return d
    return _hoi_lon(model_viet(), _viet_hong, _viet_sai, he_thong, cau, khuon, *a, nguong=3, **k)


def xem_qwen(he_thong: str, cau: str, khuon: dict, *a, **k) -> dict:
    """Như hoi_qwen nhưng dùng model xem hình, hỏng thì model_qwen() xem thay. Mọi câu có ảnh đều hỏi qua đây."""
    if dung_codex() and (d := _hoi_codex("xem", he_thong, cau, khuon, *a, **k)) is not None:
        return d
    return _hoi_lon(model_xem(), _xem_hong, _xem_sai, he_thong, cau, khuon, *a, **k)


def _hoi_lon(ten: str, hong: list[str], sai: list[str], he_thong: str, cau: str, khuon: dict, *a, nguong: int = 2, tu_lo: bool = False, **k) -> dict:
    """`nguong`: số câu trả lời sai thì thôi dùng model này. `tu_lo`: trả lời sai thì ném QwenHong cho người gọi tự xử, không đổi model."""
    if ten == model_qwen():
        return hoi_qwen(he_thong, cau, khuon, *a, **k)
    try:  # vài bản Ollama bỏ qua `format` khi tắt suy nghĩ, nên nhắc khuôn trong lời
        d = hoi_qwen(f"{he_thong}\nTrả đúng một JSON theo khuôn: {json.dumps(khuon, ensure_ascii=False)}", cau, khuon, *a, model=ten, **k)
        if nguong > 2:
            sai.clear()  # vẫn trả lời được: chỉ tính các lần sai liền nhau
        return d
    except LoiStudio as exc:
        if not ollama_chay():
            raise
        if isinstance(exc, QwenHong):
            if tu_lo:
                raise
            sai.append(str(exc))
        if len(sai) >= nguong or not isinstance(exc, QwenHong):
            hong.append(f"{ten} lỗi: {str(exc)[:160]}")
    nha_ollama()
    return hoi_qwen(he_thong, cau, khuon, *a, **k)


def dung_khuon(d, khuon: dict, ten: str = "câu trả lời") -> None:
    """Ném ValueError khi thiếu trường hoặc sai kiểu."""
    kieu = {"object": dict, "array": list, "string": str, "boolean": bool, "integer": int}.get(khuon.get("type"))
    if kieu and (not isinstance(d, kieu) or kieu is int and isinstance(d, bool)):
        raise ValueError(f"{ten} sai kiểu")
    if "enum" in khuon and d not in khuon["enum"]:
        raise ValueError(f"{ten} phải là một trong: {', '.join(map(str, khuon['enum']))}")
    if kieu is dict:
        for k in khuon.get("required", []):
            if k not in d:
                raise ValueError(f"thiếu {k}")
        for k, x in khuon.get("properties", {}).items():
            if k in d:
                dung_khuon(d[k], x, k)
    if kieu is list:
        for x in d:
            dung_khuon(x, khuon.get("items", {}), ten)


def _hoi_ollama(model: str, he_thong: str, cau: str, khuon: dict, loi: str, hinh: list[str], nong: float, toi_da: int) -> dict:
    danh_dau_ollama()
    tin = [{"role": "system", "content": he_thong}, {"role": "user", "content": cau, **({"images": hinh} if hinh else {})}]
    if loi:
        tin.append({"role": "user", "content": f"Lần trước sai: {loi}. Trả lại JSON đầy đủ, đúng yêu cầu."})
    try:
        r = requests.post(ollama_url() + "/api/chat", timeout=900 if model == model_qwen() else 1800, json={
            "model": model, "messages": tin, "stream": False, "think": False, "format": khuon,
            "keep_alive": "5m", "options": {"num_ctx": NHO, "temperature": nong, **({"num_predict": toi_da} if toi_da else {})}})
    except requests.Timeout:
        raise LoiStudio("Qwen trả lời quá lâu. Thử lại.") from None
    except requests.RequestException:
        raise LoiStudio("Chưa bật Ollama. Chạy start-studio.bat rồi thử lại.") from None
    if r.status_code == 404:
        raise SaiModel(thieu_model(model))
    if not r.ok:
        raise LoiStudio(f"Ollama báo lỗi: {r.text[:200]}")
    tra = r.json()
    if not str((tra.get("message") or {}).get("content") or "").strip() and (tra.get("message") or {}).get("thinking"):
        raise SaiModel(f"Model {model} chỉ suy nghĩ mà không trả lời. Hãy dùng bản instruct, ví dụ qwen3-vl:8b-instruct.")
    return tra


def hoi_qwen(he_thong: str, cau: str, khuon: dict, kiem=lambda d: None, dung=lambda: False, lan: int = 3,
             anh: list[Path] = (), nong: float = 0.6, toi_da: int = 0, model: str = "", gui=None) -> dict:
    """Hỏi Qwen, bắt trả JSON theo khuôn; `kiem` ném ValueError nếu nội dung chưa đạt thì hỏi lại. `toi_da`: cắt khi viết quá số token này.
    `gui`: hỏi nơi khác thay cho Ollama (Codex), nhận câu báo lỗi của lần trước, trả chữ."""
    ai = "Codex" if gui else "Qwen"
    model = model or model_qwen()
    khoa = hashlib.sha1(json.dumps([model, he_thong, cau, khuon], ensure_ascii=False).encode()).hexdigest()
    if _so_tay and not anh and khoa in _so_tay[1]:
        d = _so_tay[1].pop(khoa)  # chỉ dùng một lần: hỏi lại y câu này là vì cần câu trả lời khác
        try:
            kiem(d)
            return d
        except (ValueError, KeyError, TypeError):
            pass
    loi, dut, hinh = "", False, [] if gui else [anh_nho(p) for p in anh]
    for i in range(lan):
        if dung():
            raise DaDung
        if gui:
            tra = {"message": {"content": gui(loi)}}
        else:
            tra = _hoi_ollama(model, he_thong, cau, khuon, loi, hinh, nong + 0.1 * i, toi_da)
        chu = re.sub(r"<think>.*?</think>", "", str((tra.get("message") or {}).get("content") or ""), flags=re.S)
        dut = True
        try:
            d = json.loads(chu[chu.index("{"):chu.rindex("}") + 1])
            dut = False
            if model != model_qwen():
                dung_khuon(d, khuon)
            kiem(d)
            if _so_tay and not anh:
                _so_tay[2][khoa] = d
                _so_tay[0].write_text(json.dumps(_so_tay[2], ensure_ascii=False), encoding="utf-8")
            return d
        except (ValueError, KeyError, TypeError) as exc:
            loi = "câu trả lời bị đứt vì quá dài, viết ngắn lại" if tra.get("done_reason") == "length" else str(exc)[:200] or exc.__class__.__name__
    if dut:
        raise QwenHong(f"{ai} trả lời bị đứt giữa chừng sau {lan} lần, không phải do yêu cầu của bạn. Bấm Tiếp tục để chạy lại từ đoạn này.", chu)
    raise QwenHong(f"{ai} viết chưa đạt sau {lan} lần ({loi}). Bấm Tiếp tục để thử lại, hoặc sửa yêu cầu rồi viết lại lời.")
