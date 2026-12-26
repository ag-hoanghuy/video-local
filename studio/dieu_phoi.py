"""Chạy việc lần lượt, mỗi lúc một việc, vì card màn hình chỉ đủ chỗ cho một model.

Mỗi bước ghi kết quả ra đĩa rồi mới qua bước sau, nên dừng hay tắt máy giữa chừng thì lần sau chạy tiếp từ chỗ dở.
"""

from __future__ import annotations

import contextlib
import copy
import json
import os
import queue
import re
import shutil
import threading
import time
import traceback
from pathlib import Path

from studio import cai_dat, canh_chu, cau_doc, cau_noi, chon_mau, codex, cong_cu, dung_lien, ke_hoach, khung_kenh, kiem_hinh, kiem_tra, may, nhac, that
from studio.cong_cu import code, wan
from studio import giong as giong_doc
from studio.du_an import DuAn, kho
from studio.may import GOC, DaDung, LoiStudio, QwenHong

import make_voice

LAM_LAI = 2  # số lần tự làm lại khi máy báo lỗi hoặc ảnh chuẩn chưa đúng
LAM_LAI_ANH = 1  # vẽ lại cả lượt mấy lần khi không ảnh nào đạt; mỗi lượt vẽ mấy ảnh thì theo Cài đặt
LAM_LAI_CLIP = 1  # clip mất vài phút mỗi cảnh nên chỉ tự làm lại một lần
TEN_BUOC = {"survey": "Tìm cảnh", "cut_check": "Tìm cảnh", "local": "Đo từng cảnh", "look": "Xem từng cảnh",
            "look_again": "Xem lại cảnh bị sót", "voices": "Tách giọng", "speech": "Chép lời", "frames": "Xuất khung hình", "finish": "Tổng hợp"}
CHO_QWEN, CHO_QWEN_LON = 300, 900  # giây chờ mỗi câu khi phân tích; model lớn chạy một phần bằng RAM nên lâu hơn
XONG = {"phan_tich": "cho_yeu_cau", "tim": "ke_hoach", "lap": "ke_hoach", "tao": "xong"}
QWEN_THU_LAI = 2  # chế độ tự động: Qwen trả lời hỏng thì tự chạy tiếp bước đó mấy lần rồi mới dừng


class ChoTai(LoiStudio):
    """Máy làm xong phần của máy, còn chờ người dùng tải ảnh hoặc clip. Không phải lỗi."""


class DieuPhoi:
    def __init__(self):
        self.mo: dict[str, DuAn] = {}
        self._hang: queue.Queue = queue.Queue()
        threading.Thread(target=self._chay, daemon=True).start()

    # ---------------------------------------------------------------- dự án
    def lay(self, ma: str) -> DuAn:
        if ma not in self.mo:
            d = DuAn(ma)
            if d.dang_chay():  # Studio bị tắt giữa chừng
                d.luu(trang_thai="dung")
            self.mo[ma] = d
        return self.mo[ma]

    def tat_ca(self) -> list[DuAn]:
        ds = []
        for p in sorted(kho().glob("*/du_an.json"), reverse=True):
            try:
                ds.append(self.lay(p.parent.name))
            except (KeyError, ValueError):
                continue
        return ds

    def nhan_ban(self, d: DuAn) -> DuAn:
        m = d.nhan_ban()
        self.mo[m.ma] = m
        return m

    def xoa(self, d: DuAn) -> None:
        d.xoa()
        self.mo.pop(d.ma, None)

    def giao(self, d: DuAn, viec: str) -> None:
        if d.dang_chay():
            raise LoiStudio("Dự án này đang chạy.")
        d._dung.clear()
        d.luu(trang_thai=viec, viec=viec, loi="", buoc="Đang chờ", tien=[0, 0])
        self._hang.put((d, viec))

    def dung(self, d: DuAn) -> None:
        d._dung.set()

    def tat(self, cho: float = 10) -> None:
        """Studio sắp tắt: dừng việc đang chạy và chờ nó dọn xong, để lần sau bấm Tiếp tục được."""
        het = time.time() + cho
        for d in list(self.mo.values()):
            d._dung.set()
        while time.time() < het and any(d.dang_chay() for d in list(self.mo.values())):
            time.sleep(0.1)

    def _chay(self) -> None:
        while True:
            d, viec = self._hang.get()
            while viec:
                viec = self._mot_buoc(d, viec)

    def _mot_buoc(self, d: DuAn, viec: str) -> str:
        """Làm một bước, trả bước kế tiếp nếu làm luôn được, không thì rỗng."""
        t0 = time.time()
        try:
            may.bat_dau_codex()
            may.kiem_model()
            may.bat_dau_xem()
            truoc = dict(codex.da_dung)
            for lan in range(QWEN_THU_LAI + 1):
                if d.dung():
                    raise DaDung
                try:
                    try:
                        {"phan_tich": phan_tich, "tim": tim, "lap": lap, "tao": tao}[viec](d)
                    finally:
                        bao_xem(d)
                        bao_codex(d, viec, truoc)
                    break
                except QwenHong as exc:
                    if lan == QWEN_THU_LAI or not cai_dat.doc()["tu_dong"]:
                        raise
                    ghi(d, f"tự chạy lại bước {viec}: {exc}")
            sau = buoc_sau(d, viec)
            if sau:  # không qua trạng thái nghỉ, để trang web vẫn theo dõi tiếp và nút Dừng vẫn dừng được
                d.luu(trang_thai=sau, viec=sau, chi_lam=[], buoc="Đang chờ", tien=[0, 0], mat=round(time.time() - t0))
            else:
                d.luu(trang_thai=XONG[viec] if d.da["chung"] or viec != "tim" else "cho_yeu_cau", buoc="", tien=[0, 0], mat=round(time.time() - t0))
            return sau
        except DaDung:
            d.luu(trang_thai="dung", buoc="", tien=[0, 0])
        except ChoTai as exc:
            d.luu(trang_thai="cho_tai", loi=str(exc), buoc="", tien=[0, 0])
        except LoiStudio as exc:
            d.luu(trang_thai="loi", loi=str(exc), buoc="")
        except Exception as exc:
            with d.nhat_ky.open("a", encoding="utf-8") as fh:
                traceback.print_exc(file=fh)
            d.luu(trang_thai="loi", loi=f"Lỗi: {str(exc)[:200]}", buoc="")
        return ""


def buoc_sau(d: DuAn, viec: str) -> str:
    """Phân tích xong mà đã có yêu cầu thì viết lời luôn. Viết xong thì dừng cho người dùng duyệt; chế độ tự động thì làm video luôn."""
    if viec == "phan_tich" and d.da["yeu_cau"].strip():
        return "lap"
    return "tao" if viec == "lap" and cai_dat.doc()["tu_dong"] else ""


def tu_lam_thay(d: DuAn) -> None:
    """Chế độ tự động không dừng chờ ảnh thật: cảnh máy tự nhận ra là cần ảnh mà chưa có thì máy vẽ thay, báo ở cuối. Cảnh người dùng tự chọn thì vẫn chờ."""
    if not cai_dat.doc()["tu_dong"]:
        return
    for c in d.da["canh"]:
        if c.get("can_tai") and not c.get("can_tai_tay") and not c.get("cho_that") and that.thieu(d, c):
            c.update(can_tai=False, tu_thay=True)
            d.bo_dung(c)
    d.luu()


def ghi(d: DuAn, cau: str) -> None:
    with d.nhat_ky.open("a", encoding="utf-8") as fh:
        fh.write(cau + "\n")


XEM_THAY = "Hình được xem bằng"


def bao_xem(d: DuAn) -> None:
    """Model xem hình đã chọn mà không dùng được thì nói rõ trên trang."""
    cu = [x for x in d.da["chu_y"] if not x.startswith(XEM_THAY)]
    if may.xem_hong():
        cu.append(f"{XEM_THAY} {may.model_qwen()} vì {may.xem_hong()}.")
        ghi(d, cu[-1])
    if cu != d.da["chu_y"]:
        d.luu(chu_y=cu)


QWEN_THAY = "Qwen làm thay Codex ở phần"
MODEL_THAY = "Gói ChatGPT không dùng được"
TEN_VIEC = {"phan_tich": "xem video mẫu", "tim": "tìm cảnh cần ảnh", "lap": "viết lời", "tao": "làm video"}


def bao_codex(d: DuAn, viec: str, truoc: dict) -> None:
    """Ghi số lượt đã hỏi Codex. Bước nào Codex hỏng, Qwen làm tiếp thì báo trên trang, giữ tới khi bước đó chạy lại."""
    dung = {k: codex.da_dung[k] - truoc[k] for k in truoc}
    if dung["luot"]:
        ghi(d, f"Codex, {TEN_VIEC[viec]}: {dung['luot']} lượt hỏi, {dung['gui']} token gửi, {dung['nhan']} token nhận")
    truoc.update(codex.da_dung)
    thay = {k: v for k, v in (d.da.get("codex_thay") or {}).items() if k != viec}
    if may.codex_hong():
        thay[viec] = may.codex_hong()
    ly_do: dict[str, list[str]] = {}
    for k in TEN_VIEC:
        if k in thay:
            ly_do.setdefault(thay[k], []).append(TEN_VIEC[k])
    doi = [f"{MODEL_THAY} {m}, dùng model mặc định của Codex. Chọn lại trong Cài đặt." for m in sorted(codex.model_hong)] if may.dung_codex() else []
    cu = [x for x in d.da["chu_y"] if not x.startswith((QWEN_THAY, MODEL_THAY))] + doi + [f"{QWEN_THAY} {', '.join(v)} vì {k}." for k, v in ly_do.items()]
    if cu != d.da["chu_y"] or thay != (d.da.get("codex_thay") or {}):
        d.luu(chu_y=cu, codex_thay=thay)


# ------------------------------------------------------------------ 1. phân tích
def lenh_rea() -> list:
    exe = GOC / "rea-video" / ".venv" / "Scripts" / "rea-video.exe"
    if not exe.is_file():
        raise LoiStudio("Chưa cài rea-video. Chạy setup.bat.")
    return [exe]


def chua_xem_hinh(pt: Path) -> bool:
    """Bản phân tích mà Qwen không xem được cảnh nào: loại cảnh chỉ là đoán, không dùng được."""
    try:
        b = json.loads((pt / "breakdown.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return not ((b.get("analysis") or {}).get("vlm") or {}).get("used")


def xem_bang(d: DuAn, b: dict, co_codex: bool = False) -> str:
    """Ghi model nào đã xem các cảnh. Trả câu báo khi model lớn được chọn mà model nhỏ phải xem thay."""
    ten = [str(v["_model"]) for s in b["shots"] if (v := s.get("vlm") or {}).get("_model")]
    if not ten:
        return ""
    ghi(d, "phân tích bằng " + ", ".join(f"{t} ({ten.count(t)} cảnh)" for t in dict.fromkeys(ten)))
    if co_codex:  # Codex hỏng hẳn thì bao_codex báo
        sot = 0 if may.codex_hong() else len(ten) - ten.count("codex")
        return f"Phân tích: {sot}/{len(ten)} cảnh xem bằng Qwen vì Codex trả lời chưa đạt." if sot else ""
    lon, nho = may.model_xem(), may.model_qwen()
    if lon not in ten:
        may.thoi_xem(f"{lon} lỗi khi phân tích")  # khỏi chờ nó hỏng thêm lần nữa ở phần sau của bước này
    return f"Phân tích: {ten.count(nho)}/{len(ten)} cảnh xem bằng {nho} vì {lon} lỗi." if nho in ten else ""


def phan_tich(d: DuAn) -> None:
    pt, lon, co_codex = d.goc / "phan_tich", False, False
    if chua_xem_hinh(pt):
        (pt / "breakdown.json").unlink()
    if not (pt / "breakdown.json").is_file():
        may.can_hoi()
        may.nhuong_card()

        def nhip():
            try:
                p = json.loads((pt / "progress.json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return
            moi = (TEN_BUOC.get(p.get("step"), "Phân tích"), [p.get("done") or 0, p.get("total") or 0])
            if moi != (d.da["buoc"], d.da["tien"]):
                d.luu(buoc=moi[0], tien=moi[1])

        d.luu(buoc="Tìm cảnh")
        # "ollama" chỉ là chữ giữ chỗ, không phải key
        co_codex = may.dung_codex()
        ten = [*(["codex"] if co_codex else []), *([may.model_xem(), may.model_qwen()] if not co_codex or may.ollama_chay() else [])]
        lon = len(set(ten)) > 1
        qwen = {"REA_VLM_BASE_URL": may.ollama_url() + "/v1", "REA_VLM_API_KEY": "ollama",
                "REA_VLM_MODEL": ",".join(dict.fromkeys(ten)),  # tên sau thay khi tên trước lỗi
                "REA_VLM_MEDIA": "frames",
                "REA_VLM_OLLAMA_CTX": str(may.NHO), "REA_VLM_TIMEOUT": str(CHO_QWEN_LON if lon or co_codex else CHO_QWEN), "REA_VLM_MAX_TOKENS": "8000"}
        lenh = [*lenh_rea(), "decompose", d.mau, "-o", pt, "--vlm", "--lang", "en", "--workers", "1",  # một card: hỏi dồn thì câu sau hết giờ chờ
                "--no-whole", "--no-moments"]  # hai lượt xem thêm mà Studio không dùng đến
        if d.da["tieng"] == "vi":
            lenh += ["--asr-lang", "vi"]
        with cau_noi.mo(d.goc, d.dung) if co_codex else contextlib.nullcontext("") as cau:
            if cau:
                qwen["REA_VLM_BASE_URL"] = cau + "/v1"
            ma = may.chay(lenh, d.nhat_ky, d.dung, cwd=GOC / "rea-video", nhip=nhip, env=qwen)
        if ma != 0 or not (pt / "breakdown.json").is_file():
            raise LoiStudio("Phân tích lỗi. Xem nhat_ky.txt trong thư mục dự án.")
    b = json.loads((pt / "breakdown.json").read_text(encoding="utf-8"))
    vlm = (b.get("analysis") or {}).get("vlm") or {}
    if not vlm.get("used"):
        with d.nhat_ky.open("a", encoding="utf-8") as fh:
            fh.write(f"Qwen không xem được cảnh nào: {vlm.get('errors') or vlm.get('status')}\n")
        ly_do = f" (Codex: {may.codex_hong()})" if may.codex_hong() else ""
        raise LoiStudio(f"Máy không xem được cảnh nào nên chưa biết loại cảnh{ly_do}. Bấm Tiếp tục để xem lại. Vẫn lỗi thì gửi file nhat_ky.txt.")
    kq = ke_hoach.doc_phan_tich(b)
    sot = [str(c["so"]) for c in kq["canh"] if c.pop("chua_xem")]
    thay = xem_bang(d, b, co_codex) if lon or co_codex else ""
    chu_y = [f"Cảnh {', '.join(sot)}: Qwen chưa xem được, loại cảnh chỉ là đoán."] if sot and vlm.get("status") == "partial" else []
    chu_y += [thay] if thay else []
    if [(c["so"], c["khung"]) for c in d.da["canh"]] == [(c["so"], c["khung"]) for c in kq["canh"]]:  # đọc lại phân tích cũ: giữ phần đã nhận ra
        for c, cu in zip(kq["canh"], d.da["canh"]):
            c.update({k: cu[k] for k in ("that", "can_tai", "can_tai_tay", "can_gi", "cho_that", "tu_thay") if k in cu})
            if c.get("can_tai"):
                that.dat_can(c, True)
    d.luu(**kq, chu_y=chu_y)
    that.dem(d)
    if may.hoi_duoc():
        that.tim(d)


def tim(d: DuAn) -> None:
    """Chỉ tìm lại cảnh cần ảnh, clip thật; không phân tích lại video, không đụng kịch bản."""
    may.can_hoi("thử lại")
    may.nhuong_card()
    for c in d.da["canh"]:
        c.pop("that", None)
        c.pop("tu_thay", None)
    cu = {c["so"]: c["cong_cu"] for c in d.da["canh"]}
    that.tim(d)
    for c in d.da["canh"]:
        c["cho_that"] = bool(c.get("can_tai"))  # người dùng tự bấm tìm là muốn dùng ảnh thật: chế độ tự động cũng chờ
    if d.da["chung"]:
        may.bat_dau_viet()
        chon_mau.viet_can(d.da, d.dung, lambda cau: ghi(d, cau))
        may.nha_ollama()
    for c in d.da["canh"]:
        if c["cong_cu"] != cu[c["so"]] or c.get("can_tai") and not c.get("so_that"):  # cảnh vừa thành cảnh cần ảnh thật thì phải dựng lại
            d.xoa_clip(c)
    d.luu()


# ------------------------------------------------------------------ 2. kế hoạch
def xem_anh_gui(d: DuAn) -> None:
    """Nhận ra ảnh người dùng gửi là người, sản phẩm hay bối cảnh. Mỗi ảnh chỉ xem một lần."""
    biet = d.da.get("loai_anh", {})
    moi = [p for p in d.anh_tai_len() if p != d.logo() and p.name not in biet]
    if moi:
        d.luu(buoc="Xem ảnh bạn gửi")
        d.luu(loai_anh={**biet, **{p.name: kiem_hinh.xem_anh_gui(p, d.dung, d.da.get("anh_o", {}).get(p.name, "")) for p in moi}})


VIET_THAY = "Kịch bản viết bằng"
THIEU_Y = "Yêu cầu chưa đủ thông tin"
BAO_NHIEU = 8  # số dòng báo kịch bản chưa đạt, nhiều hơn thì rối


def loi_goc(d: DuAn) -> list[dict]:
    """Lời của video mẫu kèm giờ, đọc lại từ bản phân tích (dự án cũ cũng có)."""
    try:
        return make_voice.original_lines(json.loads((d.goc / "phan_tich" / "breakdown.json").read_text(encoding="utf-8")))[0]
    except (OSError, ValueError, KeyError, TypeError):
        return []


def doc_thu(d: DuAn, da: dict) -> dict[int, tuple[float, float]]:
    """Đọc thử mọi câu của bản nháp bằng VieNeu: {số câu: (giây đọc, giây có)}. File giọng giữ lại để lúc ghép khỏi đọc lần nữa."""
    muc = muc_doc(d, da)
    if da["giong"] == "khong" or not muc or not make_voice.vieneu_python().is_file():
        return {}
    d.luu(buoc="Đọc thử lời", tien=[0, 0])
    may.nha_ollama()  # model viết đang chiếm gần hết RAM
    try:
        doc_cau(d, muc, d.dung)
        return {m["so"]: (do_cau(m), m["end"] - m["start"]) for m in muc}
    except DaDung:
        raise
    except Exception as exc:  # không đọc thử được thì kịch bản vẫn dùng được, lúc ghép sẽ báo câu dài
        ghi(d, f"không đọc thử được: {exc}")
        return {}


def do_toc(da: dict, dung=lambda: False) -> dict:
    """{giong, tieng}: giọng của dự án đọc mấy tiếng mỗi giây, để viết lời vừa cảnh. Không đo được thì {} và dùng mức chung."""
    if ke_hoach.toc(da):
        return da["toc_do"]
    tieng = giong_doc.toc_do(da["giong"], dung)
    return {"giong": da["giong"], "tieng": tieng} if tieng else {}


def lap(d: DuAn) -> None:
    pt = d.goc / "phan_tich"
    if (chua_xem_hinh(pt) or not (pt / "breakdown.json").is_file()) and not any(c.get("cc_tay") or c["cong_cu"] == "tai_len" for c in d.da["canh"]):
        phan_tich(d)  # dự án làm từ bản cũ: tự xem lại hình, khỏi phải tạo dự án mới
    may.nhuong_card()
    xem_anh_gui(d)
    if not d.da.get("da_tim") and may.hoi_duoc():  # dự án phân tích từ bản cũ: chỉ xem thêm phần này
        that.tim(d)
    that.dem(d)
    tu_lam_thay(d)  # trước khi viết, để máy viết luôn phần hình cho các cảnh đó

    def tien(x, n, b="Viết cảnh"):
        d.luu(buoc=b, tien=[x, n])

    d.luu(buoc="Đo tốc độ giọng đọc")
    d.luu(toc_do=do_toc(d.da, d.dung))
    d.luu(buoc="Hiểu yêu cầu")
    may.bat_dau_viet()
    nhap = copy.deepcopy(d.da)  # viết xong hết mới thay kế hoạch cũ, lỗi giữa chừng thì không để lại kế hoạch dở
    with may.nho_cau_tra_loi(d.goc / "ke_hoach_do.json"):  # lỗi giữa chừng thì lần sau viết tiếp từ đợt đang dở
        ke_hoach.lap(nhap, d.dung, tien, bool(d.da.get("giu_chot")), cai_dat.doc()["sua_kich_ban"], loi_goc(d), lambda da: doc_thu(d, da))
        chon_mau.viet_can(nhap, d.dung, lambda cau: ghi(d, cau))
        chon_mau.chon(nhap, d.dung, lambda x, n: tien(x, n, "Chọn mẫu cảnh chữ"), lambda cau: ghi(d, cau))
    ghi(d, f"kịch bản viết bằng {codex.ten('viet') if may.dung_codex() else may.model_viet()}" + (f" ({may.viet_hong()})" if may.viet_hong() else ""))
    viet_hong = may.viet_hong()
    d.luu(buoc="Chọn nhạc nền", tien=[0, 0])
    goi_y = nhac.goi_y(nhap, d.dung)
    may.nha_ollama()
    chu_y = [x for x in d.da["chu_y"] if not x.startswith((VIET_THAY, THIEU_Y))]
    thieu = nhap.pop("thieu_y", [])
    if thieu:
        chu_y.append(f"{THIEU_Y} cho cảnh {', '.join(thieu)} nên lời bị lặp ý hoặc nói quá. Viết thêm thông tin ở bước Chuẩn bị rồi viết lại lời, hoặc sửa thẳng câu đó.")
    if viet_hong:
        chu_y.append(f"{VIET_THAY} {may.model_qwen()} vì {viet_hong}.")
    if d.da.get("nhac", {}).get("may"):  # bài máy chọn cho kịch bản cũ; bài người dùng chọn thì giữ
        d.da.pop("nhac")
    d.da.pop("lien_hong", None)
    shutil.rmtree(d.goc / "lien", ignore_errors=True)
    for k in ("anh_doi", "ta_lai"):  # kịch bản mới đã viết theo ảnh hiện có
        d.da.pop(k, None)
    d.luu(canh=nhap["canh"], cau=nhap["cau"], chua_xuat="kich_ban", chung=nhap["chung"], chot=nhap["chot"], giu_chot=False, chu_y=chu_y, nhac_goi_y=goi_y,
          **({} if d.da.get("ten_rieng") else {"ten": nhap["ten"]}))
    for c in d.da["canh"]:
        d.xoa_clip(c)
    for ten in ("nhan_vat.png", "san_pham.png"):
        (d.goc / ten).unlink(missing_ok=True)


# ------------------------------------------------------------------ 3. tạo video
def da_lam(d: DuAn, c: dict) -> bool:
    return bool(c["xong"] and d.clip(c).is_file())


def bo_ban_hong(d: DuAn, c: dict) -> None:
    """Bỏ thứ vừa bị chấm chưa đạt để làm lại: clip hỏng thì giữ ảnh, ảnh hỏng thì vẽ lại."""
    nhac, p = c.get("nhac", ""), d.clip(c)
    if not p.is_file():
        p = d.thu_muc(c) / "anh.png"
    if p.is_file() and c.get("chua_dat"):  # cất lại: chế độ tự động có thể cần nếu bản làm lại còn tệ hơn
        (d.thu_muc(c) / "giu").mkdir(exist_ok=True)
        shutil.copyfile(p, d.thu_muc(c) / "giu" / p.name)
    loi = c.get("chua_dat") if p.is_file() else ""
    d.xoa_clip(c, ca_anh=p.name == "anh.png")
    c["nhac"] = nhac
    if loi:
        d.ban_giu[c["so"], p.name] = loi


def nhan_ban_tot(d: DuAn, c: dict, ten: str) -> bool:
    """Chế độ tự động, hết lượt mà cảnh vẫn chưa đạt: nhận bản ít lỗi nhất rồi đi tiếp. Không có bản nào thì trả False."""
    p, cu = d.thu_muc(c) / ten, d.ban_giu.get((c["so"], ten))
    if cu and (not p.is_file() or not c.get("chua_dat") or cu.count(";") < c["chua_dat"].count(";")):
        shutil.copyfile(d.thu_muc(c) / "giu" / ten, p)
        c["chua_dat"] = cu
    if not p.is_file():
        return False
    c.update(chap_nhan=True, tu_nhan=True, loi_bao="")
    return True


def mo_ta(c: dict, clip: bool) -> str:
    return f"{c['anh']} {c['chuyen_dong'] if clip else ''}"


def xem_hinh(d: DuAn, c: dict, hinh: list[Path]) -> tuple[list[str], list[str], str]:
    """(các lỗi, các câu nhắc để vẽ lại, lý do nếu Qwen không kiểm được)."""
    chung = d.da["chung"]
    vat = chung.get("ten_vat", "") if c.get("co_san_pham") else ""
    chuan = wan.anh_chuan(d, "san_pham")[:1] if vat else []
    cach = {"dung": chung["cach_dung"], "sai": chung.get("dung_sai", ""), "kem": chung.get("do_kem", [])} \
        if chung.get("cach_dung") and (vat or c.get("dang_dung")) else None
    try:
        return *kiem_hinh.cham(hinh, mo_ta(c, len(hinh) > 1), vat, d.dung, chuan[0] if chuan else None,
                               bool(vat and d.anh_loai("san_pham")), cach), ""
    except LoiStudio as exc:  # Qwen trả lời hỏng thì không bỏ cảnh, nhưng phải báo là chưa kiểm
        return [], [], str(exc)[:120]


def ghi_cham(d: DuAn, c: dict, loi: list[str], nhac: list[str], chua_kiem: str, clip: bool) -> bool:
    """Ghi kết quả chấm vào cảnh, kèm lý do nếu chưa đạt."""
    c.pop("chua_kiem", None)
    if chua_kiem:
        c["chua_kiem"] = chua_kiem
    c.update(chua_dat="; ".join(loi), nhac=". ".join(nhac))
    if loi:
        with d.nhat_ky.open("a", encoding="utf-8") as fh:
            fh.write(f"cảnh {c['so']} chưa đạt ({'clip' if clip else 'ảnh'}): {c['chua_dat']}\n")
    return not loi


def chon_anh(d: DuAn, c: dict) -> bool:
    """Chấm từng ảnh vừa vẽ, giữ ảnh tốt nhất làm anh.png. Không ảnh nào đạt thì giữ ảnh ít lỗi nhất để người dùng xem."""
    tm = d.thu_muc(c)
    ung = [(p, *xem_hinh(d, c, [p])) for p in sorted(tm.glob("anh_*.png"))]
    if not ung:  # anh.png có sẵn từ lần trước nhưng chưa được kiểm
        return ghi_cham(d, c, *xem_hinh(d, c, [tm / "anh.png"]), False)
    hang = lambda u: len(u[1]) + 1 if u[1] else 1 if u[3] else 0  # đạt, rồi chưa kiểm được, rồi ít lỗi
    tot = [u for u in ung if hang(u) == min(map(hang, ung))]
    i = 0
    if len(tot) > 1 and hang(tot[0]) == 0:
        try:
            i = kiem_hinh.chon([u[0] for u in tot], mo_ta(c, False), d.dung)
        except LoiStudio:  # không so được thì ảnh nào cũng đã đạt rồi
            pass
    p, loi, nhac, chua = tot[i]
    p.replace(tm / "anh.png")
    for u in ung:
        u[0].unlink(missing_ok=True)
    return ghi_cham(d, c, loi, nhac, chua, False)


def thu_goc(d: DuAn, ten: str, nhac: str) -> None:
    (d.goc / f"{ten}.png").unlink(missing_ok=True)
    try:
        wan.ve_goc(d, ten, nhac)
    except (DaDung, LoiStudio):
        raise
    except Exception as exc:  # thiếu ảnh chuẩn vẫn làm được từng cảnh
        with d.nhat_ky.open("a", encoding="utf-8") as fh:
            fh.write(f"ảnh chuẩn {ten}: {exc}\n")


def ve_goc(d: DuAn, kiem: bool) -> None:
    """Vẽ và kiểm ảnh chuẩn của nhân vật, sản phẩm trước, vì mọi cảnh đều theo nó."""
    can = [t for t in wan.can_anh_goc(d) if t not in d.da["chung"].get("goc_dat", [])]
    nhac: dict[str, str] = {}
    for _ in range(LAM_LAI + 1):
        for t in can:
            if d.dung():
                raise DaDung
            d.luu(buoc="Vẽ nhân vật, sản phẩm", tien=[0, 0])
            if t in nhac or not (d.goc / f"{t}.png").is_file():
                thu_goc(d, t, nhac.get(t, ""))
        if not (can and kiem):
            return
        may.nhuong_card()
        d.luu(buoc="Kiểm ảnh")
        for t in [t for t in can if (d.goc / f"{t}.png").is_file()]:
            vat = d.da["chung"]["ten_vat"] if t == "san_pham" else ""
            try:
                loi, nh = kiem_hinh.cham([d.goc / f"{t}.png"], d.da["chung"][t], vat, d.dung)
            except LoiStudio:
                loi, nh = [], []
            if loi:
                nhac[t] = ". ".join(nh)
            else:
                can.remove(t)
                d.da["chung"]["goc_dat"] = [*d.da["chung"].get("goc_dat", []), t]
        may.nha_ollama()
        d.luu()
    for t in can:  # ảnh chuẩn sai thì cảnh nào cũng sai theo: thà không dùng
        (d.goc / f"{t}.png").unlink(missing_ok=True)


def ve_anh(d: DuAn, can: list[dict], ds: dict, kiem: bool) -> None:
    """Vẽ hết ảnh rồi mới kiểm hết, để card chỉ phải đổi model một lần mỗi vòng. Cảnh chưa đạt thì vẽ lại.
    Có Qwen thì mỗi cảnh vẽ vài ảnh để chọn: vẽ ảnh nhanh hơn làm clip nhiều, mà ảnh hỏng thì clip hỏng theo."""
    so_anh = cai_dat.doc()["so_anh"] if kiem else 1
    for lan in range(LAM_LAI_ANH + 1):
        can = [c for c in can if not c.get("anh_dat") and not (c.get("chap_nhan") and (d.thu_muc(c) / "anh.png").is_file())]
        for i, c in enumerate(can):
            d.luu(buoc="Vẽ lại ảnh chưa đạt" if lan else "Vẽ ảnh", tien=[i, len(can)])
            if c.get("chua_dat"):
                bo_ban_hong(d, c)
            thu(d, c, lambda c=c: cong_cu.nap(ds[c["cong_cu"]]).chuan_bi(c, d, so_anh))
        can = [c for c in can if not c["loi_bao"]]
        if not (can and kiem):
            return
        may.nhuong_card()
        for i, c in enumerate(can):
            d.luu(buoc="Chọn ảnh", tien=[i, len(can)])
            c["anh_dat"] = chon_anh(d, c)
        may.nha_ollama()
        d.luu()


def lam_clip(d: DuAn, can: list[dict], ds: dict, kiem: bool) -> None:
    # Dựng Wan trước, rồi nhả ComfyUI một lần cho cả nhóm cảnh chữ.
    can = sorted(can, key=lambda c: c["cong_cu"] == "code")
    for lan in range(LAM_LAI_CLIP + 1):
        da_nha = False
        for i, c in enumerate(can):
            d.luu(buoc="Làm lại cảnh chưa đạt" if lan else "Làm cảnh", tien=[i, len(can)], dang_lam=c["so"])
            if c.get("chua_dat") and not c.get("chap_nhan"):
                bo_ban_hong(d, c)
            if not c["loi_bao"] and not da_lam(d, c):
                if c["cong_cu"] == "code" and not da_nha:
                    may.nha_comfy()
                    da_nha = True
                if kiem and hasattr(cong_cu.nap(ds[c["cong_cu"]]), "chuan_bi") and not c.get("chap_nhan"):
                    c["clip_dat"] = False  # chưa kiểm; tắt máy lúc này thì lần sau vẫn kiểm
                thu(d, c, lambda c=c: lam_canh(d, c, cong_cu.nap(ds[c["cong_cu"]])))
        can = [c for c in can if da_lam(d, c) and c.get("clip_dat") is False]
        if not (can and kiem):
            return
        may.nhuong_card()
        for i, c in enumerate(can):
            d.luu(buoc="Kiểm clip", tien=[i, len(can)])
            c["clip_dat"] = ghi_cham(d, c, *xem_hinh(d, c, kiem_tra.khung_xem(d.clip(c), d.thu_muc(c), d.giay_canh(c))), True)
        may.nha_ollama()
        can = [c for c in can if not c["clip_dat"]]
        for c in can:
            c["xong"] = False
        d.luu()


def dien_mau(d: DuAn, con: list[dict]) -> None:
    """Người dùng đổi mẫu mà chưa điền chữ: nhờ Qwen lấy chữ từ lời đọc. Không đủ dữ liệu thì cảnh dùng hình máy vẽ."""
    can = [c for c in con if c["cong_cu"] == "code" and (c.get("dung") or {}).get("can_dien") and not c.get("so_that")]
    if not can:
        return
    may.can_hoi()
    may.nhuong_card()
    may.bat_dau_viet()
    for i, c in enumerate(can):
        d.luu(buoc="Điền chữ vào mẫu", tien=[i, len(can)])
        c["dung"]["loi"] = chon_mau.dien(c, d.da, d.dung)
    may.nha_ollama()
    d.luu()


def ap_sua(d: DuAn) -> None:
    """Chỗ người dùng sửa ở bước Xem và sửa: đến lúc làm bản mới mới bỏ clip cũ, trước đó vẫn xem được."""
    for c in d.da["canh"]:
        viec = c.pop("cho_lam", "")
        if viec == "ve":
            nhac, x = c.get("nhac", ""), c.get("dung") or {}
            if c.get("muon") and c["cong_cu"] == "code" and not x.get("tay") and x.get("mau", "khong") != "khong":
                c["dung"] = {"mau": "khong", "muc": [], "tay": True, "can_dien": False, "may": {k: x[k] for k in ("mau", "muc") if k in x}}  # muốn đổi hình thì phải có hình
            d.xoa_clip(c)
            c.update(nhac=nhac, ve_lai=True)
        elif viec:
            d.bo_dung(c)
    d.luu()


def doi_hinh(d: DuAn, con: list[dict]) -> None:
    """Ý "Muốn đổi hình thế nào" của cảnh quay: Qwen sửa phần tả hình trước khi vẽ. Cảnh chữ thì canh_chu.chon tự đọc ý này."""
    can = [c for c in con if c["cong_cu"] == "wan" and c.get("muon") and c.get("muon_xong") != c["muon"]]
    if not can:
        return
    may.can_hoi()
    may.nhuong_card()
    may.bat_dau_viet()
    for i, c in enumerate(can):
        d.luu(buoc="Sửa hình theo ý bạn", tien=[i, len(can)])
        ke_hoach.doi_hinh(d.da, c, d.dung)
        c["muon_xong"] = c["muon"]
    may.nha_ollama()
    d.luu()


TEN_TA = {"san_pham": "Sản phẩm", "nhan_vat": "Nhân vật", "boi_canh": "Bối cảnh"}


def ta_lai(d: DuAn) -> None:
    """Người dùng đổi sang sản phẩm khác kiểu dáng, người khác, hoặc nơi khác: tả lại theo ảnh mới, sửa phần tả hình. Lời đọc giữ nguyên.
    Ghi lại từng cảnh đã sửa nên dừng giữa chừng thì lần sau làm nốt."""
    for k, x in list((d.da.get("ta_lai") or {}).items()):
        may.can_hoi()
        may.nhuong_card()
        if not x.get("moi"):
            xem_anh_gui(d)
            loai = {"nhan_vat": "nguoi"}.get(k, k)
            anh = [v["ta"] for ten, v in d.da.get("loai_anh", {}).items() if v["loai"] == loai and (d.goc / "anh" / ten).is_file()]
            if not anh:
                raise LoiStudio(f"Máy không thấy {TEN_TA[k].lower()} trong ảnh bạn gửi. Đổi ảnh khác rõ hơn rồi bấm Tiếp tục.")
            d.luu(buoc="Tả lại theo ảnh mới", tien=[0, 0])
            may.bat_dau_viet()
            x["cu"], x["moi"] = d.da["chung"].get(k, ""), ke_hoach.ta_lai(d.da, k, anh, d.dung)
            khac = [(c, canh_chu.de_bai(c, d.da)) for c in d.da["canh"] if c["cong_cu"] == "code" and c["so"] not in x["canh"]]
            d.da["chung"][k] = x["moi"]
            for c, de in khac:  # cảnh chữ không dính tới ảnh này: hình đã vẽ vẫn dùng
                canh_chu.giu_hinh(c, d, de)
            d.da["chung"]["goc_dat"] = [t for t in d.da["chung"].get("goc_dat", []) if t != k]
            (d.goc / f"{k}.png").unlink(missing_ok=True)
            d.luu()
        may.bat_dau_viet()
        tong = len(x["canh"])
        while x["canh"]:
            d.luu(buoc="Sửa hình theo ảnh mới", tien=[tong - len(x["canh"]), tong])
            c = d.lay_canh(x["canh"][0])
            if c["cong_cu"] == "wan":
                ke_hoach.doi_hinh(d.da, c, d.dung, f"{TEN_TA[k]} đổi từ \"{x['cu']}\" sang \"{x['moi']}\". " +
                                  ("Cảnh nào vốn ở nơi khác thì giữ nơi đó. Người, đồ vật và hành động giữ nguyên." if k == "boi_canh" else "Bỏ mọi chi tiết ngoại hình cũ, bối cảnh và hành động giữ nguyên."))
            x["canh"].pop(0)
            d.luu()
        d.da["ta_lai"].pop(k)
        may.nha_ollama()
        d.luu()


def tao(d: DuAn) -> None:
    """Máy làm phần của máy trước. Cảnh còn thiếu ảnh, clip thì để cuối; người dùng tải lên trong lúc chạy thì làm luôn."""
    ta_lai(d)  # trước ap_sua: tả lại chưa được thì hình cũ còn nguyên
    ap_sua(d)
    tu_lam_thay(d)
    # lúc ghép danh sách chú ý được làm mới; tự động thì người dùng chưa kịp thấy phần báo lúc viết lời
    bao = [x for x in d.da["chu_y"] if x.startswith((VIET_THAY, THIEU_Y))] if cai_dat.doc()["tu_dong"] and d.da.get("chua_xuat") == "kich_ban" else []
    while True:
        cho = [c["so"] for c in d.da["canh"] if that.thieu(d, c)]
        d.luu(dang_cho=cho)
        try:
            tao_luot(d, cho)
        finally:
            d.luu(dang_cho=[])
        if not cho:
            d.luu(chu_y=[*d.da["chu_y"], *(x for x in bao if x not in d.da["chu_y"])])
            return
        if all(that.thieu(d, d.lay_canh(so)) for so in cho):
            may.nha_comfy()
            raise ChoTai(f"Máy làm xong phần của mình. Cảnh {', '.join(map(str, cho))} chưa có clip hoặc ảnh: tải lên rồi bấm Tiếp tục, hoặc chọn Không cần.")


def tao_luot(d: DuAn, cho: list[int]) -> None:
    ds = cong_cu.doc()
    con = [c for c in d.da["canh"] if not da_lam(d, c) or c.get("clip_dat") is False and not c.get("chap_nhan")]
    chon = d.da.get("chi_lam")  # người dùng chỉ chọn vài cảnh để làm lại: cảnh đỏ khác để nguyên
    if chon:
        con = [c for c in con if c["so"] in chon or not c.get("chua_dat") or c.get("chap_nhan")]
    con = [c for c in con if c["so"] not in cho]
    for c in con:
        c.pop("hong", None)
    doi_hinh(d, con)
    dien_mau(d, con)
    co_code = any(c["cong_cu"] == "code" for c in con)
    if (con or dung_lien.da_co(d)) and dung_lien.hop_le(d):
        if cho:  # dựng liền cần đủ ảnh của mọi cảnh
            return
        if con and may.hoi_duoc():
            xem_anh_gui(d)
        d.luu(buoc="Đọc giọng", tien=[0, 0])
        dung_lien.lam(d, giong(d, sum(d.giay_canh(c) for c in d.da["canh"])))
        con = [c for c in con if not da_lam(d, c)]
    for c in con:
        if not cong_cu.co(ds[c["cong_cu"]]):
            raise LoiStudio(f"Cảnh {c['so']}: công cụ này chưa có trên máy.")
    ai = [c for c in con if hasattr(cong_cu.nap(ds[c["cong_cu"]]), "chuan_bi")]
    kiem = bool(ai) and may.hoi_duoc()
    if ai:
        if not may.comfy_chay():
            raise LoiStudio("Chưa bật ComfyUI. Chạy start-studio.bat rồi bấm Tiếp tục.")
        if kiem:
            xem_anh_gui(d)
        else:
            for c in ai:
                c["chua_kiem"] = "Ollama chưa bật"
        may.nha_ollama()
        ve_goc(d, kiem)
        ve_anh(d, [c for c in ai if not d.clip(c).is_file()], ds, kiem)
        if cai_dat.doc()["tu_dong"]:
            for c in ai:
                if not d.clip(c).is_file() and not c.get("chap_nhan") and (c.get("chua_dat") or c["loi_bao"]):
                    nhan_ban_tot(d, c, "anh.png")
            d.luu()
    code.chuan_bi_hinh([c for c in con if c["cong_cu"] == "code" and not d.clip(c).is_file()], d)
    lam_clip(d, [c for c in con if not c.get("chua_dat") or c.get("chap_nhan") or d.clip(c).is_file()], ds, kiem)
    if cai_dat.doc()["tu_dong"]:
        for c in con:
            if not c["xong"] and c["cong_cu"] != "tai_len":
                c["xong"] = nhan_ban_tot(d, c, "clip.mp4")
    d.luu(chi_lam=[])  # làm hết lượt đã chọn; dừng giữa chừng thì chưa tới đây nên Tiếp tục vẫn làm đúng các cảnh đó
    hong = [c["so"] for c in d.da["canh"] if not c["xong"] and c["so"] not in cho]
    if hong:
        for c in con:
            if c["loi_bao"]:
                print(f"cảnh {c['so']}: {c['loi_bao']}", flush=True)
                c["hong"] = c["loi_bao"]  # màn sửa cảnh ghi lý do
            c["loi_bao"] = ""  # bấm Tiếp tục thì được thử lại
        chua_dat = [c["so"] for c in d.da["canh"] if c.get("chua_dat") and not c["xong"]]
        may_loi = [so for so in hong if so not in chua_dat]
        cau = []
        if may_loi:
            cau.append(f"Cảnh {', '.join(map(str, may_loi))} chưa làm được. Bấm Tiếp tục để thử lại, hoặc đổi cách làm.")
        if chua_dat:
            goi_y = " Thêm ảnh thật của sản phẩm sẽ dễ đúng hơn." if d.da["chung"].get("ten_vat") and not d.anh_loai("san_pham") else ""
            cau.append(f"Cảnh {', '.join(map(str, chua_dat))} chưa đúng yêu cầu. Bấm Vẫn dùng nếu thấy ổn, hoặc ghi chỗ muốn đổi. Bấm Tiếp tục là làm lại hết cảnh lỗi.{goi_y}")
        raise LoiStudio(" ".join(cau))
    if cho:
        return
    for c in d.da["canh"]:
        c.pop("ve_lai", None)
    if ai or co_code:
        may.nha_comfy()
    ghep(d)
    thieu_mau = [str(c["so"]) for c in d.da["canh"] if c["cong_cu"] == "code" and (c.get("dung") or {}).get("tay") and (c.get("dung") or {}).get("loi") and not c.get("so_that")]
    if thieu_mau:
        d.luu(chu_y=[*d.da["chu_y"], f"Cảnh {', '.join(thieu_mau)}: lời đọc không đủ dữ liệu cho mẫu đã chọn nên máy vẽ hình thay."])
    mau = [str(c["so"]) for c in d.da["canh"] if c.get("du_phong")]
    if mau:
        d.luu(chu_y=[*d.da["chu_y"], f"Cảnh {', '.join(mau)} chưa vẽ được hình nên chỉ có chữ. Bấm Vẽ lại hình để vẽ lần nữa."])
    xau = [str(c["so"]) for c in d.da["canh"] if c.get("hinh_xau")]
    if xau:
        d.luu(chu_y=[*d.da["chu_y"], f"Cảnh {', '.join(xau)}: hình minh họa vẽ mấy lần vẫn còn lỗi. Chưa ưng thì bấm Vẽ lại hình."])
    chua = [str(c["so"]) for c in d.da["canh"] if c.get("chua_kiem")]
    if chua:
        d.luu(chu_y=[*d.da["chu_y"], f"Cảnh {', '.join(chua)}: Qwen chưa kiểm được hình, tự xem lại."])
    tam = [str(c["so"]) for c in d.da["canh"] if c.get("tu_nhan")]
    if tam:
        d.luu(chu_y=[*d.da["chu_y"], f"Cảnh {', '.join(tam)} làm mãi chưa đúng hẳn, máy dùng tạm bản tốt nhất. Chưa ưng thì bấm Vẽ lại hình."])
    thay = [str(c["so"]) for c in d.da["canh"] if c.get("tu_thay") and c["cong_cu"] == "code" and not c.get("so_that")]
    if thay:
        d.luu(chu_y=[*d.da["chu_y"], f"Cảnh {', '.join(thay)}: video mẫu dùng ảnh hoặc clip thật, bạn chưa gửi nên máy tự làm hình thay. Muốn dùng đồ thật thì mở cảnh đó rồi tải lên."])
    if cai_dat.doc()["tu_dong"]:
        d.luu(chu_y=[*d.da["chu_y"], *kich_ban_chua_dat(d.da["canh"])])


def kich_ban_chua_dat(canh: list[dict]) -> list[str]:
    """Mỗi lý do một dòng kèm số cảnh, để biết cảnh nào cần sửa gì."""
    ly_do: dict[str, list[str]] = {}
    for c in canh:
        for x in filter(None, re.split(r"(?:; |^)Xem lại(?: lời)?: ", c.get("canh_bao", ""))):
            ly_do.setdefault(x, []).append(str(c["so"]))
    ds = [f"Cảnh {', '.join(so)}: {x}." for x, so in ly_do.items()]
    return ds[:BAO_NHIEU] + ([f"Còn {len(ds) - BAO_NHIEU} chỗ nữa, xem chữ đỏ ở bước Duyệt lời."] if len(ds) > BAO_NHIEU else [])


def thu(d: DuAn, c: dict, viec) -> None:
    """Làm, lỗi thì thử lại tối đa LAM_LAI lần; một cảnh hỏng không làm mất các cảnh khác."""
    # Dựng bằng code thì làm lại cũng ra y vậy.
    so_lan = 1 if c.get("cong_cu") == "code" else LAM_LAI + 1
    for lan in range(so_lan):
        if d.dung():
            raise DaDung
        try:
            viec()
            c["loi_bao"] = ""
            d.luu()
            return
        except (DaDung, LoiStudio):
            raise
        except Exception as exc:
            c["loi_bao"] = str(exc)[:200]
            d.luu()
            with d.nhat_ky.open("a", encoding="utf-8") as fh:
                fh.write(f"cảnh {c['so']} lần {lan + 1}: {exc}\n")


def lam_canh(d: DuAn, c: dict, cc) -> None:
    c["xong"] = False
    cc.lam(c, d)
    loi = kiem_tra.loi_clip(d.clip(c), d.giay_canh(c), d.da["rong"], d.da["cao"], c["cong_cu"] != "tai_len", c["cong_cu"] == "code")
    if loi:
        d.clip(c).unlink()
        for p in d.thu_muc(c).glob("phan_*"):
            p.unlink()
        raise RuntimeError("clip lỗi: " + loi)
    c["xong"] = True


# ------------------------------------------------------------------ ghép, giọng, CapCut
def muc_doc(d: DuAn, da: dict | None = None) -> list[dict]:
    """[{so, canh, start, end, text}] cho từng câu đọc: câu bắt đầu ở cảnh đầu và được đọc đến hết cảnh cuối của nó."""
    da, dau, ra, t = da or d.da, {}, [], 0.0
    for c in da["canh"]:
        dau[c["so"]] = t
        t += d.giay_canh(c)
        dau[c["so"], "het"] = t
    for k in cau_doc.cua(da):
        a, b = dau[k["canh"][0]], dau[k["canh"][-1], "het"]
        if k.get("loi", "").strip():
            ra.append({"so": k["so"], "canh": k["canh"], "start": a + min(0.15, (b - a) / 10), "end": b, "text": k["loi"].strip()})
    return ra


KHOA_DOC = threading.Lock()  # nghe thử trên web và lúc ghép dùng chung file việc


def doc_cau(d: DuAn, muc: list[dict], dung=lambda: False) -> None:
    """Đọc các câu chưa có file giọng, ghi đường dẫn vào từng mục."""
    ten, tm = d.da["giong"], d.goc / "giong"
    tm.mkdir(exist_ok=True)
    for m in muc:
        m["file"] = tm / make_voice.clip_name(m["so"], m["text"], "vieneu:" + ten, "", ".wav")
    with KHOA_DOC:
        thieu = [(m["text"], m["file"]) for m in muc if not (m["file"].is_file() and m["file"].stat().st_size)]
        if not thieu:
            return
        py = make_voice.vieneu_python()
        if not py.is_file():
            raise LoiStudio("Chưa cài giọng VieNeu. Chạy lại setup.bat, hoặc chọn Tắt lời.")
        jobs = tm / "viec.json"
        jobs.write_text(json.dumps({"voice": ten, "items": [{"text": t, "dest": str(f)} for t, f in thieu]},
                                   ensure_ascii=False), encoding="utf-8")
        if may.chay([py, "-X", "utf8", GOC / "tools" / "vieneu_say.py", jobs], d.nhat_ky, dung) != 0:
            raise LoiStudio("Đọc giọng bị lỗi. Bấm Tiếp tục để thử lại.")


def do_cau(m: dict) -> float:
    """Số giây đọc câu này, đã bỏ phần im ở hai đầu."""
    m["file"] = make_voice.trim_silence(m["file"])
    return make_voice.duration(m["file"])


def giong(d: DuAn, tong: float) -> list[dict]:
    """[{file, start, speed, text, dai, so, canh}] cho từng câu; lời dài quá thì báo vào chu_y."""
    muc = muc_doc(d)
    if d.da["giong"] == "khong" or not muc:
        return []
    doc_cau(d, muc, d.dung)
    ra, het, chu_y = [], 0.0, []
    for m in muc:
        noi, ten = do_cau(m), cau_doc.ten(m)
        cau_doc.ghi_noi(d.da, m["so"], noi)
        nhanh, qua = make_voice.fit(noi, m["end"] - m["start"])
        dau = max(m["start"], het)
        if qua:
            chu_y.append(f"Cảnh {ten}: lời dài quá, nên rút ngắn.")
        if dau >= tong - 0.2:
            chu_y.append(f"Cảnh {ten}: hết chỗ, lời bị bỏ.")
            continue
        het = dau + noi / nhanh + make_voice.GAP
        if het - make_voice.GAP > tong + 0.05:
            chu_y.append(f"Cảnh {ten}: lời bị cắt ở cuối video.")
        ra.append({"file": m["file"], "start": dau, "speed": nhanh, "text": m["text"], "dai": noi / nhanh, "so": m["so"], "canh": m["canh"]})
    d.luu(chu_y=chu_y)
    return ra


def dong_srt(cau: list[dict], tong: float) -> list[tuple[float, float, str]]:
    """Dòng phụ đề. Câu chạy qua nhiều cảnh thì cắt thành cụm ngắn, không để cả câu dài đứng yên trên hình."""
    ra = []
    for c in cau:
        if len(c["canh"]) == 1:
            ra.append((c["start"], min(tong, c["start"] + c["dai"]), c["text"]))
            continue
        for cum in khung_kenh.cum_phu_de(khung_kenh.gio_chu(c["text"], c["dai"])):
            ra.append((c["start"] + cum[0][1], min(tong, c["start"] + cum[-1][2]), " ".join(x for x, _, _ in cum)))
    return ra


def gio_srt(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def them_nhac(d: DuAn, video: Path, cau: list[dict], dai: float, rieng: Path) -> dict | None:
    """Thêm nhạc nền vào `video` (ghi đè). Trả bài đã dùng, None khi không có nhạc. Chế độ tự động mà chưa ai chọn thì lấy bài máy gợi ý đầu tiên."""
    if "nhac" not in d.da and cai_dat.doc()["tu_dong"]:
        ds = nhac.goi_y_cua(d.da)
        if ds:
            d.luu(nhac={"bai": ds[0], "to": "vua", "may": True})
    chon = d.da.get("nhac") or {}
    if not chon.get("bai"):
        return None
    d.luu(buoc="Ghép nhạc nền")
    bai, tam = nhac.tim(chon["bai"]), video.with_name("nhac.tam.mp4")
    try:
        if not bai:
            raise LoiStudio("không thấy bài nhạc trên máy")
        nhac.ghep(video, nhac.tep(bai["id"]), cau, dai, chon.get("to", "vua"), tam, rieng)
        tam.replace(video)
        return bai
    except LoiStudio as exc:  # mất nhạc thì vẫn có video, chỉ báo
        rieng.unlink(missing_ok=True)
        d.luu(chu_y=[*d.da["chu_y"], f"Video xuất ra chưa có nhạc nền: {exc}. Chọn lại bài rồi xuất bản mới."])
        return None
    finally:
        tam.unlink(missing_ok=True)


def ghep(d: DuAn) -> None:
    d.luu(buoc="Đọc giọng", tien=[0, 0], chu_y=[])
    tong = sum(d.giay_canh(c) for c in d.da["canh"])
    cau = giong(d, tong)
    if d.dung():
        raise DaDung
    clip, t = {}, 0.0
    theo = {so: c for c in cau for so in c["canh"]}
    for i, c in enumerate(d.da["canh"]):
        clip[c["so"]] = d.clip(c)
        if d.da.get("khung") and khung_kenh.co():
            d.luu(buoc="Dựng khung kênh, phụ đề", tien=[i, len(d.da["canh"])])
            clip[c["so"]] = khung_kenh.de(d, c, theo.get(c["so"]), t)
        t += d.giay_canh(c)
    d.luu(buoc="Ghép video", tien=[0, 0])
    tm = d.goc / "xuat"
    shutil.rmtree(tm / "capcut", ignore_errors=True)
    (tm / "capcut").mkdir(parents=True, exist_ok=True)
    ds = tm / "ds.txt"
    ds.write_text("".join(f"file '{clip[c['so']].as_posix()}'\n" for c in d.da["canh"]), encoding="utf-8")
    cam, tam = tm / "cam.mp4", tm / "video.tam.mp4"
    may.ffmpeg("-f", "concat", "-safe", "0", "-i", ds, "-c", "copy", "-movflags", "+faststart", cam)
    dai = may.thong_tin(cam)["dai"]
    if abs(dai - tong) > 0.15:
        raise RuntimeError(f"video ghép dài {dai:.2f} giây, cần {tong:.2f}")
    if cau:
        make_voice.mix(cam, cau, tam, dai)
    else:
        shutil.copyfile(cam, tam)
    loi = tm / "loi.tam.m4a"  # lời chưa có nhạc: để nghe thử bài khác mà không bị chồng nhạc cũ
    if cau:
        may.ffmpeg("-i", tam, "-vn", "-c:a", "copy", loi)
    bai = them_nhac(d, tam, cau, dai, tm / "capcut" / "nhac_nen.m4a")
    if bai and bai["nguon"]:
        (tm / "capcut" / "ghi_nguon_nhac.txt").write_text(bai["nguon"], encoding="utf-8-sig")
    if (tm / "video.mp4").is_file() and not list(tm.glob("ban_*.mp4")):  # bản làm trước khi Studio biết giữ nhiều bản
        shutil.copyfile(tm / "video.mp4", tm / "ban_01.mp4")
    so = max((int(p.stem[4:]) for p in tm.glob("ban_*.mp4") if p.stem[4:].isdigit()), default=0) + 1
    shutil.copyfile(tam, tm / f"ban_{so:02d}.mp4")
    if bai and cau:
        loi.replace(nhac.tep_loi(tm / f"ban_{so:02d}.mp4"))
    loi.unlink(missing_ok=True)
    tam.replace(tm / "video.mp4")
    may.ffmpeg("-ss", f"{min(1.5, dai / 2):.2f}", "-i", tm / "video.mp4", "-frames:v", "1", "-vf", "scale=-2:480", "-update", "1", tm / "bia.jpg")
    srt = "\n".join(f"{i}\n{gio_srt(a)} --> {gio_srt(b)}\n{chu}\n" for i, (a, b, chu) in enumerate(dong_srt(cau, tong), 1))
    # thư mục kéo vào CapCut: clip đánh số theo thứ tự, giọng từng câu (mang số của cảnh mở câu), phụ đề
    cc = tm / "capcut"
    for c in d.da["canh"]:
        shutil.copyfile(clip[c["so"]], cc / f"{c['so']:02d}.mp4")
    for c in cau:
        shutil.copyfile(c["file"], cc / f"giong_{c['so']:02d}.wav")
    if srt:
        (cc / "phu_de.srt").write_text(srt, encoding="utf-8-sig")
        shutil.copyfile(cc / "phu_de.srt", tm / "phu_de.srt")
    cam.unlink(missing_ok=True)
    for c in d.da["canh"]:
        c.pop("sua", None)
    ten, nhac_ban = f"ban_{so:02d}.mp4", d.da.get("nhac_ban", {})
    if bai:
        nhac_ban = {**nhac_ban, ten: {"ten": bai["ten"], "nguon": bai["nguon"], "bai": bai["id"], "to": d.da["nhac"].get("to", "vua")}}
    d.luu(ban=int(time.time()), chua_xuat="", nhac_ban=nhac_ban, moc_ban={**d.da.get("moc_ban", {}), ten: [[round(c["start"], 3), round(c["dai"], 3)] for c in cau]})


def mo_thu_muc(p: Path) -> None:
    if os.name == "nt":
        os.startfile(p)  # noqa: S606  (thư mục do Studio tạo)
