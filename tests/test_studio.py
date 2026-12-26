"""Studio: bảng quy tắc, chặn số tự bịa, và cả luồng web với AI giả (không cần card, model hay mạng)."""

import json
import random
import re
import subprocess
import sys
import threading
import time
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from fake_comfyui import FakeComfyUI  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from studio import cai_dat, cau_doc, cong_cu, dieu_phoi, doan, giong, ke_hoach, kiem_tra, may, server  # noqa: E402
from studio.cong_cu import code, wan  # noqa: E402
from studio.du_an import DuAn  # noqa: E402
from custom_tools.comfyui_local.workflows import model_files, wan_length  # noqa: E402 (studio đã thêm đường dẫn)

GOC_WEB = {"origin": "http://127.0.0.1:8190"}


def video(p: Path, giay: float, size="640x360", nguon="testsrc2") -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"{nguon}=size={size}:rate=24:duration={giay}",
                    "-pix_fmt", "yuv420p", str(p)], check=True)
    return p


def shot(i, f0, f1, nhan, **them):
    return {"index": i, "start": f0 / 24, "end": f1 / 24, "start_frame": f0, "end_frame": f1,
            "base": {"label": nhan, "confidence": 0.8}, "assets": {}, "features": {"camera_traj": "push_in"}, **them}


BREAKDOWN = {"source": {"width": 640, "height": 360, "fps": 24.0, "duration": 9.0},
             "speech": {"ok": True, "lines": [{"start": 0.2, "end": 1.5, "text": "xin chào"}]},
             "analysis": {"vlm": {"used": True}},
             "shots": [shot(1, 0, 48, "code_render"), shot(2, 48, 192, "live_action"),  # cảnh 2 dài 6 giây: phải nối 2 clip
                       shot(3, 192, 216, "ai_video")]}


class QwenGia:
    """Trả lời /api/chat theo khuôn được hỏi; `hong` lần đầu trả chữ không phải JSON.
    chot, chung, mach, y, loi, soat, canh, xem, chon: hàm (câu trả lời mặc định, lần thứ mấy, tin gửi đi) -> câu trả lời, để dựng tình huống."""

    LOI = "Mời bạn ghé quán thử ly trà sữa thơm béo mới pha mỗi ngày nhé, vị trà đậm mà vẫn dịu, uống hoài không ngán"

    def __init__(self, hong=0):
        self.hong, self.hoi, self.dem = hong, [], {}
        self.chot = self.chung = self.mach = self.y = self.loi = self.soat = self.canh = self.xem = self.chon = self.chia = self.nen = lambda kq, lan, x: kq
        self.tim = lambda so, x: {"thay": "chữ", "loai": "khong", "ta": ""}
        self.mau = lambda so, x: {"canh": [{"so": s, "mau": "khong", "muc": [], "thieu_mau": ""} for s in so]}
        self.can = lambda so, x: {"canh": [{"so": s, "can": "Ảnh chụp quán"} for s in so]}
        self.dien = lambda so, x: {"muc": []}
        gia = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def tra(self, x):
                b = json.dumps(x).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def do_GET(self):
                self.tra({"version": "gia"})

            def do_POST(self):
                x = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if self.path != "/api/chat":
                    return self.tra({})
                muc = x["format"]["properties"].get("canh", {}).get("items", {}).get("properties", {})
                phu = "tim" if "loai" in x["format"]["properties"] and "thay" in x["format"]["properties"] else \
                    "mau" if "thieu_mau" in muc else "can" if "can" in muc else "dien" if "muc" in x["format"]["properties"] else ""
                if phu:  # tìm cảnh cần ảnh thật, chọn mẫu dựng: đếm riêng, không lẫn với các lượt viết kịch bản
                    gia.dem[phu] = gia.dem.get(phu, 0) + 1
                    return self.tra({"message": {"content": json.dumps(getattr(gia, phu)([int(s) for s in re.findall(r'"so": (\d+)', x["messages"][1]["content"])], x))}})
                gia.hoi.append(x)
                if gia.hong:
                    gia.hong -= 1
                    return self.tra({"message": {"content": "xin lỗi"}})
                loai, kq = gia.mac_dinh(x["format"]["properties"], x["messages"][1]["content"])
                gia.dem[loai] = gia.dem.get(loai, 0) + 1
                if loai != "anh":
                    kq = getattr(gia, loai)(kq, gia.dem[loai], x)
                if "ca_bai" in x["format"]["properties"]:  # lượt viết cả bài một mạch
                    kq.setdefault("ca_bai", "cả bài")
                self.tra({"message": {"content": json.dumps(kq)}})

        self.sv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.sv.server_address[1]}"

    def mac_dinh(self, truong, cau):
        so = [int(s) for s in re.findall(r'"so": (\d+)', cau)]
        if "chu_the" in truong:
            return "chot", {"the_loai": "Quảng cáo", "chu_the": "trà sữa", "nguoi_xem": "người trẻ", "giong_van": "gần gũi", "ket": "ghé quán",
                            "phai_co": [], "khong_co": ["ấm siêu tốc"], "thong_tin": []}
        if "net_ve" in truong:
            return "nen", {"nguoi_ten": "cô gái áo trắng", "nguoi_ta": "a young Vietnamese woman, white shirt", "boi_canh_ten": "quán cà phê", "boi_canh_ta": "a small Hanoi cafe",
                           "san_pham_ten": "", "san_pham_ta": "", "net_ve": "realistic photo, warm light"}
        if "ten_vat" in truong:
            return "chung", {"ten": "Trà sữa Mây", "nhan_vat": "a young Vietnamese woman, white shirt", "boi_canh": "Hanoi cafe",
                             "san_pham": "milk tea in a clear plastic cup", "ten_vat": "milk tea", "phong_cach": "warm light",
                             "cach_dung": "one hand holds the cup, lips on the straw", "do_kem": ["straw"], "dung_sai": "pouring it on the face"}
        if "phai_co_o_dot" in truong:
            so = [int(s) for s in re.findall(r'"dot_so": (\d+)', cau)]
            return "mach", {"dot": [{"dot_so": s, "noi_dung": f"nội dung đợt {s}"} for s in so], "phai_co_o_dot": []}
        if "phai_co_o_canh" in truong:
            return "y", {"canh": [{"so": s, "vai": "mở đầu", "y": "trà sữa ngon", "neu_van_de": False, "co_san_pham": True, "dang_dung": False}
                                  for s in so], "phai_co_o_canh": []}
        if "tot_nhat" in truong:
            return "chon", {"so_sanh": "hình 1 đẹp", "tot_nhat": 1}
        if "dung_vat" in truong:
            return "xem", {"thay": "a cup", "tay_cam": "", "dung_cach": True, "vat_chinh": "milk tea", "dung_vat": True, "giong_mau": True, "chu_doc_duoc": "", "tay_chan_sai": False,
                           "dung_canh": True, "ly_do": ""}
        if set(truong) == {"anh", "chuyen_dong"}:
            return "anh", {"anh": "a cup of milk tea on a table", "chuyen_dong": "steam rises"}
        if set(truong) == {"ta"}:
            return "anh", {"ta": "milk tea in a tall blue cup"}
        if "loai" in truong:
            return "anh", {"loai": "san_pham", "ta": "a red toothbrush"}
        if "bai" in truong:  # chia ý cả bài: mỗi câu một ý không trùng chữ
            return "chia", {"bai": [{"so": s, "y": " ".join(random.Random(s).choices(self.LOI.split(), k=2)) + f" {chr(96 + s)}a {chr(96 + s)}b {chr(96 + s)}c {chr(96 + s)}d", "nhip": "vua"} for s in so]}
        if "cau_sai" in truong:
            return "soat", {"cau_sai": []}
        if "cau" in truong:  # lời vừa đủ theo giới hạn của từng câu
            den, w = [int(x) for x in re.findall(r'"loi_den": (\d+)', cau)], self.LOI.replace(",", "").split()
            return "loi", {"cau": [{"so": s, "loi": " ".join(random.Random(zlib.crc32(cau.encode()) + s).sample(w, min(n, len(w))))} for s, n in zip(so, den)]}
        return "canh", {"canh": [{"so": s, "ten": f"Ly trà {s}", "anh": f"scene {s}, she holds a milk tea",
                                  "chuyen_dong": "she smiles", "co_nguoi": True, "mau": "tieu_de", "tieu_de": "Trà sữa", "dong": ["Giảm giá"]}
                                 for s in so]}

    def __enter__(self):
        threading.Thread(target=self.sv.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *a):
        self.sv.shutdown()
        self.sv.server_close()


@pytest.fixture()
def moi_truong(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_OUT", str(tmp_path / "kho"))
    rea = tmp_path / "rea.py"
    rea.write_text("import sys,pathlib,json\np=pathlib.Path(sys.argv[sys.argv.index('-o')+1]);p.mkdir(parents=True,exist_ok=True)\n"
                   f"(p/'breakdown.json').write_text({json.dumps(json.dumps(BREAKDOWN))},encoding='utf-8')\n", encoding="utf-8")
    monkeypatch.setattr(dieu_phoi, "lenh_rea", lambda: [sys.executable, rea])
    monkeypatch.setattr(giong, "toc_do", lambda *a: None)  # máy có VieNeu thật thì test cũng không đọc thật
    monkeypatch.setattr(may, "co_hyperframes", lambda: True)
    monkeypatch.setattr(code, "lam", lambda c, nc: nc.chuan_hoa([video(nc.thu_muc(c) / "render.mp4", c["giay"] + 0.2)], c))
    monkeypatch.setattr(code, "chuan_bi_hinh", lambda ds, nc: None)  # vẽ hình cảnh chữ: xem test_canh_chu.py
    monkeypatch.setattr(server, "dp", dieu_phoi.DieuPhoi())
    clip = video(tmp_path / "wan.mp4", 5.04).read_bytes()
    with QwenGia() as q, FakeComfyUI(mp4_bytes=clip) as cf:
        monkeypatch.setenv("STUDIO_OLLAMA_URL", q.url)
        monkeypatch.setenv("COMFYUI_URL", cf.url)
        yield TestClient(server.app, base_url="http://127.0.0.1:8190", headers=GOC_WEB), q, cf, tmp_path


def cho(web, ma, giay=60):
    het = time.time() + giay
    while time.time() < het:
        d = web.get(f"/api/du-an/{ma}").json()
        if not d["dang_chay"]:
            return d
        time.sleep(0.1)
    raise AssertionError(f"quá lâu: {d['buoc']} {d['tien']}")


def den_ke_hoach(web, tmp, yeu_cau="quảng cáo trà sữa"):
    mau = video(tmp / "mau.mp4", 9)
    r = web.put("/api/du-an?ten=quảng cáo.mp4&tieng=vi", content=mau.read_bytes())
    assert r.status_code == 200, r.text
    d = cho(web, r.json()["ma"])
    assert d["trang_thai"] == "cho_yeu_cau", d["loi"]
    web.post(f"/api/du-an/{d['ma']}/ke-hoach", json={"yeu_cau": yeu_cau, "giong": "khong", "giu_phong_cach": True, "giu_chuyen_dong": True})
    d = cho(web, d["ma"])
    assert d["trang_thai"] == "ke_hoach", d["loi"]
    return d


# ------------------------------------------------------------------ quy tắc
def test_chon_cong_cu():
    qt, ds = ke_hoach.doc_quy_tac(), cong_cu.doc()
    assert ke_hoach.chon_cong_cu("live_action", "", qt, ds) == ("wan", "wan")
    assert ke_hoach.chon_cong_cu("avatar", "", qt, ds) == ("wan", "mc_noi")  # chưa có MC nói thì tạm dùng Wan
    assert ke_hoach.chon_cong_cu("live_action", "R04-precise-motion", qt, ds) == ("wan", "wan_animate")


def test_web_chi_hien_cong_cu_da_noi(moi_truong):
    ds = moi_truong[0].get("/api/may").json()["cong_cu"]
    assert {c["id"] for c in ds} == {"wan", "code", "tai_len"}


def test_quy_tac_chi_goi_cong_cu_co_khai_bao():
    qt, ds = ke_hoach.doc_quy_tac(), cong_cu.doc()
    for uu_tien in [*qt["nhan"].values(), *qt["quy_tac_rea"].values(), qt["mac_dinh"]]:
        assert set(uu_tien) <= set(ds)
    assert set(qt["nhan"]) <= set(qt["ten_nhan"])
    for cc in ds.values():
        if cc.get("code"):
            assert callable(cong_cu.nap(cc).lam)


def test_so_tu_bia_khong_len_man_hinh():
    x = dict(ten="Giá", loi="Chỉ 29.000 đồng", anh="a", chuyen_dong="b", co_nguoi=False, mau="gia", tieu_de="Giảm 50%",
             dong=["29.000đ", "Rẻ nhất"])
    c = {"co_noi": True}
    ke_hoach.dien(c, x, "trà sữa giá 29.000đ")
    assert "50" not in c["tieu_de"] and c["dong"] == ["29.000đ", "Rẻ nhất"] and "canh_bao" not in c
    ke_hoach.dien(c, x, "trà sữa")
    assert c["dong"] == ["Rẻ nhất"] and c["mau"] == "danh_sach"
    ke_hoach.dien(c, {**x, "tieu_de": "3 bước pha trà"}, "trà sữa giá 29.000đ")
    assert c["tieu_de"] == "3 bước pha trà" and "canh_bao" not in c


def test_gop_canh_vun():
    ds = ke_hoach.gop_canh([shot(1, 0, 3, "a"), shot(2, 3, 48, "b"), shot(3, 48, 51, "c"), shot(4, 51, 99, "d")], 24)
    assert [(k, s["index"]) for _, _, k, s in ds] == [(51, 2), (48, 4)]  # vụn ở đầu vào cảnh sau, ở giữa vào cảnh trước
    assert ds[0][0] == 0 and sum(k for _, _, k, _ in ds) == 99
    assert len(ke_hoach.gop_canh([shot(1, 0, 3, "a")], 24)) == 1


def test_bang_chu_dung_yen_thi_lam_bang_code(monkeypatch):
    monkeypatch.setattr(may, "co_hyperframes", lambda: True)
    chu = {"vlm": {"overlay_text": ["CÔNG SUẤT", "1500W", "Đun nhanh"]}}
    b = {**BREAKDOWN, "shots": [shot(1, 0, 48, "static_hold", **chu), shot(2, 48, 96, "live_action", **chu), shot(3, 96, 144, "static_hold")]}
    assert [c["cong_cu"] for c in ke_hoach.doc_phan_tich(b)["canh"]] == ["code", "wan", "wan"]


def _da(**them):
    c = {"so": 1, "giay": 5.0, "loi": "", "cong_cu": "wan", "co_san_pham": True, "loi_mau": "bảo hành 12 tháng lỗi 1 đổi 1 luôn", "chu_mau": ["ĐẾ XOAY 360°"]}
    return {"canh": [c], "giong": "Trúc Ly", "chot": {"khong_co": ["đế xoay"]}, "chung": {"ten_vat": "toothbrush"}, **them}


def _kiem(c, x, da, biet):
    """Lỗi của lời cộng lỗi của hình, khi mỗi cảnh một câu."""
    c = next(k for k in da["canh"] if k["so"] == c["so"])
    cu, c["loi"] = c.get("loi", ""), x["loi"]
    try:
        return ke_hoach.loi_loi(cau_doc.tai(da, c["so"]), x["loi"], da, biet) + ke_hoach.loi_canh(c, x, da, biet)
    finally:
        c["loi"] = cu


@pytest.mark.parametrize("doi, loi", [
    ({}, ""),
    ({"loi": "Chải răng"}, "ngắn quá"),
    ({"loi": "Bàn chải lông mềm chải sạch từng kẽ răng mà êm"}, "ngắn quá"),  # 11 tiếng cho 5 giây: im mất nửa cảnh
    ({"loi": "răng " * 40}, "dài quá"),
    ({"loi": "Bàn chải lông mềm giảm 50% cho cả nhà mình dùng thử ngay"}, "có số"),
    ({"loi": "Bàn chải lông mềm được bảo hành 12 tháng cho cả nhà"}, "chép câu"),
    ({"tieu_de": "Đế xoay tiện lợi"}, "không được có"),
    ({"anh": "a woman holds a soap dispenser"}, "toothbrush"),
    ({"anh": 'a toothbrush with "mua ngay" above'}, "chữ viết"),
    ({"anh": "cô gái cầm toothbrush"}, "tiếng Anh"),
])
def test_kiem_kich_ban(doi, loi):
    """Các lỗi của video bàn chải đánh răng làm từ mẫu ấm siêu tốc."""
    x = {"ten": "Mở đầu", "loi": "Bàn chải lông mềm chải sạch từng kẽ răng mà vẫn êm nướu cho cả nhà mình", "anh": "a woman holds a toothbrush",
         "chuyen_dong": "", "tieu_de": "Lông siêu mềm", "dong": [], **doi}
    ra = _kiem(_da()["canh"][0], x, _da(), "quảng cáo bàn chải đánh răng")
    assert (not ra) if not loi else any(loi in r for r in ra), ra


def _kem(**doi):
    da = _da(chung={"ten_vat": "toothpaste tube", "do_kem": ["toothbrush"]})
    da["canh"][0].update(dang_dung=True)
    x = {"ten": "Dùng", "loi": "Lấy một chút kem lên bàn chải rồi chải thật nhẹ nhàng khắp hai hàm răng", "anh": "a woman brushes her teeth with a toothbrush, "
         "a toothpaste tube in her other hand", "chuyen_dong": "she brushes gently", "tieu_de": "", "dong": [], **doi}
    return _kiem(da["canh"][0], x, da, "quảng cáo kem đánh răng")


def test_canh_dung_san_pham_phai_du_do_kem():
    """Video kem đánh răng: máy đưa cả tuýp kem lên miệng vì không ai bắt phải có bàn chải."""
    assert not _kem()
    assert any("toothbrush" in r for r in _kem(anh="a woman puts a toothpaste tube to her mouth"))
    assert any("không nhìn thấy" in r for r in _kem(chuyen_dong="bad breath comes out of her mouth"))


# ------------------------------------------------------------------ mẫu cảnh chữ
def test_mau_canh_du_cho_dien_va_thoat_html():
    da = {"rong": 1080, "cao": 1920, "fps": "30", "giu_phong_cach": True}
    for mau in ke_hoach.MAU:
        t = code.dung_html({"khung": 90, "mau": mau, "ten": "x", "tieu_de": "<script>{{GIAY}}", "dong": ["A: 10%", "B: 5%"],
                            "mau_sac": ["#ffffff"]}, da, None)
        assert "<script>{{" not in t and "&lt;script&gt;{{GIAY}}" in t
        assert not re.search(r"\{\{(?!GIAY\}\}<)", t.replace("&lt;script&gt;{{GIAY}}", ""))


def test_bang_chu_co_anh_san_pham():
    da = {"rong": 1080, "cao": 1920, "fps": "30", "giu_phong_cach": True, "chot": {"ket": "mua ngay"}, "canh": [{"so": 1}, {"so": 2}]}
    c = {"so": 1, "khung": 90, "mau": "danh_sach", "tieu_de": "Công dụng", "dong": ["Sạch", "Mua ngay"], "mau_sac": []}
    anh = '<div class="sp"><img src="san_pham.png"'
    lop = lambda t: re.search(r'id="nd" class="([^"]*)"', t)[1].split()
    dau = code.dung_html(c, da, None, "san_pham.png")
    assert anh in dau and lop(dau) == ["doc", "co-anh"]  # bảng ở giữa video: không có nút
    ket = code.dung_html({**c, "so": 2}, da, None, "san_pham.png")
    assert anh in ket and "nut" in lop(ket)
    assert "nut" not in lop(code.dung_html({**c, "so": 2}, {**da, "chot": {"ket": ""}}, None, "san_pham.png"))
    for t in (code.dung_html(c, da, None), code.dung_html({**c, "mau": "so_lieu", "dong": ["A: 5", "B: 9"]}, da, None, "san_pham.png")):
        assert 'class="sp"' not in t and lop(t) == ["doc"]  # không có sản phẩm, hoặc biểu đồ: giữ bảng cũ


def test_chon_anh_san_pham_cho_bang_chu(moi_truong):
    from PIL import Image

    web, _, _, tmp = moi_truong
    d = server.dp.lay(den_ke_hoach(web, tmp)["ma"])
    c, cuoi = d.da["canh"][0], d.da["canh"][-1]
    assert code.anh_san_pham(c, d) is None  # chưa có ảnh nào
    Image.new("RGB", (8, 8)).save(d.goc / "san_pham.png")
    assert code.anh_san_pham(c, d).name == "san_pham.png"
    assert code.anh_san_pham({**c, "neu_van_de": True}, d) is None and code.anh_san_pham({**c, "co_san_pham": False}, d) is None
    assert code.anh_san_pham({**cuoi, "co_san_pham": False}, d)  # cảnh kết luôn có
    d.da["chung"]["ten_vat"] = ""
    assert code.anh_san_pham(c, d) is None  # video kiến thức


def test_mau_chu_luon_doc_duoc():
    for nen in ("#ffffff", "#000000", "#808080", "#ffb703", "#c23b2b"):
        m = code.chon_mau([nen, "#7f7f7f"])
        assert code.tuong_phan(m["chu"], nen) >= 4.5 and code.tuong_phan(m["tren_nhan"], m["nhan"]) >= 4.5


def test_ti_le():
    assert wan.ti_le(1080, 1920) == "9:16" and wan.ti_le(1080, 1350) == "3:4" and wan.ti_le(1920, 1080) == "16:9"


# ------------------------------------------------------------------ Wan 14B
def ds_file(thieu=""):
    m = model_files()
    return {n: {n: {"input": {"required": {"ten": ["COMBO", {"options": [m[k] for k in ks if k != thieu]}]}}}} for n, ks in {
        "UNETLoader": ("wan5b_unet", "wan14b_high", "wan14b_low"), "LoraLoaderModelOnly": ("wan14b_lora_high", "wan14b_lora_low"),
        "VAELoader": ("wan21_vae",)}.items()}


def test_co_14b(monkeypatch):
    with FakeComfyUI() as cf:
        monkeypatch.setenv("COMFYUI_URL", cf.url)
        assert not wan.co_14b()
        cf.nut = ds_file()
        assert wan.co_14b()
        for thieu in ("wan14b_high", "wan14b_low", "wan14b_lora_high", "wan14b_lora_low", "wan21_vae"):
            cf.nut = ds_file(thieu)  # tải dở thì chưa dùng
            assert not wan.co_14b()
    assert not wan.co_14b()  # ComfyUI tắt


@pytest.mark.parametrize("co, chon, lon", [(True, "14b", True), (True, "5b", False), (False, "14b", False)])
def test_ca_luong_chon_wan(moi_truong, co, chon, lon):
    web, _, cf, tmp = moi_truong
    cf.nut = ds_file() if co else {}
    web.patch("/api/cai-dat", json={"wan": chon})
    ma = den_ke_hoach(web, tmp)["ma"]
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong", d["loi"]
    clip = [w for w in map(json.dumps, cf.prompts.values()) if "SaveVideo" in w]
    assert len(clip) == 3 and all((model_files()["wan14b_high"] in w) == lon for w in clip)
    assert f"Wan {'14B' if lon else '5B'}" in DuAn(ma).nhat_ky.read_text(encoding="utf-8")


@pytest.mark.parametrize("lon", [True, False])
def test_clip_wan_du_khung(tmp_path, monkeypatch, lon):
    """Wan làm tròn xuống bội số 4 khung: cảnh dài ghép nhiều đoạn không được hụt."""
    from PIL import Image

    monkeypatch.setenv("STUDIO_OUT", str(tmp_path))
    monkeypatch.setattr(wan, "co_14b", lambda: lon)
    d = DuAn.moi("mau", "vi")
    d.luu(rong=270, cao=480, fps="30", canh=[])
    f, nhieu, co = (16, 81, "240x416") if lon else (24, 121, "176x320")

    def goi(tool, nc, output_path, duration, **k):
        assert tool.fps == f
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=size={co}:rate={f}", "-frames:v",
                        str(wan_length(duration, f, nhieu)), "-pix_fmt", "yuv420p", output_path], check=True)

    monkeypatch.setattr(wan, "_goi", goi)
    for so, giay in enumerate((1.2, 3.1, 4.9, 5.0, 6.3, 8.7, 10.1, 13.6), 1):
        c = dict(so=so, giay=giay, khung=round(giay * 30), anh="a", chuyen_dong="b", may_quay="")
        Image.new("RGB", (8, 8)).save(d.thu_muc(c) / "anh.png")
        wan.lam(c, d)
        t = may.thong_tin(d.clip(c))
        assert abs(t["dai"] - giay) < 0.03 and (t["rong"], t["cao"]) == (270, 480), (giay, t)


# ------------------------------------------------------------------ kiểm tra clip
def test_kiem_tra_clip(tmp_path):
    assert kiem_tra.loi_clip(video(tmp_path / "a.mp4", 2), 2, 640, 360) == ""
    assert "dài" in kiem_tra.loi_clip(tmp_path / "a.mp4", 3, 640, 360)
    assert "khung" in kiem_tra.loi_clip(tmp_path / "a.mp4", 2, 360, 640)
    assert "đen" in kiem_tra.loi_clip(video(tmp_path / "b.mp4", 2, nguon="color"), 2, 640, 360)


# ------------------------------------------------------------------ cả luồng
def test_ca_luong(moi_truong):
    web, q, cf, tmp = moi_truong
    d = den_ke_hoach(web, tmp)
    assert [c["cong_cu"] for c in d["canh"]] == ["code", "wan", "wan"]
    assert all(c["loi"] and not c.get("canh_bao") for c in d["canh"])  # cảnh gốc không ai nói vẫn có lời
    assert d["chot"]["chu_the"] == "trà sữa" and d["chung"]["ten_vat"] == "milk tea"
    assert q.hoi[0]["think"] is False and q.hoi[0]["options"]["num_ctx"] >= 8192
    ma = d["ma"]
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong", d["loi"]
    assert all(c["xong"] for c in d["canh"])
    x = DuAn(ma).goc / "xuat"
    assert abs(may.thong_tin(x / "video.mp4")["dai"] - 9) < 0.1
    assert sorted(p.name for p in (x / "capcut").iterdir()) == ["01.mp4", "02.mp4", "03.mp4"]
    wf = [json.dumps(p) for p in cf.prompts.values()]
    assert sum("SaveVideo" in w for w in wf) == 3  # cảnh 6 giây hai clip, cảnh 1 giây một clip
    assert sum("SaveImage" in w for w in wf) == 8  # nhân vật, sản phẩm và hai cảnh, mỗi cảnh ba ảnh
    assert q.dem["xem"] == 10 and q.dem["chon"] == 2 and all(x["messages"][1]["images"] for x in q.hoi if "dung_vat" in x["format"]["properties"])
    # làm lại một cảnh: chỉ cảnh đó chạy lại
    web.post(f"/api/du-an/{ma}/lam-lai", json={"so": [3]})
    assert cho(web, ma)["trang_thai"] == "xong"
    assert len(cf.prompts) - len(wf) == 4  # ba ảnh, một clip; ảnh chuẩn đã đạt thì không vẽ lại
    assert web.get(f"/api/du-an/{ma}/tep/xuat/video.mp4").status_code == 200


def test_clip_cua_nguoi_dung(moi_truong):
    web, _, cf, tmp = moi_truong
    d = den_ke_hoach(web, tmp)
    ma = d["ma"]
    for so in (2, 3):
        web.patch(f"/api/du-an/{ma}/canh/{so}", json={"cong_cu": "tai_len"})
    web.post(f"/api/du-an/{ma}/tao")
    assert "chưa có clip" in cho(web, ma)["loi"]
    ngan = video(tmp / "ngan.mp4", 1.5, "320x240").read_bytes()
    for so in (2, 3):
        r = web.put(f"/api/du-an/{ma}/canh/{so}/clip?ten=a.mp4", content=ngan)
        assert r.status_code == 200, r.text
    assert r.json()["canh"][1]["ngan"] and not r.json()["canh"][2]["ngan"]
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong", d["loi"]
    assert not cf.prompts


def test_qwen_tra_sai_thi_hoi_lai(moi_truong):
    web, q, _, tmp = moi_truong
    q.hong = 2
    den_ke_hoach(web, tmp)
    assert len(q.hoi) == 8  # hai lần hỏng, rồi sáu lượt hỏi


def test_clip_hong_thi_bao_va_giu_canh_khac(moi_truong):
    web, _, cf, tmp = moi_truong
    d = den_ke_hoach(web, tmp)
    tot, cf.mp4 = cf.mp4, video(tmp / "den.mp4", 5.04, nguon="color").read_bytes()  # clip đen
    web.post(f"/api/du-an/{d['ma']}/tao")
    d = cho(web, d["ma"], 90)
    assert d["trang_thai"] == "loi" and "2, 3" in d["loi"]
    assert [c["xong"] for c in d["canh"]] == [True, False, False]
    cf.mp4 = tot
    web.post(f"/api/du-an/{d['ma']}/tiep")
    assert cho(web, d["ma"])["trang_thai"] == "xong"


def test_dung_roi_tiep(moi_truong, monkeypatch):
    web, _, cf, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    cham = threading.Event()
    goc = code.lam
    monkeypatch.setattr(code, "lam", lambda c, nc: (cham.wait(20), goc(c, nc)))
    web.post(f"/api/du-an/{ma}/tao")
    assert web.patch(f"/api/du-an/{ma}/canh/1", json={"loi": "x"}).status_code == 409  # đang chạy thì không cho sửa
    web.post(f"/api/du-an/{ma}/dung")
    cham.set()
    assert cho(web, ma)["trang_thai"] == "dung"
    web.post(f"/api/du-an/{ma}/tiep")
    assert cho(web, ma)["trang_thai"] == "xong"


def test_chua_bat_comfyui(moi_truong, monkeypatch):
    web, _, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    monkeypatch.setenv("COMFYUI_URL", "http://127.0.0.1:9")
    web.post(f"/api/du-an/{ma}/tao")
    assert "ComfyUI" in cho(web, ma)["loi"]


def test_giong_va_phu_de(moi_truong):
    web, _, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    d = server.dp.lay(ma)
    d.luu(giong="Trúc Ly")
    loi = d.da["canh"][0]["loi"]
    cau_doc.dat(d.da, 2, "")
    d.luu()
    tm = d.goc / "giong"
    tm.mkdir()
    ten = dieu_phoi.make_voice.clip_name(1, loi, "vieneu:" + dieu_phoi.make_voice.VIENEU_VOICES["nu"], "", ".wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=duration=1", str(tm / ten)], check=True)
    web.post(f"/api/du-an/{ma}/tao")
    kq = cho(web, ma)
    assert kq["trang_thai"] == "xong", kq["loi"]
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(d.goc / "xuat/video.mp4")],
                       capture_output=True, text=True).stdout.split()
    assert r == ["video", "audio"]
    assert "00:00:00,150 --> 00:00:01," in (d.goc / "xuat/capcut/phu_de.srt").read_text(encoding="utf-8-sig")


# ------------------------------------------------------------------ đối chiếu với yêu cầu
def test_viet_lai_dung_canh_loi(moi_truong):
    web, q, _, tmp = moi_truong

    def loi(kq, lan, x):
        if lan == 1:
            kq["cau"][1]["loi"] = "Giảm 50% ngay"
        return kq

    q.loi = loi
    d = den_ke_hoach(web, tmp)
    assert q.dem["loi"] == 2 and q.dem["canh"] == 1 and not any(c.get("canh_bao") for c in d["canh"])
    hoi = [x["messages"][1]["content"] for x in q.hoi if "cau" in x["format"]["properties"]]
    assert re.findall(r'"so": (\d+)', hoi[-1]) == ["1"] and "Giảm 50% ngay" in hoi[-1] and "có số người dùng không cho" in hoi[-1]
    assert "xin chào" in q.hoi[0]["messages"][1]["content"] and not any("xin chào" in x["messages"][1]["content"] for x in q.hoi[3:])  # người viết không thấy lời của video mẫu


def test_viet_mai_khong_dat_thi_bao(moi_truong):
    web, q, _, tmp = moi_truong
    q.loi = lambda kq, lan, x: {"cau": [{**c, "loi": "Giảm 50% ngay"} for c in kq["cau"]]}
    d = den_ke_hoach(web, tmp)
    assert [c["cau"]["canh"] for c in d["canh"]] == [[1], [2, 3], [2, 3]]
    assert q.dem["loi"] == 1 + 2 * ke_hoach.SUA_LAI and all("số" in d["canh"][i]["canh_bao"] for i in (0, 1))  # mỗi câu 5 lần


def test_sua_tung_canh_dat_thi_dung(moi_truong):
    web, q, _, tmp = moi_truong
    rieng = lambda c: {**c, "loi": " ".join("t" + chr(97 + i) for i in range(len(c["loi"].split())))}  # không trùng chữ với câu khác
    q.loi = lambda kq, lan, x: {"cau": [rieng(c) for c in kq["cau"]]} if lan == 5 else {"cau": [{**c, "loi": "Giảm 50% ngay"} if c["so"] == 2 or lan > 1 else c for c in kq["cau"]]}
    d = den_ke_hoach(web, tmp)
    assert q.dem["loi"] == 5 and not any(c.get("canh_bao") for c in d["canh"])
    assert all(re.findall(r'"so": (\d+)', x["messages"][1]["content"]) == ["1"] and "ban_cu" in x["messages"][1]["content"] for x in [h for h in q.hoi if "cau" in h["format"]["properties"]][-4:])


def test_giu_ban_tot_nhat(monkeypatch):
    da = _da(chung={"ten_vat": ""}, chot={}, yeu_cau="")
    k, x = cau_doc.cua(da)[0], lambda n: "răng " * n
    tra = iter([x(10), x(3), may.QwenHong("hỏng"), x(1)])

    def viet(*a):
        n = next(tra)
        if isinstance(n, Exception):
            raise n
        return {1: n}

    monkeypatch.setattr(ke_hoach, "viet_loi", viet)
    monkeypatch.setattr(ke_hoach, "viet_them", lambda *a: "sai " * 99)  # viết thêm mà quá dài thì không lấy
    ra, loi = ke_hoach.sua_loi(da, k, x(5), "", "", None, 4, lambda lan: None)
    assert ke_hoach.so_tieng(ra) == 10 and "thêm 7 tiếng" in loi[0]


@pytest.mark.parametrize("chu, la", [("Level 1", False), ("Cấp độ 7", False), ("Level 8", True), ("giá 50k", True), ("Level 3 giảm 5%", True)])
def test_dem_muc_theo_yeu_cau(chu, la):
    assert ke_hoach.so_la(chu, "7 level pha cà phê, giá 29k") is la
    assert ke_hoach.so_la("Level 1", "pha cà phê")


def test_ten_phai_co_noi_dung(moi_truong):
    web, q, _, tmp = moi_truong
    q.canh = lambda kq, lan, x: {"canh": [{**c, "ten": "Mở Đầu", "tieu_de": "Chi Tiết" if lan == 1 else "Trà Sữa ngon"} for c in kq["canh"]]}
    d = den_ke_hoach(web, tmp)
    assert q.dem["canh"] == 2 and "chung chung" in q.hoi[-1]["messages"][1]["content"]  # chỉ bảng chữ mới phải viết lại chữ lớn
    assert d["canh"][0]["ten"] == "Trà sữa ngon" and [c["vai"] for c in d["canh"]] == ["trà sữa ngon"] * 3


def test_dan_y_phai_du_thu_nguoi_dung_doi(moi_truong):
    web, q, _, tmp = moi_truong
    q.chot = lambda kq, lan, x: {**kq, "phai_co": ["cảnh quán đông khách"], "khong_co": ["trà sữa", "ấm siêu tốc"], "thong_tin": ["giá 99k"]}
    q.y = lambda kq, lan, x: {**kq, "phai_co_o_canh": [0] if lan == 1 else [2]}
    d = den_ke_hoach(web, tmp)
    assert q.dem["y"] == 2 and d["chot"]["phai_co"] == ["cảnh quán đông khách"]
    assert d["chot"]["khong_co"] == ["ấm siêu tốc"] and d["chot"]["thong_tin"] == []  # không cấm chính chủ thể, không nhận số bịa


def test_giu_loai_canh_nhu_video_mau(moi_truong):
    """Kem đánh răng làm từ ấm siêu tốc: bảng chữ thành cảnh người, cảnh người thành bảng chữ."""
    web, q, _, tmp = moi_truong
    ma = (d := den_ke_hoach(web, tmp))["ma"]
    hoi = next(x for x in q.hoi if "phai_co_o_canh" in x["format"]["properties"])
    assert "cach" not in hoi["format"]["properties"]["canh"]["items"]["properties"]  # Qwen không còn chỗ để đổi
    assert re.findall(r'"loai_canh": "(\w+)"', hoi["messages"][1]["content"]) == ["chu", "quay", "quay"]
    server.dp.lay(ma).da["canh"][1]["cong_cu"] = "code"  # kế hoạch cũ bị Qwen đổi loại: lập lại thì về đúng mẫu
    web.patch(f"/api/du-an/{ma}/canh/1", json={"cong_cu": "wan"})  # người dùng tự chọn thì lần sau giữ
    web.patch(f"/api/du-an/{ma}/canh/3", json={"cong_cu": "code"})
    web.post(f"/api/du-an/{ma}/ke-hoach", json={"yeu_cau": "trà sữa", "giong": "khong", "giu_phong_cach": True, "giu_chuyen_dong": True})
    assert [c["cong_cu"] for c in cho(web, ma)["canh"]] == ["wan", "wan", "code"]


def test_doi_toan_chu_thi_theo_nguoi_dung(moi_truong):
    web, _, _, tmp = moi_truong
    d = den_ke_hoach(web, tmp, "làm video toàn chữ và đồ họa, 5 mẹo tiết kiệm điện")
    assert [c["cong_cu"] for c in d["canh"]] == ["code"] * 3


def test_canh_neu_van_de_chua_co_san_pham(moi_truong):
    web, q, _, tmp = moi_truong
    q.y = lambda kq, lan, x: {**kq, "canh": [{**c, "neu_van_de": c["so"] == 2, "dang_dung": c["so"] == 2} for c in kq["canh"]]}
    q.canh = lambda kq, lan, x: kq if lan == 1 else {"canh": [{**c, "anh": "a tired woman at her desk"} for c in kq["canh"]]}
    c = den_ke_hoach(web, tmp)["canh"][1]
    assert c["neu_van_de"] and not c["co_san_pham"] and not c["dang_dung"]
    assert q.dem["canh"] == 2 and c["anh"] == "a tired woman at her desk" and not c.get("canh_bao")
    assert "chưa được có milk tea" in q.hoi[-1]["messages"][1]["content"]


def test_khong_quay_nguoi_qua_guong():
    x = {"ten": "a", "loi": "Bàn chải lông mềm chải sạch từng kẽ răng mà vẫn êm nướu cho cả nhà mình", "anh": "a woman with a toothbrush in front of a mirror",
         "chuyen_dong": "", "tieu_de": "", "dong": [], "co_nguoi": True}
    loi = lambda yc, **k: _kiem(_da()["canh"][0], {**x, **k}, _da(yeu_cau=yc), yc)
    assert any("gương" in l for l in loi("bàn chải"))
    assert any("gương" in l for l in loi("cô gái gương mặt tươi"))  # gương mặt không phải cái gương
    assert not loi("cô gái soi gương") and not loi("bàn chải", co_nguoi=False)


def test_video_khong_co_san_pham(moi_truong):
    """Video kiến thức: không có vật chính thì mấy luật về sản phẩm không được cản."""
    web, q, cf, tmp = moi_truong
    q.chung = lambda kq, lan, x: {**kq, "san_pham": "", "ten_vat": "", "cach_dung": "", "do_kem": [], "dung_sai": ""}
    q.y = lambda kq, lan, x: {**kq, "canh": [{**c, "neu_van_de": True} for c in kq["canh"]]}
    d = den_ke_hoach(web, tmp, "7 level chủ quán cà phê")
    assert q.dem["y"] == 1 and not any(c["neu_van_de"] or c["co_san_pham"] or c.get("canh_bao") for c in d["canh"])
    web.post(f"/api/du-an/{d['ma']}/tao")
    d = cho(web, d["ma"])
    assert d["trang_thai"] == "xong", d["loi"]
    assert sum("SaveImage" in json.dumps(w) for w in cf.prompts.values()) == 7  # nhân vật và hai cảnh, mỗi cảnh ba ảnh


def dai(so_canh=52, **them):
    """Video mẫu dài, cảnh nào cũng tả dài như thật."""
    b = {**BREAKDOWN, "source": {**BREAKDOWN["source"], "duration": so_canh * 3.0}, "speech": {"ok": True, "lines": [
        {"start": i * 3 + 0.5, "end": i * 3 + 2.5, "text": f"lời gốc số {i} " * 20} for i in range(so_canh)]}, **them}
    b["shots"] = [shot(i + 1, i * 72, (i + 1) * 72, "code_render" if i % 3 else "ai_video", vlm={
        "description": f"mô tả cảnh {i} " * 40, "overlay_text": [f"chữ gốc {i} " * 20] * 5}) for i in range(so_canh)]
    return b


def test_video_dai_chia_dot(moi_truong):
    """Video 52 cảnh: hỏi hết một lần thì Qwen hết chỗ nhớ và trả lời bị đứt."""
    _, q, _, _ = moi_truong
    chot = {"the_loai": "", "chu_the": "trà sữa", "nguoi_xem": "", "giong_van": "", "ket": "ghé quán", "phai_co": ["logo", "giá"], "khong_co": [], "thong_tin": []}
    q.chot = lambda kq, lan, x: chot
    q.mach = lambda kq, lan, x: {**kq, "phai_co_o_dot": [6, 2]}
    q.y = lambda kq, lan, x: {**kq, "phai_co_o_canh": [kq["canh"][0]["so"]] * 2}
    da = {"yeu_cau": "kể chuyện pha trà sữa", "giong": "Trúc Ly", "chung": {}, "ten": "", **ke_hoach.doc_phan_tich(dai())}
    tien = []
    ke_hoach.lap(da, tien=lambda x, n, b="Viết cảnh": tien.append((b, x, n)))
    assert len(da["canh"]) == 52 and all(c["y"] and c["loi"] for c in da["canh"])
    assert q.dem["mach"] == 1 and q.dem["y"] == 6 and [x for b, x, n in tien if b == "Lập dàn ý"] == [0, 0, 9, 17, 26, 35, 43]
    cau = [x["messages"][1]["content"] for x in q.hoi]
    assert max(map(len, cau)) < 24000  # khoảng 8000 token, còn nửa bộ nhớ để trả lời
    y = [x["messages"][1]["content"] for x in q.hoi if "phai_co_o_canh" in x["format"]["properties"]]
    assert '"phai_co": ["giá"]' in y[1] and '"phai_co": ["logo"]' in y[5] and '"phai_co": []' in y[0]
    assert ["Cảnh cuối: ghé quán" in c for c in y] == [False] * 5 + [True]  # chỉ đợt cuối mới kêu gọi
    assert "9. trà sữa ngon" in y[1] and "Các cảnh ngay trước" not in y[0]


def test_video_ngan_van_hoi_mot_lan(moi_truong):
    web, q, _, tmp = moi_truong
    den_ke_hoach(web, tmp)
    assert "mach" not in q.dem and q.dem["y"] == 1
    assert [len(x) for x in ke_hoach.chia_dot([{}] * 11)] == [6, 5] and len(ke_hoach.chia_dot([{}])) == 1


def test_loi_giua_chung_thi_viet_tiep_tu_dot_do(moi_truong, monkeypatch):
    web, q, _, tmp = moi_truong
    monkeypatch.setenv("STUDIO_QWEN_VIET", may.model_qwen())  # có model viết riêng thì 8B viết thay, xem test_model_viet_hong
    d = den_ke_hoach(web, tmp)
    q.dem.clear()
    q.canh = lambda kq, lan, x: {} if lan <= 3 else kq  # viết cảnh hỏng cả ba lần
    web.post(f"/api/du-an/{d['ma']}/ke-hoach", json={"yeu_cau": "quảng cáo trà sữa mới", "giong": "khong", "giu_phong_cach": True, "giu_chuyen_dong": True})
    d = cho(web, d["ma"])
    assert d["trang_thai"] == "loi" and "Tiếp tục" in d["loi"] and q.dem["y"] == 1
    web.post(f"/api/du-an/{d['ma']}/tiep")
    d = cho(web, d["ma"])
    assert d["trang_thai"] == "ke_hoach", d["loi"]
    assert (q.dem["chot"], q.dem["chung"], q.dem["y"]) == (1, 1, 1)  # ba lượt trước không phải hỏi lại
    assert not (server.dp.lay(d["ma"]).goc / "ke_hoach_do.json").exists()


def test_tra_loi_bi_dut_thi_bao_dung(moi_truong, monkeypatch):
    class Dut:
        status_code, ok = 200, True

        def json(self):
            return {"message": {"content": '{"canh": [{"so": 1}, {"so"'}, "done_reason": "length"}

    gui = []
    monkeypatch.setattr(may.requests, "post", lambda *a, **k: gui.append(k["json"]) or Dut())
    with pytest.raises(may.LoiStudio, match="không phải do yêu cầu"):
        may.hoi_qwen("a", "b", {})
    assert "quá dài" in gui[1]["messages"][-1]["content"]


def _rea(monkeypatch, tmp, *ban):
    """rea-video giả: mỗi lần chạy trả một bản phân tích, ghi lại lệnh và biến môi trường."""
    f = tmp / "rea2.py"
    f.write_text("import sys,pathlib,json,os\np=pathlib.Path(sys.argv[sys.argv.index('-o')+1]);p.mkdir(parents=True,exist_ok=True)\n"
                 f"g=pathlib.Path(r'{tmp}')/'lan.json';n=json.loads(g.read_text()) if g.exists() else []\n"
                 "n.append([sys.argv[1:],{k:v for k,v in os.environ.items() if k.startswith('REA_VLM')}]);g.write_text(json.dumps(n))\n"
                 f"b=json.loads({json.dumps(json.dumps(ban))});(p/'breakdown.json').write_text(json.dumps(b[min(len(n),len(b))-1]),encoding='utf-8')\n", encoding="utf-8")
    monkeypatch.setattr(dieu_phoi, "lenh_rea", lambda: [sys.executable, f])
    return lambda: json.loads((tmp / "lan.json").read_text())


CHUA_XEM = {**BREAKDOWN, "analysis": {"vlm": {"used": False, "status": "failed", "errors": ["S01: timed out"]}}}


def test_qwen_khong_xem_duoc_thi_dung_lai(moi_truong, monkeypatch):
    web, _, _, tmp = moi_truong
    lan = _rea(monkeypatch, tmp, CHUA_XEM, BREAKDOWN)
    d = cho(web, web.put("/api/du-an?ten=a.mp4&tieng=vi", content=video(tmp / "mau.mp4", 9).read_bytes()).json()["ma"])
    assert d["trang_thai"] == "loi" and "không xem được cảnh nào" in d["loi"] and not d["canh"]
    assert "timed out" in server.dp.lay(d["ma"]).nhat_ky.read_text(encoding="utf-8")
    web.post(f"/api/du-an/{d['ma']}/tiep")
    assert cho(web, d["ma"])["trang_thai"] == "cho_yeu_cau"
    lenh, bien = lan()[0]
    assert lenh[lenh.index("--workers") + 1] == "1" and int(bien["REA_VLM_OLLAMA_CTX"]) >= 16000 and float(bien["REA_VLM_TIMEOUT"]) > 180


def test_du_an_cu_chua_xem_hinh_thi_tu_phan_tich_lai(moi_truong, monkeypatch):
    web, _, _, tmp = moi_truong
    d = den_ke_hoach(web, tmp)
    (server.dp.lay(d["ma"]).goc / "phan_tich" / "breakdown.json").write_text(json.dumps(CHUA_XEM), encoding="utf-8")
    lan = _rea(monkeypatch, tmp, BREAKDOWN)
    web.post(f"/api/du-an/{d['ma']}/ke-hoach", json={"yeu_cau": "trà sữa", "giong": "khong", "giu_phong_cach": True, "giu_chuyen_dong": True})
    assert cho(web, d["ma"])["trang_thai"] == "ke_hoach" and len(lan()) == 1


def test_canh_bi_sot_thi_noi_ro(moi_truong, monkeypatch):
    web, _, _, tmp = moi_truong
    b = dai(3, analysis={"vlm": {"used": True, "status": "partial"}})
    del b["shots"][1]["vlm"]
    _rea(monkeypatch, tmp, b)
    d = cho(web, web.put("/api/du-an?ten=a.mp4&tieng=vi", content=video(tmp / "mau.mp4", 9).read_bytes()).json()["ma"])
    assert d["trang_thai"] == "cho_yeu_cau" and d["chu_y"] == ["Cảnh 2: Qwen chưa xem được, loại cảnh chỉ là đoán."]


def test_ten_buoc_khop_voi_rea_video():
    ma = (ROOT / "rea-video/rea_video/pipeline.py").read_text(encoding="utf-8")
    assert set(re.findall(r'progress\(out, "(\w+)"', ma)) - {"moments"} <= set(dieu_phoi.TEN_BUOC)


# ------------------------------------------------------------------ tắt Studio
def con_chay(pid):
    return str(pid) in subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, errors="replace").stdout


CHAY_NGAM = "import sys,time,os,pathlib;pathlib.Path(sys.argv[1]).write_text(str(os.getpid()));time.sleep(60)"


@pytest.mark.skipif(sys.platform != "win32", reason="chỉ Windows")
def test_dong_ngang_thi_khong_chay_ngam(tmp_path):
    f = tmp_path / "pid"
    p = subprocess.Popen([sys.executable, "-c", "import sys,pathlib;sys.path.insert(0,sys.argv[1]);from studio import may;"
                          "may.chay([sys.executable,'-c',sys.argv[3],sys.argv[2]],pathlib.Path(sys.argv[2]+'.log'))", str(ROOT), str(f), CHAY_NGAM])
    het = time.time() + 30
    while time.time() < het and not (f.is_file() and f.read_text()):
        time.sleep(0.1)
    con = int(f.read_text())
    assert con_chay(con)
    p.kill()  # như bấm X: không kịp dọn gì
    p.wait()
    het = time.time() + 10
    while time.time() < het and con_chay(con):
        time.sleep(0.2)
    assert not con_chay(con)


def test_tat_studio_thi_dung_viec_dang_chay(moi_truong, monkeypatch):
    web, _, _, tmp = moi_truong
    f = tmp / "pid"
    monkeypatch.setattr(dieu_phoi, "lenh_rea", lambda: [sys.executable, "-c", CHAY_NGAM, f])
    ma = web.put("/api/du-an?ten=a.mp4&tieng=vi", content=video(tmp / "mau.mp4", 9).read_bytes()).json()["ma"]
    het = time.time() + 20
    while time.time() < het and not f.is_file():
        time.sleep(0.1)
    server.dp.tat()
    assert web.get(f"/api/du-an/{ma}").json()["trang_thai"] == "dung"


def test_ngat_ket_noi_khong_in_loi():
    import logging

    r = lambda e: logging.LogRecord("asyncio", 40, "", 0, "", (), (type(e), e, None))
    assert not server.BoLoiNgatKetNoi().filter(r(ConnectionResetError())) and server.BoLoiNgatKetNoi().filter(r(ValueError()))


def test_sua_phan_may_hieu(moi_truong):
    web, q, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    web.patch(f"/api/du-an/{ma}/chot", json={"chu_the": "cà phê muối", "thong_tin": ["giá 29k", ""]})
    web.post(f"/api/du-an/{ma}/ke-hoach", json={"yeu_cau": "trà sữa", "giong": "khong", "giu_phong_cach": True, "giu_chuyen_dong": True, "giu_chot": True})
    d = cho(web, ma)
    assert q.dem["chot"] == 1 and q.dem["chung"] == 2  # giữ bản người dùng sửa, tả lại hình theo bản đó
    assert d["chot"]["chu_the"] == "cà phê muối" and "cà phê muối" in q.hoi[-1]["messages"][1]["content"]
    assert web.patch(f"/api/du-an/{ma}/chot", json={"chu_the": " "}).status_code == 409


def sai(dieu_kien):
    """Qwen chấm hình không đúng sản phẩm khi `dieu_kien(câu hỏi, lần)`."""
    return lambda kq, lan, x: {**kq, "dung_vat": False, "vat_chinh": "bình xịt"} if dieu_kien(x["messages"][1]["content"], lan) else kq


def test_anh_sai_thi_ve_lai(moi_truong):
    web, q, cf, tmp = moi_truong
    da_sai = []
    q.xem = sai(lambda cau, lan: "scene 2" in cau and "khung hình của một clip" not in cau and len(da_sai) < 3 and (da_sai.append(1) or True))
    ma = den_ke_hoach(web, tmp)["ma"]
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong", d["loi"]
    anh = [json.dumps(w) for w in cf.prompts.values() if "SaveImage" in json.dumps(w)]
    assert len(anh) == 11 and all("must be clearly visible" in a for a in anh[-3:])  # cả ba ảnh hỏng mới vẽ lại
    assert not d["canh"][1]["chua_dat"]


def test_chon_anh_tot_nhat(moi_truong, monkeypatch):
    from studio import kiem_hinh

    web, _, _, tmp = moi_truong
    d = server.dp.lay(den_ke_hoach(web, tmp)["ma"])
    c, tm = d.da["canh"][1], d.thu_muc(d.da["canh"][1])
    cham = {"1": (["méo"], ["a"]), "2": ([], []), "3": ([], [])}
    monkeypatch.setattr(kiem_hinh, "cham", lambda hinh, *a: cham[hinh[0].read_text()])
    duoc_so = []
    monkeypatch.setattr(kiem_hinh, "chon", lambda hinh, *a: duoc_so.append([p.name for p in hinh]) or 1)

    def lam():
        (tm / "anh.png").unlink(missing_ok=True)
        for i in "123":
            (tm / f"anh_{i}.png").write_text(i)
        dat = dieu_phoi.chon_anh(d, c)
        assert not list(tm.glob("anh_*.png"))
        return dat, (tm / "anh.png").read_text()

    assert lam() == (True, "3") and duoc_so == [["anh_2.png", "anh_3.png"]] and not c["chua_dat"]
    cham.update({"1": (["méo", "sai vật"], ["a", "b"]), "2": (["méo"], ["a"]), "3": (["x", "y", "z"], [])})
    assert lam() == (False, "2") and c["chua_dat"] == "méo" and len(duoc_so) == 1  # giữ ảnh ít lỗi nhất cho người dùng xem

    def hong(hinh, *a):
        raise may.LoiStudio("Qwen hỏng")

    monkeypatch.setattr(kiem_hinh, "cham", hong)
    assert lam() == (True, "1") and "Qwen hỏng" in c["chua_kiem"]


def test_anh_sai_mai_thi_dung_lai_bao(moi_truong):
    web, q, cf, tmp = moi_truong
    q.xem = sai(lambda cau, lan: "scene 2" in cau)
    ma = den_ke_hoach(web, tmp)["ma"]
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "loi" and "Cảnh 2 chưa đúng yêu cầu" in d["loi"] and "ảnh thật" in d["loi"]
    assert not d["co_video"] and "bình xịt" in d["canh"][1]["chua_dat"]
    assert [c["xong"] for c in d["canh"]] == [True, False, True]
    assert sum("SaveVideo" in json.dumps(w) for w in cf.prompts.values()) == 1  # ảnh chưa đúng thì không tốn công làm clip
    assert web.post(f"/api/du-an/{ma}/canh/1/van-dung").status_code == 409
    x = web.post(f"/api/du-an/{ma}/canh/2/van-dung").json()
    assert x["loi"] == "" and x["trang_thai"] == "dung"
    web.post(f"/api/du-an/{ma}/tiep")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong" and d["co_video"], d["loi"]


def test_clip_sai_thi_lam_lai_mot_lan(moi_truong):
    web, q, cf, tmp = moi_truong
    q.xem = sai(lambda cau, lan: "khung hình của một clip" in cau and "scene 3" in cau)
    ma = den_ke_hoach(web, tmp)["ma"]
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "loi" and "Cảnh 3 chưa đúng" in d["loi"] and d["canh"][2]["co_clip"]
    wf = [json.dumps(w) for w in cf.prompts.values()]
    assert sum("SaveVideo" in w for w in wf) == 4 and sum("SaveImage" in w for w in wf) == 8  # làm lại clip, giữ ảnh
    d = web.post(f"/api/du-an/{ma}/canh/3/van-dung").json()
    assert d["canh"][2]["xong"]
    web.post(f"/api/du-an/{ma}/tiep")
    assert cho(web, ma)["trang_thai"] == "xong" and len(cf.prompts) == len(wf)


def test_dung_sai_cach_thi_ve_lai(moi_truong):
    web, q, cf, tmp = moi_truong
    q.y = lambda kq, lan, x: {**kq, "canh": [{**c, "dang_dung": c["so"] == 2} for c in kq["canh"]]}
    q.canh = lambda kq, lan, x: {"canh": [{**c, "anh": c["anh"] + " with a straw"} for c in kq["canh"]]}
    da_sai = []
    q.xem = lambda kq, lan, x: {**kq, "dung_cach": False} if "scene 2" in x["messages"][1]["content"] and len(da_sai) < 3 and (da_sai.append(1) or True) else kq
    ma = den_ke_hoach(web, tmp)["ma"]
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong", d["loi"]
    anh = [json.dumps(w) for w in cf.prompts.values() if "SaveImage" in json.dumps(w)]
    assert len(anh) == 11 and anh[-1].count("Correct use: one hand holds the cup") == 2  # một lần trong mô tả, một lần nhắc khi vẽ lại
    assert sum("Correct use" in a for a in anh) == 6 and not any("pouring it" in a or "only product" in a for a in anh)
    hoi = [x["messages"][1]["content"] for x in q.hoi if "dung_cach" in x["format"]["properties"]]
    assert any("pouring it on the face" in h and "không tính straw" in h for h in hoi)
    assert "sai cách" in (server.dp.lay(ma).nhat_ky).read_text(encoding="utf-8")


def test_lam_lai_nhieu_canh_da_chon(moi_truong, monkeypatch):
    web, q, cf, tmp = moi_truong
    q.xem = sai(lambda cau, lan: "scene 2" in cau or "scene 3" in cau)
    ma = den_ke_hoach(web, tmp)["ma"]
    web.post(f"/api/du-an/{ma}/tao")
    assert "Cảnh 2, 3 chưa đúng" in cho(web, ma)["loi"]
    q.xem = lambda kq, lan, x: kq
    n = len(cf.prompts)
    assert web.post(f"/api/du-an/{ma}/lam-lai", json={"so": []}).status_code == 409
    assert web.post(f"/api/du-an/{ma}/lam-lai", json={"so": [9]}).status_code == 409
    # dừng giữa chừng rồi Tiếp tục: vẫn chỉ làm cảnh đã chọn, cảnh đỏ kia để nguyên
    cham, goc = threading.Event(), code.lam
    monkeypatch.setattr(code, "lam", lambda c, nc: (cham.wait(20), goc(c, nc)))
    web.post(f"/api/du-an/{ma}/lam-lai", json={"so": [1, 3]})
    web.post(f"/api/du-an/{ma}/dung")
    cham.set()
    assert cho(web, ma)["trang_thai"] == "dung"
    web.post(f"/api/du-an/{ma}/tiep")
    d = cho(web, ma)
    assert [c["xong"] for c in d["canh"]] == [True, False, True] and "Cảnh 2 chưa đúng" in d["loi"] and not d["co_video"]
    moi = [json.dumps(w) for w in list(cf.prompts.values())[n:]]
    assert moi and not any("scene 2" in w for w in moi)
    assert "must be clearly visible" in next(w for w in moi if "SaveImage" in w)  # nhớ chỗ sai lần trước
    # Tiếp tục lần nữa thì làm nốt cảnh đỏ còn lại rồi ghép
    web.post(f"/api/du-an/{ma}/tiep")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong" and d["co_video"], d["loi"]


def test_khong_kiem_duoc_thi_noi_ro(moi_truong, monkeypatch):
    web, _, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    monkeypatch.setenv("STUDIO_OLLAMA_URL", "http://127.0.0.1:9")
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong" and any("2, 3: Qwen chưa kiểm" in c for c in d["chu_y"]), d["loi"]


def test_anh_san_pham_that(moi_truong):
    """Có ảnh sản phẩm thật thì dùng nó cho mọi cảnh có sản phẩm, không vẽ ảnh chuẩn."""
    from PIL import Image

    web, q, cf, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    Image.new("RGB", (64, 64), "red").save(tmp / "a.png")
    web.put(f"/api/du-an/{ma}/anh?ten=a.png", content=(tmp / "a.png").read_bytes())
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong", d["loi"]
    assert d["loai_anh"]["a.png"]["loai"] == "san_pham" and q.dem["anh"] == 1
    goc = server.dp.lay(ma).goc
    assert (goc / "nhan_vat.png").is_file() and not (goc / "san_pham.png").exists()
    anh = [json.dumps(w) for w in cf.prompts.values() if "SaveImage" in json.dumps(w)]
    assert len(anh) == 7 and "same object as in reference image 2" in anh[-1]
    assert web.delete(f"/api/du-an/{ma}/anh?ten=a.png").json()["loai_anh"] == {}


def _doi_anh(web, tmp, ma, ten, mau="blue"):
    from PIL import Image

    for cu in web.get(f"/api/du-an/{ma}").json()["anh_tai_len"]:
        web.delete(f"/api/du-an/{ma}/anh?ten={cu}")
    Image.new("RGB", (64, 64), mau).save(tmp / ten)
    return web.put(f"/api/du-an/{ma}/anh?ten={ten}", content=(tmp / ten).read_bytes()).json()


def _loi_doc(d):
    return [c["loi"] for c in d["canh"]], [c["cau"]["loi"] for c in d["canh"]]


def test_doi_anh_giu_loi(moi_truong):
    """Đổi ảnh cùng món: chỉ cảnh có sản phẩm làm lại theo ảnh mới, lời và phần tả hình giữ nguyên từng chữ."""
    web, q, cf, tmp = moi_truong
    d = den_ke_hoach(web, tmp)
    ma, goc = d["ma"], f"/api/du-an/{d['ma']}"
    assert not d.get("anh_doi") and d["theo_anh"]["san_pham"] == [1, 2, 3] and d["theo_anh"]["nguoi"] == [2, 3]
    server.dp.lay(ma).da["canh"][2]["co_san_pham"] = False  # cảnh cuối là cảnh quay không có sản phẩm
    web.post(goc + "/tao")
    cu = cho(web, ma)
    assert cu["trang_thai"] == "xong", cu["loi"]
    d = _doi_anh(web, tmp, ma, "b.png")
    assert d["anh_doi"] and d["theo_anh"]["san_pham"] == [1, 2]
    d = web.post(goc + "/doi-anh", json={"kieu": "cu"}).json()
    assert not d.get("anh_doi") and [c.get("cho_lam", "") for c in d["canh"]] == ["ve", "ve", ""] and d["chua_xuat"] and d["canh"][1]["co_clip"]
    ve, clip3 = q.dem.get("anh", 0), d["canh"][2]["clip_luc"]
    web.post(goc + "/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong" and d["ban_xuat"] == ["ban_01.mp4", "ban_02.mp4"], d["loi"]
    assert _loi_doc(d) == _loi_doc(cu) and d["chung"]["san_pham"] == cu["chung"]["san_pham"] and d["canh"][1]["anh"] == cu["canh"][1]["anh"]
    assert d["canh"][2]["clip_luc"] == clip3 and q.dem["anh"] == ve + 1  # chỉ thêm một lượt xem ảnh mới
    assert any("same object as in reference" in json.dumps(w) for w in list(cf.prompts.values())[-8:])


def test_doi_sang_san_pham_khac_kieu(moi_truong, monkeypatch):
    """Khác kiểu dáng: tả lại sản phẩm theo ảnh mới, sửa phần tả hình; dừng giữa chừng thì lần sau làm nốt. Lời không đổi."""
    web, q, _, tmp = moi_truong
    cu = den_ke_hoach(web, tmp)
    ma, goc = cu["ma"], f"/api/du-an/{cu['ma']}"
    assert web.post(goc + "/doi-anh", json={"kieu": "khac"}).status_code == 409  # chưa có ảnh nào
    assert web.post(goc + "/doi-anh", json={"kieu": "x"}).status_code == 400
    _doi_anh(web, tmp, ma, "moi.png")
    assert web.post(goc + "/doi-anh", json={"kieu": "khac"}).json()["ta_lai"] == {"san_pham": {"canh": [1, 2, 3]}}
    ta, sua, that_ = [], [], ke_hoach.doi_hinh
    monkeypatch.setattr(ke_hoach, "ta_lai", lambda da, k, anh, dung: ta.append(anh) or "milk tea in a tall blue cup")

    def doi(da, c, dung, y=""):
        sua.append((c["so"], y))
        if len(sua) == 2:
            raise may.QwenHong("đứt")
        c["anh"] = "a blue milk tea on a table"
    monkeypatch.setattr(ke_hoach, "doi_hinh", doi)
    web.post(goc + "/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "loi" and d["ta_lai"]["san_pham"]["canh"] == [3], d["loi"]
    assert all(c["cho_lam"] == "ve" for c in d["canh"])  # chưa tả lại xong thì chưa bỏ hình cũ
    web.post(goc + "/tiep")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong" and d["ta_lai"] == {} and d["chung"]["san_pham"] == "milk tea in a tall blue cup", d["loi"]
    assert ta == [["a red toothbrush"]] and [s for s, _ in sua] == [2, 3, 3] and "tall blue cup" in sua[0][1]
    assert _loi_doc(d) == _loi_doc(cu) and that_ is not doi


def test_ta_lai_theo_anh_moi(moi_truong, monkeypatch):
    """Câu hỏi thật gửi model: phải gọi đúng tên món, sai thì hỏi lại; phần tả hình phải còn nhắc món đó."""
    hoi = []

    def tra(ht, cau, khuon, kiem, dung=None, **k):
        hoi.append(cau)
        for d in ({"ta": "a red box"}, {"ta": "milk tea, blue cup"}) if "ta" in khuon["properties"] else (
                {"anh": "a cat", "chuyen_dong": "walks"}, {"anh": "a blue milk tea", "chuyen_dong": "steam"}):
            try:
                kiem(d)
                return d
            except ValueError:
                continue
    monkeypatch.setattr(may, "viet_qwen", tra)
    da = {"chung": {"ten_vat": "milk tea", "san_pham": "milk tea in a red cup"}}
    assert ke_hoach.ta_lai(da, "san_pham", ["blue cup"]) == "milk tea, blue cup" and "blue cup" in hoi[0]
    c = {"so": 1, "anh": "a red milk tea", "chuyen_dong": "x", "co_san_pham": True}
    ke_hoach.doi_hinh(da, c, y="đổi sang xanh")
    assert c["anh"] == "a blue milk tea" and "đổi sang xanh" in hoi[1]


def test_gui_du_roi_moi_chay_thi_viet_loi_luon(moi_truong):
    """Không bật tự động mà đã có yêu cầu: phân tích xong viết lời luôn rồi dừng cho duyệt."""
    web, _, _, tmp = moi_truong
    ma = web.put("/api/du-an?ten=a.mp4&tieng=vi&cho=1", content=video(tmp / "mau.mp4", 9).read_bytes()).json()["ma"]
    x = web.patch(f"/api/du-an/{ma}/yeu-cau", json={"yeu_cau": "trà sữa", "giong": "khong", "giu_phong_cach": False, "giu_chuyen_dong": True}).json()
    assert (x["giu_phong_cach"], x["giu_chuyen_dong"]) == (False, True)
    web.post(f"/api/du-an/{ma}/tiep")
    d = cho(web, ma)
    assert d["trang_thai"] == "ke_hoach" and d["chung"] and not d["co_video"], d["loi"]


def test_trang_web_da_dong_goi(moi_truong):
    """Giao diện nằm sẵn trong repo, không lấy gì từ mạng."""
    web = moi_truong[0]
    trang = web.get("/").text
    tep = re.findall(r'(?:src|href)="(/assets/[^"]+)"', trang)
    assert len(tep) >= 2 and "http" not in re.sub(r'href="data:[^"]*"', "", trang)
    for t in tep:
        r = web.get(t)
        assert r.status_code == 200 and len(r.content) > 500
    assert "fonts.googleapis" not in web.get(tep[0]).text and web.get("/assets/%2e%2e/%2e%2e/server.py").status_code == 404


# ------------------------------------------------------------------ dự án, giọng
def test_nhan_ban_xoa_doi_ten(moi_truong):
    web, _, cf, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    for _ in range(2):
        web.post(f"/api/du-an/{ma}/tao")
        assert cho(web, ma)["trang_thai"] == "xong"
    assert web.get(f"/api/du-an/{ma}").json()["ban_xuat"] == ["ban_01.mp4", "ban_02.mp4"]
    assert web.patch(f"/api/du-an/{ma}", json={"ten": "Tết"}).json()["ten"] == "Tết"
    so = len(cf.prompts)
    m = web.post(f"/api/du-an/{ma}/nhan-ban").json()
    assert m["ma"] != ma and m["ten"] == "Tết (bản sao)" and m["trang_thai"] == "ke_hoach" and m["ban_xuat"] == []
    ds = {x["ma"]: x for x in web.get("/api/du-an").json()}
    assert (ds[ma]["so_canh"], ds[ma]["so_ban"], ds[ma]["bia"]) == (3, 2, "xuat/bia.jpg") and ds[m["ma"]]["so_ban"] == 0
    assert web.delete(f"/api/du-an/{ma}").status_code == 200
    assert web.get(f"/api/du-an/{ma}").status_code == 404 and not DuAn(m["ma"]).goc.with_name(ma).exists()
    web.post(f"/api/du-an/{m['ma']}/tao")  # bản sao tự đứng được, clip đã có thì không làm lại
    assert cho(web, m["ma"])["trang_thai"] == "xong" and len(cf.prompts) == so


def test_dang_chay_thi_khong_xoa(moi_truong, monkeypatch):
    web, _, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    cham = threading.Event()
    monkeypatch.setattr(code, "lam", lambda c, nc: cham.wait(20))
    web.post(f"/api/du-an/{ma}/tao")
    assert web.delete(f"/api/du-an/{ma}").status_code == 409 and web.post(f"/api/du-an/{ma}/nhan-ban").status_code == 409
    web.post(f"/api/du-an/{ma}/dung")
    cham.set()
    cho(web, ma)


def test_giong(moi_truong, monkeypatch):
    web, _, _, tmp = moi_truong
    assert giong.tach("⭐ Trúc Ly — Nữ · Bắc · Phong cách tự nhiên") == {"ten": "Trúc Ly", "gioi": "Nữ", "vung": "Bắc", "kieu": "Phong cách tự nhiên"}
    assert giong.tach("Loading model") is None
    monkeypatch.setattr(giong, "_ds", [giong.tach("Đức Trí — Nam · Nam · x")])
    ma = den_ke_hoach(web, tmp)["ma"]
    assert web.patch(f"/api/du-an/{ma}/giong", json={"giong": "Đức Trí"}).json()["giong"] == "Đức Trí"
    assert web.patch(f"/api/du-an/{ma}/giong", json={"giong": "Ai Đó"}).status_code == 409
    assert web.get("/api/giong/nghe?ten=Ai Đó").status_code == 409


# ------------------------------------------------------------------ an toàn
def test_web_khac_khong_goi_duoc(moi_truong):
    web, _, _, tmp = moi_truong
    assert web.put("/api/du-an?ten=a.mp4", content=b"x", headers={"origin": "http://xau.example"}).status_code == 403
    assert web.get("/api/may", headers={"host": "xau.example"}).status_code == 400


def test_khong_doc_file_ngoai_du_an(moi_truong):
    web, _, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    for p in ("%2e%2e/%2e%2e/mau.mp4", "du_an.json", "nhat_ky.txt"):
        assert web.get(f"/api/du-an/{ma}/tep/{p}").status_code == 404
    assert web.get("/api/du-an/..%5C..").status_code == 404
    assert web.put(f"/api/du-an/{ma}/anh?ten=..%5Cx.png", content=b"khong phai anh").status_code == 409


def test_file_khong_phai_video(moi_truong):
    web, *_ = moi_truong
    assert web.put("/api/du-an?ten=a.mp4", content=b"abc").status_code == 409
    assert web.put("/api/du-an?ten=a.exe", content=b"abc").status_code == 409
    assert web.get("/api/du-an").json() == []


# ------------------------------------------------------------------ cài đặt, chế độ tự động
def bat_tu_dong(web, **them):
    assert web.patch("/api/cai-dat", json={"tu_dong": True, **them}).status_code == 200


def gui_mau(web, tmp):
    r = web.put("/api/du-an?ten=a.mp4&tieng=vi", content=video(tmp / "mau.mp4", 9).read_bytes())
    assert r.status_code == 200, r.text
    return r.json()


def test_cai_dat(moi_truong, monkeypatch):
    web, _, cf, tmp = moi_truong
    assert web.get("/api/cai-dat").json() == cai_dat.MAC_DINH and not cai_dat.MAC_DINH["tu_dong"]
    monkeypatch.setattr(giong, "_ds", [giong.tach("Đức Trí — Nam · Nam · x")])
    moi = {**cai_dat.MAC_DINH, "tu_dong": False, "sua_kich_ban": 3, "so_anh": 1, "wan": "5b", "ve": "flux", "qwen_viet": "8b", "qwen_xem": "35b", "giong": "Đức Trí"}
    assert web.patch("/api/cai-dat", json=moi).json() == moi == cai_dat.doc()
    for sai_ in ({"so_anh": 99}, {"so_anh": True}, {"tu_dong": 1}, {"sua_kich_ban": "5"}, {"wan": "99b"}, {"qwen_viet": "7b"}, {"qwen_xem": "7b"}):
        assert web.patch("/api/cai-dat", json=sai_).status_code == 400
    assert web.patch("/api/cai-dat", json={"giong": "Ai Đó"}).status_code == 409
    assert cai_dat.doc() == moi and gui_mau(web, tmp)["giong"] == "Đức Trí"
    ma = den_ke_hoach(web, tmp)["ma"]
    web.post(f"/api/du-an/{ma}/tao")
    assert cho(web, ma)["trang_thai"] == "xong"
    assert sum("SaveImage" in json.dumps(w) for w in cf.prompts.values()) == 4  # nhân vật, sản phẩm, mỗi cảnh một ảnh
    (cai_dat.kho() / "cai_dat.json").write_text("hỏng", encoding="utf-8")
    assert web.get("/api/cai-dat").json() == cai_dat.MAC_DINH


def test_tu_dong_tu_dau_den_cuoi(moi_truong, monkeypatch):
    web, _, _, tmp = moi_truong
    bat_tu_dong(web)
    cham, goc = threading.Event(), dieu_phoi.phan_tich
    monkeypatch.setattr(dieu_phoi, "phan_tich", lambda d: (cham.wait(20), goc(d)))
    ma = gui_mau(web, tmp)["ma"]
    r = web.patch(f"/api/du-an/{ma}/yeu-cau", json={"yeu_cau": "quảng cáo trà sữa", "giong": "khong"})  # viết trong lúc đang phân tích
    assert r.status_code == 200, r.text
    cham.set()
    d = cho(web, ma, 120)  # một mạch, không nghỉ lần nào
    assert d["trang_thai"] == "xong" and d["co_video"] and d["yeu_cau"] == "quảng cáo trà sữa", d["loi"]


def test_tu_dong_gui_anh_truoc_khi_chay(moi_truong, monkeypatch):
    web, _, cf, tmp = moi_truong
    tep = tmp / "pin.png"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:size=64x64", "-frames:v", "1", str(tep)], check=True)
    PNG = tep.read_bytes()
    bat_tu_dong(web)
    d = web.put("/api/du-an?ten=a.mp4&tieng=vi&cho=1", content=video(tmp / "mau.mp4", 9).read_bytes()).json()
    ma = d["ma"]
    time.sleep(.5)
    assert not web.get(f"/api/du-an/{ma}").json()["dang_chay"] and not (server.dp.lay(ma).goc / "phan_tich").exists()
    assert web.patch(f"/api/du-an/{ma}/yeu-cau", json={"yeu_cau": "quảng cáo trà sữa", "giong": "khong"}).status_code == 200
    assert web.put(f"/api/du-an/{ma}/anh?ten=hong.png", content=b"khong phai anh").status_code == 409
    assert web.put(f"/api/du-an/{ma}/anh?ten=pin.png", content=PNG).status_code == 200
    cham, goc = threading.Event(), dieu_phoi.phan_tich
    monkeypatch.setattr(dieu_phoi, "phan_tich", lambda d: (cham.wait(20), goc(d)))
    assert web.post(f"/api/du-an/{ma}/tiep").json()["dang_chay"]
    assert web.put(f"/api/du-an/{ma}/anh?ten=pin2.png", content=PNG).status_code == 200  # đang phân tích vẫn thêm, bỏ được
    assert web.delete(f"/api/du-an/{ma}/anh?ten=pin2.png").json()["anh_tai_len"] == ["pin.png"]
    cham.set()
    d = cho(web, ma, 120)
    assert d["trang_thai"] == "xong" and d["anh_tai_len"] == ["pin.png"], d["loi"]
    assert list(server.dp.lay(ma).da["loai_anh"]) == ["pin.png"]  # Qwen đã xem ảnh trước khi viết
    assert [p.name for p in wan.anh_chuan(server.dp.lay(ma), "san_pham")] == ["pin.png"] and cf.uploads  # hình vẽ theo ảnh này, không tự vẽ sản phẩm


def test_anh_dang_chep_do_thi_bo_qua(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_OUT", str(tmp_path))
    d = DuAn.moi("a.mp4", "vi")
    (d.goc / "anh").mkdir()
    for t in ("a.png", "b.png.part"):
        (d.goc / "anh" / t).write_bytes(b"x")
    assert [p.name for p in d.anh_tai_len()] == ["a.png"]


def test_tu_dong_chua_co_yeu_cau_thi_cho(moi_truong):
    web, _, _, tmp = moi_truong
    bat_tu_dong(web)
    ma = gui_mau(web, tmp)["ma"]
    assert cho(web, ma)["trang_thai"] == "cho_yeu_cau"
    web.post(f"/api/du-an/{ma}/ke-hoach", json={"yeu_cau": "trà sữa", "giong": "khong", "giu_phong_cach": True, "giu_chuyen_dong": True})
    assert cho(web, ma, 120)["trang_thai"] == "xong"


def test_tu_dong_van_dung_duoc(moi_truong, monkeypatch):
    web, _, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    bat_tu_dong(web)
    cham, goc = threading.Event(), dieu_phoi.lap
    monkeypatch.setattr(dieu_phoi, "lap", lambda d: (goc(d), cham.wait(20)))
    web.post(f"/api/du-an/{ma}/ke-hoach", json={"yeu_cau": "trà sữa", "giong": "khong", "giu_phong_cach": True, "giu_chuyen_dong": True})
    web.post(f"/api/du-an/{ma}/dung")
    cham.set()
    d = cho(web, ma)
    assert d["trang_thai"] == "dung" and not d["co_video"]
    monkeypatch.setattr(dieu_phoi, "lap", goc)
    web.post(f"/api/du-an/{ma}/tiep")
    assert cho(web, ma, 120)["trang_thai"] == "xong"


def test_tu_dong_canh_chua_dat_thi_dung_ban_tot(moi_truong):
    web, q, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    bat_tu_dong(web)
    q.xem = sai(lambda cau, lan: "scene 2" in cau or "scene 3" in cau and "khung hình của một clip" in cau)  # cảnh 2 hỏng ảnh, cảnh 3 hỏng clip
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma, 90)
    assert d["trang_thai"] == "xong" and d["co_video"], d["loi"]
    assert any("Cảnh 2, 3 làm mãi" in c for c in d["chu_y"]) and [bool(c.get("tu_nhan")) for c in d["canh"]] == [False, True, True]
    q.xem = lambda kq, lan, x: kq
    web.post(f"/api/du-an/{ma}/lam-lai", json={"so": [2]})
    d = cho(web, ma, 90)
    assert d["trang_thai"] == "xong" and not d["canh"][1].get("tu_nhan") and any("Cảnh 3 làm mãi" in c for c in d["chu_y"])


def test_lay_lai_ban_it_loi_hon(moi_truong):
    web, _, _, tmp = moi_truong
    d = server.dp.lay(den_ke_hoach(web, tmp)["ma"])
    c = d.da["canh"][1]
    d.clip(c).write_text("cũ")
    c.update(chua_dat="méo", nhac="n")
    dieu_phoi.bo_ban_hong(d, c)
    d.clip(c).write_text("mới")
    c["chua_dat"] = "méo; sai vật"
    assert dieu_phoi.nhan_ban_tot(d, c, "clip.mp4") and d.clip(c).read_text() == "cũ" and c["chua_dat"] == "méo"
    d.xoa_clip(c)  # người dùng đổi kịch bản: bản cất của kịch bản cũ không được quay lại
    assert not dieu_phoi.nhan_ban_tot(d, c, "clip.mp4")


def test_tu_dong_khong_co_clip_thi_moi_dung(moi_truong):
    web, _, cf, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    bat_tu_dong(web)
    cf.mp4 = video(tmp / "den.mp4", 5.04, nguon="color").read_bytes()
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma, 90)
    assert d["trang_thai"] == "loi" and "2, 3" in d["loi"] and not d["co_video"]


def test_tu_dong_qwen_hong_thi_tu_chay_tiep(moi_truong):
    web, q, _, tmp = moi_truong
    d = den_ke_hoach(web, tmp)
    q.dem.clear()
    q.canh = lambda kq, lan, x: {} if lan <= 3 else kq
    bat_tu_dong(web)
    web.post(f"/api/du-an/{d['ma']}/ke-hoach", json={"yeu_cau": "trà sữa mới", "giong": "khong", "giu_phong_cach": True, "giu_chuyen_dong": True})
    d = cho(web, d["ma"], 120)
    assert d["trang_thai"] == "xong" and q.dem["y"] == 1, d["loi"]


def test_model_mac_dinh_la_ban_instruct(monkeypatch):
    monkeypatch.delenv("STUDIO_QWEN_MODEL", raising=False)
    ten = may.model_qwen()
    assert ten.endswith("-instruct")
    assert json.loads((may.GOC / "config/models.json").read_text(encoding="utf-8"))["ollama"] == [ten]
    assert f'"REA_VLM_MODEL" = "{ten}"' in (may.GOC / "setup.ps1").read_text(encoding="utf-8-sig")


def test_chua_tai_model_thi_bao_ngay(moi_truong, monkeypatch):
    web, q, _, tmp = moi_truong
    that = may.requests.get
    ds = [{"name": "qwen3-vl:8b"}]

    class Tra:
        ok = True

        def json(self):
            return {"models": ds}

    monkeypatch.setattr(may.requests, "get", lambda url, **k: Tra() if url.endswith("/api/tags") else that(url, **k))
    r = web.put("/api/du-an?ten=a.mp4&tieng=vi", content=video(tmp / "mau.mp4", 9).read_bytes())
    d = cho(web, r.json()["ma"])
    assert d["trang_thai"] == "loi" and "ollama pull qwen3-vl:8b-instruct" in d["loi"] and not q.dem
    ds.append({"name": "qwen3-vl:8b-instruct"})
    web.post(f"/api/du-an/{d['ma']}/tiep")
    assert cho(web, d["ma"])["trang_thai"] == "cho_yeu_cau"


# ------------------------------------------------------------------ yêu cầu chia mục: 7 level chủ quán cà phê
YC7 = """Làm video "7 level chủ quán cà phê", nền xanh đậm, chữ vàng. Mỗi level một cảnh, có một chi tiết hài. Level 4 là đoạn căng nhất.
Mở đầu: 5 giờ sáng máy pha hỏng. Sau đó hiện thang 7 bậc.
Level 1: xe đẩy vỉa hè. Level 2: thuê mặt bằng nhỏ. Level 3: thuê nhân viên. Level 4: đông nhưng lỗ. Level 5: có công thức riêng. Level 6: mở quán thứ hai. Level 7: chuỗi quán.
Kết: hỏi người xem đang ở level mấy.
Không bịa số tiền."""


@pytest.mark.parametrize("yc", [YC7, YC7.replace("\n", " "), "7 level pha cà phê"])
def test_chia_doan_du_va_dung_thu_tu(yc):
    ds = doan.chia({"yeu_cau": yc, "canh": [{"so": i} for i in range(1, 53)]})
    assert [d["ten"] for d in ds] == ["Mở đầu", *[f"Level {i}" for i in range(1, 8)], "Kết"]
    assert [s for d in ds for s in d["canh"]] == list(range(1, 53)) and all(d["canh"] for d in ds)
    if "vỉa hè" in yc:
        assert "xe đẩy" in ds[1]["ta"] and "căng nhất" in ds[4]["ta"] and "thang 7 bậc" in ds[0]["ta"] and "hỏi người xem" in ds[-1]["ta"]
        assert "Không bịa số tiền" in ds[2]["chung"] and "Mỗi level một đoạn" in ds[2]["chung"] and "Level 4" not in ds[2]["chung"]


def test_khong_co_muc_hoac_qua_it_canh_thi_nhu_cu():
    canh = [{"so": i} for i in range(1, 7)]
    assert not doan.chia({"yeu_cau": YC7, "canh": canh})
    for yc in ("quảng cáo ấm 20% giảm giá", "3 bước pha trà", "giá có 3 mức, 5 giờ sáng mở cửa"):
        assert not doan.chia({"yeu_cau": yc, "canh": canh * 9})


def _bay_level(q, **them):
    q.chot = lambda kq, lan, x: {**kq, "chu_the": "7 level chủ quán cà phê", "ket": "hỏi đang ở level mấy", "khong_co": ["DEVOPS"],
                                 "phai_co": ["Nhân vật mặc tạp dề nâu", "Mở đầu: máy hỏng", *[f"Level {i}: ý {i}" for i in range(1, 8)], "Kết: hỏi level"]}
    q.chung = lambda kq, lan, x: {**kq, "san_pham": "", "ten_vat": "", "cach_dung": "", "do_kem": [], "dung_sai": ""}
    b = dai()
    for s in b["shots"]:
        s["vlm"]["description"] = "A close-up bar chart titled '7 LEVEL NGHỀ DEVOPS' on the left"
    da = {"yeu_cau": YC7, "giong": "Trúc Ly", "chung": {}, "ten": "", **ke_hoach.doc_phan_tich(b), **them}
    ke_hoach.lap(da)
    return da


def test_bay_level_moi_lan_chi_thay_mot_doan(moi_truong):
    """Video cà phê thật: mất level 5 đến 7, kết sớm ở cảnh 6, chữ DEVOPS của video mẫu lên hình."""
    _, q, _, _ = moi_truong
    da = _bay_level(q)
    assert sum(p.startswith("Level") for p in da["chot"]["phai_co"]) == 7 and "doan" not in da  # không cắt còn 8 mục
    muc = [c.get("muc", "") for c in da["canh"]]
    assert list(dict.fromkeys(muc)) == ["", *[f"Level {i}" for i in range(1, 8)]] and muc[0] == muc[-1] == ""
    dau = [c for c in da["canh"] if c.get("muc_dau")]
    assert len(dau) == 7 and all(c["loi"].startswith(c["muc"] + ":") for c in dau)
    assert "DEVOPS" not in json.dumps([[c["bo_cuc"], c["y"], c["tieu_de"], c["dong"], c["anh"]] for c in da["canh"]], ensure_ascii=False)
    assert da["canh"][0]["bo_cuc"] == "close-up, subject on the left"
    viet_ = [x["messages"][1]["content"] for x in q.hoi if "phai_co_o_canh" in x["format"]["properties"] or "mau" in str(x["format"])]
    for cau in viet_:
        m = re.search(r'CHỈ viết đoạn "([^"]+)"', cau)
        khac = [i for i in range(1, 8) if f"Level {i}:" in cau.split("Video ")[0]]
        assert m and khac in ([], [int(m[1][-1])] if m[1][-1].isdigit() else []), (m and m[1], khac)
        assert "titled" not in cau and "lời gốc" not in cau
        assert ("hỏi đang ở level mấy" in cau) == (m[1] == "Kết")
    assert not [c["canh_bao"] for c in da["canh"] if c.get("canh_bao")]


def test_chua_ta_tung_level_thi_qwen_nghi_giup(moi_truong):
    _, q, _, _ = moi_truong
    da = {"yeu_cau": "7 level pha trà sữa", "giong": "Trúc Ly", "chung": {}, "ten": "", **ke_hoach.doc_phan_tich(dai())}
    ke_hoach.lap(da)
    mach = next(x["messages"][1]["content"] for x in q.hoi if "phai_co_o_dot" in x["format"]["properties"])
    assert q.dem["mach"] == 1 and '"la": "Level 7"' in mach and all(c["loi"] for c in da["canh"])
    assert any('CHỈ viết đoạn "Level 3": nội dung đợt 4' in x["messages"][1]["content"] for x in q.hoi)


def test_loi_cua_doan(moi_truong):
    canh = [{"so": i, "giay": 5.0, "cong_cu": "code", "loi_mau": "", "chu_mau": [], "y": "chủ quán đẩy xe bán ở vỉa hè"} for i in range(1, 53)]
    da = {"yeu_cau": YC7, "giong": "Trúc Ly", "chot": {}, "chung": {"ten_vat": ""}, "canh": canh}
    da["doan"] = doan.chia(da)
    canh[5]["loi"] = "Chủ quán đẩy xe ra vỉa hè từ sớm, nắng lên tới đâu thì xe chạy theo tới đó cho mát"
    x = {"loi": canh[5]["loi"], "tieu_de": "Đẩy xe ra vỉa hè", "dong": [], "anh": "", "chuyen_dong": ""}
    loi = lambda so, **k: " ".join(_kiem(canh[so - 1], {**x, **k}, da, YC7))
    assert not loi(6)
    assert "lặp lại cảnh 6" in loi(7)
    them = " rồi mới bán được ly đầu tiên cho bác xe ôm ngồi gần đó"
    assert "đừng nhắc mục 5" in loi(6, loi="Level 5 là đẩy xe ra vỉa hè" + them) and "đừng nhắc" not in loi(6, loi="Level 1 là đẩy xe ra vỉa hè" + them)
    assert "chưa phải cuối" in loi(6, loi="Cảm ơn bạn đã theo dõi, bạn đang ở level mấy" + them)
    assert "chưa phải cuối" not in loi(52, loi="Cảm ơn bạn đã theo dõi, bạn đang ở level mấy" + them)
    assert "sập, đêm" in loi(6, tieu_de="Cà Phê Sập Đêm")


def test_chu_tren_man_hinh_lay_tu_loi_doc():
    c = {"cong_cu": "code", "y": "máy pha hỏng", "muc": "Level 1", "loi": "Level 1: Máy pha hỏng rồi, khách đứng chờ dài cả con hẻm"}
    x = dict(ten="Máy hỏng", anh="a", chuyen_dong="b", co_nguoi=False, mau="danh_sach",
             tieu_de="Cà Phê Sập Đêm", dong=["Khách Đứng Chờ", "Máy pha hỏng hụt"])
    ke_hoach.dien(c, x, "7 level cà phê")
    assert c["tieu_de"] == "Máy pha hỏng rồi" and c["dong"] == ["Khách đứng chờ"]
    ke_hoach.dien(c, {**x, "tieu_de": "KhongMay"}, "")
    assert c["tieu_de"] == "Máy pha hỏng rồi"
    assert ke_hoach.viet_hoa("Quán Ở Hà Nội", "một quán ở Hà Nội") == "Quán ở Hà Nội"


def test_net_ve_mau_khong_keo_theo_do_vat():
    assert wan.loc_kieu("Flat 2D cartoon style, robot in an office, soft lighting; clean text") == "Flat 2D cartoon style, soft lighting"


# ------------------------------------------------------------------ model viết riêng
VIET = may.VIET["35b"]


@pytest.fixture
def viet_moi():
    ds = (may._viet_hong, may._viet_sai, may._xem_hong, may._xem_sai)
    for x in ds:
        x.clear()
    yield
    for x in ds:
        x.clear()


def test_model_viet_chi_dung_de_viet(moi_truong, viet_moi):
    web, q, _, tmp = moi_truong
    d = den_ke_hoach(web, tmp)
    assert {x["model"] for x in q.hoi} == {VIET} and not d["chu_y"]  # khuôn cũng ghi trong lời, phòng Ollama bỏ qua `format`
    assert all('"required"' in x["messages"][0]["content"] and x["think"] is False for x in q.hoi)
    assert f"viết bằng {VIET}" in server.dp.lay(d["ma"]).nhat_ky.read_text(encoding="utf-8")
    q.hoi.clear()
    web.post(f"/api/du-an/{d['ma']}/tao")
    assert cho(web, d["ma"])["trang_thai"] == "xong"
    assert {x["model"] for x in q.hoi} == {may.model_qwen()}  # xem hình vẫn là model nhỏ


def test_chua_tai_model_viet_thi_dung_model_nho_va_bao(moi_truong, monkeypatch, viet_moi):
    web, q, _, tmp = moi_truong
    monkeypatch.setattr(may, "co_model", lambda ten: ten != VIET)
    d = den_ke_hoach(web, tmp)
    assert {x["model"] for x in q.hoi} == {may.model_qwen()} and [x for x in d["chu_y"] if f"chưa tải {VIET}" in x]
    web.patch("/api/cai-dat", json={"qwen_viet": "8b"})
    web.post(f"/api/du-an/{d['ma']}/ke-hoach", json={"yeu_cau": "trà sữa", "giong": "khong", "giu_phong_cach": True, "giu_chuyen_dong": True})
    assert not cho(web, d["ma"])["chu_y"]  # tự chọn 8B thì không cần nhắc


@pytest.mark.parametrize("loi, bo_luon", [(may.LoiStudio("model requires more system memory"), True), (may.SaiModel("chỉ suy nghĩ"), True), (may.QwenHong("viết sai"), False)])
def test_model_viet_hong(monkeypatch, tmp_path, viet_moi, loi, bo_luon):
    monkeypatch.setenv("STUDIO_OUT", str(tmp_path))
    monkeypatch.setattr(may, "ollama_chay", lambda: True)
    monkeypatch.setattr(may, "nha_ollama", lambda: None)
    goi = []

    def hoi(*a, model="", **k):
        goi.append(model)
        if model:
            raise loi
        return {"ok": 1}

    monkeypatch.setattr(may, "hoi_qwen", hoi)
    assert may.viet_qwen("a", "b", {}) == {"ok": 1} and goi == [VIET, ""]
    may.viet_qwen("a", "b", {})
    assert goi[2:] == ([""] if bo_luon else [VIET, ""])
    may.viet_qwen("a", "b", {})
    may.viet_qwen("a", "b", {})
    assert goi[-2:] != [VIET, ""] and may.viet_hong()  # sai ba câu liền thì thôi dùng
    monkeypatch.setattr(may, "ollama_chay", lambda: False)
    may._viet_hong.clear()
    with pytest.raises(may.LoiStudio):  # Ollama tắt thì phải báo, không đổi model
        may.viet_qwen("a", "b", {})


def test_chon_35b_xem_hinh_thi_lam_het(moi_truong, monkeypatch, viet_moi):
    web, q, _, tmp = moi_truong
    web.patch("/api/cai-dat", json={"qwen_xem": "35b"})
    env = []
    goc = may.chay
    monkeypatch.setattr(may, "chay", lambda *a, **k: env.append(k.get("env") or {}) or goc(*a, **k))
    d = den_ke_hoach(web, tmp)
    e = next(x for x in env if "REA_VLM_MODEL" in x)
    assert e["REA_VLM_MODEL"] == f"{VIET},{may.model_qwen()}" and int(e["REA_VLM_TIMEOUT"]) == dieu_phoi.CHO_QWEN_LON
    web.post(f"/api/du-an/{d['ma']}/tao")
    d = cho(web, d["ma"])
    assert d["trang_thai"] == "xong", d["loi"]
    xem = [x for x in q.hoi if "images" in x["messages"][1]]
    assert xem and {x["model"] for x in q.hoi} == {VIET} and not [x for x in d["chu_y"] if dieu_phoi.XEM_THAY in x]
    assert all('"required"' in x["messages"][0]["content"] and x["think"] is False for x in xem)


def test_mac_dinh_phan_tich_bang_8b(moi_truong, monkeypatch, viet_moi):
    web, _, _, tmp = moi_truong
    env, goc = [], may.chay
    monkeypatch.setattr(may, "chay", lambda *a, **k: env.append(k.get("env") or {}) or goc(*a, **k))
    den_ke_hoach(web, tmp)
    e = next(x for x in env if "REA_VLM_MODEL" in x)
    assert e["REA_VLM_MODEL"] == may.model_qwen() and int(e["REA_VLM_TIMEOUT"]) == dieu_phoi.CHO_QWEN


def test_chua_tai_35b_thi_8b_xem_va_bao(moi_truong, monkeypatch, viet_moi):
    web, q, _, tmp = moi_truong
    web.patch("/api/cai-dat", json={"qwen_xem": "35b", "qwen_viet": "8b"})
    monkeypatch.setattr(may, "co_model", lambda ten: ten != VIET)
    d = den_ke_hoach(web, tmp)
    web.post(f"/api/du-an/{d['ma']}/tao")
    d = cho(web, d["ma"])
    assert {x["model"] for x in q.hoi} == {may.model_qwen()}
    assert len([x for x in d["chu_y"] if x.startswith(dieu_phoi.XEM_THAY) and "chưa tải" in x]) == 1
    web.patch("/api/cai-dat", json={"qwen_xem": "8b"})
    web.post(f"/api/du-an/{d['ma']}/ke-hoach", json={"yeu_cau": "trà sữa", "giong": "khong", "giu_phong_cach": True, "giu_chuyen_dong": True})
    assert not [x for x in cho(web, d["ma"])["chu_y"] if dieu_phoi.XEM_THAY in x]


def test_xem_hong_khong_lam_hong_viet(monkeypatch, tmp_path, viet_moi):
    monkeypatch.setenv("STUDIO_OUT", str(tmp_path))
    cai_dat.luu({"qwen_xem": "35b"})
    monkeypatch.setattr(may, "ollama_chay", lambda: True)
    monkeypatch.setattr(may, "nha_ollama", lambda: None)
    goi = []

    def hoi(*a, model="", anh=(), **k):
        goi.append((model, bool(anh)))
        if model and anh:
            raise may.LoiStudio("model không xem được hình")
        return {"ok": 1}

    monkeypatch.setattr(may, "hoi_qwen", hoi)
    for _ in range(2):
        assert may.xem_qwen("a", "b", {}, anh=["x"]) == {"ok": 1}
    may.viet_qwen("a", "b", {})
    assert goi == [(VIET, True), ("", True), ("", True), (VIET, False)] and may.xem_hong() and not may.viet_hong()
    may.bat_dau_xem()
    assert may.model_xem() == VIET  # bước sau thử lại


def test_phan_tich_ghi_model_da_xem(monkeypatch, tmp_path, viet_moi):
    monkeypatch.setenv("STUDIO_OUT", str(tmp_path))
    cai_dat.luu({"qwen_xem": "35b"})
    cau = []
    monkeypatch.setattr(dieu_phoi, "ghi", lambda d, c: cau.append(c))
    nho, b = may.model_qwen(), lambda *t: {"shots": [{"vlm": {"_model": x}} for x in t] + [{}]}
    assert dieu_phoi.xem_bang(None, b(VIET, VIET)) == "" and f"{VIET} (2 cảnh)" in cau[-1]
    assert "1/2 cảnh" in dieu_phoi.xem_bang(None, b(VIET, nho)) and may.model_xem() == VIET
    assert "2/2 cảnh" in dieu_phoi.xem_bang(None, b(nho, nho)) and may.model_xem() == nho


def test_dung_khuon():
    k = ke_hoach.KHUON_DAN_Y
    x = {"so": 1, "vai": "a", "y": "b", "neu_van_de": False, "co_san_pham": True, "dang_dung": False}
    may.dung_khuon({"canh": [x], "phai_co_o_canh": [1]}, k)
    for sai_ in ({"canh": [x]}, {"canh": [{**x, "so": "1"}], "phai_co_o_canh": []}, {"canh": [{**x, "so": True}], "phai_co_o_canh": []},
                 {"canh": [{"so": 1}], "phai_co_o_canh": []}, {"canh": x, "phai_co_o_canh": []}):
        with pytest.raises(ValueError):
            may.dung_khuon(sai_, k)
    with pytest.raises(ValueError, match="một trong"):
        may.dung_khuon("bang", {"type": "string", "enum": ["gia"]})


def test_cau_da_noi_thi_khong_noi_lai():
    cu = [(3, "Khách cười rộn rã, nhưng anh ta vẫn đứng phăng phắc, tay cầm quạt, mặt nhăn nhó"), (9, "bảy level pha cà phê ở quán của Tèo")]
    so, cum = ke_hoach.lap_lai("Trời mưa to, nước ngập tới gối, khách chạy hết cả mà anh vẫn đứng phăng phắc tay cầm quạt đợi đơn mới", cu)
    assert so == 3 and "đứng phăng phắc tay cầm" in cum
    assert ke_hoach.lap_lai("Hôm nay kể tiếp bảy level pha cà phê ở quán mới mở bên sông", cu, "bảy level pha cà phê ở quán")[0] == 0
    assert ke_hoach.lap_lai("Anh ta vẫn đứng bán", cu)[0] == 0


def test_chu_lon_khong_chi_ghi_ten_muc():
    c = {"cong_cu": "code", "y": "mở quán thứ hai", "muc": "Level 6", "loi": "Level 6: Mở thêm quán thứ hai, chủ quán chạy qua chạy lại"}
    x = dict(ten="Mở quán", anh="", chuyen_dong="", co_nguoi=False, mau="tieu_de", tieu_de="Level 6", dong=[])
    ke_hoach.dien(c, x, "7 level cà phê")
    assert c["tieu_de"] == "Mở thêm quán thứ hai"


def test_canh_dai_loi_ngan_thi_viet_noi_them(monkeypatch):
    da, c = _da(yeu_cau="kể chuyện mèo", chung={"ten_vat": ""}, chot={}, giong="Trúc Ly"), {**_da()["canh"][0], "so": 1, "giay": 20, "co_san_pham": False, "y": "mèo đi chơi"}
    da["canh"] = [c]
    x = "Con mèo mở cửa đi chơi."
    k = cau_doc.cua(da)[0]
    monkeypatch.setattr(ke_hoach, "viet_loi", lambda *a: {1: x})
    kho, xin = iter("t" + chr(97 + i % 26) + chr(97 + i // 26) for i in range(500)), []

    def viet_qwen(he, cau, khuon, kiem, dung, **k):
        n = int(re.search(r"khoảng (\d+) tiếng", cau)[1])
        xin.append(n)
        with pytest.raises(ValueError):
            kiem({"them": "Con mèo mở cửa đi chơi " * (n // 6)})
        d = {"them": " ".join(next(kho) for _ in range(n)) + "."}
        kiem(d)
        return d

    monkeypatch.setattr(may, "viet_qwen", viet_qwen)
    ra, loi = ke_hoach.sua_loi(da, k, x, "", "", None, 1, lambda lan: None)
    it, nhieu = ke_hoach.gioi_han(c, True)
    assert it * 0.9 <= ke_hoach.so_tieng(ra) <= nhieu and ra.startswith(x) and not loi


def test_mau_chu_khong_lot_vao_hinh(moi_truong):
    web, q, _, tmp = moi_truong
    q.chung = lambda kq, lan, x: {**kq, "phong_cach": "flat cartoon, bold yellow text, dark blue background, golden letters"}
    assert den_ke_hoach(web, tmp)["chung"]["phong_cach"] == "flat cartoon, dark blue background"
