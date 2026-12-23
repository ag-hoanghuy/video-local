"""Kiểm tra đường dựng thật của Studio, thay Ollama và bước xuất MP4 tốn thời gian."""

import pytest

from studio import do_hoa, kiem_tra, may
from studio.cong_cu import code
from studio.du_an import DuAn


SVG = """<svg xmlns="http://www.w3.org/2000/svg">
<g data-motion="x 0 30 0 1;opacity 0 1 0 0.4">
<rect x="5" width="200" height="120" fill="#126abc"/>
<text x="10" y="80">Học &amp; làm</text></g></svg>"""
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
    tra = iter([{"svg": "<svg/>"}, {"svg": SVG}, {"loi": "chữ bị cắt"}, {"svg": SVG}, {"loi": ""}])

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
    tra = iter([{"svg": SVG}, {"loi": ""}])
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
