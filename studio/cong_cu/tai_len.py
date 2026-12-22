"""Dùng clip người dùng tự tải lên: cắt đúng khung và độ dài của cảnh, ngắn quá thì lặp lại."""

from studio.may import LoiStudio


def lam(canh: dict, nc) -> None:
    src = nc.clip_rieng(canh)
    if not src:
        raise LoiStudio(f"Cảnh {canh['so']} chưa có clip. Tải clip lên hoặc đổi cách làm.")
    nc.chuan_hoa([src], canh, lap=True)
