"""FLUX.2 vẽ khung đầu, Wan 2.2 làm cho nó chuyển động (cả hai chạy trong ComfyUI)."""

from __future__ import annotations

import math
import random
import threading
from pathlib import Path

from studio import may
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


def _anh(nc, dest: Path, prompt: str, refs: list[Path]) -> None:
    from custom_tools.comfyui_local.image_tool import LocalFlux2ImageGeneratorTool

    _goi(LocalFlux2ImageGeneratorTool(), nc, prompt=prompt, output_path=str(dest),
         aspect_ratio=ti_le(nc.da["rong"], nc.da["cao"]), reference_image_paths=[str(r) for r in refs],
         seed=random.randint(1, 2**48))


def chuan_bi(canh: dict, nc) -> None:
    dest = nc.thu_muc(canh) / "anh.png"
    if dest.is_file():
        return
    chung = nc.da["chung"]
    refs = nc.anh_tham_khao()
    nguoi = canh.get("co_nguoi") and chung["nhan_vat"]
    if nguoi and not refs:  # một ảnh gốc của nhân vật để mọi cảnh cùng một khuôn mặt
        goc = nc.goc / "nhan_vat.png"
        if not goc.is_file():
            _anh(nc, goc, f"Portrait, waist up, facing camera, plain background. {chung['nhan_vat']}. {chung['phong_cach']}", [])
        refs = [goc]
    phan = [canh["anh"]]
    if nguoi:
        phan.append(f"The person: {chung['nhan_vat']}" + (", same face, hair and outfit as in the reference image" if refs else ""))
    if chung["san_pham"]:
        phan.append(f"Main subject if visible: {chung['san_pham']}")
    phan += [f"Setting: {chung['boi_canh']}" if chung["boi_canh"] else "", chung["phong_cach"],
             canh["kieu"] if nc.da["giu_phong_cach"] and canh["kieu"].isascii() else "",
             "No text, no letters, no logo, no watermark"]
    _anh(nc, dest, ". ".join(p.strip().rstrip(".") for p in phan if p.strip()) + ".", refs[:4])


def lam(canh: dict, nc) -> None:
    from custom_tools.comfyui_local.video_tool import LocalWan22VideoGeneratorTool

    tm = nc.thu_muc(canh)
    chuan_bi(canh, nc)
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
            _goi(LocalWan22VideoGeneratorTool(), nc, prompt=prompt, output_dir=str(tm), output_path=str(tam),
                 image_path=str(dau), duration=min(TOI_DA, max(2.0, moi + 0.1)),
                 aspect_ratio=ti_le(nc.da["rong"], nc.da["cao"]), seed=random.randint(1, 2**48))
            tam.replace(p)
        phan.append(p)
        if i < n:
            dau = tm / f"cuoi_{i}.png"
            may.ffmpeg("-sseof", "-0.5", "-i", p, "-update", "1", dau)
    nc.chuan_hoa(phan, canh, moi)
