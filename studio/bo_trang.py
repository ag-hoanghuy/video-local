"""Chia một cảnh chữ thành các trang: trang nào đặt ảnh thật, trang nào dùng mẫu dựng sẵn, trang nào dùng hình máy vẽ."""

from __future__ import annotations

from studio import canh_chu, mau_dung, that
from studio.ke_hoach import tu

import dung_code

MOT_TRANG, MOI_MUC = 6, 4  # một trang mẫu dài nhiều nhất 6 giây cộng 4 giây mỗi mục


def dang_dung(c: dict) -> tuple[str, list[dict]]:
    """(mẫu, các mục) của cảnh khi không có ảnh thật; ("", []) là dùng hình máy vẽ."""
    x = c.get("dung") or {}
    ten, muc = x.get("mau", ""), x.get("muc") or []
    return (ten, muc) if ten and ten != "khong" and not x.get("can_dien") and not mau_dung.sai(ten, muc) else ("", [])


def gop(c: dict, nhip: list[dict], a: int, b: int) -> dict:
    """Các nhịp a..b thành một trang."""
    if a == b and len(nhip) == 1:
        return nhip[0]
    return {**nhip[a], "loi": " ".join(n.get("loi", "") for n in nhip[a:b + 1]), "khung": sum(n["khung"] for n in nhip[a:b + 1]),
            "dong": [x for n in nhip[a:b + 1] for x in n.get("dong") or []][:2]}


def cua_so(nhip: list[dict], muc: list[dict], giay) -> tuple[int, int]:
    """Đoạn nhịp liền nhau nhắc tới nhiều mục nhất, ngắn nhất có thể."""
    toi_da, tot = MOT_TRANG + MOI_MUC * len(muc), None
    for a in range(len(nhip)):
        for b in range(a, len(nhip)):
            dai = sum(giay(n) for n in nhip[a:b + 1])
            if b > a and dai > toi_da:
                break
            w = set(tu(" ".join(n.get("loi", "") for n in nhip[a:b + 1])))
            khop = sum(len(w & set(tu(f"{x['chu']} {x['phu']}"))) >= 0.5 * len(set(tu(f"{x['chu']} {x['phu']}"))) for x in muc)
            diem = (khop, -abs(dai - min(toi_da, 2.5 * len(muc))))
            if tot is None or diem > tot[0]:
                tot = (diem, a, b)
    return tot[1], tot[2]


def mau_anh(anh: list[dict], chon: str) -> str:
    """Mẫu hợp với số ảnh thật của trang: người dùng chọn thì theo, không thì ảnh màn hình vào khung trình duyệt."""
    if chon and not mau_dung.sai(chon, [], len(anh)):
        return chon
    return "trinh_duyet" if len(anh) == 1 and anh[0]["man_hinh"] else "the_anh"


def chia(c: dict, nc) -> list[dict]:
    """[{n: nhịp, mau, muc, anh, ve: số nhịp cần hình máy vẽ hoặc None}]"""
    nhip = canh_chu.tach_nhip(c)
    giay = lambda n: dung_code.at(n["khung"], dung_code.fps_value(nc.da["fps"]))
    anh = that.da_xem(nc, c, nhip) if c.get("so_that") else []
    if anh:
        chon = (c.get("dung") or {}).get("mau", "") if (c.get("dung") or {}).get("tay") else ""
        gom = {}
        for a in anh:
            gom.setdefault(a["nhip"], []).append(a)
        if chon == "so_sanh" and len(anh) == 2 or chon == "the_anh":  # hai mẫu này cần đủ ảnh trên cùng một trang
            dau, cuoi = min(gom), max(gom)
            muc = (c.get("dung") or {}).get("muc") or []
            return [*({"n": nhip[k], "ve": k} for k in range(dau)),
                    {"n": gop(c, nhip, dau, cuoi), "mau": chon, "muc": muc if chon == "so_sanh" and len(muc) == 2 else [], "anh": anh, "ve": None},
                    *({"n": nhip[k], "ve": k} for k in range(cuoi + 1, len(nhip)))]
        return [{"n": n, "mau": mau_anh(gom[k], chon), "muc": [], "anh": gom[k], "ve": None} if k in gom else {"n": n, "ve": k} for k, n in enumerate(nhip)]
    ten, muc = dang_dung(c)
    if not ten:
        return [{"n": n, "ve": k} for k, n in enumerate(nhip)]
    a, b = cua_so(nhip, muc, giay)
    n = {**gop(c, nhip, a, b), "tieu_de": c.get("tieu_de") or c.get("ten") or ""}
    return [*({"n": nhip[k], "ve": k} for k in range(a)),
            {"n": n, "mau": ten, "muc": muc, "anh": [], "ve": a if mau_dung.doc()[ten].HINH else None},
            *({"n": nhip[k], "ve": k} for k in range(b + 1, len(nhip)))]


def can_ve(c: dict, nc) -> list[int]:
    """Các nhịp cần hình máy vẽ."""
    return [t["ve"] for t in chia(c, nc) if t["ve"] is not None]
