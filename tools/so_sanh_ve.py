"""Vẽ cùng một cảnh bằng FLUX và Qwen Image Edit để so. Không đụng vào ảnh, clip của dự án.

    python tools/so_sanh_ve.py <mã dự án> <số cảnh>

Dự án phải có ảnh sản phẩm hoặc người (bạn tải lên, hoặc máy đã vẽ khi tạo video). ComfyUI phải đang bật.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from studio import cai_dat, may  # noqa: E402
from studio.cong_cu import wan  # noqa: E402
from studio.du_an import DuAn  # noqa: E402


def main() -> int:
    if len(sys.argv) != 3 or not sys.argv[2].isdigit():
        print(__doc__)
        return 2
    try:
        d = DuAn(sys.argv[1])
        c = d.lay_canh(int(sys.argv[2]))
    except KeyError:
        print(f"Không thấy dự án {sys.argv[1]} trong out/studio.")
        return 2
    except may.LoiStudio as exc:
        print(f"Lỗi: {exc}")
        return 2
    if not c.get("anh") or not d.da["chung"]:
        print("Dự án chưa có kế hoạch.")
        return 2
    if not may.comfy_chay():
        print("Chưa bật ComfyUI. Chạy start-studio.bat trước.")
        return 2
    if not wan.co_qwen_edit():
        print("Chưa có model Qwen Image Edit. Chạy: setup.bat edit")
        return 2
    may.nha_ollama()
    ra = d.goc / "so_sanh"
    ra.mkdir(exist_ok=True)
    goc, cai = wan._anh_qwen, cai_dat.doc
    dem = []
    wan._anh_qwen = lambda *a: (goc(*a), dem.append(1))[0]
    for ve in ("flux", "qwen"):
        cai_dat.doc = lambda ve=ve: {**cai(), "ve": ve}
        dest, t0 = ra / f"canh_{c['so']:02d}_{ve}.png", time.time()
        dest.unlink(missing_ok=True)
        wan._ve(c, d, dest)
        print(f"{ve}: {time.time() - t0:.0f} giây  {dest}")
    if not dem:
        print("Cảnh này không có ảnh sản phẩm hay nhân vật để theo, hoặc Qwen Edit bị lỗi (xem nhat_ky.txt), nên cả hai ảnh đều do FLUX vẽ.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
