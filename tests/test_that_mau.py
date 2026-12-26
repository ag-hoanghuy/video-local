"""Ảnh, clip thật trong cảnh chữ; mẫu dựng sẵn; khung kênh; Qwen Edit. AI và bước xuất MP4 là giả."""

import io
import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from test_canh_chu import du_an, vat  # noqa: E402,F401
from test_studio import cho, den_ke_hoach, moi_truong, video  # noqa: E402,F401

from studio import bo_trang, cai_dat, canh_chu, chon_mau, khung_kenh, mau_dung, may, server, that  # noqa: E402
from studio.cong_cu import code, wan  # noqa: E402


def png(rong=640, cao=400, mau="red") -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (rong, cao), mau).save(b, "PNG")
    return b.getvalue()


def muc(*chu):
    return [{"chu": c, "phu": ""} for c in chu]


# ------------------------------------------------------------------ cảnh cần ảnh thật
def can_canh_1(q):
    """Qwen giả: cảnh đầu của video mẫu có ảnh chụp màn hình bên trong."""
    lan = []
    q.tim = lambda so, x: lan.append(1) or {"thay": "", "loai": "man_hinh" if len(lan) == 1 else "khong", "ta": "trang GitHub" if len(lan) == 1 else ""}
    return lan


def test_canh_can_anh_lam_sau_cung(moi_truong):
    web, q, cf, tmp = moi_truong
    lan = can_canh_1(q)
    d = den_ke_hoach(web, tmp)
    ma, c = d["ma"], d["canh"]
    assert [x["thieu"] for x in c] == [True, False, False] and c[0]["can_gi"] == "Ảnh chụp quán" and len(lan) == 1  # chỉ xem cảnh đồ họa
    assert [x["tu"] for x in c] == [0, 2, 8]
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "cho_tai" and "Cảnh 1 " in d["loi"] and not d["co_video"]
    assert [x["co_clip"] for x in d["canh"]] == [False, True, True]  # máy làm phần của máy trước
    so_viec = len(cf.prompts)
    r = web.put(f"/api/du-an/{ma}/canh/1/that?ten=a.png", content=png())
    assert r.status_code == 200 and r.json()["canh"][0]["that_ds"] == ["01.png"] and not r.json()["canh"][0]["thieu"]
    web.post(f"/api/du-an/{ma}/tiep")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong" and d["co_video"], d["loi"]
    assert len(cf.prompts) == so_viec  # cảnh đã xong không làm lại


def test_khong_can_thi_may_ve(moi_truong):
    web, q, _, tmp = moi_truong
    can_canh_1(q)
    ma = den_ke_hoach(web, tmp)["ma"]
    r = web.patch(f"/api/du-an/{ma}/canh/1/can", json={"can": False}).json()
    assert not r["canh"][0]["thieu"] and r["canh"][0]["can_tai_tay"]
    web.post(f"/api/du-an/{ma}/tao")
    assert cho(web, ma)["trang_thai"] == "xong"
    web.post(f"/api/du-an/{ma}/tim-anh")  # tìm lại cũng không đè ý người dùng
    d = cho(web, ma)
    assert d["trang_thai"] == "ke_hoach" and not d["canh"][0]["thieu"]


def test_tu_dong_thi_may_lam_thay(moi_truong):
    """Tự động: cảnh cần ảnh thật mà chưa gửi thì máy vẽ thay và báo ở cuối; người dùng tự bấm tìm thì vẫn chờ."""
    web, q, _, tmp = moi_truong
    can_canh_1(q)
    assert web.patch("/api/cai-dat", json={"tu_dong": True}).status_code == 200
    ma = web.put("/api/du-an?ten=a.mp4&tieng=vi&cho=1", content=video(tmp / "mau.mp4", 9).read_bytes()).json()["ma"]
    web.patch(f"/api/du-an/{ma}/yeu-cau", json={"yeu_cau": "quảng cáo trà sữa", "giong": "khong"})
    web.post(f"/api/du-an/{ma}/tiep")
    d = cho(web, ma, 120)
    assert d["trang_thai"] == "xong" and d["co_video"], d["loi"]
    assert not d["canh"][0]["thieu"] and any("Cảnh 1: video mẫu dùng ảnh" in x for x in d["chu_y"]), d["chu_y"]
    can_canh_1(q)
    web.post(f"/api/du-an/{ma}/tim-anh")
    assert cho(web, ma)["canh"][0]["thieu"]
    web.post(f"/api/du-an/{ma}/tao")
    assert cho(web, ma, 120)["trang_thai"] == "cho_tai"


def test_tai_len_khi_dang_lam(moi_truong, monkeypatch):
    """Đang làm cảnh khác thì vẫn tải ảnh cho cảnh đang chờ được, máy làm luôn; cảnh máy đang làm thì không cho đụng."""
    web, q, _, tmp = moi_truong
    can_canh_1(q)
    ma = den_ke_hoach(web, tmp)["ma"]
    cu = wan.lam

    def lam(c, nc):
        if c["so"] == 2 and not web.get(f"/api/du-an/{ma}").json()["canh"][0]["that_ds"]:
            assert web.put(f"/api/du-an/{ma}/canh/3/that?ten=a.png", content=png()).status_code == 409
            assert web.put(f"/api/du-an/{ma}/canh/1/that?ten=a.png", content=png()).status_code == 200
        return cu(c, nc)

    monkeypatch.setattr(wan, "lam", lam)
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma, 90)
    assert d["trang_thai"] == "xong", d["loi"]


def test_file_that_gioi_han_va_file_hong(moi_truong):
    web, _, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    u = f"/api/du-an/{ma}/canh/2/that"
    assert web.put(u + "?ten=a.png", content=b"khong phai anh").status_code == 409
    assert web.put(u + "?ten=a.exe", content=png()).status_code == 409
    for _ in range(that.TOI_DA):
        r = web.put(u + "?ten=a.png", content=png())
    c = r.json()["canh"][1]
    assert len(c["that_ds"]) == that.TOI_DA and c["cong_cu"] == "code"  # cảnh clip AI có ảnh thật thì thành cảnh chữ
    assert web.put(u + "?ten=a.png", content=png()).status_code == 409
    c = web.delete(u + "?ten=03.png").json()["canh"][1]
    assert "03.png" not in c["that_ds"] and len(c["that_ds"]) == that.TOI_DA - 1
    web.delete(u + "?ten=../clip.mp4")
    assert len(web.get(f"/api/du-an/{ma}").json()["canh"][1]["that_ds"]) == that.TOI_DA - 1


def test_du_an_cu_chi_tim_them(moi_truong):
    web, q, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    d = server.dp.lay(ma)
    for c in d.da["canh"]:
        for k in ("that", "can_tai"):
            c.pop(k, None)
    d.luu(da_tim=False)
    loi, viet = [c["loi"] for c in d.da["canh"]], q.dem.get("canh")
    can_canh_1(q)
    web.post(f"/api/du-an/{ma}/tim-anh")
    x = cho(web, ma)
    assert x["canh"][0]["thieu"] and x["canh"][0]["can_gi"] and [c["loi"] for c in x["canh"]] == loi and q.dem.get("canh") == viet


@pytest.mark.parametrize("o,ra", [([100, 200, 400, 300], [.1, .2, .4, .3]), ([0, 0, 1000, 1000], None), ([400, 200, 100, 300], None), ([1, 2], None), ([10, 10, 2000, 50], None)])
def test_o_khoanh(o, ra):
    assert that.o_dung(o) == ra


# ------------------------------------------------------------------ chia trang
def them_anh(d, c, *co):
    for rong, cao in co:
        that.cho_moi(d, c, ".png").parent.mkdir(parents=True, exist_ok=True)
        that.cho_moi(d, c, ".png").write_bytes(png(rong, cao))
    c["so_that"] = len(that.cac(d, c))


def test_anh_that_khong_qua_may_ve(du_an, monkeypatch):
    d, canh, thu_tu, trang = du_an
    c = canh[0]
    monkeypatch.setattr(may, "hoi_qwen", lambda *a, **k: thu_tu.append("xem") or {"thay": "a page", "man_hinh": True, "nhip": 1, "ten": "", "co_o": True, "o": [100, 100, 400, 200]})
    them_anh(d, c, (1280, 800))
    code.chuan_bi_hinh([c], d)
    assert thu_tu == ["nha_comfy", "xem", "nha_ollama"]
    code.lam(c, d)
    assert "that_01.png" in trang[0] and not c.get("du_phong") and c["xem_that"]["01.png"]["o"] == [.1, .1, .4, .2]
    assert that.cac(d, c)[0].read_bytes() == png(1280, 800)  # file gốc còn nguyên
    code.chuan_bi_hinh([c], d)
    assert len(thu_tu) == 3  # đã xem rồi thì thôi


def test_nhieu_anh_theo_tung_nhip(du_an):
    d, canh, _, _ = du_an
    c = {**canh[0], "khung": 30 * 16, "giay": 16, "loi": "Đầu tiên mở trang chủ lên xem thử. Sau đó bấm vào nút tải về máy. Cuối cùng chạy file cài đặt là xong việc. Mọi thứ đã sẵn sàng để dùng ngay."}
    n = len(canh_chu.tach_nhip(c))
    assert n > 1
    them_anh(d, c, (1280, 800), (500, 900))
    ds = bo_trang.chia(c, d)
    assert len(ds) == n and sum(len(t.get("anh", [])) for t in ds) == 2 and sum(t["n"]["khung"] for t in ds) == c["khung"]
    c["dung"] = {"mau": "so_sanh", "muc": [], "tay": True}  # người dùng bảo so sánh thì hai ảnh lên cùng một trang
    ds = bo_trang.chia(c, d)
    assert [t["mau"] for t in ds if t.get("mau")] == ["so_sanh"] and sum(t["n"]["khung"] for t in ds) == c["khung"]


def test_mau_thay_hinh_va_giu_du_khung(du_an):
    d, canh, thu_tu, trang = du_an
    c = canh[0]
    c["loi"], c["dung"] = "gửi video rồi viết yêu cầu rồi bấm tạo", {"mau": "buoc", "muc": muc("Gửi video", "Viết yêu cầu", "Bấm tạo")}
    assert bo_trang.can_ve(c, d) == [] and sum(t["n"]["khung"] for t in bo_trang.chia(c, d)) == c["khung"]
    code.chuan_bi_hinh([c], d)
    assert thu_tu == []  # không cần vẽ thì không đụng tới card
    code.lam(c, d)
    assert "Viết yêu cầu" in trang[0] and not c.get("du_phong")
    c["dung"]["muc"] = muc("Một mục")  # thiếu mục thì về hình máy vẽ
    assert bo_trang.can_ve(c, d) == [0]


# ------------------------------------------------------------------ chọn mẫu
DA = {"yeu_cau": "hướng dẫn cài đặt, chạy lệnh git pull", "chot": {"chu_the": "studio", "phai_co": [], "thong_tin": []}}
CANH = {"loi": "Chỉ có ba bước, gửi video, viết yêu cầu, rồi bấm tạo", "tieu_de": "Ba bước"}


@pytest.mark.parametrize("ten,ds,dat", [
    ("buoc", muc("Gửi video", "Viết yêu cầu", "Bấm tạo"), True), ("buoc", muc("Gửi video"), False),
    ("buoc", muc("Thuê diễn viên nổi tiếng", "Quay ngoài trời nắng"), False), ("so_lon", [{"chu": "95%", "phu": "hài lòng"}], False),
    ("lenh", muc("git pull"), True), ("lenh", muc("rm -rf thu_muc"), False)])
def test_khong_cho_bia_chu_vao_mau(ten, ds, dat):
    assert (chon_mau.loi(ten, ds, CANH, DA) == "") is dat


def test_mau_sai_mai_thi_bo_va_ghi_mau_con_thieu(moi_truong):
    web, q, _, tmp = moi_truong
    can_canh_1(q)
    q.tim = lambda so, x: {"thay": "", "loai": "khong", "ta": ""}
    q.mau = lambda so, x: {"canh": [{"so": s, "mau": "so_lon", "muc": [{"chu": "99%", "phu": "bịa"}], "thieu_mau": ""} for s in so]}
    d = den_ke_hoach(web, tmp)
    assert d["canh"][0]["dung"] == {"mau": "khong", "muc": []} and q.dem["mau"] == 3
    q.mau = lambda so, x: {"canh": [{"so": s, "mau": "khong", "muc": [], "thieu_mau": "bản đồ"} for s in so]}
    web.post(f"/api/du-an/{d['ma']}/ke-hoach", json={"yeu_cau": "khác", "giong": "khong", "giu_phong_cach": True, "giu_chuyen_dong": True})
    cho(web, d["ma"])
    assert "chưa có mẫu cho: bản đồ" in server.dp.lay(d["ma"]).nhat_ky.read_text(encoding="utf-8")


def test_nguoi_dung_doi_mau(moi_truong):
    web, q, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    u = f"/api/du-an/{ma}/canh/1"
    server.dp.lay(ma).da["canh"][0]["loi"] = "Mời bạn ghé quán, thử ly trà sữa"
    c = web.patch(u, json={"dung": {"mau": "danh_sach"}}).json()["canh"][0]
    assert c["dung"]["can_dien"] and c["dung"]["tay"]
    q.dien = lambda so, x: {"muc": muc("Ghé quán", "Thử ly trà sữa")}
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong" and [x["chu"] for x in d["canh"][0]["dung"]["muc"]] == ["Ghé quán", "Thử ly trà sữa"], d["loi"]
    c = web.patch(u, json={"dung": {"muc": muc("Một", "Hai", "Ba")}}).json()["canh"][0]
    assert c["dung"]["mau"] == "danh_sach" and len(c["dung"]["muc"]) == 3 and not c["xong"]
    assert web.patch(u, json={"dung": {"muc": muc("Một")}}).status_code == 409
    assert web.patch(u, json={"dung": {"mau": "la"}}).status_code == 409
    q.dien = lambda so, x: {"muc": []}  # không đủ dữ liệu: vẽ hình thay và nói rõ
    web.patch(u, json={"dung": {"mau": "dong_thoi_gian"}})
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong" and any("mẫu đã chọn" in x for x in d["chu_y"])
    assert not (web.patch(u, json={"dung": {"mau": ""}}).json()["canh"][0].get("dung") or {}).get("tay")


# ------------------------------------------------------------------ khung kênh
def test_khung_kenh_luu_va_bat_tat(moi_truong):
    web, _, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    assert web.patch(f"/api/du-an/{ma}/khung", json={"khung": True}).status_code == 409  # chưa điền gì
    r = web.patch("/api/khung", json={"ten": " Kênh   của tôi ", "mau": "#112233"}).json()
    assert r["ten"] == "Kênh của tôi" and web.patch("/api/khung", json={"mau": "đỏ"}).status_code == 400
    assert web.put("/api/khung/anh?ten=a.png", content=png()).json()["nguoi"] and web.get("/api/khung/anh").status_code == 200
    assert web.put("/api/khung/anh?ten=a.png", content=b"x").status_code == 409
    assert not web.delete("/api/khung/anh").json()["nguoi"] and web.get("/api/khung/anh").status_code == 404
    d = server.dp.lay(ma)
    for c in d.da["canh"]:
        c["xong"] = True
    x = web.patch(f"/api/du-an/{ma}/khung", json={"khung": True}).json()
    assert x["khung"] and [c["xong"] for c in x["canh"]] == [False, True, True]  # chỉ dựng lại cảnh chữ
    assert khung_kenh.vung(d.da)[1] > 0
    assert khung_kenh.co() and not den_ke_hoach(web, tmp)["khung"]  # máy còn lưu tên kênh, video mới vẫn không có khung


def test_phu_de_du_chu_dung_gio():
    chu = "Chỉ có ba bước, gửi video mẫu, viết yêu cầu, rồi bấm tạo video là xong."
    gio = khung_kenh.gio_chu(chu, 5.0)
    assert " ".join(g[0] for g in gio) == chu and gio[0][1] == 0 and abs(gio[-1][2] - 5) < .01
    assert all(a[2] <= b[1] + .002 for a, b in zip(gio, gio[1:]))
    cum = khung_kenh.cum_phu_de(gio)
    assert [g for c in cum for g in c] == gio and all(len(c) <= khung_kenh.CUM + 1 for c in cum)


def test_trang_khung_thoat_ky_tu(monkeypatch, tmp_path):
    t = {"rong": 1080, "cao": 1920, "fps": "30", "giay": 3, "muc": "<b>", "dau_video": True, "tien": [1, 3], "ten": "<script>x", "dong_duoi": "a & b",
         "mau": "#e8622c", "nguoi": 0, "phu_de": [[("<i>", 0.1, 0.5)]]}
    h = khung_kenh.trang(t, False)
    assert "<script>x" not in h and "<i>" not in h.split('id="pd"')[1].split("</div>")[0] and "a &amp; b" in h


# ------------------------------------------------------------------ Qwen Edit
@pytest.fixture
def ve_gia(monkeypatch, tmp_path):
    from custom_tools.comfyui_local import image_tool as it

    goi = []

    def gia(ten, hong=False):
        def chay(self, output_path, **k):
            goi.append(ten)
            return {"success": False, "error": "hết bộ nhớ"} if hong else (Path(output_path).write_bytes(png()), {"success": True, "output_path": output_path})[1]
        return chay

    monkeypatch.setenv("STUDIO_OUT", str(tmp_path))
    monkeypatch.setattr(it.LocalFlux2ImageGeneratorTool, "_run", gia("flux"))
    monkeypatch.setattr(it.LocalQwenImageEditTool, "_run", gia("qwen"))
    monkeypatch.setattr(wan, "co_qwen_edit", lambda: True)
    nc = SimpleNamespace(da={"rong": 1080, "cao": 1920}, nhat_ky=tmp_path / "nk.txt", dung=lambda: False)
    return nc, goi, lambda: monkeypatch.setattr(it.LocalQwenImageEditTool, "_run", gia("qwen", True)), tmp_path


def test_qwen_edit_chi_ve_hinh_co_anh_chuan(ve_gia):
    nc, goi, _, tm = ve_gia
    wan._anh(nc, tm / "a.png", "x", [])
    wan._anh(nc, tm / "a.png", "x", [tm / "chuan.png"])
    cai_dat.luu({"ve": "flux"})
    wan._anh(nc, tm / "a.png", "x", [tm / "chuan.png"])
    assert goi == ["flux", "qwen", "flux"]


def test_qwen_edit_loi_thi_ve_flux(ve_gia):
    nc, goi, hong, tm = ve_gia
    hong()
    for _ in range(4):
        wan._anh(nc, tm / "a.png", "x", [tm / "chuan.png"])
    assert goi == ["qwen", "flux"] * 2 + ["flux"] * 2 and "hết bộ nhớ" in nc.nhat_ky.read_text(encoding="utf-8")


def test_chua_co_model_qwen_edit(ve_gia, monkeypatch):
    nc, goi, _, tm = ve_gia
    monkeypatch.setattr(wan, "co_qwen_edit", lambda: False)
    wan._anh(nc, tm / "a.png", "x", [tm / "chuan.png"])
    assert goi == ["flux"]


# ------------------------------------------------------------------ mẫu
def test_moi_mau_co_du_khai_bao():
    assert len(mau_dung.doc()) == 10
    for ten, m in mau_dung.doc().items():
        assert m.TEN and m.IT <= m.NHIEU and m.KIEU >= 2 and m.ANH, ten


def test_lenh_so_sanh_hai_model(moi_truong, monkeypatch, capsys):
    sys.path.insert(0, str(ROOT / "tools"))
    import so_sanh_ve

    web, _, cf, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    web.post(f"/api/du-an/{ma}/tao")
    assert cho(web, ma, 90)["trang_thai"] == "xong"
    truoc = {p: p.stat().st_mtime_ns for p in (server.dp.lay(ma).goc / "canh").rglob("*") if p.is_file()}
    monkeypatch.setattr(sys, "argv", ["x", ma, "2"])
    assert so_sanh_ve.main() == 2 and "setup.bat edit" in capsys.readouterr().out  # chưa tải model
    monkeypatch.setattr(wan, "co_qwen_edit", lambda: True)
    monkeypatch.setattr(wan, "_anh_qwen", wan._anh_qwen)
    monkeypatch.setattr(cai_dat, "doc", cai_dat.doc)  # trả lại sau test
    assert so_sanh_ve.main() == 0, capsys.readouterr().out
    assert len(list((server.dp.lay(ma).goc / "so_sanh").glob("canh_02_*.png"))) == 2
    assert {p: p.stat().st_mtime_ns for p in truoc} == truoc
