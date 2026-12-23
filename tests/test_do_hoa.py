"""Kiểm tra đường dựng thật của Studio, thay Ollama và bước xuất MP4 tốn thời gian."""

import re
import subprocess

import pytest

from studio import do_hoa, kiem_tra, may
from studio.cong_cu import code
from studio.du_an import DuAn


SVG = """<svg xmlns="http://www.w3.org/2000/svg">
<g data-motion="x 0 30 0 1;opacity 0 1 0 0.4">
<rect x="5" width="200" height="120" fill="#126abc"/>
<text x="10" y="80">Học &amp; làm</text></g></svg>"""
DAT = {"thay": "một hình", "dat": True, "loi": "không có lỗi"}  # Qwen hay ghi thêm câu này dù đạt
DE = {"viewBox": "0 0 540 960", "giay": 3, "mau": {"nen": "#112233"}}


@pytest.mark.parametrize("them", [
    '<script>alert(1)</script>', '<image href="file:///secret"/>',
    '<rect onclick="run()"/>', '<text style="background:url(http://example.org)"/>',
    '<path fill="url(https://example.org)"/>', '<foreignObject/>',
    '<g data-motion="__proto__ 0 1 0 1"/>', '<g data-motion="x NaN 1 0 1"/>',
    '<g data-motion="x 1 2 1 3"/>', '<!DOCTYPE svg>', '<unclosed>',
])
def test_tu_choi_svg(them):
    with pytest.raises(ValueError):
        do_hoa.kiem_svg(SVG.replace("</svg>", them + "</svg>"), DE, {})


def test_anh_va_timeline():
    svg = SVG.replace("</svg>", '<image href="logo" width="80" height="80"/></svg>')
    html = do_hoa.trang(svg, DE, {"logo": "logo.png"}, "30", 3)
    assert 'href="logo.png"' in html and 'viewBox="0 0 540 960"' in html
    assert 'Học &amp; làm' in html and 'tl.fromTo' in html and 'data-motion' not in html
    with pytest.raises(ValueError, match="Thiếu ảnh"):
        do_hoa.kiem_svg(SVG, DE, {"logo": "logo.png"})


@pytest.fixture
def du_an(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_OUT", str(tmp_path))
    d = DuAn.moi("mau", "vi")
    c = dict(so=1, khung=90, giay=3, cong_cu="code", tieu_de="Học & làm", mau_sac=[], dong=[])
    d.luu(rong=540, cao=960, fps="30", canh=[c], chung={"ten_vat": ""})
    monkeypatch.setattr(may, "co_hyperframes", lambda: True)
    monkeypatch.setattr(may, "ollama_chay", lambda: True)
    monkeypatch.setattr(code, "GSAP", d.goc / "du_an.json")
    monkeypatch.setattr(kiem_tra, "khung_xem", lambda *a: [1, 2, 3])
    monkeypatch.setattr(kiem_tra, "loi_clip", lambda *a: "")
    return d, c


def test_sua_svg_roi_sua_hinh(du_an, monkeypatch):
    d, c = du_an
    cau, trang = [], []
    tra = iter([{"svg": "<svg/>"}, {"svg": SVG}, {"thay": "", "dat": False, "loi": "chữ bị cắt"}, {"svg": SVG}, DAT])

    def hoi(he, noi_dung, *args, **kw):
        cau.append(noi_dung)
        return next(tra)

    monkeypatch.setattr(may, "hoi_qwen", hoi)
    monkeypatch.setattr(code, "render", lambda *a: trang.append(a[-1]))
    code.lam(c, d)
    assert "chuyển động" in cau[1] and "chữ bị cắt" in cau[3]
    assert len(trang) == 2 and not c.get("du_phong")


def test_tiep_tuc_dung_lai_ma_va_lam_lai_xoa_ma(du_an, monkeypatch):
    d, c = du_an
    tra = iter([{"svg": SVG}, DAT])
    monkeypatch.setattr(may, "hoi_qwen", lambda *a, **kw: next(tra))

    def dung(*a):
        raise may.DaDung

    monkeypatch.setattr(code, "render", dung)
    with pytest.raises(may.DaDung):
        code.lam(c, d)
    monkeypatch.setattr(code, "render", lambda *a: None)
    code.lam(c, d)
    cache = d.thu_muc(c) / "do_hoa.json"
    assert cache.is_file() and not c.get("du_phong")
    d.xoa_clip(c)
    assert not cache.exists()


@pytest.mark.parametrize("bat", [True, False])
def test_du_phong(du_an, monkeypatch, bat):
    d, c = du_an
    trang, hoi = [], []
    monkeypatch.setattr(may, "ollama_chay", lambda: bat)
    monkeypatch.setattr(may, "hoi_qwen", lambda *a, **kw: hoi.append(1) or {"svg": "<svg/>"})
    monkeypatch.setattr(code, "render", lambda *a: trang.append(a[-1]))
    code.lam(c, d)
    assert len(hoi) == (3 if bat else 0)
    assert c["du_phong"] and len(trang) == 1 and 'id="nd"' in trang[0]
    assert "đồ họa Qwen" in d.nhat_ky.read_text(encoding="utf-8")


def test_bo_thu_vo_hai_giu_hinh():
    svg = '<?xml version="1.0"?><!-- nền -->' + SVG.replace("<rect ", '<!-- vật --><rect class="a" font-family="Arial" text-anchor="left" ')
    hinh, dong = do_hoa.kiem_svg(svg.replace("<g data", '<g id="root" data').replace("<svg ", '<svg width="100%" '), DE, {})
    assert "#126abc" in hinh and len(dong) == 2 and 'id="p1"' in hinh
    assert not re.search("Arial|class|root|left|<!--", hinh)


@pytest.mark.parametrize("svg, loi", [("<svg>" + "a" * 33000 + "</svg>", "quá dài"), ("<!DOCTYPE svg><svg/>", "DOCTYPE"),
                                      (SVG.replace("#126abc", "url(#g)"), "fill")])
def test_noi_dung_loi(svg, loi):
    with pytest.raises(ValueError, match=loi):
        do_hoa.kiem_svg(svg, DE, {})


def test_vi_tri_tach_khoi_chuyen_dong():
    svg = '<svg><g transform="translate(9 9)" data-motion="y 60 0 0 1" opacity="0.5"><rect/><text>a</text></g><circle r="2"/></svg>'
    hinh, _ = do_hoa.kiem_svg(svg, DE, {})
    assert '<g transform="translate(9 9)"><g opacity="0.5" id="p1"><rect /><text>a</text></g></g><circle' in hinh


def test_hinh_hien_o_dau_canh_khong_phai_dung_im(tmp_path):
    def clip(ten, loc):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", loc, "-pix_fmt", "yuv420p", str(tmp_path / ten)], check=True)
        return tmp_path / ten

    # chữ hiện trong nửa giây đầu rồi đứng cho người xem đọc
    hien = clip("a.mp4", "color=0x202040:s=270x480:r=24:d=6,drawbox=80:200:60:40:orange:fill,fade=in:st=0:d=0.5:color=0x202040")
    dung = clip("b.mp4", "color=0x202040:s=270x480:r=24:d=6,drawbox=80:200:60:40:orange:fill")
    assert kiem_tra.loi_clip(hien, 6, 270, 480, True, True) == ""
    assert kiem_tra.loi_clip(dung, 6, 270, 480, True, True) == "hình đứng im"


def test_khong_kiem_duoc_thi_giu_clip(du_an, monkeypatch):
    d, c = du_an

    def hoi(he, *a, **kw):
        if "Kiểm tra" in he:
            raise may.QwenHong("hỏng")
        return {"svg": SVG}

    monkeypatch.setattr(may, "hoi_qwen", hoi)
    monkeypatch.setattr(code, "render", lambda *a: None)
    code.lam(c, d)
    assert c["chua_kiem"] and not c.get("du_phong")


def test_ve_dai_qua_thi_bao_ve_gon(du_an, monkeypatch):
    d, c = du_an
    gui = []

    class Tra:
        status_code, ok = 200, True

        def __init__(self, *chu):
            self.chu = chu

        def json(self):
            return {"message": {"content": self.chu[0]}, "done_reason": self.chu[1]}

    tra = iter([Tra('{"svg": "<svg><path d=', "length"), Tra(may.json.dumps({"svg": SVG}), "stop"), Tra(may.json.dumps(DAT), "stop")])
    monkeypatch.setattr(may.requests, "post", lambda *a, **k: gui.append(k["json"]) or next(tra))
    monkeypatch.setattr(may, "anh_nho", lambda p: "")
    monkeypatch.setattr(code, "render", lambda *a: None)
    code.lam(c, d)
    assert not c.get("du_phong") and gui[0]["options"]["num_predict"] == do_hoa.TOKEN
    cau = gui[1]["messages"][1]["content"]
    assert "đơn giản hơn" in cau and "Bấm Tiếp tục" not in cau
    assert "<path d=" in (d.thu_muc(c) / "do_hoa_hong_1.svg").read_text(encoding="utf-8")


class ChiNghi:
    """Bản thinking: hết lượt mà mới suy nghĩ, câu trả lời trống."""
    status_code, ok = 200, True

    def json(self):
        return {"message": {"content": "", "thinking": "Let me think"}, "done_reason": "length"}


def test_model_chi_suy_nghi_thi_dung_ngay(du_an, monkeypatch):
    d, c = du_an
    gui = []
    monkeypatch.setattr(may.requests, "post", lambda *a, **k: gui.append(1) or ChiNghi())
    monkeypatch.setattr(code, "render", lambda *a: pytest.fail("không được dựng mẫu dự phòng"))
    with pytest.raises(may.SaiModel, match="instruct"):
        code.lam(c, d)
    assert len(gui) == 1 and "chỉ suy nghĩ" in d.nhat_ky.read_text(encoding="utf-8")


def test_model_chi_suy_nghi_luc_kiem_hinh_cung_dung(du_an, monkeypatch):
    d, c = du_an

    class Ve:
        status_code, ok = 200, True

        def json(self):
            return {"message": {"content": may.json.dumps({"svg": SVG})}, "done_reason": "stop"}

    tra = iter([Ve(), ChiNghi()])
    monkeypatch.setattr(may.requests, "post", lambda *a, **k: next(tra))
    monkeypatch.setattr(may, "anh_nho", lambda p: "")
    monkeypatch.setattr(code, "render", lambda *a: None)
    with pytest.raises(may.SaiModel):
        code.lam(c, d)
