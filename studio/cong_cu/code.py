"""Cảnh chữ, HyperFrames dựng clip. Mỗi trang là ảnh thật người dùng tải, mẫu dựng sẵn (studio/mau_dung) hoặc hình do máy vẽ (studio/canh_chu.py).
Không vẽ được hình thì dùng mẫu toàn chữ."""

from __future__ import annotations

import html
import json
import re
import shutil
from pathlib import Path

from studio import bo_trang, canh_chu, khung_kenh, kiem_hinh, mau_dung, may, that, ve_codex
from studio.cong_cu import wan
from studio.may import GOC, LoiStudio

import dung_code

MAU = Path(__file__).resolve().parent.parent / "mau_canh"
GSAP = GOC / "hyperframes/node_modules/hyperframes/dist/vendor/npm/gsap@3.15.0/dist/gsap.min.js"
SO = re.compile(r"\d+(?:[.,]\d+)*")
KIEM_LAI = 2  # số lượt vẽ lại hình cảnh chữ bị Qwen chê
NGUOI_CACH = 2  # vẽ nhân vật chính rồi thì ít nhất bấy nhiêu hình sau vẽ thứ khác


# ------------------------------------------------------------------ màu và cỡ chữ
def _sang(mau: str) -> float:
    k = [int(mau[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    k = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in k]
    return 0.2126 * k[0] + 0.7152 * k[1] + 0.0722 * k[2]


def tuong_phan(a: str, b: str) -> float:
    x, y = sorted((_sang(a), _sang(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def chon_mau(ds: list[str]) -> dict:
    """Nền, chữ, màu nhấn từ bảng màu của cảnh mẫu; chữ luôn đủ tương phản với nền."""
    nen = ds[0] if ds else "#14213d"
    chu = max(("#ffffff", "#101216"), key=lambda m: tuong_phan(m, nen))

    def ruc(m):
        k = [int(m[i:i + 2], 16) for i in (1, 3, 5)]
        return max(k) - min(k)

    nhan = [m for m in [*ds[1:], "#ffb703", "#c2410c"] if tuong_phan(m, nen) >= 3 and ruc(m) > 60]
    nhan_mau = nhan[0] if nhan else chu
    return {"nen": nen, "chu": chu, "nhan": nhan_mau,
            "tren_nhan": max(("#ffffff", "#101216"), key=lambda m: tuong_phan(m, nhan_mau))}


MAU_TEN = {  # tên màu trong yêu cầu -> (làm nền, làm chữ)
    "xanh đậm": ("#10245c", "#4f8cff"), "xanh navy": ("#10245c", "#4f8cff"), "xanh than": ("#10245c", "#4f8cff"), "xanh dương đậm": ("#10245c", "#4f8cff"),
    "xanh lá đậm": ("#0f3d2a", "#4ade80"), "xanh lá": ("#15803d", "#4ade80"), "xanh nhạt": ("#cfe8ff", "#8ecbff"), "xanh dương": ("#1d4ed8", "#60a5fa"),
    "xanh": ("#1d4ed8", "#60a5fa"), "vàng": ("#ffd23f", "#ffd23f"), "đỏ": ("#b91c1c", "#ff5a4f"), "cam": ("#ea580c", "#ff9f43"),
    "hồng": ("#fbcfe8", "#ff8fc7"), "tím": ("#4c1d95", "#c4a5ff"), "nâu": ("#4a2c1a", "#c98f5e"), "kem": ("#fff6e5", "#fff6e5"),
    "xám": ("#374151", "#d1d5db"), "trắng": ("#ffffff", "#ffffff"), "đen": ("#0b0b0f", "#101216")}


def mau_yeu_cau(chu: str) -> dict:
    """Màu người dùng ghi rõ: "nền xanh đậm, chữ vàng" -> {"nen": ..., "chu": ...}."""
    ten = "|".join(sorted(MAU_TEN, key=len, reverse=True))
    ra = {}
    for i, (k, dau) in enumerate((("nen", "nền"), ("chu", "chữ"))):
        m = re.search(rf"(?<!\w){dau}(?: màu)? ({ten})(?!\w)", chu, re.I)
        if m:
            ra[k] = MAU_TEN[m[1].lower()][i]
    return ra


def mau_canh(c: dict, da: dict) -> dict:
    """Màu của cảnh chữ: người dùng ghi màu nào thì theo màu đó, còn lại theo video mẫu."""
    ds = [x for x in c.get("mau_sac") or [] if re.fullmatch("#[a-fA-F0-9]{6}", x)] if da.get("giu_phong_cach", True) else []
    yc = mau_yeu_cau(da.get("yeu_cau", ""))
    if yc.get("nen"):
        ds = [yc["nen"], *ds[1:]]
    if yc.get("chu") and not ds:
        ds = ["#14213d"]
    mau = chon_mau(ds)
    if yc.get("chu") and tuong_phan(yc["chu"], mau["nen"]) >= 4.5:
        mau["tieu"] = yc["chu"]
        if yc["chu"] not in ("#ffffff", "#101216"):  # chữ có màu thì mảng nhấn cùng màu cho đồng bộ
            mau.update(nhan=yc["chu"], tren_nhan=max(("#ffffff", "#101216"), key=lambda m: tuong_phan(m, yc["chu"])))
    return mau


def co_chu(chu: str, rong: float, lon: int, nho: int, dong: int) -> int:
    """Cỡ chữ lớn nhất để `chu` xếp vừa số dòng cho phép."""
    for co in range(lon, nho, -4):
        toi_da, n, dai = rong / (co * 0.62), 1, 0
        for tu in chu.split():
            if len(tu) > toi_da:
                break
            if dai and dai + 1 + len(tu) > toi_da:
                n, dai = n + 1, len(tu)
            else:
                dai += len(tu) + (1 if dai else 0)
        else:
            if n <= dong:
                return co
    return nho


def so_lieu(dong: list[str]) -> list[tuple[str, str, float]]:
    """Các dòng "tên: số" -> [(tên, chữ của số, số)]."""
    muc = []
    for d in dong:
        ten, _, gia = d.rpartition(":")
        m = SO.search(gia)
        if not (ten and m):
            continue
        s = m.group()
        so = float(re.sub(r"[.,](?=\d{3}(?:\D|$))", "", s).replace(",", "."))
        muc.append((ten.strip(), gia.strip(), so))
    return muc


def _cot(dong: list[str], e) -> str:
    """Thanh biểu đồ từ các dòng "tên: số"; độ dài thanh theo đúng tỉ lệ các số."""
    muc = so_lieu(dong)
    dinh = max((m[2] for m in muc), default=0) or 1
    cung_loai = len({SO.sub("", g).strip() for _, g, _ in muc}) == 1 and len({s for _, _, s in muc}) > 1
    return "".join(f'<div class="cot vao"><div class="nhan-cot"><span>{e(t)}</span><b>{e(g)}</b></div>'
                   + (f'<div class="ranh"><i class="thanh" style="width:{max(2, s / dinh * 100):.1f}%"></i></div>' if cung_loai else "")
                   + "</div>" for t, g, s in muc)


def anh_san_pham(canh: dict, nc) -> Path | None:
    """Ảnh sản phẩm đặt lên bảng chữ: ảnh thật người dùng gửi, không có thì ảnh chuẩn máy vẽ. Cảnh kết luôn có."""
    return next(iter(wan.anh_chuan(nc, "san_pham")), None) if dung_san_pham(canh, nc.da) else None


def dung_san_pham(canh: dict, da: dict) -> bool:
    return bool(da["chung"].get("ten_vat") and not canh.get("neu_van_de") and (canh.get("co_san_pham") or _cuoi(canh, da)))


def _cuoi(canh: dict, da: dict) -> bool:
    return bool(da.get("canh")) and da["canh"][-1]["so"] == canh.get("so")


def dung_html(canh: dict, da: dict, logo: str | None, san_pham: str | None = None) -> str:
    e = lambda s: html.escape(str(s), quote=True)
    rong, cao, giay = da["rong"], da["cao"], dung_code.at(canh["khung"], dung_code.fps_value(da["fps"]))
    ngang = rong > cao
    mau = canh.get("mau") or "tieu_de"
    keu_goi = bool(san_pham and _cuoi(canh, da) and (da.get("chot") or {}).get("ket"))
    if keu_goi and mau in ("tieu_de", "danh_sach"):  # cảnh kết có sản phẩm: ảnh ở giữa, dòng cuối thành nút
        mau = "logo"
    if mau == "so_lieu":  # biểu đồ đã kín khung
        san_pham = None
    dong, tieu = list(canh.get("dong") or []), canh.get("tieu_de") or canh.get("ten") or ""
    vung = rong * 0.84
    gia = ""
    if mau == "gia":  # chữ có số là giá, đứng to nhất
        for i, d in enumerate(dong):
            if SO.search(d):
                gia = dong.pop(i)
                break
        else:
            gia, tieu = tieu, canh.get("ten") or ""
    thay = {
        "NOI_DUNG": (MAU / f"{mau}.html").read_text(encoding="utf-8"),
        "TIEU_DE": " ".join(f'<span class="tu"><i>{e(t)}</i></span>' for t in tieu.split()),
        "DONG": "".join(f'<li class="vao">{e(d)}</li>' for d in dong),
        "COT": _cot(dong, e),
        "GIA": e(gia), "CO_GIA": co_chu(gia, vung * 0.86, 190, 60, 2),
        "LOGO": f'<img class="logo" src="{e(logo)}" alt="">' if logo else "",
        "SAN_PHAM": f'<div class="sp"><img src="{e(san_pham)}" alt=""></div>' if san_pham else "",
        "LOP": (" co-anh" + (" nut" if keu_goi and mau == "logo" else "")) if san_pham else "",
        "CO_TIEU_DE": co_chu(tieu, vung * 0.52, 84, 44, 3) if san_pham and ngang else co_chu(tieu, vung, 100, 52, 3) if san_pham else co_chu(tieu, vung, 118 if ngang else {"tieu_de": 164, "logo": 150}.get(mau, 112), 52, 3 if ngang else 4),
        "TREN": khung_kenh.vung(da)[0], "DUOI": khung_kenh.vung(da)[1], "RONG": rong, "CAO": cao, "GIAY": giay, "FPS": da["fps"], "HUONG": "ngang" if ngang else "doc",
        "NHANH": round(min(1.0, giay / 2.6), 3),
        **{f"MAU_{k.upper()}": v for k, v in mau_canh(canh, da).items()},
    }
    trang = (MAU / "khung.html").read_text(encoding="utf-8").replace("{{NOI_DUNG}}", thay.pop("NOI_DUNG"))
    return re.sub(r"\{\{(\w+)\}\}", lambda m: str(thay[m.group(1)]), trang)  # một lượt: chữ người dùng không bị thay tiếp


def bang_so(c: dict) -> bool:
    """Cảnh có từ hai dòng "tên: số" khác nhau thì vẽ biểu đồ bằng mẫu. Các số bằng nhau thì biểu đồ không nói lên gì, vẽ hình như cảnh khác.
    Có ảnh thật hoặc người dùng tự chọn kiểu thì theo người dùng."""
    if c.get("so_that") or (c.get("dung") or {}).get("tay"):
        return False
    return c.get("mau") == "so_lieu" and len({s for _, _, s in so_lieu(c.get("dong") or [])}) >= 2


def ghi_loi(nc, c, loi):
    with nc.nhat_ky.open("a", encoding="utf-8") as f:
        f.write(f"Cảnh {c['so']} cảnh chữ: {str(loi)[:400]}\n")


def chuan_bi_hinh(ds: list[dict], nc) -> None:
    """Chọn hình cho mọi cảnh chữ bằng Qwen, vẽ hết, rồi cho Qwen kiểm hết: mỗi lượt card chỉ đổi model một lần."""
    xem_anh_that(ds, nc)
    ve_codex.lam_het(ds, nc)
    ds = [c for c in ds if not ve_codex.da_ve(c, nc) and not bang_so(c) and canh_chu.can_ve(c, nc) and not (canh_chu.da_ve(c, nc) and canh_chu.da_kiem(c, nc))]
    if not ds:
        return
    may.can_hoi()
    if not may.comfy_chay():
        raise LoiStudio("Chưa bật ComfyUI. Chạy start-studio.bat rồi bấm Tiếp tục.")
    can = {c["so"]: c for c in ds if not canh_chu.da_ve(c, nc)}
    if can:
        chon = _chon_hinh(can, nc)
        _ve_theo_anh_chuan(chon, nc)
        for i, (c, hinh) in enumerate(chon):
            nc.luu(buoc="Vẽ hình cho cảnh chữ", tien=[i, len(chon)])
            try:
                canh_chu.ve(c, nc, hinh, lambda cau, c=c: ghi_loi(nc, c, cau))
            except RuntimeError as exc:
                if isinstance(exc, LoiStudio):
                    raise
                ghi_loi(nc, c, exc)
    _kiem_hinh([c for c in ds if canh_chu.da_ve(c, nc)], nc)


def xem_anh_that(ds: list[dict], nc) -> None:
    """Qwen xem ảnh, clip thật để biết đặt vào nhịp nào. Ollama chưa bật thì rải đều theo thứ tự."""
    can = [c for c in ds if c.get("so_that") and that.can_xem(nc, c, canh_chu.tach_nhip(c))]
    if not can or not may.hoi_duoc():
        return
    may.nhuong_card()
    for i, c in enumerate(can):
        nc.luu(buoc="Xem ảnh bạn tải lên", tien=[i, len(can)])
        that.xem(nc, c, canh_chu.tach_nhip(c))
    may.nha_ollama()
    nc.luu()


def _ve_theo_anh_chuan(chon: list, nc) -> None:
    """Hình phải giống ảnh chuẩn thì Qwen Edit vẽ, hình khác thì FLUX: vẽ hết một loại trước để card khỏi đổi model qua lại."""
    can = [(c, i, v) for c, hinh in chon for i, v in enumerate(hinh, 1) if v.get("san_pham") or v.get("la_nhan_vat")]
    if not can or not wan.dung_qwen(nc):
        return
    for k, (c, i, v) in enumerate(can):
        nc.luu(buoc="Vẽ nhân vật, sản phẩm cho cảnh chữ", tien=[k, len(can)])
        try:
            v["file"] = canh_chu.ve_mot(nc, v, nc.thu_muc(c), i, lambda cau, c=c: ghi_loi(nc, c, cau)).name
        except (may.DaDung, LoiStudio):
            raise
        except Exception as exc:  # hỏng thì lượt vẽ chung thử lại
            ghi_loi(nc, c, exc)


def _chon_hinh(can: dict[int, dict], nc) -> list[tuple[dict, list[dict]]]:
    may.nhuong_card()
    may.bat_dau_viet()
    chon, cu, nguoi = [], [], []  # cu: mọi hình trước đó theo thứ tự video; nguoi: từng hình có nhân vật chính không
    chung = nc.da["chung"]
    for c in [x for x in nc.da["canh"] if x["cong_cu"] == "code" and not bang_so(x)]:
        if c["so"] not in can:  # đã vẽ từ lần trước
            da = canh_chu.da_ve(c, nc)
            cu += [v["ta"] for v in da]
            nguoi += [bool(v.get("la_nhan_vat")) for v in da]
            continue
        c, hinh = can[c["so"]], []
        nc.luu(buoc="Chọn hình cho cảnh chữ", tien=[len(chon), len(can)])
        sp = c.get("co_san_pham") and not c.get("neu_van_de") and chung.get("ten_vat") and wan.anh_chuan(nc, "san_pham")
        ve = canh_chu.can_ve(c, nc)
        for k, n in enumerate(canh_chu.tach_nhip(c)):
            if k not in ve:
                continue
            if sp and k == ve[0]:  # có ảnh sản phẩm thì hình chính là chính nó
                hinh.append({"ten": chung["ten_vat"], "ta": chung.get("san_pham") or chung["ten_vat"], "san_pham": True, "nhip": k,
                             "co_mau_xanh_la": bool(re.search(r"\bgreen\b", chung.get("san_pham", ""), re.I)), "cu_dong": "phong"})
                continue
            try:
                moi = canh_chu.chon(n, nc.da, nc.dung, cu, not any(nguoi[-NGUOI_CACH:]))
            except may.QwenHong as exc:
                ghi_loi(nc, c, exc)
                continue
            hinh += [{**v, "nhip": k} for v in moi]
            cu += [v["ta"] for v in moi]
            nguoi.append(any(v["la_nhan_vat"] for v in moi))
        if hinh:
            chon.append((c, hinh))
    may.nha_ollama()
    return chon


def _kiem_hinh(ds: list[dict], nc) -> None:
    """Qwen xem từng hình vừa vẽ; hình lỗi thì vẽ lại, giữ bản ít lỗi hơn. Hết lượt vẫn lỗi: hình phụ thì bỏ, hình chính thì dùng và báo."""
    bo = [(c, canh_chu.da_ve(c, nc)) for c in ds]
    cho = [(c, v, v) for c, hinh in bo for v in hinh if not v.get("san_pham")]  # (cảnh, hình đang giữ, bản cần xem); sản phẩm thật có nhãn chữ nên không xét
    for lan in range(KIEM_LAI + 1):
        if not cho:
            break
        may.nhuong_card()
        for i, (c, v, moi) in enumerate(cho):
            if nc.dung():
                raise may.DaDung
            nc.luu(buoc="Kiểm hình cảnh chữ", tien=[i, len(cho)])
            try:
                loi, nhac = kiem_hinh.cham_ve(nc.thu_muc(c) / moi["file"], v["ta"], nc.dung)
            except may.QwenHong as exc:
                loi, nhac = [], ""
                ghi_loi(nc, c, f"chưa kiểm được hình: {exc}")
            if loi:
                ghi_loi(nc, c, f"hình \"{v['ten']}\": {'; '.join(loi)}")
            if moi is v or len(loi) < len(v["loi"]):
                v.update(file=moi["file"], loi=loi)
            v["nhac"] = nhac
        may.nha_ollama()
        hong = [(c, v) for c, v, _ in cho if v["loi"]]
        cho = []
        if lan == KIEM_LAI:
            break
        for i, (c, v) in enumerate(hong):
            nc.luu(buoc="Vẽ lại hình chưa đạt", tien=[i, len(hong)])
            tm = nc.thu_muc(c)
            try:
                p = canh_chu.ve_mot(nc, v, tm, f"{Path(v['file']).stem[4:]}_{lan + 1}", lambda cau, c=c: ghi_loi(nc, c, cau))
            except (may.DaDung, LoiStudio):
                raise
            except Exception as exc:  # vẽ lại không được thì vẫn còn bản cũ
                ghi_loi(nc, c, exc)
                continue
            cho.append((c, v, {**v, "file": p.name}))
    for c, hinh in bo:
        giu = [v for v in hinh if not v.get("loi") or not any(x is not v and x.get("nhip") == v.get("nhip") and not x.get("loi") for x in hinh)]
        c["hinh_xau"] = any(v.get("loi") for v in giu)
        canh_chu.ghi_chon(c, nc, [{k: x for k, x in v.items() if k != "nhac"} for v in giu], True)


def so_trang(c: dict, nc) -> int:
    return 1 if bang_so(c) else len(bo_trang.chia(c, nc))


def lam(canh: dict, nc) -> None:
    if not may.co_hyperframes():
        raise LoiStudio("Chưa cài HyperFrames. Chạy lại setup.bat.")
    if nc.dung():
        raise may.DaDung
    if clip := ve_codex.da_ve(canh, nc):
        canh.pop("du_phong", None)
        canh.pop("chua_kiem", None)
        return nc.chuan_hoa([clip], canh)
    tm = nc.thu_muc(canh) / "html"
    shutil.rmtree(tm, ignore_errors=True)
    tm.mkdir(parents=True)
    shutil.copyfile(GSAP, tm / "gsap.min.js")
    for k in ("du_phong", "chua_kiem"):
        canh.pop(k, None)
    logo = nc.logo()
    if logo:
        shutil.copyfile(logo, tm / ("logo" + logo.suffix))
        logo = "logo" + logo.suffix
    if not bang_so(canh):
        trang = _cac_trang(canh, nc, tm, logo)
        if trang:
            return render(canh, nc, tm, *trang)
    if not bang_so(canh):
        canh["du_phong"] = True
    sp = anh_san_pham(canh, nc)
    if sp:
        shutil.copyfile(sp, tm / ("san_pham" + sp.suffix))
    render(canh, nc, tm, dung_html(canh, nc.da, logo, "san_pham" + sp.suffix if sp else None))


def _cac_trang(canh: dict, nc, tm: Path, logo: str | None) -> list[str]:
    """HTML từng trang của cảnh. Rỗng khi không có ảnh thật, không có mẫu và cũng không vẽ được hình nào."""
    ds, hinh = bo_trang.chia(canh, nc), canh_chu.da_ve(canh, nc) if canh_chu.can_ve(canh, nc) else []
    if not hinh and not any(t.get("mau") for t in ds):
        return []
    nc.luu(buoc=f"Dựng cảnh chữ {canh['so']}")
    for v in hinh:
        shutil.copyfile(nc.thu_muc(canh) / v["file"], tm / v["file"])
    kieu = sum(so_trang(c, nc) for c in nc.da["canh"] if c["cong_cu"] == "code" and c["so"] < canh["so"])
    co, trang, mau, vung = sorted({v.get("nhip", 0) for v in hinh}), [], mau_canh(canh, nc.da), khung_kenh.vung(nc.da)
    for k, t in enumerate(ds):
        giay = dung_code.at(t["n"]["khung"], dung_code.fps_value(nc.da["fps"]))
        o_logo = logo if logo and _cuoi(canh, nc.da) and k == len(ds) - 1 else ""
        gan = min(co, key=lambda x: abs(x - t["ve"])) if co and t["ve"] is not None else None  # nhịp không vẽ được hình thì dùng hình của nhịp gần nhất
        cua = [v for v in hinh if v.get("nhip", 0) == gan]
        if t.get("mau"):
            anh = [that.chep(a, tm, giay, nc.da["fps"]) for a in t["anh"]]
            trang.append(mau_dung.trang(t["mau"], t["n"], nc.da, mau, kieu + k, giay, t["muc"], anh, cua[0]["file"] if cua else "", o_logo, vung))
        elif cua:
            trang.append(canh_chu.trang(t["n"], nc.da, cua, tm, mau, kieu + k, giay, o_logo, vung))
        else:
            canh["du_phong"] = True
            trang.append(dung_html({**t["n"], "mau": "danh_sach" if t["n"].get("dong") else "tieu_de"}, nc.da, o_logo or None))
    return trang


def render(canh, nc, tm, *trang):
    """Xuất từng trang HTML thành một đoạn rồi nối lại thành clip của cảnh."""
    (tm / "hyperframes.json").write_text(json.dumps({"paths": {"blocks": "compositions", "assets": "assets"}}), encoding="utf-8")
    (tm / "meta.json").write_text(json.dumps({"id": f"canh{canh['so']}", "name": f"canh{canh['so']}"}), encoding="utf-8")
    doan = []
    for i, x in enumerate(trang, 1):
        (tm / "index.html").write_text(x, encoding="utf-8")
        ra = nc.thu_muc(canh) / ("render.mp4" if len(trang) == 1 else f"render_{i}.mp4")
        ra.unlink(missing_ok=True)
        ma = may.chay([dung_code.hf_bin(), "render", "--quality", "high", "--output", ra], nc.nhat_ky, nc.dung, cwd=tm,
                      env=dung_code.NO_TELEMETRY)
        if ma != 0 or not ra.is_file():
            raise RuntimeError("HyperFrames render lỗi (xem nhat_ky.txt)")
        doan.append(ra)
    nc.chuan_hoa(doan, canh)
