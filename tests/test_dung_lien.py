"""Dựng liền cả video và dùng ảnh người dùng gửi. Codex, HyperFrames, Qwen Edit đều là bản giả."""

import json
import re
import shutil
import subprocess
import wave

import numpy as np
import pytest
from PIL import Image, ImageDraw

from test_studio import moi_truong, video  # noqa: F401
from studio import cai_dat, dang, dieu_phoi, dung_lien, may, ve_codex
from studio.cong_cu import code, wan
from studio.du_an import DuAn

HTML = """<!DOCTYPE html><html><head><script src="gsap.min.js"></script><script src="film.js"></script></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{giay}" data-width="640" data-height="360"><div id="film">{chu}</div></div>
<script>const tl=gsap.timeline({{paused:true}});window.__timelines={{}};window.__timelines["main"]=tl;</script></body></html>"""


def nguoi_png(p, nen=(0, 0, 0, 0)):
    im = Image.new("RGBA", (300, 400), nen)
    ImageDraw.Draw(im).ellipse((80, 60, 220, 340), fill=(200, 120, 90, 255))
    p.parent.mkdir(parents=True, exist_ok=True)
    im.save(p)


@pytest.fixture()
def nc(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_OUT", str(tmp_path / "kho"))
    monkeypatch.setattr(may, "dung_codex", lambda: not may._codex_hong)
    monkeypatch.setattr(may, "co_hyperframes", lambda: True)
    monkeypatch.setattr(may, "comfy_chay", lambda: False)
    may._codex_hong.clear()
    d = DuAn.moi("thu.mp4", "vi")
    canh = [{"so": i, "khung": 30, "giay": 1.0, "cong_cu": "code", "loi": f"Câu số {i}", "tieu_de": f"Chữ {i}", "dong": [], "nhan": "code_render", "xong": False, "loi_bao": ""} for i in (1, 2, 3)]
    d.da.update(canh=canh, chung={"ten_vat": "", "nhan_vat": ""}, rong=640, cao=360, fps="30", yeu_cau="về nước", giu_phong_cach=True, giong="khong")
    d.hoi, d.tra, d.xem_loi, d.xuat_loi, d.so_xuat, d.trang = [], [], [], [], 0, []

    def hoi(viec, he, cau, khuon=None, anh=(), dung=None, cho=0):
        d.hoi.append((cau, khuon, len(anh)))
        x = d.tra.pop(0) if d.tra else json.dumps({"sua": [{"cu": 'id="film"', "moi": 'id="film" class="clip"'}]}) if khuon else HTML.format(giay=3.0, chu="hình")
        if isinstance(x, Exception):
            raise x
        return x

    def xuat(nc_, tm, ra, giay):
        d.so_xuat += 1
        d.trang.append((tm / "index.html").read_text(encoding="utf-8"))
        if d.xuat_loi:
            raise ve_codex.Hong(d.xuat_loi.pop(0))
        return video(ra, giay)

    monkeypatch.setattr(ve_codex.codex, "hoi", hoi)
    monkeypatch.setattr(ve_codex, "xuat", xuat)
    monkeypatch.setattr(dung_lien, "_xem", lambda d_, clip: d.xem_loi.pop(0) if d.xem_loi else [])
    yield d
    may._codex_hong.clear()


def test_mot_bo_code_cho_ca_video(nc):
    assert dung_lien.lam(nc, [])
    assert len(nc.hoi) == 1 and nc.so_xuat == 1 and all(x in nc.hoi[0][0] for x in ("Chữ 1", "Câu số 3", "1.0 to 2.0 s"))
    for c in nc.da["canh"]:
        t = may.thong_tin(nc.clip(c))
        assert c["xong"] and abs(t["dai"] - 1) < .04 and (t["rong"], t["cao"]) == (640, 360)
    assert dung_lien.GAN in nc.trang[0] and "FILM" in (nc.goc / "lien/html/film.js").read_text(encoding="utf-8")
    assert dung_lien.lam(nc, []) and len(nc.hoi) == 1 and nc.so_xuat == 1  # không đổi gì thì không làm lại


def test_sua_mot_canh_chi_sua_doan_do(nc):
    dung_lien.lam(nc, [])
    c = nc.da["canh"][1]
    c["tieu_de"] = "Chữ mới"
    nc.bo_dung(c)
    assert dung_lien.lam(nc, []) and c["xong"] and nc.so_xuat == 2
    cau, khuon, _ = nc.hoi[-1]
    assert khuon is ve_codex.KHUON_SUA and "Scene 2, big title" in cau and "Chữ mới" in cau and "Scene 1, big title" not in cau


def test_ve_lai_mot_canh(nc):
    dung_lien.lam(nc, [])
    c = nc.da["canh"][2]
    c["cho_lam"] = "ve"
    dieu_phoi.ap_sua(nc)
    assert c["ve_lai"] and dung_lien.lam(nc, []) and "Scene 3: the user does not like" in nc.hoi[-1][0] and "ve_lai" not in c


def test_doi_giong_chi_xuat_lai(nc, tmp_path):
    dung_lien.lam(nc, [])
    f = tmp_path / "a.wav"
    with wave.open(str(f), "wb") as w:
        w.setparams((1, 2, 24000, 0, "NONE", ""))
        t = np.arange(24000) / 24000
        w.writeframes((np.sin(6.28 * 220 * t) * 20000 * (t < .5)).astype(np.int16).tobytes())
    cau = [{"file": f, "start": 1.0, "speed": 1.0, "text": "Câu số hai", "dai": 1.0, "so": 2, "canh": [2]}]
    assert dung_lien.lam(nc, cau) and len(nc.hoi) == 1 and nc.so_xuat == 2
    dl = json.loads(re.search(r"const D=(\{.*\});", (nc.goc / "lien/html/film.js").read_text(encoding="utf-8"))[1])
    m = dl["mieng"]
    assert m[:12] == "0" * 12 and "2" in m[12:18] and set(m[19:]) == {"0"}
    assert dl["cau"][0]["tieng"][0][:2] == ["Câu", 1.0] and dl["phude"][0][2] == "Câu số hai"


def test_hong_thi_ve_tung_canh(nc):
    nc.xuat_loi = ["TypeError"] * 9
    assert not dung_lien.lam(nc, []) and len(nc.hoi) == 3 and nc.da["lien_hong"]
    assert dung_lien.cach(nc) == {"lien": False, "vi": "bản dựng liền bị lỗi"} and not any(c["xong"] for c in nc.da["canh"])


def test_het_luot_thi_khong_danh_dau_hong(nc):
    nc.tra = [ve_codex.codex.CodexHong("gói ChatGPT hết lượt dùng Codex")]
    assert not dung_lien.lam(nc, []) and not nc.da.get("lien_hong") and "hết lượt" in may._codex_hong[0]


def test_giu_ban_it_loi(nc):
    nc.xem_loi = [["Scene 2: a", "Scene 3: b"], ["Scene 2: a"], ["Scene 1: a", "Scene 2: b"]]
    assert dung_lien.lam(nc, []) and [c["hinh_xau"] for c in nc.da["canh"]] == [False, True, False]


def test_file_la_bi_chan(nc):
    nc.tra = [HTML.format(giay=3.0, chu='<img src="la.png">'), json.dumps({"sua": [{"cu": '<img src="la.png">', "moi": ""}]})]
    assert dung_lien.lam(nc, []) and "la.png" in nc.hoi[1][0] and nc.so_xuat == 1


@pytest.mark.parametrize("doi, vi", [({"cong_cu": "wan"}, "cảnh 2 là cảnh quay"), ({"dung": {"tay": True, "mau": "cot"}}, "cảnh 2 dùng mẫu bạn chọn"), ({"giay": 200}, "dài hơn"),
                                     ({"mau": "so_lieu", "dong": ["a: 1", "b: 2"]}, "")])
def test_khi_nao_dung_lien(nc, doi, vi):
    nc.da["canh"][1].update(doi)
    x = dung_lien.cach(nc)
    assert x["lien"] is (not vi) and vi in x["vi"]


def test_video_cu_dang_dung_tung_canh_thi_giu(nc):
    video(nc.clip(nc.da["canh"][0]), 1.0)
    assert not dung_lien.cach(nc)["lien"]


def test_clip_nguoi_dung_gui(nc):
    p = nc.thu_muc(nc.da["canh"][0]) / "that"
    p.mkdir()
    (p / "01.png").write_bytes(b"x")
    assert dung_lien.cach(nc)["lien"]
    (p / "02.mp4").write_bytes(b"x")
    assert "clip bạn tải lên" in dung_lien.cach(nc)["vi"]


# ------------------------------------------------------------------ cả bước làm video
def chuan_bi_tao(nc, monkeypatch):
    ghep = []
    monkeypatch.setattr(dieu_phoi, "ghep", lambda d: ghep.append(1))
    monkeypatch.setattr(may, "nha_comfy", lambda: None)
    return ghep


def test_tao_di_theo_cach_dung_lien(nc, monkeypatch):
    ghep = chuan_bi_tao(nc, monkeypatch)
    dieu_phoi.tao(nc)
    assert ghep and len(nc.hoi) == 1 and all(c["xong"] for c in nc.da["canh"])
    dieu_phoi.tao(nc)
    assert len(nc.hoi) == 1 and nc.so_xuat == 1


def test_tao_hong_thi_sang_tung_canh(nc, monkeypatch):
    chuan_bi_tao(nc, monkeypatch)
    nc.xuat_loi = ["x"] * 3
    goi = []
    monkeypatch.setattr(code, "chuan_bi_hinh", lambda ds, d: goi.append([c["so"] for c in ds]))
    monkeypatch.setattr(code, "lam", lambda c, d: video(d.clip(c), 1.0))
    dieu_phoi.tao(nc)
    assert goi == [[1, 2, 3]] and all(c["xong"] for c in nc.da["canh"])


def test_con_thieu_anh_thi_cho(nc, monkeypatch):
    chuan_bi_tao(nc, monkeypatch)
    nc.da["canh"][1]["can_tai"] = True
    with pytest.raises(dieu_phoi.ChoTai):
        dieu_phoi.tao(nc)
    assert not nc.hoi


# ------------------------------------------------------------------ ảnh người dùng gửi
def test_dung_luon_anh_gui(nc):
    nguoi_png(nc.goc / "anh/nam.png")
    nguoi_png(nc.goc / "anh/lo.png", (255, 255, 255, 255))
    nc.da["loai_anh"] = {"nam.png": {"loai": "nguoi", "ta": "a man"}, "lo.png": {"loai": "san_pham", "ta": "a jar"}}
    assert dung_lien.lam(nc, [])
    cau, _, so_anh = nc.hoi[0]
    assert "nguoi_1.png" in cau and "vat_1.png" in cau and "never redraw" in cau and so_anh == 2 and "design one main character" not in cau
    with Image.open(nc.goc / "lien/html/nguoi_1.png") as im:
        assert im.size == (141, 281)  # cắt sát người, điểm ảnh giữ nguyên
        assert im.getpixel((70, 140)) == (200, 120, 90, 255)
    assert "transparent cut-out" in cau and "rounded frame" in cau
    nguoi_png(nc.goc / "anh/lo.png", (250, 250, 255, 255))
    nc.da["loai_anh"]["them.png"] = {"loai": "san_pham", "ta": ""}
    nguoi_png(nc.goc / "anh/them.png")
    for c in nc.da["canh"]:
        c["ve_lai"] = True
    assert dung_lien.lam(nc, []) and "photos supplied by the user changed" in nc.hoi[-1][0] and "does not like" not in nc.hoi[-1][0]


def test_tung_canh_cung_dung_anh(nc, monkeypatch):
    nguoi_png(nc.goc / "anh/nam.png")
    nc.da["loai_anh"] = {"nam.png": {"loai": "nguoi", "ta": "a man"}}
    c = nc.da["canh"][0]
    chung = {"phong_cach": "flat", "mau": ["#101010"], "nhan_vat": [{"ten": "cậu bé", "ta": "a boy", "svg": '<g id="nv1"/>'}]}
    nc.tra = [HTML.format(giay=1.0, chu='<img src="nguoi_1.png">').replace('<script src="film.js"></script>', "")]
    monkeypatch.setattr(ve_codex, "_xem", lambda *a: [])
    assert ve_codex.lam(c, nc, chung) and "nguoi_1.png" in nc.hoi[0][0] and 'id="nv1"' not in nc.hoi[0][0] and nc.hoi[0][2] == 1


@pytest.fixture()
def qwen_edit(nc, monkeypatch):
    """Qwen Edit giả: vẽ người trên nền xanh; bản mở miệng chỉ khác một đốm đỏ ở miệng."""
    nguoi_png(nc.goc / "anh/nam.png")
    nc.da["loai_anh"] = {"nam.png": {"loai": "nguoi", "ta": "a man"}}
    nc.ve, nc.giong = [], []
    monkeypatch.setattr(may, "comfy_chay", lambda: True)
    monkeypatch.setattr(may, "nha_ollama", lambda: None)
    monkeypatch.setattr(wan, "dung_qwen", lambda d: True)

    def ve(khung, dest, prompt, refs):
        nc.ve.append(prompt)
        im = Image.new("RGB", (1024, 1024), (0, 255, 0))
        k = ImageDraw.Draw(im)
        k.ellipse((300, 150, 720, 900), fill=(200, 120, 90))
        if "mouth is open" in prompt:
            k.ellipse((480, 400, 540, 440), fill=(60, 10, 10))
        im.save(dest)

    monkeypatch.setattr(wan, "_anh_qwen", ve)
    monkeypatch.setattr(may, "viet_qwen", lambda *a, **k: {"dang": [{"ten": f"d{i}", "ta": f"pose {i}", "noi": i == 0} for i in range(4)]})

    def xem(he, cau, khuon, *a, **k):
        if khuon is dang.KHUON_MIENG:
            return {"chi_khac_mieng": True, "mieng_mo": True}
        return nc.giong.pop(0) if nc.giong else {"thay": "", "cung_nguoi": True, "dung_dang": True, "loi": ""}

    monkeypatch.setattr(may, "xem_qwen", xem)
    return nc


def test_tao_nhieu_dang(qwen_edit, tmp_path):
    nc = qwen_edit
    ds = dang.dat(nc, tmp_path / "a" / "html") if (tmp_path / "a/html").mkdir(parents=True) is None else []
    assert [x["ten"] for x in ds] == [f"nguoi_dang_{i}.png" for i in (1, 2, 3, 4)] and ds[0]["mo"] and not ds[1]["mo"] and len(nc.ve) == 5
    with Image.open(tmp_path / "a/html" / ds[0]["ten"]) as a, Image.open(tmp_path / "a/html" / ds[0]["mo"]) as b:
        assert a.size == b.size and np.abs(np.asarray(a).astype(int) - np.asarray(b)).max() > 50
    dang.dat(nc, tmp_path / "a" / "html")
    assert len(nc.ve) == 5  # làm một lần


def test_dang_khong_giong_thi_ve_lai_roi_bo(qwen_edit):
    nc = qwen_edit
    xau = {"thay": "", "cung_nguoi": False, "dung_dang": True, "loi": "different nose"}
    nc.giong = [xau, xau, xau]
    ds = dang.tao_dang(nc, nc.goc / "anh/nam.png")
    assert [x["ten"] for x in ds] == ["d1", "d2", "d3"] and "different nose" in nc.ve[1]


def test_khong_dang_nao_giong_thi_dung_anh_goc(qwen_edit, tmp_path):
    nc = qwen_edit
    nc.giong = [{"thay": "", "cung_nguoi": False, "dung_dang": True, "loi": "x"}] * 12
    (tmp_path / "a/html").mkdir(parents=True)
    assert [x["ten"] for x in dang.dat(nc, tmp_path / "a/html")] == ["nguoi_1.png"]


def test_qwen_edit_loi_thi_dung_anh_goc_va_lan_sau_thu_lai(qwen_edit, monkeypatch):
    nc = qwen_edit
    monkeypatch.setattr(wan, "_anh_qwen", lambda *a: (_ for _ in ()).throw(RuntimeError("hết bộ nhớ")))
    assert dang.tao_dang(nc, nc.goc / "anh/nam.png") == [] and not (nc.goc / "dang/dang.json").exists()


def test_ghep_mieng_lech_thi_bo():
    a = Image.effect_noise((400, 400), 60).convert("RGB")
    lech = Image.new("RGB", a.size)
    lech.paste(a, (6, 0))
    assert dang.ghep_mieng(a, lech) is None and dang.ghep_mieng(a, a) is None


def test_film_js_chay_dung(nc):
    """Chạy film.js bằng node: miệng và phụ đề đổi theo giờ."""
    if not shutil.which("node"):
        pytest.skip("không có node")
    dl = {"canh": {}, "cau": [], "tong": 1, "mieng": "0120", "phude": [[0.05, 0.2, "chào bạn"]]}
    js = dung_lien.FILM_JS % (json.dumps(dl), 12) + """
const mk=ds=>({children:ds.map(k=>({dataset:{mieng:k},style:{}}))}),a=mk(['dong','vua','mo']),b=mk(['dong','mo']),p={textContent:''};
FILM.dat(0);const ra=[];for(const t of [0,1/12,2/12,3/12]){FILM.dat(t);ra.push([a,b].map(g=>g.children.filter(x=>x.style.display!=='none').map(x=>x.dataset.mieng).join())+'|'+p.textContent)}
console.log(JSON.stringify(ra))"""
    js = "const window=globalThis;const document={querySelectorAll:s=>s==='[data-noi]'?[a,b]:[p]};" + js.replace("const mk", "var mk").replace("),a=mk", "),a=mk")
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8")
    assert json.loads(r.stdout) == ["dong,dong|", "vua,dong|chào bạn", "mo,mo|chào bạn", "dong,dong|"], r.stderr
