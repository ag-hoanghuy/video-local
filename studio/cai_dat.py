"""Cài đặt chung cho mọi dự án, lưu ở out/studio/cai_dat.json. Đang chạy mà đổi thì bước sau mới theo."""

from __future__ import annotations

import json

from studio.du_an import KHOA, kho

import make_voice

MAC_DINH = {"tu_dong": False, "sua_kich_ban": 5, "so_anh": 3, "wan": "14b", "ve": "qwen", "qwen_viet": "35b", "qwen_xem": "8b", "giong": make_voice.VIENEU_VOICES["nu"]}
CHON = {"tu_dong": (False, True), "sua_kich_ban": (3, 5, 8), "so_anh": (1, 3, 5), "wan": ("14b", "5b"), "ve": ("qwen", "flux"), "qwen_viet": ("35b", "8b"), "qwen_xem": ("8b", "35b")}


def hop_le(k: str, v) -> bool:
    return any(type(v) is type(x) and v == x for x in CHON[k]) if k in CHON else k == "giong" and isinstance(v, str) and bool(v.strip())


def doc() -> dict:
    try:
        d = json.loads((kho() / "cai_dat.json").read_text(encoding="utf-8"))
        return {**MAC_DINH, **{k: v for k, v in d.items() if hop_le(k, v)}}
    except (OSError, ValueError, AttributeError):  # chưa có, hoặc file hỏng
        return dict(MAC_DINH)


def luu(doi: dict) -> dict:
    if not all(hop_le(k, v) for k, v in doi.items()):
        raise ValueError("cài đặt không hợp lệ")
    with KHOA:
        d = {**doc(), **doi}
        f = kho() / "cai_dat.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        tam = f.with_suffix(".tam")
        tam.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        tam.replace(f)
    return d
