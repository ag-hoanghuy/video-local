"""Codex viết code cảnh 2D: soát code, sửa lỗi, giữ hình cũ khi sửa chữ, hỏng thì về mẫu dựng sẵn. Không gọi Codex thật, không mở trình duyệt."""

import json
import re

import pytest

from test_studio import moi_truong, video  # noqa: F401
from studio import may, ve_codex
from studio.cong_cu import code
from studio.du_an import DuAn

HTML = """<!DOCTYPE html><html><head><script src="gsap.min.js"></script></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{giay}" data-width="360" data-height="640"><svg xmlns="http://www.w3.org/2000/svg"><text id="t">{chu}</text></svg></div>
<script>const tl=gsap.timeline({{paused:true}});window.__timelines={{}};window.__timelines["main"]=tl;</script></body></html>"""
CHUNG = {"phong_cach": "flat", "mau": ["#101010", "#ffffff", "#ff0000"], "nhan_vat": [{"ten": "cậu bé", "ta": "a boy", "svg": '<g id="nv1"><path d="M0 0"/></g>'}]}


@pytest.fixture()
def nc(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_OUT", str(tmp_path / "kho"))
    monkeypatch.setattr(may, "dung_codex", lambda: not may._codex_hong)
    monkeypatch.setattr(may, "co_hyperframes", lambda: True)
    may._codex_hong.clear()
    d = DuAn.moi("thu.mp4", "vi")
    canh = [{"so": i, "khung": 60, "giay": 2.0, "cong_cu": "code", "loi": f"Câu số {i} của bài", "tieu_de": f"Chữ {i}", "dong": [], "nhan": "code_render"} for i in (1, 2)]
    d.da.update(canh=canh, chung={"ten_vat": "", "nhan_vat": "a boy"}, rong=360, cao=640, fps="30", yeu_cau="hoạt hình 2D về nước", giu_phong_cach=True)
    d.hoi, d.ve_loi, d.xem_loi, d.chay_loi = [], [], [], []

    def hoi(viec, he, cau, khuon=None, anh=(), dung=None):
        d.hoi.append((cau, khuon))
        if khuon is ve_codex.KHUON_CHUNG:
            return json.dumps(CHUNG)
        if d.ve_loi:
            x = d.ve_loi.pop(0)
            if isinstance(x, Exception):
                raise x
            return x
        if khuon is ve_codex.KHUON_SUA:
            return json.dumps({"sua": [{"cu": '<text id="t"', "moi": '<text id="t" x="1"'}]})
        return HTML.format(giay=2.0, chu=re.search(r'- "(.*?)"', cau)[1])

    monkeypatch.setattr(ve_codex.codex, "hoi", hoi)

    def chay(c, nc_, tm):
        if d.chay_loi:
            raise ve_codex.Hong(d.chay_loi.pop(0))
        return video(d.thu_muc(c) / "codex_thu.mp4", 2.0)

    monkeypatch.setattr(ve_codex, "_chay", chay)
    monkeypatch.setattr(ve_codex, "_xem", lambda c, n, clip: d.xem_loi.pop(0) if d.xem_loi else [])
    yield d
    may._codex_hong.clear()


def test_ve_het_dung_chung_nhan_vat(nc):
    c1, c2 = nc.da["canh"]
    ve_codex.lam_het([c1, c2], nc)
    assert ve_codex.da_ve(c1, nc) and ve_codex.da_ve(c2, nc) and len(nc.hoi) == 3
    assert all('<g id="nv1">' in cau for cau, _ in nc.hoi[1:]) and "Chữ 2" in nc.hoi[2][0]
    ve_codex.lam_het([c1, c2], nc)
    assert len(nc.hoi) == 3  # làm rồi thì không hỏi lại
    code.lam(c1, nc)
    assert nc.clip(c1).is_file() and not c1.get("du_phong")


def test_loi_thi_sua_toi_da_hai_lan(nc):
    c = nc.da["canh"][0]
    nc.chay_loi = ["TypeError: x"] * 9
    ve_codex.lam_het([c], nc)
    assert not ve_codex.da_ve(c, nc) and len(nc.hoi) == 1 + 3 and "TypeError: x" in nc.hoi[2][0]


def test_xem_thay_loi_thi_giu_ban_it_loi(nc):
    c = nc.da["canh"][0]
    nc.xem_loi = [["tay rời", "chữ cắt"], ["chữ cắt"], ["tay rời", "chữ cắt", "trống"]]
    ve_codex.lam_het([c], nc)
    assert ve_codex.da_ve(c, nc) and c["hinh_xau"] and 'x="1"' in (nc.thu_muc(c) / "codex.html").read_text(encoding="utf-8")
    nc.xem_loi = []


def test_sua_chu_thi_sua_ban_cu(nc):
    c = nc.da["canh"][0]
    ve_codex.lam_het([c], nc)
    nc.bo_dung(c)
    c["tieu_de"] = "Chữ mới"
    assert not ve_codex.da_ve(c, nc)
    n = len(nc.hoi)
    nc.ve_loi = [json.dumps({"sua": [{"cu": "Chữ 1", "moi": "Chữ mới"}]})]
    ve_codex.lam_het([c], nc)
    assert len(nc.hoi) == n + 1 and nc.hoi[-1][1] is ve_codex.KHUON_SUA and "Chữ mới" in (nc.thu_muc(c) / "codex.html").read_text(encoding="utf-8")


def test_het_luot_thi_dung_han(nc):
    c1, c2 = nc.da["canh"]
    nc.ve_loi = [ve_codex.codex.CodexHong("gói ChatGPT hết lượt dùng Codex")]
    ve_codex.lam_het([c1, c2], nc)
    assert len(nc.hoi) == 2 and "hết lượt" in may._codex_hong[0] and not ve_codex.da_ve(c1, nc)


@pytest.mark.parametrize("xau", ['<script src="https://x.com/a.js"></script>', "<script>fetch('/api')</script>", "<iframe src='a'></iframe>", "<script>Math.random()</script>",
                                 "<img src='C:/a.png'>", "<style>@keyframes a{}</style>", "<script>gsap.to(a,{repeat:-1})</script>", "<script>new Date()</script>",
                                 "<style>a{background:url(//x.com/a)}</style>", "<script>location.href='a'</script>", "<image href='la.png'/>"])
def test_soat_chan_code_la(xau):
    assert not ve_codex.soat(HTML.format(giay=2.0, chu="a"), 2.0, 360, 640)
    assert ve_codex.soat(HTML.format(giay=2.0, chu="a").replace("</body>", xau + "</body>"), 2.0, 360, 640)


def test_soat_khung():
    h = HTML.format(giay=3.0, chu="a")
    assert ve_codex.soat(h, 2.0, 360, 640) and ve_codex.soat(h.replace("__timelines", "x"), 3.0, 360, 640)
    assert not ve_codex.soat(h.replace("</svg>", '<image href="logo.png"/><path fill="url(#a)"/></svg>'), 3.0, 360, 640, ("logo.png",))


def test_ap_sua():
    assert ve_codex.ap_sua("abc", [{"cu": "b", "moi": "x"}]) == "axc"
    for sua in ([], [{"cu": "z", "moi": ""}]):
        with pytest.raises(ve_codex.Hong):
            ve_codex.ap_sua("abc", sua)


@pytest.mark.parametrize("yc, kq", [("làm video hoạt hình 2D về nước", True), ("phim hoạt hình 3D", False), ("quảng cáo trà sữa", False), ("đừng làm hoạt hình, quay thật", False), ("kiểu 2d vui", True)])
def test_la_hoat_hinh(yc, kq):
    assert ve_codex.la_hoat_hinh({"yeu_cau": yc}) is kq


def test_canh_nao_thi_ve(nc):
    c = nc.da["canh"][0]
    assert ve_codex.hop(c)
    for doi in ({"cong_cu": "wan"}, {"so_that": 1}, {"dung": {"tay": True, "mau": "cot"}}, {"mau": "so_lieu", "dong": ["a: 1", "b: 2"]}):
        assert not ve_codex.hop({**c, **doi})
    assert ve_codex.hop({**c, "dung": {"tay": True, "mau": "khong"}}) and ve_codex.hop({**c, "dung": {"mau": "cot"}})
    assert ve_codex.nen_code({"nhan": "live_action"}, {"yeu_cau": "hoạt hình"}) and ve_codex.nen_code({"nhan": "anim_2d"}, {"yeu_cau": "a"})
    assert not ve_codex.nen_code({"nhan": "live_action"}, {"yeu_cau": "a"}) and not ve_codex.nen_code({"nhan": "anim_2d"}, {"yeu_cau": "a", "giu_phong_cach": False})


def test_codex_ve_het_thi_khong_can_comfyui(nc, monkeypatch):
    monkeypatch.setattr(may, "comfy_chay", lambda: False)
    monkeypatch.setattr(may, "ollama_chay", lambda: True)
    code.chuan_bi_hinh(nc.da["canh"], nc)
    assert all(ve_codex.da_ve(c, nc) for c in nc.da["canh"])


def test_codex_hong_thi_ve_cach_cu(nc, monkeypatch):
    monkeypatch.setattr(may, "comfy_chay", lambda: False)
    monkeypatch.setattr(may, "ollama_chay", lambda: True)
    monkeypatch.setattr(may, "co_hyperframes", lambda: False)
    with pytest.raises(may.LoiStudio, match="ComfyUI"):  # tới lượt FLUX vẽ hình
        code.chuan_bi_hinh(nc.da["canh"], nc)
    assert not nc.hoi
