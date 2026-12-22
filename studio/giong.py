"""Danh sách giọng VieNeu và câu nghe thử (đọc một lần rồi giữ lại)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import threading
from pathlib import Path

from studio import may
from studio.du_an import kho
from studio.may import GOC, LoiStudio

import make_voice

CAU_THU = "Xin chào, đây là giọng đọc thử cho video của bạn."
_khoa, _ds = threading.Lock(), []


def _python() -> Path:
    py = make_voice.vieneu_python()
    if not py.is_file():
        raise LoiStudio("Chưa cài giọng VieNeu. Chạy lại setup.bat.")
    return py


def tach(dong: str) -> dict | None:
    """"⭐ Trúc Ly — Nữ · Bắc · Phong cách tự nhiên" -> {ten, gioi, vung, kieu}"""
    ten, co, sau = dong.strip().lstrip("⭐ ").partition(" — ")
    muc = [x.strip() for x in sau.split("·")]
    return {"ten": ten.strip(), "gioi": muc[0], "vung": muc[1], "kieu": " ".join(muc[2:])} if co and len(muc) >= 2 else None


def danh_sach() -> list[dict]:
    with _khoa:
        if not _ds:
            r = subprocess.run([str(_python()), "-X", "utf8", str(GOC / "tools" / "vieneu_say.py"), "--list"], capture_output=True,
                               text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, creationflags=may.KHONG_CUA_SO)
            ds = [g for g in map(tach, r.stdout.splitlines()) if g]
            if r.returncode != 0 or not ds:
                raise LoiStudio("Không lấy được danh sách giọng VieNeu. Lần đầu cần mạng để tải giọng.")
            _ds.extend(ds)
        return list(_ds)


def kiem(ten: str) -> str:
    if ten != "khong" and ten not in {g["ten"] for g in danh_sach()}:
        raise LoiStudio("Không có giọng này.")
    return ten


def nghe_thu(ten: str) -> Path:
    if ten == "khong":
        raise LoiStudio("Đang tắt lời.")
    kiem(ten)
    tm = kho() / "nghe_thu"
    ra = tm / (hashlib.sha1(f"{ten}|{CAU_THU}".encode()).hexdigest()[:12] + ".wav")
    with _khoa:
        if not ra.is_file():
            tm.mkdir(parents=True, exist_ok=True)
            tam = ra.with_suffix(".tam.wav")
            viec = ra.with_suffix(".json")
            viec.write_text(json.dumps({"voice": ten, "items": [{"text": CAU_THU, "dest": str(tam)}]}, ensure_ascii=False), encoding="utf-8")
            ma = may.chay([_python(), "-X", "utf8", GOC / "tools" / "vieneu_say.py", viec], tm / "nhat_ky.txt")
            viec.unlink(missing_ok=True)
            if ma != 0 or not tam.is_file():
                raise LoiStudio("Đọc thử bị lỗi.")
            tam.replace(ra)
    return ra
