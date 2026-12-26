"""Nhạc nền: kho nhạc trên máy, chọn bài hợp với video, ghép nhạc nhỏ xuống khi có lời đọc.

Tải kho nhạc: python -m studio.nhac
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
import sys
import threading
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

import requests
import yaml

from studio import may
from studio.may import GOC, DaDung, LoiStudio

DUOI_NHAC = {".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac"}
RIENG = "cua_toi"  # nhạc người dùng tự thêm: nhac/cua_toi/
TO = {"nho": -5.0, "vua": 0.0, "to": 5.0}  # dB
DUOI_LOI, NHUONG = 9.0, 9.0  # lúc không có lời nhạc nhỏ hơn giọng bấy nhiêu dB, lúc có lời nhỏ thêm bấy nhiêu nữa
KHONG_LOI = -16.0  # LUFS khi video không có lời đọc
VAO, RA = 0.25, 0.5  # giây nhạc nhỏ dần trước câu đọc và to dần sau câu đọc
SO_GOI_Y = 3
# dùng khi chưa hỏi được Qwen: chữ có trong yêu cầu -> kiểu nhạc
TU_KHOA = {"Công nghệ, sôi động": "công nghệ|phần mềm|ứng dụng|lập trình|code|github|máy tính|điện thoại|sạc|pin|laptop|robot|điện tử",
           "Sang, thư giãn": "cao cấp|sang trọng|cà phê|coffee|nhà hàng|khách sạn|nội thất|nước hoa|spa|trang sức|thời trang|mỹ phẩm|du lịch",
           "Nhẹ nhàng": "cảm động|nhẹ nhàng|gia đình|sức khỏe|chăm sóc|mẹ|ấm áp|câu chuyện|kỷ niệm|đám cưới"}
_khoa, _khoa_thu = threading.Lock(), threading.Lock()
_tai = {"dang_tai": False, "xong": 0, "tong": 0, "loi": ""}


def thu_muc() -> Path:
    return Path(os.getenv("STUDIO_NHAC") or GOC / "nhac")


@lru_cache(maxsize=1)
def _kho() -> dict:
    return yaml.safe_load(Path(__file__).with_suffix(".yaml").read_text(encoding="utf-8"))


def danh_sach() -> list[dict]:
    """[{id, ten, kieu, ta, mb, co, rieng, nguon}]: kho có sẵn rồi tới nhạc người dùng thêm."""
    k, tm = _kho(), thu_muc()
    ds = [{"id": b["file"], "ten": b["ten"], "kieu": kieu, "ta": b["ta"], "mb": b["mb"], "co": (tm / b["file"]).is_file(), "rieng": False,
           "nguon": f"\"{b.get('tieu_de', b['ten'])}\" {k['tac_gia']}. {k['giay_phep']}"} for kieu, bai in k["kieu"].items() for b in bai]
    for p in sorted((tm / RIENG).glob("*")):
        if p.suffix.lower() in DUOI_NHAC:
            ds.append({"id": f"{RIENG}/{p.name}", "ten": p.stem, "kieu": "Nhạc của tôi", "ta": "", "mb": round(p.stat().st_size / 1e6, 1), "co": True, "rieng": True, "nguon": ""})
    return ds


def tim(ma: str) -> dict | None:
    """Bài đã có trên máy; đường dẫn chỉ lấy từ danh sách nên không trỏ ra ngoài thư mục nhạc được."""
    return next((b for b in danh_sach() if b["id"] == ma and b["co"]), None)


def tep(ma: str) -> Path:
    if not tim(ma):
        raise LoiStudio("Không thấy bài nhạc này trên máy.")
    return thu_muc() / ma


def dai_nhac(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type:format=duration", "-of", "default=nw=1", str(p)],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL, creationflags=may.KHONG_CUA_SO)
    m = re.search(r"duration=([\d.]+)", r.stdout)
    if "codec_type=audio" not in r.stdout or not m:
        raise LoiStudio("Không đọc được file nhạc này.")
    return float(m[1])


# ------------------------------------------------------------------ tải kho
def _tai_mot(b: dict) -> None:
    dich = thu_muc() / b["id"]
    tam = dich.with_name(dich.name + ".part")
    try:
        with requests.get(_kho()["duong_dan"] + quote(b["id"]), stream=True, timeout=30) as r:
            r.raise_for_status()
            n = 0
            with tam.open("wb") as fh:
                for khoi in r.iter_content(1 << 16):
                    n += len(khoi)
                    fh.write(khoi)
            if n != int(r.headers.get("Content-Length") or n):
                raise LoiStudio("tải bị đứt giữa chừng")
        dai_nhac(tam)
        tam.replace(dich)
    finally:
        tam.unlink(missing_ok=True)


def tai(bao=lambda i, n, ten: None) -> list[str]:
    """Tải các bài còn thiếu, trả tên những bài tải lỗi. Một bài lỗi không chặn các bài khác."""
    thieu, loi = [b for b in danh_sach() if not b["co"]], []
    thu_muc().mkdir(parents=True, exist_ok=True)
    for i, b in enumerate(thieu):
        bao(i, len(thieu), b["ten"])
        try:
            _tai_mot(b)
        except (requests.RequestException, OSError, LoiStudio):
            loi.append(b["ten"])
    return loi


def trang_thai() -> dict:
    return {"bai": danh_sach(), **_tai}


def bat_dau_tai() -> None:
    def lam():
        try:
            loi = tai(lambda i, n, ten: _tai.update(xong=i, tong=n))
            _tai["loi"] = f"Chưa tải được: {', '.join(loi)}. Kiểm tra mạng rồi bấm tải lại." if loi else ""
        except Exception as exc:
            _tai["loi"] = f"Tải nhạc bị lỗi: {str(exc)[:160]}"
        finally:
            _tai["dang_tai"] = False

    with _khoa:
        if _tai["dang_tai"]:
            return
        _tai.update(dang_tai=True, xong=0, tong=0, loi="")
    threading.Thread(target=lam, daemon=True).start()


# ------------------------------------------------------------------ chọn bài
def _de_bai(da: dict) -> dict:
    c = da.get("chot") or {}
    return {"yeu_cau": da.get("yeu_cau", ""), **{k: c.get(k, "") for k in ("chu_the", "the_loai", "giong_van", "nguoi_xem")}}


def doan(da: dict) -> list[str]:
    """Chọn theo chữ trong yêu cầu, không cần Qwen."""
    chu = " ".join(map(str, _de_bai(da).values())).lower()
    diem = {k: len(set(re.findall(rf"(?<!\w)(?:{t})(?!\w)", chu))) for k, t in TU_KHOA.items()}
    kieu = max(diem, key=diem.get)
    ds = [b for b in danh_sach() if b["co"] and not b["rieng"]]
    return [b["id"] for b in sorted(ds, key=lambda b: b["kieu"] != (kieu if diem[kieu] else "Vui tươi"))][:SO_GOI_Y]


def da_dung(tru: str = "") -> dict[str, int]:
    """Mỗi bài đang được mấy dự án khác dùng."""
    from studio.du_an import kho

    dem: dict[str, int] = {}
    for f in kho().glob("*/du_an.json"):
        m = re.search(r'"nhac": \{\s*"bai": "([^"]+)"', f.read_text(encoding="utf-8", errors="replace")) if f.parent.name != tru else None
        if m:
            dem[m[1]] = dem.get(m[1], 0) + 1
    return dem


def goi_y(da: dict, dung=lambda: False) -> list[str]:
    """Qwen đọc nội dung video và mô tả từng bài rồi chọn 5 bài hợp; bài ít dùng ở dự án khác được đưa lên trước."""
    ds = [b for b in danh_sach() if b["co"] and not b["rieng"]]
    if len(ds) <= SO_GOI_Y:
        return [b["id"] for b in ds]
    can = min(5, len(ds))
    loi = " ".join(c.get("loi", "") for c in da.get("canh", []))[:1200]

    def kiem(d):
        so = [int(x) for x in d["bai"]]
        if len(set(so)) != can or not all(1 <= x <= len(ds) for x in so):
            raise ValueError(f"bai phải có đúng {can} số khác nhau, từ 1 đến {len(ds)}")

    khuon = {"type": "object", "properties": {"khong_khi": {"type": "string"}, "bai": {"type": "array", "items": {"type": "integer"}}}, "required": ["khong_khi", "bai"]}
    try:
        d = may.viet_qwen("Bạn chọn nhạc nền cho video quảng cáo ngắn.", f"""Video: {_de_bai(da)}
Lời đọc: {loi}

Các bài nhạc:
""" + "\n".join(f"{i}. {b['ten']} ({b['kieu']}): {b['ta']}" for i, b in enumerate(ds, 1)) + f"""

khong_khi: không khí của video này trong vài chữ.
bai: số thứ tự của {can} bài hợp nhất với nội dung và không khí đó, hợp nhất đứng trước.""", khuon, kiem, dung, nong=0.3, tu_lo=True)
    except DaDung:
        raise
    except Exception:  # nhạc là phần thêm: không chọn được thì không làm hỏng kịch bản
        return doan(da)
    dem = da_dung(da.get("ma", ""))
    return sorted([ds[int(x) - 1]["id"] for x in d["bai"]], key=lambda x: dem.get(x, 0))[:SO_GOI_Y]


def goi_y_cua(da: dict) -> list[str]:
    co = {b["id"] for b in danh_sach() if b["co"]}
    return [x for x in da.get("nhac_goi_y", []) if x in co] or doan(da)


# ------------------------------------------------------------------ ghép
GIONG_STEREO = "aresample=48000,aformat=channel_layouts=mono,pan=stereo|c0=c0|c1=c0"  # để ffmpeg tự đổi mono sang stereo thì giọng nhỏ đi 3 dB


def do_to(p: Path, loc: str = "anull") -> float | None:
    """Độ to trung bình (LUFS), không tính chỗ im. None khi không có tiếng."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(p), "-vn", "-af", loc + ",ebur128", "-f", "null", "-"], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, creationflags=may.KHONG_CUA_SO)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m and float(m[-1]) > -60 else None


def doan_loi(cau: list[dict]) -> list[tuple[float, float]]:
    """Các đoạn nhạc phải nhỏ. Hai câu gần nhau thì gộp, để nhạc không lên xuống liên tục."""
    ra: list[list[float]] = []
    for c in sorted(cau, key=lambda c: c["start"]):
        a, b = c["start"] - VAO, c["start"] + c["dai"] + RA
        if ra and a - ra[-1][1] < 0.6:
            ra[-1][1] = max(ra[-1][1], b)
        else:
            ra.append([a, b])
    return [(a, b) for a, b in ra]


def ghep(video: Path, bai: Path, cau: list[dict], dai: float, to: str, ra: Path, rieng: Path | None = None) -> None:
    """Thêm nhạc vào `video`, ghi ra `ra`. `rieng`: chỉ nhạc, không nhỏ theo lời, để chỉnh tay trong CapCut."""
    goc = ra.with_name("nhac.tam.wav")
    try:
        may.ffmpeg("-stream_loop", "-1", "-t", f"{dai + 30:.3f}", "-i", bai, "-vn", "-af", f"silenceremove=start_periods=1:start_threshold=-60dB,aresample=48000,aformat=channel_layouts=stereo,atrim=0:{dai:.3f}",
                   "-t", f"{dai:.3f}", goc)
        nhac, giong = do_to(goc), do_to(video, GIONG_STEREO) if cau else None
        if nhac is None:
            raise LoiStudio("Bài nhạc này không có tiếng.")
        tang = min(20.0, (KHONG_LOI if giong is None else giong - DUOI_LOI) + TO.get(to, 0.0) - nhac)
        cuoi = min(2.0, dai / 4)
        nen = f"volume={tang:.2f}dB,afade=t=in:d=0.3,afade=t=out:st={dai - cuoi:.3f}:d={cuoi:.3f}"
        if rieng:
            may.ffmpeg("-i", goc, "-af", nen + ",alimiter=limit=0.95:level=false", "-c:a", "aac", "-b:a", "192k", rieng)
        if giong is None:
            may.ffmpeg("-i", video, "-i", goc, "-filter_complex", f"[1:a]{nen},alimiter=limit=0.95:level=false[a]", "-map", "0:v", "-map", "[a]",
                       "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{dai:.3f}", "-movflags", "+faststart", ra)
            return
        k = 1 - 10 ** (-NHUONG / 20)
        ha = "+".join(f"clip(min((t-{a:.3f})/{VAO},({b:.3f}-t)/{RA}),0,1)" for a, b in doan_loi(cau))
        may.ffmpeg("-i", video, "-i", goc, "-filter_complex",
                   f"[1:a]{nen},asetnsamples=n=256,volume='1-{k:.4f}*({ha})':eval=frame[n];[0:a]{GIONG_STEREO}[g];"
                   f"[g][n]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.95:level=false[a]",
                   "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{dai:.3f}", "-movflags", "+faststart", ra)
    finally:
        goc.unlink(missing_ok=True)



# ------------------------------------------------------------------ nghe thử cùng video, chưa xuất bản mới
def tep_loi(ban: Path) -> Path:
    """Tiếng lời đọc chưa có nhạc của một bản xuất có nhạc."""
    return ban.with_suffix(".loi.m4a")


def do_loi(p: Path, dai: float) -> list[dict]:
    """Chỗ nào có lời, đo từ tiếng của bản xuất cũ chưa ghi mốc câu đọc."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(p), "-vn", "-af", "silencedetect=noise=-45dB:d=0.3", "-f", "null", "-"], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, creationflags=may.KHONG_CUA_SO)
    if "Audio:" not in r.stderr:
        return []
    ra, dau = [], 0.0
    for kieu, so in re.findall(r"silence_(start|end): (-?[\d.]+)", r.stderr) + [("start", str(dai))]:
        if kieu == "end":
            dau = float(so)
        elif dau is not None:
            if float(so) - dau > 0.05:
                ra.append({"start": dau, "dai": float(so) - dau})
            dau = None
    return ra


def nghe_thu(d, ban: str) -> Path:
    """Video của bản `ban` với nhạc đang chọn, ghép đúng cách lúc xuất. Giữ lại một file, chọn lại bài cũ thì khỏi ghép lại."""
    if ban not in d.ban_xuat():
        raise LoiStudio("Không thấy bản này. Tải lại trang.")
    goc, chon = d.goc / "xuat" / ban, d.da.get("nhac") or {}
    ma, to = chon.get("bai", ""), chon.get("to", "vua")
    bai, moc, loi = tep(ma) if ma else None, d.da.get("moc_ban", {}).get(ban), tep_loi(goc)
    co_nhac = ban in d.da.get("nhac_ban", {})
    if co_nhac and moc is None:
        raise LoiStudio("Bản này xuất trước khi có phần nghe thử nên nhạc cũ còn dính trong tiếng. Bấm Cập nhật video một lần, từ bản đó là nghe thử được.")
    khoa = hashlib.sha1(repr([ban, goc.stat().st_mtime_ns, ma, to, bai and bai.stat().st_mtime_ns]).encode()).hexdigest()[:12]
    ra = goc.parent / "nghe_thu" / f"{khoa}.mp4"
    with _khoa_thu:
        if ra.is_file():
            return ra
        ra.parent.mkdir(exist_ok=True)
        for p in ra.parent.iterdir():
            try:
                p.unlink()
            except OSError:  # trình duyệt còn đang mở, lần sau xóa
                pass
        sach, tam = ra.with_name("sach.tam.mp4"), ra.with_name("ra.tam.mp4")
        try:
            if not co_nhac:
                nguon = goc
            else:  # thay tiếng có nhạc cũ bằng tiếng chỉ có lời
                nguon = sach
                them = ["-i", loi, "-map", "0:v", "-map", "1:a"] if loi.is_file() else ["-map", "0:v"]
                may.ffmpeg("-i", goc, *them, "-c", "copy", "-movflags", "+faststart", sach)
            if bai:
                dai = may.thong_tin(goc)["dai"]
                ghep(nguon, bai, do_loi(nguon, dai) if moc is None else [{"start": a, "dai": b} for a, b in moc], dai, to, tam)
                tam.replace(ra)
            elif co_nhac:
                sach.replace(ra)
            else:
                return goc
        finally:
            for p in (sach, tam):
                p.unlink(missing_ok=True)
    return ra


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    hong = tai(lambda i, n, ten: print(f"    nhạc {i + 1}/{n}: {ten}", flush=True))
    print(f"    !   chưa tải được: {', '.join(hong)}" if hong else "    OK  kho nhạc nền")
    sys.exit(1 if hong else 0)
