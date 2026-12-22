"""Studio: bảng quy tắc, chặn số tự bịa, và cả luồng web với AI giả (không cần card, model hay mạng)."""

import json
import re
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from fake_comfyui import FakeComfyUI  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from studio import cong_cu, dieu_phoi, giong, ke_hoach, kiem_tra, may, server  # noqa: E402
from studio.cong_cu import code, wan  # noqa: E402
from studio.du_an import DuAn  # noqa: E402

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
    """Trả lời /api/chat theo đúng các cảnh được hỏi; `hong` lần đầu trả chữ không phải JSON."""

    def __init__(self, hong=0):
        self.hong, self.hoi = hong, []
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
                gia.hoi.append(x)
                if gia.hong:
                    gia.hong -= 1
                    return self.tra({"message": {"content": "xin lỗi"}})
                if "nhan_vat" in x["format"]["properties"]:
                    kq = {"ten": "Trà sữa Mây", "nhan_vat": "a young Vietnamese woman, white shirt", "boi_canh": "Hanoi cafe",
                          "san_pham": "milk tea", "phong_cach": "warm light"}
                else:
                    so = [int(s) for s in re.findall(r'"so": (\d+)', x["messages"][1]["content"])]
                    kq = {"canh": [{"so": s, "ten": f"Cảnh {s}", "loi": "Mời bạn", "anh": f"scene {s}", "chuyen_dong": "she smiles",
                                    "co_nguoi": True, "mau": "tieu_de", "tieu_de": "Trà sữa", "dong": ["Giảm 50%"]} for s in so]}
                self.tra({"message": {"content": json.dumps(kq)}})

        self.sv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.sv.server_address[1]}"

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
    monkeypatch.setattr(may, "co_hyperframes", lambda: True)
    monkeypatch.setattr(code, "lam", lambda c, nc: nc.chuan_hoa([video(nc.thu_muc(c) / "render.mp4", c["giay"] + 0.2)], c))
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
    assert c["dong"] == ["Rẻ nhất"] and c["mau"] == "danh_sach" and c["canh_bao"]
    ke_hoach.dien(c, {**x, "tieu_de": "3 bước pha trà"}, "trà sữa giá 29.000đ")
    assert c["tieu_de"] == "3 bước pha trà" and "canh_bao" not in c


# ------------------------------------------------------------------ mẫu cảnh chữ
def test_mau_canh_du_cho_dien_va_thoat_html():
    da = {"rong": 1080, "cao": 1920, "fps": "30", "giu_phong_cach": True}
    for mau in ke_hoach.MAU:
        t = code.dung_html({"khung": 90, "mau": mau, "ten": "x", "tieu_de": "<script>{{GIAY}}", "dong": ["A: 10%", "B: 5%"],
                            "mau_sac": ["#ffffff"]}, da, None)
        assert "<script>{{" not in t and "&lt;script&gt;{{GIAY}}" in t
        assert not re.search(r"\{\{(?!GIAY\}\}<)", t.replace("&lt;script&gt;{{GIAY}}", ""))


def test_mau_chu_luon_doc_duoc():
    for nen in ("#ffffff", "#000000", "#808080", "#ffb703", "#c23b2b"):
        m = code.chon_mau([nen, "#7f7f7f"])
        assert code.tuong_phan(m["chu"], nen) >= 4.5 and code.tuong_phan(m["tren_nhan"], m["nhan"]) >= 4.5


def test_ti_le():
    assert wan.ti_le(1080, 1920) == "9:16" and wan.ti_le(1080, 1350) == "3:4" and wan.ti_le(1920, 1080) == "16:9"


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
    assert d["canh"][0]["loi"] == "Mời bạn" and d["canh"][1]["loi"] == ""  # cảnh gốc không nói thì không có lời
    assert d["canh"][0]["dong"] == []  # "Giảm 50%" là số bịa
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
    assert sum("SaveImage" in w for w in wf) == 3  # nhân vật và hai cảnh
    # làm lại một cảnh: chỉ cảnh đó chạy lại
    web.post(f"/api/du-an/{ma}/canh/3/lam-lai")
    assert cho(web, ma)["trang_thai"] == "xong"
    assert len(cf.prompts) - len(wf) == 2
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
    assert len(q.hoi) == 4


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
    tm = d.goc / "giong"
    tm.mkdir()
    ten = dieu_phoi.make_voice.clip_name(1, "Mời bạn", "vieneu:" + dieu_phoi.make_voice.VIENEU_VOICES["nu"], "", ".wav")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=duration=1", str(tm / ten)], check=True)
    web.post(f"/api/du-an/{ma}/tao")
    kq = cho(web, ma)
    assert kq["trang_thai"] == "xong", kq["loi"]
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(d.goc / "xuat/video.mp4")],
                       capture_output=True, text=True).stdout.split()
    assert r == ["video", "audio"]
    assert "00:00:00,150 --> 00:00:01," in (d.goc / "xuat/capcut/phu_de.srt").read_text(encoding="utf-8-sig")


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
