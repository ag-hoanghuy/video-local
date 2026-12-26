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
CAU_DO = ("Tối về nhà, mở cửa ra là thấy căn phòng ấm áp, dễ chịu hẳn sau một ngày dài.", "Mình thử dùng món này được vài hôm rồi, tiện hơn mình nghĩ nhiều.",
          "Bạn cứ xem kỹ thông tin trước, thấy hợp thì hãy chọn nhé.")  # đọc một lần để biết giọng nhanh hay chậm
_khoa, _khoa_do, _ds = threading.Lock(), threading.Lock(), []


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


def toc_do(ten: str, dung=lambda: False) -> float | None:
    """Số tiếng mỗi giây của một giọng: đo một lần rồi nhớ lại. None là không đo được, khi đó dùng mức chung."""
    if ten == "khong" or not make_voice.vieneu_python().is_file():
        return None
    tm = kho() / "nghe_thu"
    nho = tm / "toc_do.json"
    with _khoa_do:
        try:
            biet = json.loads(nho.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            biet = {}
        if isinstance(biet, dict) and isinstance(biet.get(ten), (int, float)):
            return biet[ten]
        tm.mkdir(parents=True, exist_ok=True)
        ma = hashlib.sha1(f"{ten}|{CAU_DO}".encode()).hexdigest()[:12]
        ds, viec = [tm / f"do_{ma}_{i}.wav" for i in range(len(CAU_DO))], tm / f"do_{ma}.json"
        try:
            viec.write_text(json.dumps({"voice": ten, "items": [{"text": t, "dest": str(p)} for t, p in zip(CAU_DO, ds)]}, ensure_ascii=False), encoding="utf-8")
            if may.chay([_python(), "-X", "utf8", GOC / "tools" / "vieneu_say.py", viec], tm / "nhat_ky.txt", dung) != 0:
                return None
            giay = sum(make_voice.duration(make_voice.trim_silence(p)) for p in ds)
            tieng = round(sum(len(t.split()) for t in CAU_DO) / giay, 2)
        except may.DaDung:
            raise
        except Exception:
            return None
        finally:
            for p in tm.glob(f"do_{ma}*"):
                p.unlink(missing_ok=True)
        if not 3 <= tieng <= 8:  # đo ra số vô lý thì thà dùng mức chung
            return None
        nho.write_text(json.dumps({**(biet if isinstance(biet, dict) else {}), ten: tieng}, ensure_ascii=False), encoding="utf-8")
        return tieng
