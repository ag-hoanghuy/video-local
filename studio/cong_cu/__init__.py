"""Mỗi công cụ là một file .yaml (khai báo) và một file .py cùng thư mục (đoạn nối).

Thêm công cụ mới: thêm <id>.yaml có `ten`, `can`, `code: <tên file .py>`, và file .py đó có
    lam(canh, nc) -> None        làm ra file nc.clip(canh), dài ít nhất canh["khung"] khung hình
    chuan_bi(canh, nc) -> None   (không bắt buộc) bước chạy trước cho mọi cảnh, ví dụ vẽ ảnh đầu
rồi thêm id vào quy_tac.yaml. Phần còn lại của Studio không phải sửa.
"""

from __future__ import annotations

import importlib
from pathlib import Path

import yaml

THU_MUC = Path(__file__).resolve().parent


def doc() -> dict[str, dict]:
    ds = {}
    for p in THU_MUC.glob("*.yaml"):
        ds[p.stem] = {"id": p.stem, "thu_tu": 99, "can": [], **yaml.safe_load(p.read_text(encoding="utf-8"))}
    return dict(sorted(ds.items(), key=lambda kv: kv[1]["thu_tu"]))


def co(cc: dict) -> bool:
    """Đã nối vào Studio và đã cài trên máy (ComfyUI có đang bật hay không thì xét lúc chạy)."""
    if not cc.get("code"):
        return False
    if "hyperframes" in cc["can"]:
        from studio import may

        return may.co_hyperframes()
    return True


def nap(cc: dict):
    return importlib.import_module(f"studio.cong_cu.{cc['code']}")
