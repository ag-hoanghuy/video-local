"""Hỏi Codex CLI đã đăng nhập bằng gói ChatGPT trên máy này: xem hình, viết kịch bản, viết code cảnh 2D.

Mỗi câu là một lượt `codex exec` riêng, chạy lần lượt, trong thư mục trống, chỉ đọc và tắt hết công cụ: Codex chỉ trả chữ về, không đụng file, không chạy lệnh.
Khung hình, ảnh và nội dung hỏi được gửi sang OpenAI. Hết lượt hay lỗi thì ném CodexHong, may.py đổi sang Qwen.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from studio import may

VIEC = ("xem", "viet", "ve")  # xem hình, viết lời, viết code 2D: mỗi việc một model và mức suy nghĩ riêng trong Cài đặt
TAT = ("shell_tool", "unified_exec", "apps", "plugins", "multi_agent", "image_generation", "browser_use", "computer_use", "goals", "hooks",
       "view_image", "skill_search", "tool_suggest", "sleep_tool")  # không cần tới, để lại thì mỗi câu tốn thêm khoảng 10 nghìn token
CHO = {"xem": 300, "viet": 600, "ve": 1500}  # giây chờ một câu
HET_LUOT = re.compile(r"usage limit|rate.?limit|quota|limit reached|too many requests|\b429\b|out of credits", re.I)
CHUA_VAO = re.compile(r"not logged in|log ?in again|sign in again|unauthorized|\b401\b|refresh token|token.{0,20}(?:expired|revoked)", re.I)
SAI_MODEL = re.compile(r"model.{0,80}(?:not supported|does not exist|not found|no access|not available)|unknown model", re.I)
KHOA = threading.Lock()  # một đăng nhập, mỗi lúc một câu
_nho: dict = {}
da_dung = {"luot": 0, "gui": 0, "nhan": 0}
model_hong: set[str] = set()  # model người dùng chọn mà gói này không có: dùng model mặc định của Codex


class CodexHong(may.LoiStudio):
    """Không dùng tiếp được Codex trong bước này."""


def lenh() -> str:
    return os.getenv("STUDIO_CODEX") or shutil.which("codex") or ""


def _chay_nhanh(*a, cho: int = 20) -> tuple[int, str]:
    try:
        r = subprocess.run([lenh(), *a], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=cho,
                           stdin=subprocess.DEVNULL, creationflags=may.KHONG_CUA_SO)
        return r.returncode, r.stdout or r.stderr or ""
    except (OSError, subprocess.TimeoutExpired):
        return -1, ""


def trang_thai(moi: bool = False) -> dict:
    """{co, dang_nhap, models}: máy có Codex chưa, đăng nhập chưa, gói này chọn được model nào. Nhớ trong nửa phút."""
    if not moi and _nho.get("lenh") == lenh() and time.time() - _nho["luc"] < 30:
        return _nho["kq"]
    kq = {"co": bool(lenh()), "dang_nhap": False, "models": []}
    if kq["co"]:
        ma, _ = _chay_nhanh("login", "status")
        kq["co"], kq["dang_nhap"] = ma != -1, ma == 0
        if kq["dang_nhap"]:
            try:
                ds = json.loads(_chay_nhanh("debug", "models")[1])["models"]
                kq["models"] = [{"id": m["slug"], "ten": str(m.get("display_name") or m["slug"])} for m in ds if m.get("visibility") == "list"]
            except (ValueError, KeyError, TypeError):
                pass  # không lấy được danh sách thì vẫn dùng được model đang chọn
    _nho.update(lenh=lenh(), luc=time.time(), kq=kq)
    return kq


def vuong() -> str:
    """Lý do chưa dùng được Codex, rỗng nếu dùng được."""
    t = trang_thai()
    return "" if t["dang_nhap"] else "chưa đăng nhập Codex" if t["co"] else "máy chưa cài Codex"


def ten(viec: str) -> str:
    from studio import cai_dat

    cd = cai_dat.doc()
    m = cd[f"codex_{viec}"]
    return f"codex {'mặc định' if m in model_hong else m} {cd[f'codex_{viec}_muc']}"


def khuon_chat(k: dict) -> dict:
    """Khuôn JSON theo luật của OpenAI: object nào cũng phải liệt kê đủ trường và không nhận trường lạ."""
    ra = {x: v for x, v in k.items() if x not in ("properties", "items")}
    if "properties" in k:
        ra.update(properties={x: khuon_chat(v) for x, v in k["properties"].items()}, required=list(k["properties"]), additionalProperties=False)
    if "items" in k:
        ra["items"] = khuon_chat(k["items"])
    return ra


def hoi(viec: str, he_thong: str, cau: str, khuon: dict | None = None, anh: list[bytes] = (), dung=lambda: False, cho: int = 0) -> str:
    """Câu trả lời của Codex. `anh`: ảnh JPEG đã thu nhỏ. `cho`: số giây chờ nếu khác mức thường của việc này."""
    from studio import cai_dat

    cd = cai_dat.doc()
    model, muc = cd[f"codex_{viec}"], cd[f"codex_{viec}_muc"]
    with KHOA:
        for lan in range(3):
            try:
                return _mot_luot("" if model in model_hong else model, muc, he_thong, cau, khuon, anh, dung, cho or CHO[viec])
            except _SaiModel:
                if model in model_hong:
                    raise CodexHong("Codex không chạy được model nào của gói này") from None
                model_hong.add(model)
            except _LoiTam as exc:
                if lan:
                    raise CodexHong(f"Codex lỗi: {exc}") from None
                time.sleep(2)
        raise CodexHong("Codex lỗi nhiều lần liền")


class _SaiModel(Exception):
    pass


class _LoiTam(Exception):
    pass


def _mot_luot(model: str, muc: str, he_thong: str, cau: str, khuon: dict | None, anh, dung, cho: int) -> str:
    tm = Path(tempfile.mkdtemp(prefix="studio-codex-"))
    try:
        (tm / "trong").mkdir()
        (tm / "he_thong.md").write_bytes(he_thong.encode())
        (tm / "cau.txt").write_bytes(cau.encode())
        a = [lenh(), "exec", "--ephemeral", "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check", "-s", "read-only", "-C", tm / "trong", "--json",
             "-o", tm / "tra.txt", "-c", f"model_reasoning_effort={muc}", "-c", "web_search=disabled",
             "-c", f"model_instructions_file='{(tm / 'he_thong.md').as_posix()}'"]
        for t in TAT:
            a += ["--disable", t]
        if model:
            a += ["-m", model]
        if khuon:
            (tm / "khuon.json").write_text(json.dumps(khuon_chat(khuon), ensure_ascii=False), encoding="utf-8")
            a += ["--output-schema", tm / "khuon.json"]
        for i, b in enumerate(anh):
            (tm / f"hinh_{i + 1}.jpg").write_bytes(b)
            a += ["-i", tm / f"hinh_{i + 1}.jpg"]
        with (tm / "cau.txt").open("rb") as vao, (tm / "ra.jsonl").open("wb") as ra, (tm / "loi.txt").open("wb") as loi:
            try:
                p = subprocess.Popen([str(x) for x in [*a, "-"]], stdin=vao, stdout=ra, stderr=loi, cwd=tm / "trong", creationflags=may.KHONG_CUA_SO)
            except OSError as exc:
                raise CodexHong(f"không mở được Codex ({exc.strerror})") from None
            may._tat_theo_studio(p)
            try:
                het = time.time() + cho
                while p.poll() is None:
                    if dung():
                        raise may.DaDung
                    if time.time() > het:
                        raise CodexHong("Codex trả lời quá lâu")
                    time.sleep(0.2)
            finally:
                if p.poll() is None:
                    may.tat_cay(p)
        bao = _doc_ra((tm / "ra.jsonl").read_text(encoding="utf-8", errors="replace"))
        tra = (tm / "tra.txt").read_text(encoding="utf-8", errors="replace").strip() if (tm / "tra.txt").is_file() else ""
        if p.returncode == 0 and tra:
            return tra
        chu = bao or (tm / "loi.txt").read_text(encoding="utf-8", errors="replace").strip()[-300:] or "không trả lời"
        if HET_LUOT.search(chu):
            raise CodexHong("gói ChatGPT hết lượt dùng Codex")
        if CHUA_VAO.search(chu):
            _nho.clear()
            raise CodexHong("Codex bị đăng xuất, chạy codex login để đăng nhập lại")
        if SAI_MODEL.search(chu):
            raise _SaiModel
        raise _LoiTam(chu[:200])
    finally:
        shutil.rmtree(tm, ignore_errors=True)


def _doc_ra(chu: str) -> str:
    """Cộng số token đã dùng, trả câu báo lỗi nếu có."""
    loi = ""
    da_dung["luot"] += 1
    for d in chu.splitlines():
        try:
            x = json.loads(d)
        except ValueError:
            continue
        if x.get("type") == "turn.completed":
            u = x.get("usage") or {}
            da_dung["gui"] += u.get("input_tokens") or 0
            da_dung["nhan"] += u.get("output_tokens") or 0
        elif x.get("type") in ("error", "turn.failed"):
            loi = str(x.get("message") or (x.get("error") or {}).get("message") or "")
    return loi
