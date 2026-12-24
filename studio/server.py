"""Web của Studio, chỉ mở trên máy này: python -m studio.server  ->  http://127.0.0.1:8190"""

from __future__ import annotations

import argparse
import asyncio
import logging
import shutil
import webbrowser
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from studio import cai_dat, cong_cu, dieu_phoi, giong, khung_kenh, mau_dung, may, that
from studio import ke_hoach as ke_hoach_
from studio.du_an import DUOI_ANH, DUOI_VIDEO, DuAn
from studio.may import LoiStudio

WEB = Path(__file__).parent / "web"
MAX_VIDEO, MAX_ANH = 2 << 30, 30 << 20
CHU_SUA = {"ten", "loi", "anh", "chuyen_dong", "tieu_de"}
CHOT_CHU, CHOT_DS = ke_hoach_.CHOT_CHU, ke_hoach_.CHOT_DS
dp = dieu_phoi.DieuPhoi()


def gon(d: DuAn) -> dict:
    ds = {**d.da, "dang_chay": d.dang_chay(), "dang_dung": d.dang_chay() and d.dung(),
          "anh_tai_len": [p.name for p in d.anh_tai_len()], "ban_xuat": d.ban_xuat(), "mau": next((p.name for p in d.goc.glob("mau.*") if p.suffix != ".part"), ""), "co_video": (d.goc / "xuat" / "video.mp4").is_file()}
    thieu = {c["so"] for c in d.da["canh"] if that.thieu(d, c)}
    ds["canh"] = [{**{k: v for k, v in c.items() if k != "xem_that"}, "tu": round(that.bat_dau(d, c), 3), "that_ds": [p.name for p in that.cac(d, c)],
                   "thieu": c["so"] in thieu, "can_gi": that.can_gi(c) if c.get("can_tai") or c["so"] in thieu else "", "co_clip_rieng": bool(d.clip_rieng(c)), "co_clip": d.clip(c).is_file(),
                   "co_anh": (d.thu_muc(c) / "anh.png").is_file()} for c in d.da["canh"]]
    return ds


def rang_buoc(ham):
    """Lỗi thành JSON có câu báo; việc đụng ổ đĩa chạy ở luồng khác."""
    async def boc(req: Request):
        try:
            return JSONResponse(await ham(req))
        except KeyError:
            return JSONResponse({"loi": "Không thấy dự án này."}, 404)
        except LoiStudio as exc:
            return JSONResponse({"loi": str(exc)}, 409)
        except (ValueError, TypeError):
            return JSONResponse({"loi": "Yêu cầu không hợp lệ."}, 400)
    return boc


def lay(req: Request, ranh: bool = True) -> DuAn:
    d = dp.lay(req.path_params["ma"])
    if ranh and d.dang_chay():
        raise LoiStudio("Đang chạy. Bấm Dừng trước.")
    return d


async def nhan_file(req: Request, dich: Path, toi_da: int) -> None:
    tam, n = dich.with_name(dich.name + ".part"), 0
    dich.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tam.open("wb") as fh:
            async for khoi in req.stream():
                n += len(khoi)
                if n > toi_da:
                    raise LoiStudio("File lớn quá.")
                await run_in_threadpool(fh.write, khoi)
        if not n:
            raise LoiStudio("File rỗng.")
        tam.replace(dich)
    finally:
        tam.unlink(missing_ok=True)


def duoi(req: Request, cho_phep: set[str]) -> tuple[str, str]:
    ten = Path(req.query_params.get("ten", "").replace("\\", "/")).name
    d = Path(ten).suffix.lower()
    if d not in cho_phep:
        raise LoiStudio("Không nhận loại file này.")
    return ten, d


async def trang(req):
    return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-store"})


async def may_nay(req):
    ol, cf = await run_in_threadpool(may.ollama_chay), await run_in_threadpool(may.comfy_chay)
    return {"ollama": ol, "comfyui": cf,
            "cong_cu": [{"id": c["id"], "ten": c["ten"], "co": cong_cu.co(c)} for c in cong_cu.doc().values() if c.get("code")]}


async def danh_sach(req):
    def doc():
        return [{**{k: d.da[k] for k in ("ma", "ten", "trang_thai", "luc", "buoc", "tien")}, "ban": d.da.get("ban", 0),
                 "dang_chay": d.dang_chay(), "so_canh": len(d.da["canh"]), "so_ban": len(d.ban_xuat()), "bia": d.anh_bia()}
                for d in dp.tat_ca()]
    return await run_in_threadpool(doc)


async def doi_ten(req):
    d, x = lay(req, False), await req.json()
    ten = str(x["ten"]).strip()[:80]
    if not ten:
        raise LoiStudio("Tên không được để trống.")
    d.luu(ten=ten, ten_rieng=True)
    return gon(d)


async def nhan_ban(req):
    return gon(await run_in_threadpool(dp.nhan_ban, lay(req)))


async def xoa(req):
    await run_in_threadpool(dp.xoa, lay(req))
    return {"xoa": True}


async def cac_giong(req):
    return await run_in_threadpool(giong.danh_sach)


async def nghe_thu(req):
    try:
        p = await run_in_threadpool(giong.nghe_thu, req.query_params.get("ten", ""))
    except LoiStudio as exc:
        return JSONResponse({"loi": str(exc)}, 409)
    return FileResponse(p, media_type="audio/wav")


async def chon_giong(dang_dung: str, x: dict) -> str:
    ten = str(x["giong"])
    return ten if ten == dang_dung else await run_in_threadpool(giong.kiem, ten)


async def xem_cai_dat(req):
    return cai_dat.doc()


async def sua_cai_dat(req):
    x = await req.json()
    doi = {k: x[k] for k in cai_dat.MAC_DINH if k in x}
    if "giong" in doi:
        doi["giong"] = await chon_giong(cai_dat.doc()["giong"], doi)
    return cai_dat.luu(doi)


def lay_truoc_lap(req: Request) -> DuAn:
    """Yêu cầu và ảnh sửa được cả lúc đang phân tích: chế độ tự động phân tích xong mới lấy ra lập kế hoạch."""
    d = lay(req, False)
    if d.dang_chay() and d.da["trang_thai"] != "phan_tich":
        raise LoiStudio("Đang chạy. Bấm Dừng trước.")
    return d


async def yeu_cau(req):
    d, x = lay_truoc_lap(req), await req.json()
    d.luu(yeu_cau=str(x["yeu_cau"]).strip()[:3000])
    d.luu(giong=await chon_giong(d.da["giong"], x))
    return gon(d)


async def moi(req):
    ten, d_ = duoi(req, DUOI_VIDEO)
    d = DuAn.moi(ten, "vi" if req.query_params.get("tieng") == "vi" else "auto", cai_dat.doc()["giong"], khung_kenh.co())
    try:
        await nhan_file(req, d.goc / f"mau{d_}", MAX_VIDEO)
        await run_in_threadpool(may.thong_tin, d.mau)
    except BaseException:
        shutil.rmtree(d.goc, ignore_errors=True)  # thư mục vừa tạo ở trên, chưa có gì của người dùng
        raise
    d = dp.lay(d.ma)
    if req.query_params.get("cho"):  # trang web còn gửi yêu cầu và ảnh, xong mới gọi /tiep
        d.luu(trang_thai="dung", viec="phan_tich")
    else:
        dp.giao(d, "phan_tich")
    return gon(d)


async def xem(req):
    return await run_in_threadpool(gon, lay(req, False))


async def them_anh(req):
    d = lay_truoc_lap(req)
    ten, _ = duoi(req, DUOI_ANH)
    if len(d.anh_tai_len()) >= 5:
        raise LoiStudio("Tối đa 5 ảnh.")
    dich = d.goc / "anh" / ten
    await nhan_file(req, dich, MAX_ANH)
    try:
        from PIL import Image

        with Image.open(dich) as im:
            im.verify()
    except Exception:
        dich.unlink(missing_ok=True)
        raise LoiStudio("Không đọc được ảnh này.") from None
    d.da.get("loai_anh", {}).pop(ten, None)  # ảnh mới cùng tên thì phải xem lại
    d.luu()
    return gon(d)


async def bo_anh(req):
    d = lay_truoc_lap(req)
    for p in d.anh_tai_len():
        if p.name == req.query_params.get("ten"):
            p.unlink()
            d.da.get("loai_anh", {}).pop(p.name, None)
    d.luu()
    return gon(d)


async def ke_hoach(req):
    d, x = lay(req), await req.json()
    yc = str(x["yeu_cau"]).strip()[:3000]
    if not yc:
        raise LoiStudio("Viết yêu cầu trước.")
    if not d.da["canh"]:
        raise LoiStudio("Chưa phân tích xong video mẫu.")
    d.luu(yeu_cau=yc, giong=await chon_giong(d.da["giong"], x), giu_phong_cach=bool(x["giu_phong_cach"]), giu_chuyen_dong=bool(x["giu_chuyen_dong"]),
          giu_chot=bool(x.get("giu_chot") and d.da.get("chot")))
    dp.giao(d, "lap")
    return gon(d)


async def sua_chot(req):
    """Người dùng sửa phần "máy hiểu là"; bấm viết lại thì kịch bản theo bản này."""
    d, x = lay(req), await req.json()
    if not d.da.get("chot"):
        raise LoiStudio("Chưa có kế hoạch.")
    chot = {**d.da["chot"], **{k: str(x[k]).strip()[:200] for k in CHOT_CHU if k in x},
            **{k: ke_hoach_.cat(x[k], 12) for k in CHOT_DS if k in x}}
    if not chot["chu_the"]:
        raise LoiStudio("Phải ghi video nói về gì.")
    d.luu(chot=chot)
    return gon(d)


async def van_dung(req):
    """Người dùng xem cảnh bị chấm chưa đạt và thấy ổn."""
    d = lay(req)
    c = d.lay_canh(req.path_params["so"])
    if not c.get("chua_dat"):
        raise LoiStudio("Cảnh này không bị chấm lỗi.")
    c["chap_nhan"] = True
    c["xong"] = d.clip(c).is_file()
    con = any(x.get("chua_dat") and not x.get("chap_nhan") for x in d.da["canh"])
    d.luu(**({} if con else {"trang_thai": "dung", "loi": ""}))
    return gon(d)


async def dat_giong(req):
    d, x = lay(req), await req.json()
    d.luu(giong=await chon_giong(d.da["giong"], x))
    return gon(d)


def lay_cho(req: Request) -> tuple[DuAn, dict]:
    """Cảnh đang chờ tải lên thì sửa được cả khi máy đang làm các cảnh khác."""
    d = lay(req, False)
    c = d.lay_canh(req.path_params["so"])
    if d.dang_chay() and not (d.da["trang_thai"] == "tao" and c["so"] in d.da.get("dang_cho", [])):
        raise LoiStudio("Đang chạy. Bấm Dừng trước.")
    return d, c


async def them_that(req):
    """Nhận một ảnh hoặc clip thật cho cảnh chữ."""
    d, c = lay_cho(req)
    _, d_ = duoi(req, DUOI_ANH | DUOI_VIDEO)
    if len(that.cac(d, c)) >= that.TOI_DA:
        raise LoiStudio(f"Mỗi cảnh tối đa {that.TOI_DA} ảnh hoặc clip.")
    dich = that.cho_moi(d, c, d_)
    tam = dich.with_name(f"_moi_{id(req)}{d_}")
    try:
        await nhan_file(req, tam, MAX_VIDEO if d_ in DUOI_VIDEO else MAX_ANH)
        try:
            await run_in_threadpool(that.co_file, tam)
        except Exception:
            raise LoiStudio("Không đọc được file này.") from None
        tam.replace(that.cho_moi(d, c, d_))
    finally:
        tam.unlink(missing_ok=True)
    if c["cong_cu"] != "code":
        c.update(cong_cu="code", cc_tay=True)
        d.xoa_clip(c)
    if not c.get("tieu_de"):
        c["tieu_de"] = ke_hoach_.lay_tu_loi(c.get("loi", "")) or c.get("ten", "")
    c["so_that"] = len(that.cac(d, c))
    d.bo_dung(c)
    d.luu()
    return gon(d)


async def bo_that(req):
    d, c = lay_cho(req)
    for p in that.cac(d, c):
        if p.name == req.query_params.get("ten"):
            p.unlink()
    c["so_that"] = len(that.cac(d, c))
    d.bo_dung(c)
    d.luu()
    return gon(d)


async def can_that(req):
    """Người dùng báo cảnh này cần hoặc không cần ảnh thật. Không cần thì máy vẽ hình như cảnh khác."""
    (d, c), x = lay_cho(req), await req.json()
    can = bool(x["can"])
    if not can and c["cong_cu"] == "tai_len":  # cảnh chờ clip: trả về cho máy làm
        goc = c.get("cc_goc")
        c.update(cong_cu=goc if goc in ("wan", "code") else "wan", cc_tay=True)
        d.xoa_clip(c)
    if can and c["cong_cu"] != "code":
        raise LoiStudio("Đổi cảnh này sang Chữ và đồ họa trước.")
    if can != bool(c.get("can_tai")):
        c.update(can_tai=can, can_tai_tay=True)
        d.bo_dung(c)
    d.luu()
    return gon(d)


async def tim_anh(req):
    d = lay(req)
    if not d.da["canh"]:
        raise LoiStudio("Chưa phân tích xong video mẫu.")
    dp.giao(d, "tim")
    return gon(d)


async def bat_khung(req):
    """Bật tắt khung kênh: chỉ cảnh chữ phải dựng lại vì chỗ trống thay đổi."""
    d, x = lay(req), await req.json()
    bat = bool(x["khung"])
    if bat and not khung_kenh.co():
        raise LoiStudio("Điền tên kênh hoặc ảnh người dẫn trong Cài đặt trước.")
    if bat != bool(d.da.get("khung")):
        for c in d.da["canh"]:
            if c["cong_cu"] == "code":
                d.bo_dung(c)
        d.luu(khung=bat)
    return gon(d)


async def xem_khung(req):
    return khung_kenh.doc()


async def sua_khung(req):
    return khung_kenh.luu(await req.json())


async def anh_khung(req):
    _, d_ = duoi(req, DUOI_ANH)
    tam = khung_kenh.cho() / f"_nhan{d_}"
    try:
        await nhan_file(req, tam, MAX_ANH)
        try:
            await run_in_threadpool(khung_kenh.dat_nguoi, tam)
        except Exception:
            raise LoiStudio("Không đọc được ảnh này.") from None
    finally:
        tam.unlink(missing_ok=True)
    return khung_kenh.doc()


async def bo_anh_khung(req):
    p = khung_kenh.nguoi()
    if p:
        p.unlink()
    return khung_kenh.doc()


async def tep_khung(req):
    p = khung_kenh.nguoi()
    return FileResponse(p, headers={"Cache-Control": "no-cache"}) if p else JSONResponse({"loi": "Không thấy."}, 404)


async def cac_mau(req):
    return [{"id": t, "ten": m.TEN, "anh": list(m.ANH), "it": m.IT, "nhieu": m.NHIEU} for t, m in mau_dung.doc().items()]


def sua_mau(d: DuAn, c: dict, x: dict) -> None:
    """Đổi mẫu, hoặc sửa chữ trong mẫu của một cảnh."""
    cu = c.get("dung") or {}
    ten = str(x.get("mau", cu.get("mau", "")))
    if ten == "":  # để máy tự chọn: giữ mẫu máy đã chọn trước đó nếu có
        c["dung"] = {k: v for k, v in (cu.get("may") or {}).items()}
        if not c["dung"]:
            c.pop("dung")
    else:
        if ten != "khong" and ten not in mau_dung.doc():
            raise LoiStudio("Không có mẫu này.")
        may_chon = cu.get("may") if cu.get("tay") else {k: cu[k] for k in ("mau", "muc") if k in cu}
        chu = 0 in getattr(mau_dung.doc().get(ten), "ANH", ())
        if "muc" in x:
            muc = [{"chu": str(m.get("chu", "")).strip()[:90], "phu": str(m.get("phu", "")).strip()[:90]} for m in x["muc"]][:6]
            muc = [m for m in muc if m["chu"]]
        else:
            muc = cu.get("muc", []) if ten == cu.get("mau") else (may_chon or {}).get("muc", []) if ten == (may_chon or {}).get("mau") else []
        if muc and ten != "khong" and not c.get("so_that"):
            sai = mau_dung.sai(ten, muc)
            if sai:
                raise LoiStudio(sai[:1].upper() + sai[1:] + ".")
        c["dung"] = {"mau": ten, "muc": muc, "tay": True, "can_dien": chu and not muc, "may": may_chon or {}}
    if c["cong_cu"] == "code":
        d.bo_dung(c)


async def sua_canh(req):
    d, x = lay(req), await req.json()
    c = d.lay_canh(req.path_params["so"])
    if "dung" in x:
        sua_mau(d, c, x["dung"])
    if "khoanh" in x and bool(x["khoanh"]) != c.get("khoanh", True):
        c["khoanh"] = bool(x["khoanh"])
        d.bo_dung(c)
    if "cong_cu" in x and x["cong_cu"] != c["cong_cu"]:
        cc = cong_cu.doc().get(x["cong_cu"])
        if not cc or not cong_cu.co(cc):
            raise LoiStudio("Công cụ này chưa có trên máy.")
        c.update(cong_cu=x["cong_cu"], cc_tay=True)
        d.xoa_clip(c)
    if "co_san_pham" in x and bool(x["co_san_pham"]) != bool(c.get("co_san_pham")):
        c["co_san_pham"] = bool(x["co_san_pham"])
        if c["cong_cu"] == "wan":
            d.xoa_clip(c)
    for k in CHU_SUA & x.keys():
        moi_ = str(x[k]).strip()[:1500]
        if moi_ != c.get(k):
            c[k] = moi_
            if k in ("anh", "chuyen_dong") and c["cong_cu"] == "wan" or k == "tieu_de" and c["cong_cu"] == "code":
                d.xoa_clip(c, ca_anh=k == "anh")
    if "dong" in x:
        dong = [str(s).strip()[:80] for s in x["dong"] if str(s).strip()][:4]
        if dong != c.get("dong"):
            c["dong"] = dong
            if c["cong_cu"] == "code":
                d.xoa_clip(c)
    c.pop("canh_bao", None)
    d.luu()
    return gon(d)


async def clip_rieng(req):
    d = lay(req)
    c = d.lay_canh(req.path_params["so"])
    _, d_ = duoi(req, DUOI_VIDEO)
    tam = d.thu_muc(c) / f"moi{d_}"
    try:
        await nhan_file(req, tam, MAX_VIDEO)
        dai = (await run_in_threadpool(may.thong_tin, tam))["dai"]
        d.xoa_clip_tru(c, tam)
        tam.replace(d.thu_muc(c) / f"rieng{d_}")
    finally:
        tam.unlink(missing_ok=True)
    c.update(cong_cu="tai_len", cc_tay=True)
    c["ngan"] = dai < c["giay"] - 0.1
    d.luu()
    return gon(d)


async def tao(req):
    d = lay(req)
    if not d.da["chung"]:
        raise LoiStudio("Chưa có kế hoạch.")
    d.da["chi_lam"] = []
    dp.giao(d, "tao")
    return gon(d)


async def tiep(req):
    d = lay(req)
    dp.giao(d, d.da["viec"] or "phan_tich")
    return gon(d)


async def lam_lai(req):
    """Làm lại các cảnh được chọn trong một lượt."""
    d, x = lay(req), await req.json()
    ds = [d.lay_canh(int(so)) for so in dict.fromkeys(x["so"])]
    if not ds:
        raise LoiStudio("Chọn cảnh cần làm lại trước.")
    for c in ds:
        nhac = c.get("nhac", "")
        d.xoa_clip(c)
        c["nhac"] = nhac  # vẽ lại thì vẫn nhắc máy chỗ sai lần trước
    d.da["chi_lam"] = [c["so"] for c in ds]
    dp.giao(d, "tao")
    return gon(d)


async def dung(req):
    d = lay(req, False)
    dp.dung(d)
    return gon(d)


async def capcut(req):
    p = lay(req, False).goc / "xuat" / "capcut"
    if not p.is_dir():
        raise LoiStudio("Chưa có video.")
    await run_in_threadpool(dieu_phoi.mo_thu_muc, p)
    return {"thu_muc": str(p)}


async def tep(req):
    """Chỉ trả hình và video bên trong thư mục của dự án."""
    try:
        d = dp.lay(req.path_params["ma"])
    except KeyError:
        return JSONResponse({"loi": "Không thấy."}, 404)
    p = (d.goc / req.path_params["duong"]).resolve()
    if not p.is_relative_to(d.goc.resolve()) or p.suffix.lower() not in DUOI_ANH | DUOI_VIDEO or not p.is_file():
        return JSONResponse({"loi": "Không thấy."}, 404)
    tai = req.query_params.get("tai")
    return FileResponse(p, filename=f"{d.da['ten'] or 'video'}{p.suffix}" if tai else None, headers={"Cache-Control": "no-cache"})


class CungTrang:
    """Trang web khác mở trong trình duyệt không gọi được Studio."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["method"] not in ("GET", "HEAD"):
            h = {k.decode().lower(): v.decode("latin-1") for k, v in scope["headers"]}
            if h.get("origin") != f"http://{h.get('host')}":
                return await JSONResponse({"loi": "Không được phép."}, 403)(scope, receive, send)
        return await self.app(scope, receive, send)


def _r(duong, ham, cach):
    return Route(duong, rang_buoc(ham), methods=[cach])


DA = "/api/du-an/{ma}"
app = Starlette(routes=[
    Route("/", trang), _r("/api/may", may_nay, "GET"), _r("/api/du-an", danh_sach, "GET"), _r("/api/du-an", moi, "PUT"),
    _r("/api/cai-dat", xem_cai_dat, "GET"), _r("/api/cai-dat", sua_cai_dat, "PATCH"),
    _r("/api/giong", cac_giong, "GET"), Route("/api/giong/nghe", nghe_thu),
    _r(DA, doi_ten, "PATCH"), _r(DA, xoa, "DELETE"), _r(DA + "/nhan-ban", nhan_ban, "POST"),
    _r(DA, xem, "GET"), _r(DA + "/anh", them_anh, "PUT"), _r(DA + "/anh", bo_anh, "DELETE"),
    _r(DA + "/ke-hoach", ke_hoach, "POST"), _r(DA + "/chot", sua_chot, "PATCH"), _r(DA + "/yeu-cau", yeu_cau, "PATCH"), _r(DA + "/giong", dat_giong, "PATCH"), _r(DA + "/tao", tao, "POST"),
    _r(DA + "/tiep", tiep, "POST"), _r(DA + "/dung", dung, "POST"), _r(DA + "/capcut", capcut, "POST"),
    _r(DA + "/canh/{so:int}", sua_canh, "PATCH"), _r(DA + "/canh/{so:int}/clip", clip_rieng, "PUT"),
    _r(DA + "/canh/{so:int}/that", them_that, "PUT"), _r(DA + "/canh/{so:int}/that", bo_that, "DELETE"), _r(DA + "/canh/{so:int}/can", can_that, "PATCH"),
    _r(DA + "/tim-anh", tim_anh, "POST"), _r(DA + "/khung", bat_khung, "PATCH"), _r("/api/mau", cac_mau, "GET"),
    _r("/api/khung", xem_khung, "GET"), _r("/api/khung", sua_khung, "PATCH"), _r("/api/khung/anh", anh_khung, "PUT"), _r("/api/khung/anh", bo_anh_khung, "DELETE"),
    Route("/api/khung/anh", tep_khung), _r(DA + "/lam-lai", lam_lai, "POST"), _r(DA + "/canh/{so:int}/van-dung", van_dung, "POST"), Route(DA + "/tep/{duong:path}", tep),
], middleware=[Middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"]), Middleware(CungTrang)])


class BoLoiNgatKetNoi(logging.Filter):
    """Trình duyệt đóng tab hay tua video thì ngắt kết nối giữa chừng: chuyện thường, không in lỗi ra cửa sổ."""

    def filter(self, r: logging.LogRecord) -> bool:
        return not (r.exc_info and isinstance(r.exc_info[1], (ConnectionResetError, asyncio.CancelledError)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=8190)
    ap.add_argument("--khong-mo", action="store_true", help="không tự mở trình duyệt")
    a = ap.parse_args()
    try:
        from env_loader import load_video_agent_env

        load_video_agent_env(may.GOC / "capsule-cinema")  # chỉ để lấy COMFYUI_URL
    except ImportError:
        pass
    dia_chi = f"http://127.0.0.1:{a.port}"
    print(f"Studio: {dia_chi}   (đóng cửa sổ này là tắt Studio)", flush=True)
    if not a.khong_mo:
        import threading

        threading.Timer(1.0, webbrowser.open, [dia_chi]).start()
    for ten in ("asyncio", "uvicorn.error"):
        logging.getLogger(ten).addFilter(BoLoiNgatKetNoi())
    try:
        uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning", timeout_graceful_shutdown=2)  # tab web còn mở vẫn tắt được
    finally:
        print("Đang tắt Studio...", flush=True)
        dp.tat()


if __name__ == "__main__":
    main()
