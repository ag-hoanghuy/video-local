"""FLUX.2 hoặc Qwen-Image-Edit vẽ khung đầu, Wan 2.2 làm cho nó chuyển động (đều chạy trong ComfyUI).

Hình có ảnh chuẩn của nhân vật, sản phẩm thì Qwen Edit vẽ vì giữ giống hơn; hình khác, hoặc Qwen Edit lỗi, thì FLUX vẽ.
Mặc định dùng Wan 14B; máy chưa tải (setup.bat full) hoặc chọn 5B trong Cài đặt thì dùng 5B."""

from __future__ import annotations

import math
import random
import re
import threading
from pathlib import Path

import requests

from studio import cai_dat, may
from studio.may import DaDung, LoiStudio

TOI_DA = 5.0  # giây mỗi clip Wan; cảnh dài hơn thì nối tiếp từ khung cuối
TI_LE = {"9:16": 9 / 16, "16:9": 16 / 9, "1:1": 1.0, "4:3": 4 / 3, "3:4": 3 / 4}


def ti_le(rong: int, cao: int) -> str:
    return min(TI_LE, key=lambda k: abs(math.log(TI_LE[k] / (rong / cao))))


def _goi(tool, nc, **kw) -> None:
    """Gọi ComfyUI ở luồng riêng để bấm Dừng thì ngắt được."""
    kq: dict = {}

    def viec():
        try:
            kq.update(tool._run(**kw))
        except Exception as exc:  # lỗi mạng giữa chừng, ổ đầy...
            kq.update(success=False, error=str(exc))

    t = threading.Thread(target=viec, daemon=True)
    t.start()
    while t.is_alive():
        t.join(0.4)
        if nc.dung():
            may.ngat_comfy()
            t.join(60)
            raise DaDung
    if not kq.get("success"):
        loi = str(kq.get("error"))
        if "is not running" in loi:
            raise LoiStudio("Chưa bật ComfyUI. Chạy start-studio.bat rồi bấm Tiếp tục.")
        raise RuntimeError(loi)


HONG_NHIEU = 2  # Qwen Edit lỗi bấy nhiêu lần thì cả lượt còn lại dùng FLUX


def dung_qwen(nc) -> bool:
    return cai_dat.doc()["ve"] == "qwen" and len(getattr(nc, "ve_hong", [])) < HONG_NHIEU and co_qwen_edit()


def _anh(nc, dest: Path, prompt: str, refs: list[Path]) -> None:
    from custom_tools.comfyui_local.image_tool import LocalFlux2ImageGeneratorTool

    if refs and dung_qwen(nc):
        try:
            return _anh_qwen(nc, dest, prompt, refs)
        except RuntimeError as exc:
            if isinstance(exc, (LoiStudio, DaDung)):
                raise
            nc.__dict__.setdefault("ve_hong", []).append(str(exc))
            with nc.nhat_ky.open("a", encoding="utf-8") as f:
                f.write(f"Qwen Edit vẽ lỗi, chuyển sang FLUX: {str(exc)[:300]}\n")
    _goi(LocalFlux2ImageGeneratorTool(), nc, prompt=prompt, output_path=str(dest),
         aspect_ratio=ti_le(nc.da["rong"], nc.da["cao"]), reference_image_paths=[str(r) for r in refs],
         seed=random.randint(1, 2**48))


def _anh_qwen(nc, dest: Path, prompt: str, refs: list[Path]) -> None:
    from custom_tools.comfyui_local.image_tool import LocalQwenImageEditTool

    _goi(LocalQwenImageEditTool(), nc, prompt=prompt, output_path=str(dest), aspect_ratio=ti_le(nc.da["rong"], nc.da["cao"]),
         reference_image_paths=[str(r) for r in refs], seed=random.randint(1, 2**48))


def can_anh_goc(nc) -> list[str]:
    """Ảnh chuẩn cần vẽ trước để người và sản phẩm giống nhau ở mọi cảnh. Có ảnh thật người dùng gửi thì khỏi vẽ."""
    chung, canh = nc.da["chung"], [c for c in nc.da["canh"] if c["cong_cu"] == "wan"]
    return [ten for ten, can in (
        ("nhan_vat", chung["nhan_vat"] and any(c.get("co_nguoi") for c in canh) and not nc.anh_loai("nguoi")),
        ("san_pham", chung.get("ten_vat") and any(c.get("co_san_pham") for c in canh) and not nc.anh_loai("san_pham"))) if can]


def ve_goc(nc, ten: str, nhac: str = "") -> Path:
    chung, dest = nc.da["chung"], nc.goc / f"{ten}.png"
    ta = (f"Portrait, waist up, facing camera, empty hands, plain background. {chung['nhan_vat']}" if ten == "nhan_vat" else
          f"Product photo of one {chung['ten_vat']}, whole object in frame, plain light background. {chung['san_pham']}. No people, no text, no logo")
    _anh(nc, dest, f"{ta}. {chung['phong_cach']}. {nhac}".strip(), [])
    return dest


def anh_chuan(nc, ten: str) -> list[Path]:
    """Ảnh thật của người dùng, không có thì ảnh chuẩn máy đã vẽ."""
    p = nc.goc / f"{ten}.png"
    return nc.anh_loai({"nhan_vat": "nguoi"}.get(ten, ten))[:2] or ([p] if p.is_file() else [])


def chuan_bi(canh: dict, nc, so: int = 1) -> None:
    """Vẽ khung đầu ra anh.png. `so` > 1: vẽ nhiều bản anh_1.png, anh_2.png... để Qwen chọn một."""
    tm = nc.thu_muc(canh)
    if (tm / "anh.png").is_file():
        return
    for i in range(1, so + 1):
        dest = tm / (f"anh_{i}.png" if so > 1 else "anh.png")
        if not dest.is_file():
            _ve(canh, nc, dest)


NET = re.compile(r"illustrat|cartoon|flat|2d|3d|vector|render|light|palette|colou?r|cinematic|realis|anime|line|shad|texture|outline|minimal|tone|grain|film", re.I)
VAT_MAU = re.compile(r"\b(?:text|charts?|bars?|screens?|robots?|office|desks?|laptops?|phones?|servers?|computers?|persons?|man|men|woman|women|people|characters?|"
                     r"trucks?|cars?|bridges?|logos?|terminals?|code\w*|graphics?|diagrams?|icons?|buttons?)\b", re.I)


def loc_kieu(kieu: str) -> str:
    """Chỉ giữ phần nói về nét vẽ, ánh sáng, màu; bỏ vế nhắc đồ vật của video mẫu."""
    return ", ".join(v.strip() for v in re.split(r"[,;.:]", kieu) if v.isascii() and NET.search(v) and not VAT_MAU.search(v))


def _ve(canh: dict, nc, dest: Path) -> None:
    chung = nc.da["chung"]
    nguoi, vat = canh.get("co_nguoi") and chung["nhan_vat"], canh.get("co_san_pham") and chung.get("ten_vat")
    refs, phan = [], [canh["anh"]]

    def them(ds: list[Path], cau: str) -> str:
        moi = [p for p in ds if p not in refs][:4 - len(refs)]
        refs.extend(moi)
        return f" ({cau} image {refs.index(moi[0]) + 1})" if moi else ""

    if nguoi:
        phan.append(f"The person: {chung['nhan_vat']}" + them(anh_chuan(nc, "nhan_vat"), "same face, hair and outfit as in reference"))
    if vat:
        phan.append(f"The {chung['ten_vat']}: {chung['san_pham']}" + them(anh_chuan(nc, "san_pham"), "exactly the same object as in reference"))
    if canh.get("dang_dung") and chung.get("cach_dung"):  # chỉ nói cách đúng: nhắc cách sai thì máy vẽ lại hay vẽ đúng cái sai đó
        phan.append(f"Correct use: {chung['cach_dung']}")
    dia_diem = them([p for p in nc.anh_loai("boi_canh") if nc.da.get("loai_anh", {}).get(p.name)], "same place as in reference")
    phan += [f"Setting: {chung['boi_canh']}{dia_diem}" if chung["boi_canh"] else "", chung["phong_cach"],
             loc_kieu(canh["kieu"]) if nc.da["giu_phong_cach"] else "", canh.get("nhac", ""),
             "No text, no letters, no logo, no watermark"]
    _anh(nc, dest, ". ".join(p.strip().rstrip(".") for p in phan if p.strip()) + ".", refs)


def co_14b() -> bool:
    return _co_file((("UNETLoader", ("wan14b_high", "wan14b_low")), ("LoraLoaderModelOnly", ("wan14b_lora_high", "wan14b_lora_low")), ("VAELoader", ("wan21_vae",))))


def co_qwen_edit() -> bool:
    return _co_file((("UNETLoader", ("qwen_edit_unet",)), ("CLIPLoader", ("qwen_edit_text",)), ("VAELoader", ("qwen_edit_vae",))))


def _co_file(cac_nut: tuple) -> bool:
    """ComfyUI đã thấy đủ các file model này chưa."""
    from custom_tools.comfyui_local.workflows import model_files

    m = model_files()
    try:
        for nut, can in cac_nut:
            r = requests.get(f"{may.comfy_url()}/object_info/{nut}", timeout=30)
            if not r.ok or any(f'"{m[k]}"' not in r.text for k in can):
                return False
    except requests.RequestException:
        return False
    return True


def lam(canh: dict, nc) -> None:
    from custom_tools.comfyui_local.video_tool import LocalWan22_14BVideoGeneratorTool, LocalWan22VideoGeneratorTool

    tm = nc.thu_muc(canh)
    chuan_bi(canh, nc)
    lon = cai_dat.doc()["wan"] == "14b" and co_14b()
    with nc.nhat_ky.open("a", encoding="utf-8") as f:
        f.write(f"cảnh {canh['so']}: Wan {'14B' if lon else '5B'}\n")
    n = max(1, math.ceil(canh["giay"] / TOI_DA - 0.02))
    moi = canh["giay"] / n
    may_quay = canh["may_quay"] if nc.da["giu_chuyen_dong"] else ""
    prompt = ". ".join(x for x in (canh["anh"].rstrip("."), canh["chuyen_dong"].rstrip("."), may_quay,
                                    "natural smooth motion") if x) + "."
    dau, phan = tm / "anh.png", []
    for i in range(1, n + 1):
        p = tm / f"phan_{i}.mp4"
        if not p.is_file():
            tam = tm / f"phan_{i}.tam.mp4"
            _goi((LocalWan22_14BVideoGeneratorTool if lon else LocalWan22VideoGeneratorTool)(), nc, prompt=prompt, output_dir=str(tm), output_path=str(tam),
                 image_path=str(dau), duration=min(TOI_DA, max(2.0, moi + 0.25)),
                 aspect_ratio=ti_le(nc.da["rong"], nc.da["cao"]), seed=random.randint(1, 2**48))
            tam.replace(p)
        phan.append(p)
        if i < n:
            dau = tm / f"cuoi_{i}.png"
            may.ffmpeg("-sseof", "-0.5", "-i", p, "-update", "1", dau)
    nc.chuan_hoa(phan, canh, moi)
