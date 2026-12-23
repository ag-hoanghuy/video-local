"""Cảnh chữ của Studio: Qwen chọn hình, FLUX vẽ, code tách nền và dựng. Qwen, FLUX và bước xuất MP4 đều là giả."""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT)]

from studio import canh_chu as t, dieu_phoi, kiem_tra, may  # noqa: E402
from studio.cong_cu import code, wan  # noqa: E402
from studio.du_an import DuAn  # noqa: E402


def vat(**k):
    return {"ten": "máy", "ta": "a broken espresso machine", "la_nhan_vat": False, "co_mau_xanh_la": False, "cu_dong": "rung", **k}


def anh_flux(nen=(10, 240, 20)):
    im = Image.new("RGB", (1024, 1024), nen)
    d = ImageDraw.Draw(im)
    d.rectangle((300, 300, 700, 700), fill=(200, 60, 40), outline=(20, 20, 20), width=14)
    d.rectangle((450, 450, 550, 550), fill=nen)  # lỗ hở
    return Image.fromarray((np.asarray(im).astype(int) + np.random.default_rng(1).integers(-6, 7, (1024, 1024, 3))).clip(0, 255).astype("uint8"))


@pytest.fixture
def du_an(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_OUT", str(tmp_path))
    d = DuAn.moi("mau", "vi")
    canh = [dict(so=i, khung=90, giay=3, cong_cu="code", y=f"ý {i}", loi=f"lời {i}", tieu_de="<b>Máy hỏng", dong=["Khách chờ"], mau="tieu_de",
                 mau_sac=["#000002"], muc="Level 1", anh="a phone", bo_cuc="", xong=False, loi_bao="") for i in (1, 2)]
    d.luu(rong=540, cao=960, fps="30", canh=canh, chot={"chu_the": "cà phê"}, yeu_cau="nền xanh đậm, chữ vàng",
          chung={"ten_vat": "", "nhan_vat": "a young man, brown apron"})
    thu_tu, trang = [], []
    for ten in ("co_hyperframes", "ollama_chay", "comfy_chay"):
        monkeypatch.setattr(may, ten, lambda: True)
    monkeypatch.setattr(may, "nha_comfy", lambda: thu_tu.append("nha_comfy"))
    monkeypatch.setattr(may, "nha_ollama", lambda: thu_tu.append("nha_ollama"))
    monkeypatch.setattr(may, "hoi_qwen", lambda *a, **k: thu_tu.append("qwen") or {"hinh": [vat()]})
    monkeypatch.setattr(wan, "_anh", lambda nc, p, cau, refs: thu_tu.append("flux") or anh_flux().save(p))
    monkeypatch.setattr(code, "GSAP", d.goc / "du_an.json")
    monkeypatch.setattr(code, "render", lambda c, nc, tm, html: trang.append(html))
    return d, canh, thu_tu, trang


# ------------------------------------------------------------------ chọn hình
def tra(monkeypatch, *ds):
    ds, gui = list(ds), []

    def hoi(he, cau, khuon, kiem, dung, **k):  # như may.hoi_qwen: sai thì hỏi lại, tối đa 3 lần
        gui.append(cau)
        for lan in range(3):
            x = {"hinh": ds[min(lan, len(ds) - 1)]}
            try:
                kiem(x)
                return x
            except ValueError as exc:
                gui.append(str(exc))
        raise may.QwenHong("hỏng")

    monkeypatch.setattr(may, "hoi_qwen", hoi)
    return gui


def test_khong_ve_trung(monkeypatch):
    """Bản thử: cảnh 3 vẽ người với xe đẩy, rồi vẽ thêm một xe đẩy nữa."""
    nguoi, xe = vat(ta="a man with a coffee cart, wearing a cap", cu_dong="rung"), vat(ta="a wooden cart with wheels")
    gui = tra(monkeypatch, [nguoi, xe])
    ra = t.chon({"y": "bán ở vỉa hè", "anh": "a phone on a bridge", "bo_cuc": "laptop"}, {})
    assert len(ra) == 1 and "cart" in gui[1] and ra[0]["cu_dong"] == "nhun"  # người thì không rung
    assert "phone" not in gui[0] and "laptop" not in gui[0]
    tra(monkeypatch, [vat(ta="a broken coffee machine with smoke"), vat(ta="an empty coffee cup")])
    assert len(t.chon({}, {})) == 2  # cùng chữ coffee nhưng là hai vật khác nhau
    tra(monkeypatch, [vat(ta="máy pha")])
    with pytest.raises(may.QwenHong):
        t.chon({}, {})


# ------------------------------------------------------------------ tách nền
@pytest.mark.parametrize("nen", [(10, 240, 20), (240, 15, 235)])
def test_tach_nen(nen):
    hinh, loi = t.tach_nen(anh_flux(nen))
    a = np.asarray(hinh)
    h, w = a.shape[:2]
    assert not loi and 380 < w < 480 and a[0, 0, 3] == 0
    assert a[h // 2, w // 2, 3] == 0  # lỗ hở cũng trong suốt
    assert tuple(a[h // 4, w // 4, :3] // 20) == (10, 3, 2) and a[h // 4, w // 4, 3] == 255
    ro = a[a[..., 3] > 200].astype(int)
    assert not (np.abs(ro[:, :3] - nen).sum(1) < 120).any()  # không còn viền màu nền


def test_tach_nen_bao_loi():
    on = Image.fromarray(np.random.default_rng(1).integers(0, 255, (512, 512, 3), dtype="uint8"))
    assert t.tach_nen(on)[0] is None
    assert t.tach_nen(Image.new("RGB", (512, 512), (0, 255, 0)))[0] is None  # không vẽ gì


def test_ve_lai_va_bo_anh_chuan_o_lan_cuoi(du_an, monkeypatch):
    d, (c, _), _, _ = du_an
    Image.new("RGB", (8, 8)).save(d.goc / "nhan_vat.png")
    goi, ghi = [], []
    monkeypatch.setattr(wan, "_anh", lambda nc, p, cau, refs: goi.append((cau, len(refs))) or
                        (anh_flux() if len(goi) == 3 else Image.new("RGB", (512, 512), (0, 255, 0))).save(p))
    t.ve(c, d, [vat(la_nhan_vat=True)], ghi.append)
    assert [r for _, r in goi] == [1, 1, 0] and len(ghi) == 2 and all("brown apron" in x for x, _ in goi)
    assert t.da_ve(c, d) and not t.da_ve({**c, "loi": "lời khác"}, d)  # đổi kịch bản thì vẽ lại


def test_hinh_phu_hong_thi_van_con_hinh_chinh(du_an, monkeypatch):
    d, (c, _), _, _ = du_an
    monkeypatch.setattr(wan, "_anh", lambda nc, p, cau, refs: (anh_flux() if "machine" in cau else Image.new("RGB", (512, 512), (0, 255, 0))).save(p))
    t.ve(c, d, [vat(), vat(ten="ly", ta="a cup")], lambda x: None)
    assert [v["ten"] for v in t.da_ve(c, d)] == ["máy"]


# ------------------------------------------------------------------ dựng
@pytest.mark.parametrize("co", [[(400, 400)], [(400, 300), (900, 300)], [(200, 700), (500, 500)]])
@pytest.mark.parametrize("khung", [(900, 1000), (800, 780), (1300, 500)])
def test_xep_khong_de_nhau(co, khung):
    o = t.xep(co, *khung)
    for i, (x, y, w, h) in enumerate(o):
        assert x >= -1 and y >= -1 and x + w <= khung[0] + 1 and y + h <= khung[1] + 1
        assert abs(w / h - co[i][0] / co[i][1]) < 0.01
        for a, b, c, d in o[i + 1:]:
            assert x + w <= a + 1 or a + c <= x + 1 or y + h <= b + 1 or b + d <= y + 1


@pytest.mark.parametrize("w, h", [(1080, 1920), (1920, 1080), (1080, 1350)])
@pytest.mark.parametrize("dong", [0, 1, 2])
def test_bo_cuc_khong_de_chu_len_hinh(w, h, dong):
    for kieu in range(t.KIEU):
        b = t.bo_cuc(kieu, w, h, dong, round(min(w, h) * 0.054))
        o = [x for x in (b["chu"], b["hinh"], b["dong"]) if x]
        for i, (x, y, r, c) in enumerate(o):
            assert x >= 0 and y >= 0 and x + r <= w and y + c <= h and r > 0 and c > h * 0.02, (kieu, o)
            for a, d, p, q in o[i + 1:]:
                assert x + r <= a or a + p <= x or y + c <= d + 1 or d + q <= y + 1, (kieu, o)


def test_mau_theo_yeu_cau():
    c = {"mau_sac": ["#000002", "#ffb703"]}
    assert code.mau_canh(c, {"yeu_cau": "7 level, nền xanh đậm, chữ vàng"}) == {"nen": "#10245c", "chu": "#ffffff", "nhan": "#ffd23f", "tren_nhan": "#101216", "tieu": "#ffd23f"}
    assert code.mau_canh(c, {"yeu_cau": "nền tảng học online, dòng chữ to"})["nen"] == "#000002"  # không nói màu thì theo mẫu
    assert "tieu" not in code.mau_canh(c, {"yeu_cau": "nền trắng, chữ vàng"})  # vàng trên trắng không đọc được


def test_qwen_va_flux_khong_tranh_card(du_an):
    d, canh, thu_tu, trang = du_an
    code.chuan_bi_hinh(canh, d)
    assert thu_tu == ["nha_comfy", "qwen", "qwen", "nha_ollama", "flux", "flux"]
    code.chuan_bi_hinh(canh, d)
    assert len(thu_tu) == 6  # chạy tiếp thì không vẽ lại
    for c in canh:
        code.lam(c, d)
    assert not canh[0].get("du_phong") and trang[0].count('class="vat"') == 1
    assert "&lt;b&gt;Máy" in trang[0] and "Level 1" in trang[0] and "#10245c" in trang[0]
    assert 'kieu="tron"' in trang[0] and 'kieu="mang"' in trang[1]  # hai cảnh liền nhau khác bố cục


def test_khong_ve_duoc_thi_dung_mau_chu_va_bao(du_an, monkeypatch):
    d, (c, c2), _, trang = du_an
    monkeypatch.setattr(wan, "_anh", lambda nc, p, cau, refs: Image.new("RGB", (512, 512), (0, 255, 0)).save(p))
    code.chuan_bi_hinh([c], d)
    code.lam(c, d)
    assert c["du_phong"] and 'id="nd"' in trang[0] and "không tách được" in d.nhat_ky.read_text(encoding="utf-8")

    def hong(*a, **k):
        raise may.QwenHong("hỏng")

    monkeypatch.setattr(may, "hoi_qwen", hong)
    code.chuan_bi_hinh([c2], d)  # một cảnh không chọn được hình thì không làm hỏng cả video
    code.lam(c2, d)
    assert c2["du_phong"]


@pytest.mark.parametrize("ten, bao", [("ollama_chay", "Ollama"), ("comfy_chay", "ComfyUI")])
def test_chua_bat_thi_bao(du_an, monkeypatch, ten, bao):
    d, canh, _, _ = du_an
    monkeypatch.setattr(may, ten, lambda: False)
    with pytest.raises(may.LoiStudio, match=bao):
        code.chuan_bi_hinh(canh, d)


def test_sai_model_va_bam_dung_thi_dung_ngay(du_an, monkeypatch):
    d, canh, _, _ = du_an

    def nem(loi):
        def f(*a, **k):
            raise loi
        return f

    monkeypatch.setattr(may, "hoi_qwen", nem(may.SaiModel("dùng bản instruct")))
    with pytest.raises(may.SaiModel):
        code.chuan_bi_hinh(canh, d)
    monkeypatch.setattr(may, "hoi_qwen", lambda *a, **k: {"hinh": [vat()]})
    monkeypatch.setattr(wan, "_anh", nem(may.DaDung()))
    with pytest.raises(may.DaDung):
        code.chuan_bi_hinh(canh, d)


def test_san_pham_ve_theo_anh_chuan_va_bieu_do_dung_mau(du_an, monkeypatch):
    d, (c, c2), thu_tu, trang = du_an
    Image.new("RGB", (8, 8)).save(d.goc / "san_pham.png")
    d.da["chung"].update(ten_vat="kettle", san_pham="kettle, white plastic")
    c["co_san_pham"] = True
    c2.update(mau="so_lieu", dong=["A: 5", "B: 9"])
    cau = []
    monkeypatch.setattr(wan, "_anh", lambda nc, p, x, refs: cau.append((x, refs[0].name)) or anh_flux().save(p))
    code.chuan_bi_hinh([c, c2], d)
    assert "qwen" not in thu_tu and len(cau) == 1 and "exactly the same object" in cau[0][0] and cau[0][1] == "san_pham.png"
    code.lam(c2, d)
    assert not c2.get("du_phong") and 'class="thanh"' in trang[0]


def test_tao_goi_ve_hinh_truoc_khi_dung(du_an, monkeypatch):
    d, canh, thu_tu, _ = du_an

    def lam(c, nc):
        thu_tu.append("dung")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=540x960:rate=30:duration=3", str(nc.clip(c))], check=True)

    monkeypatch.setattr(code, "lam", lam)
    monkeypatch.setattr(dieu_phoi, "ghep", lambda d: None)
    dieu_phoi.tao(d)
    assert [x for x in thu_tu if x in ("qwen", "flux", "dung")] == ["qwen", "qwen", "flux", "flux", "dung", "dung"] and all(c["xong"] for c in canh)


def test_hinh_hien_o_dau_canh_khong_phai_dung_im(tmp_path):
    def clip(ten, loc):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", loc, "-pix_fmt", "yuv420p", str(tmp_path / ten)], check=True)
        return tmp_path / ten

    # chữ hiện trong nửa giây đầu rồi đứng cho người xem đọc
    hien = clip("a.mp4", "color=0x202040:s=270x480:r=24:d=6,drawbox=80:200:60:40:orange:fill,fade=in:st=0:d=0.5:color=0x202040")
    dung = clip("b.mp4", "color=0x202040:s=270x480:r=24:d=6,drawbox=80:200:60:40:orange:fill")
    assert kiem_tra.loi_clip(hien, 6, 270, 480, True, True) == ""
    assert kiem_tra.loi_clip(dung, 6, 270, 480, True, True) == "hình đứng im"


class ChiNghi:
    """Bản thinking: hết lượt mà mới suy nghĩ, câu trả lời trống."""
    status_code, ok = 200, True

    def json(self):
        return {"message": {"content": "", "thinking": "Let me think"}, "done_reason": "length"}


def test_model_chi_suy_nghi_thi_dung_ngay(monkeypatch):
    gui = []
    monkeypatch.setattr(may.requests, "post", lambda *a, **k: gui.append(1) or ChiNghi())
    with pytest.raises(may.SaiModel, match="instruct"):
        t.chon({}, {})
    assert len(gui) == 1
