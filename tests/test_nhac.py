"""Nhạc nền: tải kho, chọn bài, ghép nhạc nhỏ xuống khi có lời. Không dùng mạng hay model thật."""

import json
import re
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from test_studio import cho, den_ke_hoach, moi_truong, video  # noqa: F401

from studio import cai_dat, dieu_phoi, may, nhac, server
from studio.du_an import DuAn


def am(p: Path, giay: float, tan=440, to="0.2") -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={tan}:duration={giay}", "-af", f"volume={to}", str(p)], check=True)
    return p


def kho_nhac(so=20, giay=3) -> list[dict]:
    """Bỏ nhạc giả vào `so` bài đầu của kho."""
    mau = am(nhac.thu_muc() / "mau.mp3", giay).read_bytes()
    for b in nhac.danh_sach()[:so]:
        (nhac.thu_muc() / b["id"]).write_bytes(mau)
    return nhac.danh_sach()[:so]


def do(p: Path, a: float, b: float, tan: int) -> float:
    """Độ to (dB) của một tần số trong một đoạn."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-ss", str(a), "-t", str(b - a), "-i", str(p), "-af", f"bandpass=f={tan}:w=60,bandpass=f={tan}:w=60,volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    return float(re.search(r"mean_volume: (-?[\d.]+)", r)[1])


def dai(p: Path) -> float:
    return may.thong_tin(p)["dai"]


# ------------------------------------------------------------------ ghép
def test_nhac_nho_khi_co_loi(tmp_path):
    hinh, loi = video(tmp_path / "h.mp4", 10), am(tmp_path / "loi.wav", 3, 1500, "1")
    cau = [{"file": loi, "start": 3.0, "speed": 1.0, "dai": 3.0}]
    dieu_phoi.make_voice.mix(hinh, cau, tmp_path / "co_loi.mp4", 10)
    bai = am(tmp_path / "bai.mp3", 4)  # ngắn hơn video: phải lặp
    muc = {}
    for to in nhac.TO:
        ra = tmp_path / f"{to}.mp4"
        nhac.ghep(tmp_path / "co_loi.mp4", bai, cau, 10, to, ra, tmp_path / f"{to}.m4a")
        assert abs(dai(ra) - 10) < 0.1
        muc[to] = do(ra, 1, 2.5, 440), do(ra, 3.3, 5.7, 440), do(ra, 7, 7.8, 440)
    truoc, trong, sau = muc["vua"]
    assert 7.5 < truoc - trong < 10.5 and abs(truoc - sau) < 1.5, muc  # nhỏ đúng lúc có lời, hết lời to lại, lặp không bị hụt
    assert muc["nho"][0] < truoc - 3.5 and muc["to"][0] > truoc + 3.5
    assert do(tmp_path / "vua.mp4", 3.3, 5.7, 1500) > trong + 12  # lời luôn rõ hơn nhạc
    assert abs(do(tmp_path / "vua.mp4", 3.3, 5.7, 1500) - do(tmp_path / "co_loi.mp4", 3.3, 5.7, 1500)) < 1  # giọng giữ nguyên độ to
    assert do(tmp_path / "vua.mp4", 9.7, 10, 440) < truoc - 10  # cuối video nhỏ dần
    assert abs(do(tmp_path / "vua.m4a", 1, 2.5, 440) - do(tmp_path / "vua.m4a", 3.3, 5.7, 440)) < 1  # bản cho CapCut không nhỏ theo lời
    assert not list(tmp_path.glob("*.tam.*"))


def test_bai_to_nho_khac_nhau_ghep_ra_nhu_nhau(tmp_path):
    hinh, kq = video(tmp_path / "h.mp4", 6), []
    for i, to in enumerate(("0.2", "0.9")):
        nhac.ghep(hinh, am(tmp_path / f"{i}.wav", 8, to=to), [], 6, "vua", tmp_path / f"{i}.mp4", tmp_path / f"{i}.m4a")
        kq.append(do(tmp_path / f"{i}.mp4", 1, 3, 440))
    assert abs(kq[0] - kq[1]) < 1.5, kq


def test_nhieu_cau_gan_nhau_thi_gop():
    cau = [{"start": s, "dai": 1.0} for s in (0.1, 1.3, 2.6, 8.0)]
    assert [(round(a, 2), round(b, 2)) for a, b in nhac.doan_loi(cau)] == [(-0.15, 4.1), (7.75, 9.5)]


# ------------------------------------------------------------------ chọn bài
def test_qwen_chon_bai_it_dung_len_truoc(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_OUT", str(tmp_path / "kho"))
    ds = kho_nhac()
    khac = DuAn.moi("khac", "vi")
    khac.luu(nhac={"bai": ds[11]["id"], "to": "vua"})
    d = DuAn.moi("nay", "vi")
    d.luu(yeu_cau="Giới thiệu phần mềm")
    hoi = []

    def viet(he, cau, khuon, kiem, dung, **k):
        hoi.append(cau)
        for sai in ([1, 1, 2, 3, 4], [0, 1, 2, 3, 4], [1, 2]):
            with pytest.raises(ValueError):
                kiem({"bai": sai})
        kq = {"bai": [12, 13, 14, 15, 16]}
        kiem(kq)
        return kq

    monkeypatch.setattr(may, "viet_qwen", viet)
    assert nhac.goi_y(d.da) == [ds[i]["id"] for i in (12, 13, 14)]
    assert "Giới thiệu phần mềm" in hoi[0] and "20. Deuces" in hoi[0]


def test_qwen_hong_thi_chon_theo_chu(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_OUT", str(tmp_path / "kho"))
    kho_nhac()
    monkeypatch.setattr(may, "viet_qwen", lambda *a, **k: (_ for _ in ()).throw(may.LoiStudio("hỏng")))
    kieu = {b["id"]: b["kieu"] for b in nhac.danh_sach()}
    for yc, can in (("Giới thiệu phần mềm lập trình", "Công nghệ, sôi động"), ("Quán cà phê sang trọng", "Sang, thư giãn"), ("kem đánh răng", "Vui tươi")):
        assert [kieu[x] for x in nhac.goi_y({"yeu_cau": yc})] == [can] * 3
    monkeypatch.setattr(may, "viet_qwen", lambda *a, **k: (_ for _ in ()).throw(may.DaDung()))
    with pytest.raises(may.DaDung):  # người dùng bấm Dừng
        nhac.goi_y({"yeu_cau": "x"})


def test_goi_y_chi_lay_bai_co_tren_may():
    ds = kho_nhac(4)
    assert nhac.goi_y_cua({"nhac_goi_y": ["Deuces.mp3", ds[2]["id"]]}) == [ds[2]["id"]]
    assert nhac.tim("../nhac.yaml") is None and nhac.tim("Deuces.mp3") is None


# ------------------------------------------------------------------ tải kho
def test_tai_kho(tmp_path, monkeypatch):
    mau = am(tmp_path / "m.mp3", 3).read_bytes()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            hong, cut = "Hustle" in self.path, "Deuces" in self.path
            self.send_response(404 if hong else 200)
            self.send_header("Content-Length", str(0 if hong else len(mau)))
            self.end_headers()
            if not hong:
                self.wfile.write(mau[:500] if cut else b"<html>" * (len(mau) // 6) + b" " * (len(mau) % 6) if "Cipher" in self.path else mau)

    sv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=sv.serve_forever, daemon=True).start()
    monkeypatch.setitem(nhac._kho(), "duong_dan", f"http://127.0.0.1:{sv.server_address[1]}/")
    assert sorted(nhac.tai()) == ["Cipher", "Deuces", "Hustle"]  # bài lỗi, đứt, không phải nhạc thì báo; bài khác vẫn tải
    assert sum(b["co"] for b in nhac.danh_sach()) == 17 and not list(nhac.thu_muc().glob("*.part"))
    sv.shutdown()


# ------------------------------------------------------------------ cả luồng trên web
def test_chon_nhac_roi_xuat(moi_truong):
    web, q, _, tmp = moi_truong
    ds = kho_nhac()
    d = den_ke_hoach(web, tmp)
    ma, g = d["ma"], f"/api/du-an/{d['ma']}"
    assert d["trang_thai"] == "ke_hoach" and len(d["nhac_goi_y"]) == 3 and "nhac" not in d
    web.post(g + "/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong" and not d.get("nhac_ban"), d["loi"]  # không tự động thì không tự thêm nhạc
    luc = [c["clip_luc"] for c in d["canh"]]

    assert web.patch(g + "/nhac", json={"bai": "../../x.mp3"}).status_code == 409
    assert web.patch(g + "/nhac", json={"bai": ds[0]["id"], "to": "rat_to"}).status_code == 400
    d = web.patch(g + "/nhac", json={"bai": ds[0]["id"]}).json()
    assert d["nhac"] == {"bai": ds[0]["id"], "to": "vua", "may": False} and d["chua_xuat"]
    web.post(g + "/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong" and [c["clip_luc"] for c in d["canh"]] == luc  # chỉ ghép lại tiếng
    assert list(d["nhac_ban"]) == ["ban_02.mp4"] and "Kevin MacLeod" in d["nhac_ban"]["ban_02.mp4"]["nguon"] and "By Attribution 4.0" in d["nhac_ban"]["ban_02.mp4"]["nguon"]
    x = DuAn(ma).goc / "xuat"
    assert do(x / "ban_02.mp4", 1, 3, 440) > -40
    assert {"nhac_nen.m4a", "ghi_nguon_nhac.txt"} <= {p.name for p in (x / "capcut").iterdir()}

    (nhac.thu_muc() / ds[0]["id"]).unlink()  # bài bị xóa khỏi máy: vẫn ra video, có báo
    server.dp.lay(ma).danh_dau()
    web.post(g + "/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong" and any("chưa có nhạc nền" in c for c in d["chu_y"]) and "ban_03.mp4" not in d["nhac_ban"]

    d = web.patch(g + "/nhac", json={"bai": ""}).json()
    web.post(g + "/tao")
    d = cho(web, ma)
    assert not (x / "capcut" / "nhac_nen.m4a").exists() and not any("nhạc nền" in c for c in d["chu_y"])
    assert web.post(g + "/nhan-ban").json()["nhac_ban"] == {}


def test_tu_dong_dung_bai_goi_y(moi_truong):
    web, q, _, tmp = moi_truong
    kho_nhac()
    d = den_ke_hoach(web, tmp)
    cai_dat.luu({"tu_dong": True})
    web.post(f"/api/du-an/{d['ma']}/tao")
    d = cho(web, d["ma"])
    assert d["trang_thai"] == "xong" and d["nhac"] == {"bai": d["nhac_goi_y"][0], "to": "vua", "may": True} and d["nhac_ban"]
    # người dùng bỏ nhạc thì chế độ tự động không thêm lại
    web.patch(f"/api/du-an/{d['ma']}/nhac", json={"bai": ""})
    web.post(f"/api/du-an/{d['ma']}/tao")
    d = cho(web, d["ma"])
    assert d["nhac"]["bai"] == "" and "ban_02.mp4" not in d["nhac_ban"]


def test_nhac_cua_toi(moi_truong):
    web, _, _, tmp = moi_truong
    bai = am(tmp / "a.mp3", 6).read_bytes()
    r = web.put("/api/nhac", params={"ten": "../../Nhạc quán.mp3"}, content=bai).json()
    assert r["moi"] == "cua_toi/Nhạc quán.mp3" and (nhac.thu_muc() / "cua_toi" / "Nhạc quán.mp3").is_file()
    assert web.get("/api/nhac/nghe", params={"id": r["moi"]}).content == bai
    assert web.get("/api/nhac/nghe", params={"id": "../kho/x"}).status_code == 404
    assert "cùng tên" in web.put("/api/nhac", params={"ten": "Nhạc quán.mp3"}, content=bai).json()["loi"]
    assert web.put("/api/nhac", params={"ten": "a.exe"}, content=bai).status_code == 409
    assert "Không đọc được" in web.put("/api/nhac", params={"ten": "b.mp3"}, content=b"khong phai nhac").json()["loi"]
    assert "ngắn quá" in web.put("/api/nhac", params={"ten": "c.mp3"}, content=am(tmp / "c.mp3", 2).read_bytes()).json()["loi"]
    assert [p.name for p in (nhac.thu_muc() / "cua_toi").iterdir()] == ["Nhạc quán.mp3"]
    assert web.delete("/api/nhac", params={"id": "Carefree.mp3"}).status_code == 409
    assert not any(b["rieng"] for b in web.delete("/api/nhac", params={"id": r["moi"]}).json()["bai"])
    assert json.dumps(web.get("/api/nhac").json())


def test_file_im_lang_thi_bao_chu_khong_treo(tmp_path):
    im = am(tmp_path / "im.wav", 3, to="0")
    with pytest.raises(may.LoiStudio, match="không có tiếng"):
        nhac.ghep(video(tmp_path / "h.mp4", 4), im, [], 4, "vua", tmp_path / "ra.mp4", tmp_path / "ra.m4a")


def test_dang_ghi_kich_ban_van_xem_duoc(moi_truong, monkeypatch):
    """Trang hỏi trạng thái đúng lúc máy ghi kịch bản mới (nhiều cảnh hơn) thì không được báo mất dự án."""
    web, _, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    d, cua, moi = server.dp.lay(ma), server.cau_doc.cua, []

    def chen(da):
        kq = cua(da)
        moi.append({**d.da["canh"][-1], "so": 90 + len(moi)})
        d.da["canh"] = [*d.da["canh"], moi[-1]]
        return kq

    monkeypatch.setattr(server.cau_doc, "cua", chen)
    r = web.get(f"/api/du-an/{ma}")
    assert r.status_code == 200 and moi and len(r.json()["canh"]) == 3


def test_vua_xong_luc_dang_hoi_thi_trang_thai_khong_lech(moi_truong, monkeypatch):
    """Máy chạy xong đúng lúc trang đang hỏi: không được trả "đang phân tích" mà lại "không còn chạy"."""
    web, _, _, tmp = moi_truong
    d = server.dp.lay(den_ke_hoach(web, tmp)["ma"])

    def xong(da):
        d.da["trang_thai"] = "ke_hoach"
        return []

    monkeypatch.setattr(nhac, "goi_y_cua", xong)
    d.da["trang_thai"] = "lap"
    x = web.get(f"/api/du-an/{d.ma}").json()
    assert (x["trang_thai"], x["dang_chay"]) == ("lap", True)
    x = web.get(f"/api/du-an/{d.ma}").json()
    assert (x["trang_thai"], x["dang_chay"]) == ("ke_hoach", False)


# ------------------------------------------------------------------ nghe thử cùng video
def test_do_loi_tu_tieng(tmp_path):
    hinh, loi = video(tmp_path / "h.mp4", 8), am(tmp_path / "loi.wav", 2, 1500, "1")
    assert nhac.do_loi(hinh, 8) == []
    dieu_phoi.make_voice.mix(hinh, [{"file": loi, "start": s, "speed": 1.0} for s in (0.0, 5.0)], tmp_path / "v.mp4", 8)
    assert [(round(c["start"]), round(c["dai"])) for c in nhac.do_loi(tmp_path / "v.mp4", 8)] == [(0, 2), (5, 2)]


def test_nghe_thu_khong_chong_nhac_cu(moi_truong, monkeypatch):
    web, _, _, tmp = moi_truong
    ds = kho_nhac(2, 10)
    am(nhac.thu_muc() / "b.mp3", 10, 900).replace(nhac.thu_muc() / ds[1]["id"])  # bài 1 là 440 Hz, bài 2 là 900 Hz, lời là 2000 Hz
    loi = am(tmp / "loi.wav", 3, 2000, "1")
    monkeypatch.setattr(dieu_phoi, "giong", lambda d, tong: [{"file": loi, "start": 2.0, "speed": 1.0, "dai": 3.0, "text": "xin chào", "so": 1, "canh": [1]}])
    d = den_ke_hoach(web, tmp)
    ma, g = d["ma"], f"/api/du-an/{d['ma']}"
    x = DuAn(ma).goc / "xuat"
    chon = lambda bai, to="vua": web.patch(g + "/nhac", json={"bai": bai, "to": to})  # noqa: E731

    def thu(ban):
        r = web.post(g + "/nhac/thu", json={"ban": ban})
        assert r.status_code == 200, r.text
        assert web.get(f"{g}/tep/{r.json()['tep']}").status_code == 200
        return DuAn(ma).goc / r.json()["tep"]

    web.post(g + "/tao")
    assert cho(web, ma)["trang_thai"] == "xong"
    chon(ds[0]["id"])
    a = thu("ban_01.mp4")
    luc = a.stat().st_mtime_ns
    assert do(a, 0.5, 1.5, 440) > -45 and do(a, 0.5, 1.5, 440) - do(a, 2.5, 4.5, 440) > 6 and do(a, 2.5, 4.5, 2000) > -30
    assert thu("ban_01.mp4") == a and a.stat().st_mtime_ns == luc  # chọn như cũ thì khỏi ghép lại
    d = web.get(g).json()
    assert d["ban_xuat"] == ["ban_01.mp4"] and d["chua_xuat"] and "moc_ban" not in d  # nghe thử không thành bản mới

    web.post(g + "/tao")
    d = cho(web, ma)
    assert d["nhac_ban"]["ban_02.mp4"]["bai"] == ds[0]["id"] and (x / "ban_02.loi.m4a").is_file() and d["ban_xuat"] == ["ban_01.mp4", "ban_02.mp4"]
    for s, e, tan in ((0.5, 1.5, 440), (2.5, 4.5, 440), (2.5, 4.5, 2000), (6, 6.8, 440)):
        assert abs(do(a, s, e, tan) - do(x / "ban_02.mp4", s, e, tan)) < 1  # nghe thử giống bản xuất

    cu = do(a, 0.5, 1.5, 440)
    chon(ds[1]["id"])
    b = thu("ban_02.mp4")
    assert do(b, 0.5, 1.5, 900) > -45 and do(b, 0.5, 1.5, 440) < cu - 15  # chỉ còn bài mới
    assert [p.name for p in b.parent.iterdir()] == [b.name]
    chon("")
    c = thu("ban_02.mp4")
    assert do(c, 0.5, 1.5, 440) < -60 and do(c, 2.5, 4.5, 2000) > -30  # bỏ nhạc thì còn mỗi lời

    assert web.post(g + "/nhac/thu", json={"ban": "../x.mp4"}).status_code == 409
    dd = server.dp.lay(ma)
    dd.luu(moc_ban={})  # bản có nhạc xuất từ trước khi có phần nghe thử
    assert "Cập nhật video một lần" in web.post(g + "/nhac/thu", json={"ban": "ban_02.mp4"}).json()["loi"]


def test_nghe_thu_video_khong_loi(moi_truong):
    web, _, _, tmp = moi_truong
    ds = kho_nhac(2, 10)
    ma = den_ke_hoach(web, tmp)["ma"]
    g = f"/api/du-an/{ma}"
    web.patch(g + "/nhac", json={"bai": ds[0]["id"]})
    web.post(g + "/tao")
    cho(web, ma)
    x = DuAn(ma).goc
    assert not list((x / "xuat").glob("*.m4a"))
    web.patch(g + "/nhac", json={"to": "nho"})
    p = x / web.post(g + "/nhac/thu", json={"ban": "ban_01.mp4"}).json()["tep"]
    assert 3 < do(x / "xuat/ban_01.mp4", 1, 3, 440) - do(p, 1, 3, 440) < 6.5  # nhỏ hơn đúng 5 dB, không cộng dồn
