"""Web của Studio, chỉ mở trên máy này: python -m studio.server  ->  http://127.0.0.1:8190"""

from __future__ import annotations

import argparse
import asyncio
import copy
import logging
import re
import shutil
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from studio import anh_nen, cai_dat, canh_chu, cau_doc, chon_mau, codex, cong_cu, dieu_phoi, dung_lien, giong, khung_kenh, mau_dung, may, nhac, that, ve_codex
from studio import ke_hoach as ke_hoach_
from studio.du_an import DANG_CHAY, DUOI_ANH, DUOI_VIDEO, DuAn
from studio.cong_cu import code
from studio.may import LoiStudio

WEB = Path(__file__).parent / "web"
MAX_VIDEO, MAX_ANH, MAX_NHAC = 2 << 30, 30 << 20, 60 << 20
CHU_SUA = {"ten", "anh", "chuyen_dong", "tieu_de"}
CHOT_CHU, CHOT_DS = ke_hoach_.CHOT_CHU, ke_hoach_.CHOT_DS
dp = dieu_phoi.DieuPhoi()


def luc(p) -> float:
    """Giờ ghi file; 0 khi không có (máy đang chạy có thể vừa thay file)."""
    try:
        return p.stat().st_mtime
    except OSError:
        return 0


def gon(d: DuAn) -> dict:
    da = {**d.da}  # chụp một lần: luồng nền có thể vừa ghi kịch bản mới, trạng thái, cảnh, câu phải cùng một bản
    chay = da["trang_thai"] in DANG_CHAY
    ds = {**da, "nhac_goi_y": nhac.goi_y_cua(da), "dang_chay": chay, "dang_dung": chay and d.dung(),
          "anh_tai_len": [p.name for p in d.anh_tai_len()], "ban_xuat": d.ban_xuat(), "mau": next((p.name for p in d.goc.glob("mau.*") if p.suffix != ".part"), ""), "co_video": (d.goc / "xuat" / "video.mp4").is_file()}
    thieu = {c["so"] for c in da["canh"] if that.thieu(d, c)}
    cau, xuat = {}, max((luc(d.goc / "xuat" / b) for b in ds["ban_xuat"]), default=0)
    for k in cau_doc.cua(da):
        it, nhieu = ke_hoach_.gioi_han(k, da["giong"] != "khong", ke_hoach_.toc(da))
        x = {**{t: k.get(t) for t in ("so", "canh", "giay", "loi", "noi")}, "it": it, "nhieu": nhieu}
        cau.update({s: x for s in k["canh"]})
    ds["anh_nen"] = [] if chay else anh_nen.cua(d)
    ds.pop("moc_ban", None)
    ds.pop("cau", None)  # đã nằm trong từng cảnh
    ds["canh"] = [{**{k: v for k, v in c.items() if k != "xem_that"}, "tu": round(that.bat_dau(d, c), 3), "that_ds": [p.name for p in that.cac(d, c)],
                   "thieu": c["so"] in thieu, "can_gi": that.can_gi(c) if c.get("can_tai") or c["so"] in thieu else "", "co_clip_rieng": bool(d.clip_rieng(c)), "co_clip": d.clip(c).is_file(),
                   "cau": cau[c["so"]], "bang_so": c["cong_cu"] == "code" and code.bang_so(c), "clip_luc": int(luc(d.clip(c))), "clip_moi": luc(d.clip(c)) > xuat > 0,
                   "co_anh": (d.thu_muc(c) / "anh.png").is_file()} for c in da["canh"]]
    ds["cach_dung"] = dung_lien.cach(d) if da["chung"] and may.chon_codex() else None
    ds["theo_anh"] = {} if chay or not da["chung"] else {k: [c["so"] for c in theo_anh(d, k)] for k in ("san_pham", "nguoi", "logo")}
    return ds


def theo_anh(d: DuAn, loai: str) -> list[dict]:
    """Các cảnh máy vẽ theo ảnh thật loại này: đổi ảnh thì chỉ các cảnh đó phải làm lại."""
    chung, ds = d.da["chung"], [c for c in d.da["canh"] if c["cong_cu"] in ("wan", "code") and not c.get("so_that")]
    if loai == "logo":
        return [c for c in ds if c["cong_cu"] == "code"]
    if loai == "boi_canh":
        return [c for c in ds if chung.get("boi_canh") and c["cong_cu"] == "wan"]
    if loai == "nguoi":
        return [c for c in ds if chung.get("nhan_vat") and (c.get("co_nguoi") if c["cong_cu"] == "wan" else (any(v.get("la_nhan_vat") for v in canh_chu.da_ve(c, d)) or ve_codex.da_ve(c, d) or dung_lien.da_co(d)))]
    return [c for c in ds if chung.get("ten_vat") and (c.get("co_san_pham") if c["cong_cu"] == "wan" else code.dung_san_pham(c, d.da))]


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
                 "loi": d.da["loi"], "dang_chay": d.dang_chay(), "so_canh": len(d.da["canh"]), "so_ban": len(d.ban_xuat()), "bia": d.anh_bia()}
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


async def xem_codex(req):
    return await run_in_threadpool(codex.trang_thai, "moi" in req.query_params)


async def sua_cai_dat(req):
    x = await req.json()
    doi = {k: x[k] for k in cai_dat.MAC_DINH if k in x}
    if "giong" in doi:
        doi["giong"] = await chon_giong(cai_dat.doc()["giong"], doi)
    return cai_dat.luu(doi)


def lay_truoc_lap(req: Request) -> DuAn:
    """Yêu cầu và ảnh sửa được cả lúc đang phân tích: chế độ tự động phân tích xong mới lấy ra viết lời."""
    d = lay(req, False)
    if d.dang_chay() and d.da["trang_thai"] != "phan_tich":
        raise LoiStudio("Đang chạy. Bấm Dừng trước.")
    return d


async def yeu_cau(req):
    d, x = lay_truoc_lap(req), await req.json()
    d.luu(yeu_cau=str(x["yeu_cau"]).strip()[:3000])
    d.luu(giong=await chon_giong(d.da["giong"], x), **{k: bool(x[k]) for k in ("giu_phong_cach", "giu_chuyen_dong") if k in x})
    return gon(d)


async def moi(req):
    ten, d_ = duoi(req, DUOI_VIDEO)
    d = DuAn.moi(ten, "vi" if req.query_params.get("tieng") == "vi" else "auto", cai_dat.doc()["giong"])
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
    """`loai`: tải vào ô nào của "Ảnh nên có" (nguoi, boi_canh, san_pham): thay ảnh đang ở ô đó, có lời rồi thì đánh dấu luôn các cảnh dùng ảnh này."""
    d = lay_truoc_lap(req)
    ten, d_ = duoi(req, DUOI_ANH)
    loai = req.query_params.get("loai", "")
    if loai and loai not in anh_nen.LOAI:
        raise ValueError(loai)
    cu = [t for t, k in d.da.get("anh_o", {}).items() if loai and k == loai]
    if loai:
        ten = f"{loai}-{time.time_ns() // 10**6}{d_}"  # tên mới mỗi lần để trình duyệt không hiện ảnh cũ
    if len([p for p in d.anh_tai_len() if p.name not in cu]) >= 5:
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
    if loai:
        for t in cu:
            (d.goc / "anh" / t).unlink(missing_ok=True)
            d.da["anh_o"].pop(t, None)
            d.da.get("loai_anh", {}).pop(t, None)
        d.da.setdefault("anh_o", {})[ten] = loai
        if d.da["chung"]:
            ap_anh(d, theo_anh(d, loai), anh_nen.O_CHUNG[loai])
    elif d.da["chung"]:
        d.da["anh_doi"] = True  # trang web hỏi ảnh mới là món nào, xem doi_anh
    d.luu()
    return gon(d)


async def bo_anh(req):
    d = lay_truoc_lap(req)
    for p in d.anh_tai_len():
        if p.name == req.query_params.get("ten"):
            p.unlink()
            loai = d.da.get("anh_o", {}).pop(p.name, "")
            d.da.get("loai_anh", {}).pop(p.name, None)
            if loai and not d.anh_loai(loai) and not (d.da.get("ta_lai") or {}).get(o := anh_nen.O_CHUNG[loai], {}).get("moi"):
                (d.da.get("ta_lai") or {}).pop(o, None)  # chưa kịp tả theo ảnh này thì thôi
            if d.da["chung"] and loai == "boi_canh":
                ap_anh(d, theo_anh(d, loai))
            elif d.da["chung"]:
                d.da["anh_doi"] = True
    d.luu()
    return gon(d)


def ap_anh(d: DuAn, ds: list[dict], ta_lai: str = "", ve_lai: bool = True) -> None:
    """Đánh dấu các cảnh làm lại theo ảnh mới, bấm làm video mới làm. `ta_lai`: phần tả hình phải viết lại theo ảnh."""
    for c in ds:
        ve = ve_lai and not code.bang_so(c)
        c["cho_lam"] = "ve" if ve else c.get("cho_lam") or "chu"
        d.danh_dau(c, "hinh" if ve else "chu")
    if ta_lai and ds:
        d.da.setdefault("ta_lai", {})[ta_lai] = {"canh": [c["so"] for c in ds]}


async def goi_y_anh(req):
    """Trước khi viết lời: video này nên có ảnh gì, kèm câu lệnh tạo ảnh."""
    x = await req.json()
    yc = str(x["yeu_cau"]).strip()[:3000]
    if not yc:
        raise LoiStudio("Ghi nội dung video trước.")

    def hoi():
        if any(d.dang_chay() for d in list(dp.mo.values())):
            raise LoiStudio("Máy đang làm việc khác. Chờ xong rồi thử lại.")
        may.bat_dau_codex()
        may.can_hoi("thử lại")
        if not KHOA_RUT.acquire(blocking=False):
            raise LoiStudio("Máy đang viết việc khác. Chờ chút rồi thử lại.")
        try:
            may.kiem_model()
            may.nhuong_card()
            may.bat_dau_viet()
            return {"anh": anh_nen.goi_y(yc, bool(x.get("ngang")))}
        except may.QwenHong as exc:
            raise LoiStudio("Chưa gợi ý được ảnh. Bấm lại lần nữa.") from exc
        finally:
            KHOA_RUT.release()

    return await run_in_threadpool(hoi)


async def doi_anh(req):
    """Đã có kịch bản mà đổi ảnh thật: đánh dấu các cảnh vẽ theo ảnh đó, bấm Cập nhật video mới làm. Lời đọc giữ nguyên.
    kieu: cu (vẫn món cũ, ảnh rõ hơn), khac (khác màu, kiểu dáng), nguoi (người khác), logo."""
    d, x = lay(req), await req.json()
    if not d.da["chung"]:
        raise LoiStudio("Chưa có lời đọc.")
    kieu = str(x["kieu"])
    loai = {"cu": "san_pham", "khac": "san_pham", "nguoi": "nguoi", "logo": "logo"}.get(kieu)
    if not loai:
        raise ValueError(kieu)
    if kieu in ("khac", "nguoi") and not d.anh_loai(loai):
        raise LoiStudio("Thêm ảnh mới trước.")
    ds = theo_anh(d, loai)
    if not ds:
        raise LoiStudio({"san_pham": "Không có cảnh nào vẽ sản phẩm.", "nguoi": "Không có cảnh nào vẽ người.", "logo": "Không có cảnh nào dùng logo."}[loai])
    ap_anh(d, ds, anh_nen.O_CHUNG[loai] if kieu in ("khac", "nguoi") else "", loai != "logo")
    d.da.pop("anh_doi", None)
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
        raise LoiStudio("Chưa viết lời.")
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
    ten = await chon_giong(d.da["giong"], x)
    if ten != d.da["giong"]:
        cau_doc.quen_noi(d.da)
        d.danh_dau()
    d.luu(giong=ten)
    return gon(d)


async def cac_nhac(req):
    return await run_in_threadpool(nhac.trang_thai)


async def tai_nhac(req):
    nhac.bat_dau_tai()
    return await run_in_threadpool(nhac.trang_thai)


async def nghe_nhac(req):
    try:
        return FileResponse(await run_in_threadpool(nhac.tep, req.query_params.get("id", "")))
    except LoiStudio as exc:
        return JSONResponse({"loi": str(exc)}, 404)


async def them_nhac(req):
    ten, d_ = duoi(req, nhac.DUOI_NHAC)
    ten = re.sub(r'[<>:"|?*\x00-\x1f]', "_", ten)
    dich = nhac.thu_muc() / nhac.RIENG / ten
    if dich.exists():
        raise LoiStudio("Đã có bài cùng tên. Đổi tên file rồi thêm lại.")
    tam = dich.with_name(f"_moi_{id(req)}.tam")  # đuôi lạ nên chưa hiện trong danh sách
    try:
        await nhan_file(req, tam, MAX_NHAC)
        if await run_in_threadpool(nhac.dai_nhac, tam) < 5:
            raise LoiStudio("Bài nhạc ngắn quá, cần ít nhất 5 giây.")
        tam.replace(dich)
    finally:
        tam.unlink(missing_ok=True)
    return {**await run_in_threadpool(nhac.trang_thai), "moi": f"{nhac.RIENG}/{ten}"}


async def bo_nhac(req):
    b = nhac.tim(req.query_params.get("id", ""))
    if not b or not b["rieng"]:
        raise LoiStudio("Chỉ xóa được nhạc bạn tự thêm.")
    try:
        nhac.tep(b["id"]).unlink()
    except OSError:
        raise LoiStudio("Bài này đang mở. Bấm dừng nghe rồi xóa lại.") from None
    return await run_in_threadpool(nhac.trang_thai)


async def chon_nhac(req):
    """Chọn bài, độ to, hoặc bai = "" để không dùng nhạc. Chỉ phải ghép lại tiếng, các cảnh giữ nguyên."""
    d, x = lay(req), await req.json()
    cu = d.da.get("nhac") or {}
    moi = {"bai": str(x.get("bai", cu.get("bai", ""))), "to": x.get("to", cu.get("to", "vua")), "may": False}
    if moi["to"] not in nhac.TO:
        raise ValueError("độ to")
    if moi["bai"]:
        nhac.tep(moi["bai"])
    if (moi["bai"], moi["to"] if moi["bai"] else "") != (cu.get("bai", ""), cu.get("to", "") if cu.get("bai") else ""):
        d.danh_dau()
    d.luu(nhac=moi)
    return gon(d)


async def thu_nhac(req):
    """Ghép tạm nhạc đang chọn vào bản đang xem để nghe trước, chưa thành bản mới."""
    d, x = lay(req), await req.json()
    return {"tep": (await run_in_threadpool(nhac.nghe_thu, d, str(x.get("ban", "")))).relative_to(d.goc).as_posix()}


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
    d.danh_dau(c, "hinh")
    d.bo_dung(c)
    d.luu()
    return gon(d)


async def bo_that(req):
    d, c = lay_cho(req)
    for p in that.cac(d, c):
        if p.name == req.query_params.get("ten"):
            p.unlink()
    c["so_that"] = len(that.cac(d, c))
    d.danh_dau(c, "hinh")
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
        d.danh_dau()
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
    d.danh_dau(c, "chu")
    if c["cong_cu"] == "code":
        d.bo_dung(c)


def dat_loi(d: DuAn, so: int, loi: str) -> bool:
    """Đổi câu đọc ở cảnh `so`. Chỉ đổi lời thì hình đã vẽ của mọi cảnh trong câu vẫn giữ."""
    if loi == cau_doc.tai(d.da, so)["loi"]:
        return False
    canh = [d.lay_canh(s) for s in cau_doc.tai(d.da, so)["canh"]]
    cu = [canh_chu.de_bai(c, d.da) for c in canh]
    cau_doc.dat(d.da, so, loi)
    canh[0].pop("canh_bao", None)
    for c, x in zip(canh, cu):
        canh_chu.giu_hinh(c, d, x)
        d.danh_dau(c, "loi")
    return True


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
        d.danh_dau(c, "hinh")
        d.xoa_clip(c)
    if "co_san_pham" in x and bool(x["co_san_pham"]) != bool(c.get("co_san_pham")):
        c["co_san_pham"] = bool(x["co_san_pham"])
        if c["cong_cu"] == "wan":
            d.xoa_clip(c)
    if "loi" in x:
        dat_loi(d, c["so"], " ".join(str(x["loi"]).split())[:1500])
    for k in CHU_SUA & x.keys():
        moi_ = str(x[k]).strip()[:1500]
        if moi_ != c.get(k):
            c[k] = moi_
            if k in ("anh", "chuyen_dong") and c["cong_cu"] == "wan" or k == "tieu_de" and c["cong_cu"] == "code":
                d.danh_dau(c, "chu" if k == "tieu_de" else "hinh")
                d.xoa_clip(c, ca_anh=k == "anh")
    if "dong" in x:
        dong = [str(s).strip()[:80] for s in x["dong"] if str(s).strip()][:4]
        if dong != c.get("dong"):
            c["dong"] = dong
            if c["cong_cu"] == "code":
                d.danh_dau(c, "chu")
                d.xoa_clip(c)
    c.pop("canh_bao", None)
    d.luu()
    return gon(d)


async def sua_sau(req):
    """Sửa một cảnh khi đã có video: chỉ ghi lại, bấm Cập nhật video mới làm. Clip cũ còn nguyên để xem."""
    d, x = lay(req), await req.json()
    c = d.lay_canh(req.path_params["so"])
    if "loi" in x:
        dat_loi(d, c["so"], " ".join(str(x["loi"]).split())[:1500])
    if "tieu_de" in x and c["cong_cu"] == "code":
        chu = str(x["tieu_de"]).strip()[:200]
        if not chu:
            raise LoiStudio("Chữ trên hình không được để trống.")
        if chu != c.get("tieu_de"):
            cu = canh_chu.de_bai(c, d.da)
            c["tieu_de"] = chu
            canh_chu.giu_hinh(c, d, cu)
            c["cho_lam"] = c.get("cho_lam") or "chu"
            d.danh_dau(c, "chu")
    if "muon" in x or "ve" in x:
        if c["cong_cu"] == "tai_len" or c.get("so_that") or code.bang_so(c):
            raise LoiStudio("Cảnh này không dùng hình máy vẽ.")
        muon = str(x.get("muon", c.get("muon", ""))).strip()[:300]
        ve = bool(x["ve"]) if "ve" in x else bool(muon) and muon != c.get("muon", "") or c.get("cho_lam") == "ve"
        c["muon"] = muon
        if ve:
            c["cho_lam"] = "ve"
            d.danh_dau(c, "hinh")
        elif "ve" in x and c.get("cho_lam") == "ve":  # bấm lần nữa để thôi
            c["cho_lam"] = "chu" if "chu" in c.get("sua", []) else ""
            c["sua"] = [s for s in c.get("sua", []) if s != "hinh"]
    d.luu()
    return gon(d)


async def nghe_cau(req):
    """Đọc câu của cảnh này bằng giọng của dự án. Kèm số giây đọc và số giây có, để biết có vừa cảnh không."""
    def doc():
        d = lay(req)
        m = next((m for m in dieu_phoi.muc_doc(d) if req.path_params["so"] in m["canh"]), None)
        if d.da["giong"] == "khong":
            raise LoiStudio("Đang tắt lời. Chọn giọng trước.")
        if not m:
            raise LoiStudio("Cảnh này chưa có lời.")
        dieu_phoi.doc_cau(d, [m])
        noi = dieu_phoi.do_cau(m)
        if cau_doc.tai(d.da, m["so"])["loi"].strip() == m["text"]:
            cau_doc.ghi_noi(d.da, m["so"], noi)
            d.luu()
        return m["file"], noi, m["end"] - m["start"]

    try:
        p, noi, cho = await run_in_threadpool(doc)
    except KeyError:
        return JSONResponse({"loi": "Không thấy dự án này."}, 404)
    except LoiStudio as exc:
        return JSONResponse({"loi": str(exc)}, 409)
    return FileResponse(p, media_type="audio/wav", headers={"X-Noi": f"{noi:.2f}", "X-Cho": f"{cho:.2f}", "Cache-Control": "no-store"})


KHOA_RUT = threading.Lock()


async def rut_gon(req):
    """Qwen viết ngắn lại câu đọc cho vừa các cảnh của nó."""
    d = lay(req)
    c = d.lay_canh(req.path_params["so"])

    def viet():
        k = cau_doc.tai(d.da, c["so"])
        m = next((m for m in dieu_phoi.muc_doc(d) if m["so"] == k["so"]), None)
        if not m:
            raise LoiStudio("Cảnh này chưa có lời.")
        n, nhieu = ke_hoach_.so_tieng(k["loi"]), ke_hoach_.gioi_han(k, True, ke_hoach_.toc(d.da))[1]
        if k.get("noi"):  # đã đọc thử thì tính theo giọng thật
            nhieu = int(n * (m["end"] - m["start"]) / k["noi"])
        if n <= nhieu:
            raise LoiStudio("Lời đã vừa cảnh, không cần rút.")
        if any(x.dang_chay() for x in list(dp.mo.values())):
            raise LoiStudio("Máy đang làm dự án khác. Chờ xong rồi thử lại.")
        may.bat_dau_codex()
        may.can_hoi("thử lại")
        if not KHOA_RUT.acquire(blocking=False):
            raise LoiStudio("Máy đang viết một câu khác. Chờ chút rồi thử lại.")
        try:
            may.kiem_model()
            may.nhuong_card()
            may.bat_dau_viet()
            loi = ke_hoach_.rut_gon(d.da, k, max(2, nhieu))
        except may.QwenHong as exc:
            raise LoiStudio("Chưa rút gọn được câu này. Bấm lại lần nữa, hoặc tự sửa lời.") from exc
        finally:
            KHOA_RUT.release()
        if d.dang_chay():
            raise LoiStudio("Đang chạy. Bấm Dừng trước.")
        dat_loi(d, c["so"], loi)
        d.luu()

    await run_in_threadpool(viet)
    return gon(d)


async def viet_lai(req):
    """Người dùng chưa ưng một câu: Qwen viết câu khác, chữ trên hình của câu đó đổi theo. Hình đã vẽ thì giữ."""
    d = lay(req)
    so = d.lay_canh(req.path_params["so"])["so"]

    def viet():
        cu = cau_doc.tai(d.da, so)["loi"]
        if not d.da["chung"] or not d.da.get("chot"):
            raise LoiStudio("Chưa có lời đọc.")
        if any(x.dang_chay() for x in list(dp.mo.values())):
            raise LoiStudio("Máy đang làm việc khác. Chờ xong rồi thử lại.")
        may.bat_dau_codex()
        may.can_hoi("thử lại")
        if not KHOA_RUT.acquire(blocking=False):
            raise LoiStudio("Máy đang viết một câu khác. Chờ chút rồi thử lại.")
        nhap = copy.deepcopy(d.da)
        try:
            may.kiem_model()
            may.nhuong_card()
            d.da["toc_do"] = nhap["toc_do"] = dieu_phoi.do_toc(nhap)
            may.bat_dau_viet()
            doi = {c["so"] for c in ke_hoach_.viet_lai_cau(nhap, so, sua_lai=cai_dat.doc()["sua_kich_ban"], doc=lambda da: dieu_phoi.doc_thu(d, da))}
            if doi:
                chon_mau.chon(nhap, ghi=lambda cau: dieu_phoi.ghi(d, cau), chi=doi)
        except may.QwenHong as exc:
            raise LoiStudio("Chưa viết được câu khác. Bấm lại lần nữa, hoặc tự sửa lời.") from exc
        finally:
            KHOA_RUT.release()
        if d.dang_chay():
            raise LoiStudio("Đang chạy. Bấm Dừng trước.")
        k = cau_doc.tai(d.da, so)
        if k["loi"] != cu:
            raise LoiStudio("Câu này vừa được sửa tay nên máy không ghi đè.")
        moi = {c["so"]: c for c in nhap["canh"]}
        k.update(cau_doc.tai(nhap, so))
        for s in k["canh"]:
            c = d.lay_canh(s)
            de = canh_chu.de_bai(c, d.da)
            c.clear()
            c.update(moi[s])
            canh_chu.giu_hinh(c, d, de)
            d.danh_dau(c, "loi")
            if s in doi:
                d.danh_dau(c, "chu")
                if d.clip(c).is_file():
                    c["cho_lam"] = c.get("cho_lam") or "chu"
        d.luu()

    await run_in_threadpool(viet)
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
    d.danh_dau(c, "hinh")
    d.luu()
    return gon(d)


async def tao(req):
    d = lay(req)
    if not d.da["chung"]:
        raise LoiStudio("Chưa viết lời.")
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
        c.pop("cho_lam", None)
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
    _r("/api/codex", xem_codex, "GET"), _r("/api/goi-y-anh", goi_y_anh, "POST"), _r("/api/cai-dat", xem_cai_dat, "GET"), _r("/api/cai-dat", sua_cai_dat, "PATCH"),
    _r("/api/giong", cac_giong, "GET"), Route("/api/giong/nghe", nghe_thu),
    _r("/api/nhac", cac_nhac, "GET"), _r("/api/nhac", them_nhac, "PUT"), _r("/api/nhac", bo_nhac, "DELETE"), _r("/api/nhac/tai", tai_nhac, "POST"),
    Route("/api/nhac/nghe", nghe_nhac), _r(DA + "/nhac", chon_nhac, "PATCH"), _r(DA + "/nhac/thu", thu_nhac, "POST"),
    _r(DA, doi_ten, "PATCH"), _r(DA, xoa, "DELETE"), _r(DA + "/nhan-ban", nhan_ban, "POST"),
    _r(DA, xem, "GET"), _r(DA + "/anh", them_anh, "PUT"), _r(DA + "/anh", bo_anh, "DELETE"), _r(DA + "/doi-anh", doi_anh, "POST"),
    _r(DA + "/ke-hoach", ke_hoach, "POST"), _r(DA + "/chot", sua_chot, "PATCH"), _r(DA + "/yeu-cau", yeu_cau, "PATCH"), _r(DA + "/giong", dat_giong, "PATCH"), _r(DA + "/tao", tao, "POST"),
    _r(DA + "/tiep", tiep, "POST"), _r(DA + "/dung", dung, "POST"), _r(DA + "/capcut", capcut, "POST"),
    _r(DA + "/canh/{so:int}", sua_canh, "PATCH"), _r(DA + "/canh/{so:int}/sua", sua_sau, "PATCH"),
    Route(DA + "/canh/{so:int}/nghe", nghe_cau), _r(DA + "/canh/{so:int}/rut-gon", rut_gon, "POST"), _r(DA + "/canh/{so:int}/viet-lai", viet_lai, "POST"), _r(DA + "/canh/{so:int}/clip", clip_rieng, "PUT"),
    _r(DA + "/canh/{so:int}/that", them_that, "PUT"), _r(DA + "/canh/{so:int}/that", bo_that, "DELETE"), _r(DA + "/canh/{so:int}/can", can_that, "PATCH"),
    _r(DA + "/tim-anh", tim_anh, "POST"), _r(DA + "/khung", bat_khung, "PATCH"), _r("/api/mau", cac_mau, "GET"),
    _r("/api/khung", xem_khung, "GET"), _r("/api/khung", sua_khung, "PATCH"), _r("/api/khung/anh", anh_khung, "PUT"), _r("/api/khung/anh", bo_anh_khung, "DELETE"),
    Route("/api/khung/anh", tep_khung), _r(DA + "/lam-lai", lam_lai, "POST"), _r(DA + "/canh/{so:int}/van-dung", van_dung, "POST"), Route(DA + "/tep/{duong:path}", tep),
    Mount("/assets", StaticFiles(directory=WEB / "assets", check_dir=False)),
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
