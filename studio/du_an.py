"""Dự án Studio: một thư mục out/studio/<id>/ có du_an.json, video mẫu, kết quả phân tích, từng cảnh và video xong."""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import threading
import time
from pathlib import Path

from studio import may
from studio.may import GOC, LoiStudio

import dung_code
import make_voice

KHOA = threading.RLock()
DANG_CHAY = ("phan_tich", "tim", "lap", "tao")
DUOI_VIDEO = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
DUOI_ANH = {".png", ".jpg", ".jpeg", ".webp"}


def kho() -> Path:
    return Path(os.getenv("STUDIO_OUT") or GOC / "out" / "studio")


class DuAn:
    def __init__(self, ma: str):
        if not re.fullmatch(r"\d{8}-\d{6}-[0-9a-f]{4}", ma):
            raise KeyError(ma)
        self.ma, self.goc = ma, kho() / ma
        f = self.goc / "du_an.json"
        if not f.is_file():
            raise KeyError(ma)
        self.da = json.loads(f.read_text(encoding="utf-8"))
        self.da["giong"] = make_voice.VIENEU_VOICES.get(self.da["giong"], self.da["giong"])  # dự án cũ ghi nu / nam
        self._dung = threading.Event()
        self.ban_giu: dict[tuple[int, str], str] = {}  # (số cảnh, tên file) -> lỗi của bản đang cất trong canh/<số>/giu

    @classmethod
    def moi(cls, ten: str, tieng: str, giong: str = make_voice.VIENEU_VOICES["nu"], khung: bool = False) -> "DuAn":
        ma = time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(2)
        goc = kho() / ma
        goc.mkdir(parents=True)
        da = {"ma": ma, "ten": Path(ten).stem[:60], "luc": time.time(), "tieng": tieng, "trang_thai": "moi", "viec": "",
              "buoc": "", "tien": [0, 0], "loi": "", "yeu_cau": "", "giu_phong_cach": True, "giu_chuyen_dong": True, "khung": khung,
              "giong": giong, "canh": [], "chung": {}, "chu_y": []}
        (goc / "du_an.json").write_text(json.dumps(da, ensure_ascii=False), encoding="utf-8")
        return cls(ma)

    def nhan_ban(self) -> "DuAn":
        """Dự án mới giữ phân tích, kế hoạch và clip đã làm; chưa có bản xuất."""
        ma = time.strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(2)
        tam, goc = kho() / f".chep-{ma}", kho() / ma
        try:
            shutil.copytree(self.goc, tam, ignore=lambda p, _: {"xuat", "nhat_ky.txt"} if Path(p) == self.goc else set())
            tam.rename(goc)
        except OSError:
            shutil.rmtree(tam, ignore_errors=True)
            raise LoiStudio("Không chép được dự án. Kiểm tra chỗ trống trên ổ đĩa.") from None
        d = DuAn(ma)
        tt, viec = (("ke_hoach", "lap") if d.da["chung"] else ("cho_yeu_cau", "phan_tich") if d.da["canh"] else ("dung", "phan_tich"))
        d.luu(ma=ma, ten=f"{d.da['ten']} (bản sao)"[:80], luc=time.time(), trang_thai=tt, viec=viec, loi="", buoc="", chu_y=[], chua_xuat="", nhac_ban={}, moc_ban={})
        return d

    def xoa(self) -> None:
        """Xóa hẳn thư mục dự án. Đổi tên trước: file nào đang mở thì dừng lại, không để dự án mất một nửa."""
        di = kho() / f".xoa-{self.ma}"
        for i in range(8):
            try:
                self.goc.rename(di)
                break
            except OSError:
                time.sleep(0.1 * (i + 1))
        else:
            raise LoiStudio("File của dự án đang mở ở chỗ khác. Đóng lại rồi thử.")
        shutil.rmtree(di, ignore_errors=True)

    # ---------------------------------------------------------------- lưu
    def luu(self, **doi) -> None:
        with KHOA:
            self.da.update(doi)
            f = self.goc / "du_an.json"
            tam = f.with_suffix(".tam")
            tam.write_text(json.dumps(self.da, ensure_ascii=False, indent=1), encoding="utf-8")
            for i in range(10):  # Windows: phần mềm diệt virus hay giữ file trong chốc lát
                try:
                    tam.replace(f)
                    return
                except PermissionError:
                    time.sleep(0.05 * (i + 1))
            tam.replace(f)

    def dang_chay(self) -> bool:
        return self.da["trang_thai"] in DANG_CHAY

    def dung(self) -> bool:
        return self._dung.is_set()

    # ---------------------------------------------------------------- file
    @property
    def mau(self) -> Path:
        return next(self.goc.glob("mau.*"))

    @property
    def nhat_ky(self) -> Path:
        return self.goc / "nhat_ky.txt"

    def thu_muc(self, canh: dict) -> Path:
        p = self.goc / "canh" / f"{canh['so']:02d}"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def clip(self, canh: dict) -> Path:
        return self.thu_muc(canh) / "clip.mp4"

    def clip_rieng(self, canh: dict) -> Path | None:
        return next(iter(self.thu_muc(canh).glob("rieng.*")), None)

    def ban_xuat(self) -> list[str]:
        """Các bản đã xuất, cũ trước mới sau."""
        x = self.goc / "xuat"
        return sorted(p.name for p in x.glob("ban_*.mp4")) or (["video.mp4"] if (x / "video.mp4").is_file() else [])

    def anh_bia(self) -> str:
        """Ảnh đại diện (đường dẫn trong dự án); chưa có ảnh nào thì là video mẫu."""
        so = [self.da["canh"][0].get("anh_mau")] if self.da["canh"] else []
        for p in ("xuat/bia.jpg", "canh/01/anh.png", *[f"phan_tich/{s}" for s in so if s]):
            if (self.goc / p).is_file():
                return p
        return next((p.name for p in self.goc.glob("mau.*") if p.suffix != ".part"), "")

    def anh_tai_len(self) -> list[Path]:
        return sorted(p for p in (self.goc / "anh").glob("*") if p.suffix != ".part") if (self.goc / "anh").is_dir() else []

    def anh_loai(self, loai: str) -> list[Path]:
        """Ảnh người dùng gửi theo loại Qwen nhận ra (nguoi, san_pham, boi_canh); chưa nhận được thì coi như loại nào cũng hợp."""
        return [p for p in self.anh_tai_len() if p != self.logo() and (self.loai_cua(p.name) or loai) == loai]

    def loai_cua(self, ten: str) -> str:
        """Loại của một ảnh: người dùng tải vào ô nào thì là loại đó, còn lại theo Qwen nhận ra; rỗng là chưa biết."""
        return self.da.get("anh_o", {}).get(ten) or self.da.get("loai_anh", {}).get(ten, {}).get("loai", "")

    def logo(self) -> Path | None:
        return next((p for p in self.anh_tai_len() if "logo" in p.stem.lower()), None)

    # ---------------------------------------------------------------- hình
    def chuan_hoa(self, nguon: list[Path], canh: dict, moi: float | None = None, lap: bool = False) -> None:
        """Nối các đoạn, đưa về đúng cỡ, nhịp khung và số khung của cảnh, bỏ tiếng, ghi ra clip của cảnh."""
        r, c, f = self.da["rong"], self.da["cao"], self.da["fps"]
        vao, loc = [], []
        for i, p in enumerate(nguon):
            vao += (["-stream_loop", "-1"] if lap else []) + ["-i", p]
            cat = f"trim=0:{moi:.4f}," if moi and len(nguon) > 1 and i < len(nguon) - 1 else ""
            loc.append(f"[{i}:v]{cat}setpts=PTS-STARTPTS,scale={r}:{c}:force_original_aspect_ratio=increase:flags=lanczos,"
                       f"crop={r}:{c},setsar=1,fps={f},format=yuv420p[v{i}]")
        noi = "".join(f"[v{i}]" for i in range(len(nguon))) + f"concat=n={len(nguon)}:v=1[n];[n]tpad=stop_mode=clone:stop_duration=0.2[ra]"
        tam = self.thu_muc(canh) / "clip.tam.mp4"
        may.ffmpeg(*vao, "-filter_complex", ";".join([*loc, noi]), "-map", "[ra]", "-frames:v", canh["khung"], "-an",
                   "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-video_track_timescale", "90000", tam)
        tam.replace(self.clip(canh))

    def giay_canh(self, canh: dict) -> float:
        return canh["khung"] / dung_code.fps_value(self.da["fps"])

    def danh_dau(self, canh: dict | None = None, viec: str = "") -> None:
        """Có chỗ đã đổi mà video xuất ra chưa có. `viec`: loi, chu, hinh."""
        self.da["chua_xuat"] = self.da.get("chua_xuat") or "sua"
        if canh is not None and viec not in canh.setdefault("sua", []):
            canh["sua"].append(viec)

    def bo_ket_qua(self, canh: dict, ca_anh: bool) -> None:
        """Bỏ dấu đạt / chưa đạt của lần kiểm trước."""
        self.danh_dau()
        for ten in ("clip.mp4", *(["anh.png"] if ca_anh else [])):
            self.ban_giu.pop((canh["so"], ten), None)
        for k in ("chua_dat", "nhac", "chap_nhan", "clip_dat", "chua_kiem", "du_phong", "hinh_xau", "tu_nhan", "hong", *(["anh_dat"] if ca_anh else [])):
            canh.pop(k, None)
        canh.update(xong=False, loi_bao="")

    def xoa_clip(self, canh: dict, ca_anh: bool = True) -> None:
        """Bỏ kết quả cũ của một cảnh (giữ clip người dùng tải lên)."""
        for p in self.thu_muc(canh).iterdir():
            if p.is_file() and not p.name.startswith("rieng.") and (ca_anh or p.name != "anh.png"):
                p.unlink()
        self.bo_ket_qua(canh, ca_anh)

    def bo_dung(self, canh: dict) -> None:
        """Dựng lại cảnh chữ nhưng giữ các hình đã vẽ."""
        self.danh_dau()
        for p in self.thu_muc(canh).iterdir():
            if p.is_file() and (p.name == "clip.mp4" or p.name.startswith("render")):
                p.unlink()
        for k in ("du_phong", "chua_kiem", "hong"):
            canh.pop(k, None)
        canh.update(xong=False, loi_bao="")

    def xoa_clip_tru(self, canh: dict, giu: Path) -> None:
        """Thay clip người dùng tải lên: bỏ clip cũ và kết quả cũ, giữ file vừa nhận."""
        for p in self.thu_muc(canh).iterdir():
            if p.is_file() and p != giu:
                p.unlink()
        self.bo_ket_qua(canh, True)

    def lay_canh(self, so: int) -> dict:
        for c in self.da["canh"]:
            if c["so"] == so:
                return c
        raise LoiStudio(f"không có cảnh {so}")
