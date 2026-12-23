"""Kiểm tra máy móc cho từng clip: đúng độ dài, đúng khung, không đen, không đứng hình. Mặt méo, tay lỗi thì người xem tự bắt."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

from studio import may


DAU_CANH = 1.5  # giây


def khung_nho(video: Path, giay: float, n: int = 8) -> np.ndarray:
    """n khung hình cỡ nhỏ, cách đều trong `giay` giây đầu của clip."""
    r = subprocess.run(["ffmpeg", "-v", "error", "-t", f"{giay:.3f}", "-i", str(video), "-vf", f"fps={n / max(giay, 0.1):.4f},scale=48:48,format=gray",
                        "-f", "rawvideo", "-"], capture_output=True, stdin=subprocess.DEVNULL, creationflags=may.KHONG_CUA_SO)
    d = np.frombuffer(r.stdout, np.uint8)
    return d[: len(d) // 2304 * 2304].reshape(-1, 48, 48).astype(float)


def loi_clip(video: Path, giay: float, rong: int, cao: int, xet_dung_hinh: bool = True, do_hoa: bool = False) -> str:
    """Câu báo lỗi, rỗng nếu đạt. Đồ họa hay hiện ra ở đầu cảnh rồi đứng cho người xem đọc, nên xem kỹ cả đoạn đầu."""
    t = may.thong_tin(video)
    if abs(t["dai"] - giay) > 0.12:
        return f"dài {t['dai']:.1f} giây, cần {giay:.1f}"
    if (t["rong"], t["cao"]) != (rong, cao):
        return f"sai khung {t['rong']}x{t['cao']}"
    k = khung_nho(video, giay)
    if not len(k):
        return "không đọc được hình"
    if np.mean((k.mean(axis=(1, 2)) < 8) & (k.std(axis=(1, 2)) < 4)) > 0.5:
        return "hình bị đen"
    if xet_dung_hinh and dung_im(k) and not (do_hoa and not dung_im(khung_nho(video, min(giay, DAU_CANH)))):
        return "hình đứng im"
    return ""


def dung_im(k: np.ndarray) -> bool:
    return len(k) > 2 and np.abs(np.diff(k, axis=0)).mean() < 0.05


def khung_xem(video: Path, thu_muc: Path, giay: float) -> list[Path]:
    """Ba khung hình đầu, giữa, cuối của clip để Qwen xem."""
    ra = []
    for i, phan in enumerate((0.15, 0.5, 0.9), 1):
        p = thu_muc / f"xem_{i}.jpg"
        may.ffmpeg("-ss", f"{giay * phan:.2f}", "-i", video, "-frames:v", "1", "-vf", "scale=-2:768", "-update", "1", p)
        ra.append(p)
    return ra
