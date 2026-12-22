"""Chạy việc lần lượt, mỗi lúc một việc, vì card màn hình chỉ đủ chỗ cho một model.

Mỗi bước ghi kết quả ra đĩa rồi mới qua bước sau, nên dừng hay tắt máy giữa chừng thì lần sau chạy tiếp từ chỗ dở.
"""

from __future__ import annotations

import copy
import json
import os
import queue
import shutil
import threading
import time
import traceback
from pathlib import Path

from studio import cong_cu, ke_hoach, kiem_tra, may
from studio.du_an import DuAn, kho
from studio.may import GOC, DaDung, LoiStudio

import make_voice

LAM_LAI = 2  # số lần tự làm lại khi clip lỗi
TEN_BUOC = {"survey": "Tìm cảnh", "cut_check": "Tìm cảnh", "local": "Đo từng cảnh", "look": "Xem từng cảnh", "finish": "Tổng hợp"}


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

    def _chay(self) -> None:
        while True:
            d, viec = self._hang.get()
            t0 = time.time()
            try:
                if d.dung():
                    raise DaDung
                {"phan_tich": phan_tich, "lap": lap, "tao": tao}[viec](d)
                xong = {"phan_tich": "cho_yeu_cau", "lap": "ke_hoach", "tao": "xong"}[viec]
                d.luu(trang_thai=xong, buoc="", tien=[0, 0], mat=round(time.time() - t0))
            except DaDung:
                d.luu(trang_thai="dung", buoc="", tien=[0, 0])
            except LoiStudio as exc:
                d.luu(trang_thai="loi", loi=str(exc), buoc="")
            except Exception as exc:
                with d.nhat_ky.open("a", encoding="utf-8") as fh:
                    traceback.print_exc(file=fh)
                d.luu(trang_thai="loi", loi=f"Lỗi: {str(exc)[:200]}", buoc="")


# ------------------------------------------------------------------ 1. phân tích
def lenh_rea() -> list:
    exe = GOC / "rea-video" / ".venv" / "Scripts" / "rea-video.exe"
    if not exe.is_file():
        raise LoiStudio("Chưa cài rea-video. Chạy setup.bat.")
    return [exe]


def phan_tich(d: DuAn) -> None:
    pt = d.goc / "phan_tich"
    if not (pt / "breakdown.json").is_file():
        if not may.ollama_chay():
            raise LoiStudio("Chưa bật Ollama. Chạy start-studio.bat rồi bấm Tiếp tục.")
        may.nha_comfy()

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
        qwen = {"REA_VLM_BASE_URL": may.ollama_url() + "/v1", "REA_VLM_API_KEY": "ollama",
                "REA_VLM_MODEL": may.model_qwen(), "REA_VLM_MEDIA": "frames"}
        lenh = [*lenh_rea(), "decompose", d.mau, "-o", pt, "--vlm", "--lang", "en"]
        if d.da["tieng"] == "vi":
            lenh += ["--asr-lang", "vi"]
        if may.chay(lenh, d.nhat_ky, d.dung, cwd=GOC / "rea-video", nhip=nhip, env=qwen) != 0 or not (pt / "breakdown.json").is_file():
            raise LoiStudio("Phân tích lỗi. Xem nhat_ky.txt trong thư mục dự án.")
    b = json.loads((pt / "breakdown.json").read_text(encoding="utf-8"))
    kq = ke_hoach.doc_phan_tich(b)
    chu_y = []
    if not ((b.get("analysis") or {}).get("vlm") or {}).get("used"):
        chu_y.append("Qwen chưa xem được hình, loại cảnh chỉ là đoán.")
    d.luu(**kq, chu_y=chu_y)


# ------------------------------------------------------------------ 2. kế hoạch
def lap(d: DuAn) -> None:
    may.nha_comfy()

    def tien(x, n):
        d.luu(buoc="Viết kịch bản", tien=[x, n])

    d.luu(buoc="Hiểu yêu cầu")
    nhap = copy.deepcopy(d.da)  # viết xong hết mới thay kế hoạch cũ, lỗi giữa chừng thì không để lại kế hoạch dở
    ke_hoach.lap(nhap, d.dung, tien)
    d.luu(canh=nhap["canh"], chung=nhap["chung"], **({} if d.da.get("ten_rieng") else {"ten": nhap["ten"]}))
    for c in d.da["canh"]:
        d.xoa_clip(c)
    (d.goc / "nhan_vat.png").unlink(missing_ok=True)


# ------------------------------------------------------------------ 3. tạo video
def tao(d: DuAn) -> None:
    ds = cong_cu.doc()
    con = [c for c in d.da["canh"] if not (c["xong"] and d.clip(c).is_file())]
    for c in con:
        if not cong_cu.co(ds[c["cong_cu"]]):
            raise LoiStudio(f"Cảnh {c['so']}: công cụ này chưa có trên máy.")
        if c["cong_cu"] == "tai_len" and not d.clip_rieng(c):
            raise LoiStudio(f"Cảnh {c['so']} chưa có clip. Tải clip lên hoặc đổi cách làm.")
    if any("comfyui" in ds[c["cong_cu"]]["can"] for c in con):
        if not may.comfy_chay():
            raise LoiStudio("Chưa bật ComfyUI. Chạy start-studio.bat rồi bấm Tiếp tục.")
        may.nha_ollama()

    chuan_bi = [c for c in con if hasattr(cong_cu.nap(ds[c["cong_cu"]]), "chuan_bi")]
    for i, c in enumerate(chuan_bi):  # vẽ hết ảnh trước, để card chỉ phải đổi model một lần
        d.luu(buoc="Vẽ ảnh", tien=[i, len(chuan_bi)])
        thu(d, c, lambda c=c: cong_cu.nap(ds[c["cong_cu"]]).chuan_bi(c, d))
    for i, c in enumerate(con):
        d.luu(buoc="Làm cảnh", tien=[i, len(con)], dang_lam=c["so"])
        if not c["loi_bao"]:
            thu(d, c, lambda c=c: lam_canh(d, c, cong_cu.nap(ds[c["cong_cu"]])))
    hong = [c["so"] for c in d.da["canh"] if not c["xong"]]
    if hong:
        for c in con:
            if c["loi_bao"]:
                print(f"cảnh {c['so']}: {c['loi_bao']}", flush=True)
            c["loi_bao"] = ""  # bấm Tiếp tục thì được thử lại
        raise LoiStudio(f"Cảnh {', '.join(map(str, hong))} chưa làm được. Bấm Tiếp tục để thử lại, hoặc đổi cách làm.")
    if "comfyui" in {x for c in con for x in ds[c["cong_cu"]]["can"]}:
        may.nha_comfy()
    ghep(d)


def thu(d: DuAn, c: dict, viec) -> None:
    """Làm, lỗi thì thử lại tối đa LAM_LAI lần; một cảnh hỏng không làm mất các cảnh khác."""
    for lan in range(LAM_LAI + 1):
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
    loi = kiem_tra.loi_clip(d.clip(c), d.giay_canh(c), d.da["rong"], d.da["cao"], c["cong_cu"] != "tai_len")
    if loi:
        d.clip(c).unlink()
        for p in d.thu_muc(c).glob("phan_*"):
            p.unlink()
        raise RuntimeError("clip lỗi: " + loi)
    c["xong"] = True


# ------------------------------------------------------------------ ghép, giọng, CapCut
def giong(d: DuAn, tong: float) -> list[dict]:
    """[{file, start, speed, text, dai}] cho từng câu; lời dài quá thì báo vào chu_y."""
    muc, t = [], 0.0
    for c in d.da["canh"]:
        giay = d.giay_canh(c)
        if c.get("loi", "").strip():
            muc.append({"so": c["so"], "start": t + min(0.15, giay / 10), "end": t + giay, "text": c["loi"].strip()})
        t += giay
    if d.da["giong"] == "khong" or not muc:
        return []
    ten = d.da["giong"]
    tm = d.goc / "giong"
    tm.mkdir(exist_ok=True)
    for m in muc:
        m["file"] = tm / make_voice.clip_name(m["so"], m["text"], "vieneu:" + ten, "", ".wav")
    thieu = [(m["text"], m["file"]) for m in muc if not (m["file"].is_file() and m["file"].stat().st_size)]
    if thieu:
        py = make_voice.vieneu_python()
        if not py.is_file():
            raise LoiStudio("Chưa cài giọng VieNeu. Chạy lại setup.bat, hoặc chọn Tắt lời.")
        jobs = tm / "viec.json"
        jobs.write_text(json.dumps({"voice": ten, "items": [{"text": t, "dest": str(f)} for t, f in thieu]},
                                   ensure_ascii=False), encoding="utf-8")
        if may.chay([py, "-X", "utf8", GOC / "tools" / "vieneu_say.py", jobs], d.nhat_ky, d.dung) != 0:
            raise LoiStudio("Đọc giọng bị lỗi. Bấm Tiếp tục để thử lại.")
    ra, het, chu_y = [], 0.0, []
    for m in muc:
        f = make_voice.trim_silence(m["file"])
        noi = make_voice.duration(f)
        nhanh, qua = make_voice.fit(noi, m["end"] - m["start"])
        dau = max(m["start"], het)
        if qua:
            chu_y.append(f"Cảnh {m['so']}: lời dài quá, nên rút ngắn.")
        if dau >= tong - 0.2:
            chu_y.append(f"Cảnh {m['so']}: hết chỗ, lời bị bỏ.")
            continue
        het = dau + noi / nhanh + make_voice.GAP
        if het - make_voice.GAP > tong + 0.05:
            chu_y.append(f"Cảnh {m['so']}: lời bị cắt ở cuối video.")
        ra.append({"file": f, "start": dau, "speed": nhanh, "text": m["text"], "dai": noi / nhanh, "so": m["so"]})
    d.luu(chu_y=chu_y)
    return ra


def gio_srt(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def ghep(d: DuAn) -> None:
    d.luu(buoc="Đọc giọng", tien=[0, 0], chu_y=[])
    tong = sum(d.giay_canh(c) for c in d.da["canh"])
    cau = giong(d, tong)
    if d.dung():
        raise DaDung
    d.luu(buoc="Ghép video")
    tm = d.goc / "xuat"
    shutil.rmtree(tm / "capcut", ignore_errors=True)
    (tm / "capcut").mkdir(parents=True, exist_ok=True)
    ds = tm / "ds.txt"
    ds.write_text("".join(f"file '{d.clip(c).as_posix()}'\n" for c in d.da["canh"]), encoding="utf-8")
    cam, tam = tm / "cam.mp4", tm / "video.tam.mp4"
    may.ffmpeg("-f", "concat", "-safe", "0", "-i", ds, "-c", "copy", "-movflags", "+faststart", cam)
    dai = may.thong_tin(cam)["dai"]
    if abs(dai - tong) > 0.15:
        raise RuntimeError(f"video ghép dài {dai:.2f} giây, cần {tong:.2f}")
    if cau:
        make_voice.mix(cam, cau, tam, dai)
    else:
        shutil.copyfile(cam, tam)
    if (tm / "video.mp4").is_file() and not list(tm.glob("ban_*.mp4")):  # bản làm trước khi Studio biết giữ nhiều bản
        shutil.copyfile(tm / "video.mp4", tm / "ban_01.mp4")
    so = max((int(p.stem[4:]) for p in tm.glob("ban_*.mp4") if p.stem[4:].isdigit()), default=0) + 1
    shutil.copyfile(tam, tm / f"ban_{so:02d}.mp4")
    tam.replace(tm / "video.mp4")
    may.ffmpeg("-ss", f"{min(1.5, dai / 2):.2f}", "-i", tm / "video.mp4", "-frames:v", "1", "-vf", "scale=-2:480", "-update", "1", tm / "bia.jpg")
    srt = "\n".join(f"{i}\n{gio_srt(c['start'])} --> {gio_srt(min(tong, c['start'] + c['dai']))}\n{c['text']}\n"
                    for i, c in enumerate(cau, 1))
    # thư mục kéo vào CapCut: clip đánh số theo thứ tự, giọng từng cảnh, phụ đề
    cc = tm / "capcut"
    for c in d.da["canh"]:
        shutil.copyfile(d.clip(c), cc / f"{c['so']:02d}.mp4")
    for c in cau:
        shutil.copyfile(c["file"], cc / f"giong_{c['so']:02d}.wav")
    if srt:
        (cc / "phu_de.srt").write_text(srt, encoding="utf-8-sig")
        shutil.copyfile(cc / "phu_de.srt", tm / "phu_de.srt")
    cam.unlink(missing_ok=True)
    d.luu(ban=int(time.time()))


def mo_thu_muc(p: Path) -> None:
    if os.name == "nt":
        os.startfile(p)  # noqa: S606  (thư mục do Studio tạo)
