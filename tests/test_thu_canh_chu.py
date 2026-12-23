"""Bản thử cảnh chữ kiểu mới (tools/thu_canh_chu.py): Qwen, FLUX và HyperFrames đều là giả."""

import json
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]

import thu_canh_chu as t  # noqa: E402

CANH = dict(so=1, khung=90, y="Máy pha cà phê hỏng lúc 5 giờ sáng", loi="Khách xếp hàng dài", tieu_de="Mở Đầu", dong=[],
            anh="a phone on a bridge", chuyen_dong="laptop opens", mau_sac=["#000002", "#ffb703"])
DA = dict(rong=540, cao=960, fps="30", yeu_cau="7 level cà phê", chot={"chu_the": "cà phê"}, canh=[CANH])


def vat(**k):
    return {"ten": "máy", "ta": "a broken espresso machine", "co_mau_xanh_la": False, "cu_dong": "rung", **k}


def chon(**k):
    return {"tieu_de": "5 giờ sáng, máy pha hỏng", "dong": ["Khách xếp hàng dài"], "vat": [vat()], **k}


def anh_flux(nen=(10, 240, 20), hop=(300, 300, 700, 700)):
    im = Image.new("RGB", (1024, 1024), nen)
    d = ImageDraw.Draw(im)
    d.rectangle(hop, fill=(200, 60, 40), outline=(20, 20, 20), width=14)
    d.rectangle((450, 450, 550, 550), fill=nen)  # lỗ hở
    return Image.fromarray((np.asarray(im).astype(int) + np.random.default_rng(1).integers(-6, 7, (1024, 1024, 3))).clip(0, 255).astype("uint8"))


def test_qwen_khong_thay_phan_ta_hinh_lech(monkeypatch):
    gui = []
    monkeypatch.setattr(t.may, "hoi_qwen", lambda he, cau, khuon, kiem, **k: gui.append(cau) or kiem(chon()) or chon())
    assert t.chon_vat(DA, CANH)["vat"]
    assert "Máy pha cà phê hỏng" in gui[0] and "phone" not in gui[0] and "laptop" not in gui[0]


@pytest.mark.parametrize("sai, loi", [
    (dict(tieu_de="Mở đầu"), "rỗng nội dung"), (dict(tieu_de="Giảm 50% hôm nay"), "50"), (dict(vat=[]), "1 đến 3"),
    (dict(vat=[vat(ta="máy pha cà phê")]), "tiếng Anh"), (dict(vat=[vat(), vat()]), "trùng"), (dict(dong=["a", "b", "c"]), "2 dòng")])
def test_loai_lua_chon_sai(monkeypatch, sai, loi):
    monkeypatch.setattr(t.may, "hoi_qwen", lambda he, cau, khuon, kiem, **k: kiem(chon(**sai)))
    with pytest.raises(ValueError, match=loi):
        t.chon_vat(DA, CANH)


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


def test_ve_lai_khi_nen_hong(tmp_path, monkeypatch):
    ds, noi = iter([Image.new("RGB", (512, 512), (0, 255, 0)), anh_flux()]), []
    monkeypatch.setattr(t.wan, "_anh", lambda nc, p, cau, refs: next(ds).save(p))
    assert t.ve_vat(None, vat(), tmp_path, 1, noi.append).is_file() and len(noi) == 1
    monkeypatch.setattr(t.wan, "_anh", lambda nc, p, cau, refs: Image.new("RGB", (512, 512), (0, 255, 0)).save(p))
    with pytest.raises(RuntimeError, match="3 lần"):
        t.ve_vat(None, vat(), tmp_path, 1, noi.append)


@pytest.mark.parametrize("co", [[(400, 400)], [(400, 300), (900, 300)], [(200, 700), (500, 500), (900, 200)]])
@pytest.mark.parametrize("khung", [(900, 1000), (800, 780)])
def test_xep_khong_de_nhau(co, khung):
    o = t.xep(co, *khung)
    for i, (x, y, w, h) in enumerate(o):
        assert x >= -1 and y >= -1 and x + w <= khung[0] + 1 and y + h <= khung[1] + 1
        assert abs(w / h - co[i][0] / co[i][1]) < 0.01
        for a, b, c, d in o[i + 1:]:
            assert x + w <= a + 1 or a + c <= x + 1 or y + h <= b + 1 or b + d <= y + 1


def test_chay_ca_luong_khong_sua_du_an(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("STUDIO_OUT", str(tmp_path / "kho"))
    monkeypatch.setattr(t, "ROOT", tmp_path)
    p = tmp_path / "kho" / "da1" / "du_an.json"
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps(DA, ensure_ascii=False), encoding="utf-8")
    truoc, thu_tu, trang = p.read_bytes(), [], []
    monkeypatch.setattr(t, "studio_ban", lambda: False)
    for ten in ("ollama_chay", "comfy_chay", "co_hyperframes"):
        monkeypatch.setattr(t.may, ten, lambda: True)
    monkeypatch.setattr(t.may, "kiem_model", lambda: None)
    monkeypatch.setattr(t.may, "nha_comfy", lambda: thu_tu.append("nha_comfy"))
    monkeypatch.setattr(t.may, "nha_ollama", lambda: thu_tu.append("nha_ollama"))
    monkeypatch.setattr(t.may, "hoi_qwen", lambda *a, **k: thu_tu.append("qwen") or chon(tieu_de="<b>Máy hỏng"))
    monkeypatch.setattr(t.wan, "_anh", lambda nc, q, *a: thu_tu.append("flux") or anh_flux().save(q))
    monkeypatch.setattr(t, "GSAP", p)

    def chay(lenh, nk, cwd, **k):
        trang.append((cwd / "index.html").read_text(encoding="utf-8"))
        Path(lenh[-1]).write_bytes(b"x")
        return 0

    monkeypatch.setattr(t.may, "chay", chay)
    monkeypatch.setattr(t.kiem_tra, "loi_clip", lambda *a: "")
    monkeypatch.setattr(t, "bang_xem", lambda *a: None)
    assert t.main(["da1", "--canh", "1"]) == 0
    assert thu_tu == ["nha_comfy", "qwen", "nha_ollama", "flux", "nha_comfy"]  # Qwen và FLUX không tranh card
    assert "&lt;b&gt;Máy" in trang[0] and 'src="vat_1.png"' in trang[0]
    assert p.read_bytes() == truoc and "Xong 1/1" in capsys.readouterr().out


def test_studio_dang_chay_thi_khong_chen(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("STUDIO_OUT", str(tmp_path))
    (tmp_path / "da1").mkdir()
    (tmp_path / "da1" / "du_an.json").write_text(json.dumps(DA), encoding="utf-8")
    monkeypatch.setattr(t, "studio_ban", lambda: True)
    assert t.main([]) == 2 and "Bấm Dừng" in capsys.readouterr().out
