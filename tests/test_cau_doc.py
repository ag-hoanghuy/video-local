"""Câu đọc chạy qua nhiều cảnh, soát cả bài lời, và màn sửa từng cảnh (AI giả, không cần card hay mạng)."""

import json
import subprocess
import time

import pytest

from studio import canh_chu, cau_doc, dieu_phoi, giong, ke_hoach, khung_kenh, may, server
from studio.du_an import DuAn
from test_studio import cho, den_ke_hoach, moi_truong  # noqa: F401


def canh(*moc):
    return [{"so": i + 1, "giay": round(b - a, 2)} for i, (a, b) in enumerate(zip(moc, moc[1:]))]


NHANH = canh(0, 1.0, 2.27, 3.43, 5.0, 6.8, 8.27, 9.2, 12.97, 14.07, 15.0, 15.73, 17.8, 19.3, 20.9, 23.5, 25.3, 27.9, 29.1, 29.77, 31.2, 34.9, 35.47, 37.9, 40.26, 41.13)
loi = lambda *x: [{"start": a, "end": b, "text": t} for a, b, t in x]


def du_canh(cs, ds):
    assert [s for k in ds for s in k["canh"]] == [c["so"] for c in cs]  # đủ cảnh, đúng thứ tự
    assert abs(sum(k["giay"] for k in ds) - sum(c["giay"] for c in cs)) < 0.1


# ------------------------------------------------------------------ gom cảnh
def test_video_cat_nhanh():
    ds = cau_doc.chia(NHANH, loi((0.1, 3.3, "Bạn làm video bằng tay à?"), (3.5, 8.2, "Có cách khác nhanh hơn."), (8.4, 15.6, "Công cụ này viết hình bằng code."),
                                 (15.9, 23.4, "Chữ lúc nào cũng rõ."), (23.6, 31.1, "Sửa một dòng là xong."), (31.3, 41, "Thử ngay hôm nay nhé.")))
    du_canh(NHANH, ds)
    assert [k["canh"][0] for k in ds] == [1, 4, 7, 12, 16, 21]
    assert ds[0]["hoi"] and not ds[1]["hoi"]
    assert all(ke_hoach.gioi_han(k, True)[1] >= 10 for k in ds)  # đủ chỗ cho một câu trọn; mỗi cảnh một câu thì chỉ được 4 đến 6 tiếng


def test_video_cat_cham():
    cs = canh(0, 6, 13, 19, 27)
    ds = cau_doc.chia(cs, loi((0.3, 5.5, "Một."), (6.4, 12, "Hai."), (13.5, 18, "Ba."), (19.5, 26, "Bốn.")))
    du_canh(cs, ds)
    assert [k["canh"] for k in ds] == [[1], [2], [3], [4]]


def test_video_khong_ai_noi():
    ds = cau_doc.chia(NHANH, [])
    du_canh(NHANH, ds)
    assert all(2 <= k["giay"] <= cau_doc.DAI for k in ds) and len(ds) < len(NHANH) / 2


def test_dau_muc_luon_mo_cau_moi():
    ds = cau_doc.chia(NHANH, [], {1, 7, 20})
    assert {1, 7, 20} <= {k["so"] for k in ds}


def test_du_an_cu_moi_canh_mot_cau():
    da = {"canh": [{"so": 1, "giay": 2, "loi": "a", "noi": 1.5}, {"so": 2, "giay": 3, "loi": "b"}]}
    assert [(k["canh"], k["loi"]) for k in cau_doc.cua(da)] == [([1], "a"), ([2], "b")]
    cau_doc.dat(da, 2, "câu mới")
    assert da["canh"][1]["loi"] == "câu mới" and da["canh"][0]["loi"] == "a"


def test_chia_loi_khong_mat_chu():
    x = "Máy pha hỏng rồi, khách đứng chờ dài cả con hẻm mà chủ quán vẫn chưa tới."
    for giay in ([1, 1, 1], [0.5, 4], [3]):
        ra = cau_doc.chia_loi(x, giay)
        assert len(ra) == len(giay) and " ".join(filter(None, ra)) == x
    assert cau_doc.chia_loi(x, [1, 3])[0] == "Máy pha hỏng rồi,"
    assert cau_doc.chia_loi("", [1, 1]) == ["", ""]


@pytest.mark.parametrize("cau, cut", [("Công cụ này giúp bạn và", 1), ("Vẽ hình bằng code,", 1), ("Bạn chỉ cần gõ một lệnh.", 0), ("Đây là gì?", 0)])
def test_cau_cut(cau, cut):
    assert bool(ke_hoach.CUT.search(cau)) == bool(cut)


def test_ve_ngan_nhac_lai():
    assert ke_hoach.cau_trung("Lệnh đây nhé, gõ vào đi.", [(1, "Mở máy lên. Lệnh đây nhé.")])[0] == 1
    assert ke_hoach.cau_trung("Quán Trà Sữa Mây.", [(1, "Quán Trà Sữa Mây.")], "quảng cáo Quán Trà Sữa Mây") == (0, "")


def test_phu_de_chi_hien_phan_dang_doc():
    gio = khung_kenh.gio_chu("Máy pha hỏng rồi, khách đứng chờ dài cả con hẻm mà chủ quán vẫn chưa tới.", 6)
    cum = khung_kenh.cum_phu_de(gio)
    cau = {"canh": [1, 2], "start": 0.15, "dai": 6, "text": " ".join(x for x, _, _ in gio)}
    srt = dieu_phoi.dong_srt([cau], 10)
    assert len(srt) == len(cum) > 1 and " ".join(x for _, _, x in srt) == cau["text"]
    assert all(a < b for a, b, _ in srt)


# ------------------------------------------------------------------ viết lời
def test_soat_ca_bai(moi_truong):  # noqa: F811
    """Hai câu khác chữ mà cùng ý: code không thấy, lượt soát thấy thì viết lại đúng câu đó."""
    web, q, _, tmp = moi_truong
    q.soat = lambda kq, lan, x: {"cau_sai": [{"so": 2, "loai": "lap_y", "sua": "nói về giá", "viet_lai": ""}]} if lan == 1 else kq
    q.loi = lambda kq, lan, x: kq if lan == 1 else {"cau": [{**c, "loi": " ".join("t" + chr(97 + i) for i in range(len(c["loi"].split())))} for c in kq["cau"]]}  # nói điều khác hẳn
    d = den_ke_hoach(web, tmp)
    assert q.dem["soat"] == 2 and q.dem["loi"] == 2 and not any(c.get("canh_bao") for c in d["canh"]) and not d["chu_y"]


def test_khong_du_y_thi_bao(moi_truong):  # noqa: F811
    web, q, _, tmp = moi_truong
    q.soat = lambda kq, lan, x: {"cau_sai": [{"so": 2, "loai": "lap_y", "sua": "nói ý khác", "viet_lai": ""}]}
    d = den_ke_hoach(web, tmp)
    assert any(c.startswith(dieu_phoi.THIEU_Y) and "2 đến 3" in c for c in d["chu_y"]) and "lặp ý" in d["canh"][1]["canh_bao"]


def test_doc_thu_roi_rut_ngan(moi_truong, monkeypatch):  # noqa: F811
    web, q, _, tmp = moi_truong
    lan = []

    def doc(d, da):
        lan.append(1)
        return {1: (1.0, 1.9), 2: (9.9 if len(lan) == 1 else 5.0, 6.8)}

    monkeypatch.setattr(dieu_phoi, "doc_thu", doc)
    d = den_ke_hoach(web, tmp)
    hoi = [x["messages"][1]["content"] for x in q.hoi if "cau" in x["format"]["properties"]]
    assert len(lan) == 2 and q.dem["loi"] == 2 and "đọc mất 9.9 giây" in hoi[1] and d["canh"][1]["cau"]["noi"] == 5.0


# ------------------------------------------------------------------ sửa từng cảnh
@pytest.fixture()
def xong(moi_truong):  # noqa: F811
    web, q, cf, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong" and not d["chua_xuat"] and not any(c.get("sua") for c in d["canh"])
    return web, q, cf, ma


def sua(web, ma, so, **x):
    r = web.patch(f"/api/du-an/{ma}/canh/{so}/sua", json=x)
    assert r.status_code == 200, r.text
    return r.json()


def test_sua_nhieu_canh_xuat_mot_lan(xong):
    web, q, cf, ma = xong
    da_gui, clip1 = len(cf.prompts), DuAn(ma).clip({"so": 1}).stat().st_mtime_ns
    d = sua(web, ma, 3, loi="Mời bạn ghé quán thử ly trà sữa mới nhé.")
    assert d["canh"][1]["cau"]["loi"] == "Mời bạn ghé quán thử ly trà sữa mới nhé." and d["chua_xuat"] == "sua"
    assert [c.get("sua") for c in d["canh"]] == [None, ["loi"], ["loi"]] and all(c["co_clip"] for c in d["canh"])  # đổi lời thì không mất hình
    d = sua(web, ma, 3, muon="bỏ cái ghế")
    assert d["canh"][2]["cho_lam"] == "ve" and d["canh"][2]["co_clip"] and not d["dang_chay"]  # chưa bấm xuất thì bản cũ vẫn xem được
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "xong", d["loi"]
    assert len(d["ban_xuat"]) == 2 and not d["chua_xuat"] and not any(c.get("sua") or c.get("cho_lam") for c in d["canh"])
    assert DuAn(ma).clip({"so": 1}).stat().st_mtime_ns == clip1  # cảnh không sửa thì giữ nguyên
    assert 0 < len(cf.prompts) - da_gui <= 4  # chỉ cảnh 3 vẽ lại
    assert any("bỏ cái ghế" in x["messages"][1]["content"] for x in q.hoi)


def test_bam_ve_lai_lan_nua_thi_thoi(xong):
    web, _, _, ma = xong
    assert sua(web, ma, 2, ve=True)["canh"][1]["cho_lam"] == "ve"
    d = sua(web, ma, 2, ve=False)
    assert not d["canh"][1]["cho_lam"] and not d["canh"][1]["sua"]


def test_sua_chu_tren_hinh(xong):
    web, _, _, ma = xong
    d = sua(web, ma, 1, tieu_de="Trà mới")
    assert d["canh"][0]["tieu_de"] == "Trà mới" and d["canh"][0]["cho_lam"] == "chu"
    assert web.patch(f"/api/du-an/{ma}/canh/1/sua", json={"tieu_de": " "}).status_code == 409


def test_canh_loi_thi_noi_ly_do(xong, monkeypatch):
    web, _, _, ma = xong
    sua(web, ma, 1, ve=True)
    from studio.cong_cu import code
    monkeypatch.setattr(code, "lam", lambda c, nc: (_ for _ in ()).throw(RuntimeError("thiếu file")))
    web.post(f"/api/du-an/{ma}/tao")
    d = cho(web, ma)
    assert d["trang_thai"] == "loi" and "thiếu file" in d["canh"][0]["hong"] and d["chua_xuat"] and len(d["ban_xuat"]) == 1


def test_doi_loi_khong_ve_lai_canh_chu(moi_truong):  # noqa: F811
    web, _, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    d = server.dp.lay(ma)
    c = d.da["canh"][0]
    p = d.thu_muc(c) / "chon.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"hinh": [], "de": canh_chu.de_bai(c, d.da)}, ensure_ascii=False), encoding="utf-8")
    sua(web, ma, 1, loi="Trà sữa mới pha đây.")
    assert json.loads(p.read_text(encoding="utf-8"))["de"] == canh_chu.de_bai(c, d.da)
    c["muon"] = "vẽ ly trà"  # muốn đổi hình thì phải chọn lại hình
    assert json.loads(p.read_text(encoding="utf-8"))["de"] != canh_chu.de_bai(c, d.da)


def test_nghe_thu_va_rut_gon(moi_truong, monkeypatch):  # noqa: F811
    web, q, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    u = f"/api/du-an/{ma}/canh/3"
    assert web.get(u + "/nghe").status_code == 409  # đang tắt lời
    d = server.dp.lay(ma)
    d.luu(giong="Trúc Ly")
    d.luu(canh=d.da["canh"])
    dai = "một hai ba bốn năm sáu bảy tám chín mười " * 5
    sua(web, ma, 3, loi=dai)

    def doc(d_, muc, dung=None):
        for m in muc:
            m["file"] = tmp / "a.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=duration=14", str(m["file"])], check=True)

    monkeypatch.setattr(dieu_phoi, "doc_cau", doc)
    r = web.get(u + "/nghe")
    assert r.status_code == 200 and 13 < float(r.headers["X-Noi"]) < 15 and 6 < float(r.headers["X-Cho"]) < 7
    k = web.get(f"/api/du-an/{ma}").json()["canh"][1]["cau"]
    assert k["noi"] > 13 and k["loi"] == dai.strip()
    monkeypatch.setattr(ke_hoach, "rut_gon", lambda da, k, n, dung=None: f"ngắn {n}")
    r = web.post(u + "/rut-gon")
    assert r.status_code == 200, r.text
    assert r.json()["canh"][2]["cau"]["loi"].startswith("ngắn 2")
    assert web.post(u + "/rut-gon").status_code == 409  # đã vừa thì không rút nữa


# ------------------------------------------------------------------ hỏi thiếu câu, chữ lệch câu, báo lỗi cũ
def bai(*so_canh, yeu_cau="Giới thiệu HyperFrames.\nChữ luôn rõ nét.\nNhờ Claude Code viết giúp.", **k):
    """Dự án nhỏ: mỗi câu chạy qua hai cảnh, số cảnh nhảy cóc như video thật."""
    cs = [{"so": s + i, "giay": 2.0, "cong_cu": "code", "loi": "", "y": "", "vai": "", "ten": "", "loi_mau": "", "chu_mau": []} for s in so_canh for i in (0, 1)]
    return {"yeu_cau": yeu_cau, "giong": "x", "canh": cs, "chung": {"ten_vat": "", "nhan_vat": "", "do_kem": []},
            "chot": {"chu_the": "HyperFrames", "ket": "", "phai_co": [], "thong_tin": [], "khong_co": [], "giong_van": "", "nguoi_xem": "", "the_loai": ""},
            "cau": [{"so": s, "canh": [s, s + 1], "giay": 4.0, "so_cau": 1, "hoi": False, "loi": ""} for s in so_canh], **k}


def test_thieu_mot_cau_chi_hoi_lai_cau_do(monkeypatch):
    da, hoi = bai(9, 12, 16), []

    def qwen(he, cau, khuon, kiem, dung, **k):
        so = [int(x) for x in __import__("re").findall(r'"so": (\d+)', cau)]
        hoi.append((so, k.get("tu_lo")))
        d = {"cau": [{"so": s, "loi": f"câu {s} lượt {len(hoi)}"} for s in so if len(hoi) > 1 or s != 2]}
        kiem(d)
        return d

    monkeypatch.setattr(may, "viet_qwen", qwen)
    assert ke_hoach.viet_loi(da, da["cau"], "", None) == {9: "câu 1 lượt 1", 12: "câu 1 lượt 2", 16: "câu 3 lượt 1"}
    assert hoi == [([1, 2, 3], True), ([1], False)]  # đánh số liền; hai câu đã viết thì giữ


@pytest.mark.parametrize("so", [[9, 12, 16], [1, 2, 2], [0, 1, 2]])
def test_ghi_sai_so_van_nhan_du_cau(monkeypatch, so):
    da = bai(9, 12, 16)

    def qwen(he, cau, khuon, kiem, dung, **k):
        d = {"cau": [{"so": s, "loi": x} for s, x in zip(so, "abc")]}
        kiem(d)
        return d

    monkeypatch.setattr(may, "viet_qwen", qwen)
    assert ke_hoach.viet_loi(da, da["cau"], "", None) == {9: "a", 12: "b", 16: "c"}


def test_tra_loi_sai_thi_khong_doi_model(monkeypatch):
    monkeypatch.setattr(may, "ten_viet", lambda: "lon")
    monkeypatch.setattr(may, "_viet_hong", [])
    monkeypatch.setattr(may, "_viet_sai", [])
    goi = []

    def hoi(*a, model="", **k):
        goi.append(model)
        raise may.QwenHong("thiếu đoạn [12]")

    monkeypatch.setattr(may, "hoi_qwen", hoi)
    for _ in range(4):
        with pytest.raises(may.QwenHong):
            may.viet_qwen("a", "b", {}, tu_lo=True)
    assert goi == ["lon"] * 4 and not may.viet_hong()


def test_mot_cau_khong_viet_duoc_thi_cac_cau_khac_van_con(monkeypatch):
    da = bai(1, 3, 5, doan=[])
    viet = lambda da, nhom, truoc, dung, *a: (_ for _ in ()).throw(may.QwenHong("hỏng")) if any(k["so"] == 3 for k in nhom) else {k["so"]: f"Lời riêng của câu số {'một hai ba bốn năm'.split()[k['so'] - 1]}." for k in nhom}
    monkeypatch.setattr(ke_hoach, "viet_loi", viet)
    monkeypatch.setattr(ke_hoach, "sua_loi", lambda da, k, loi, *a: (loi, [] if loi else ke_hoach.loi_loi(k, loi, da, "")))
    monkeypatch.setattr(ke_hoach, "soat", lambda da, dung: {})
    monkeypatch.setattr(ke_hoach, "THEM_LOI", 0)
    ke_hoach.viet_bai(da, "", lambda: False, lambda *a: None, 1)
    assert [bool(k["loi"]) for k in da["cau"]] == [True, False, True]
    assert "chưa viết được câu này" in da["canh"][2]["canh_bao"]


def test_chu_lon_phai_theo_cau_dang_doc():
    da = bai(1, 3)
    cau_doc.dat(da, 1, "HyperFrames giúp chữ luôn rõ nét.")
    cau_doc.dat(da, 3, "Bạn nhờ Claude Code viết giúp là xong.")
    biet = da["yeu_cau"]
    x = dict(ten="a", anh="", chuyen_dong="", co_nguoi=False, mau="tieu_de", dong=[])
    loi = lambda so, chu: ke_hoach.loi_canh(da["canh"][so], {**x, "tieu_de": chu}, da, biet)
    assert not loi(0, "Chữ rõ nét") and not loi(2, "Nhờ Claude Code")
    assert loi(0, "Nhờ Claude Code") and loi(2, "Chữ rõ nét")  # ý của câu khác, dù yêu cầu có nhắc


def test_y_cu_khong_khop_cau_thi_lay_theo_cau():
    da = bai(1, 3)
    cau_doc.dat(da, 1, "HyperFrames biến code thành video hoàn chỉnh.")
    cau_doc.dat(da, 3, "Nhờ Claude Code viết giúp là xong.")
    da["canh"][0].update(y="Người dùng gõ HTML vào ô soạn thảo", vai="gõ HTML")
    da["canh"][2].update(y="Claude Code viết giúp", vai="nhờ viết giúp")
    ke_hoach.khop_y(da, da["yeu_cau"])
    assert da["canh"][0]["y"] == da["cau"][0]["loi"] and "HTML" not in da["canh"][0]["vai"]
    assert da["canh"][2]["y"] == "Claude Code viết giúp"
    da["canh"][1]["y"] = lenh = "Hiện lệnh npx skills add heygen-com/hyperframes"
    ke_hoach.khop_y(da, da["yeu_cau"])
    assert da["canh"][1]["y"] == lenh  # câu lệnh phải hiện, dù lời không đọc


def test_may_da_thay_chu_thi_khong_bao_loi_cu(moi_truong):  # noqa: F811
    web, q, _, tmp = moi_truong
    q.canh = lambda kq, lan, x: {"canh": [{**c, "tieu_de": "Dây xoay cầu vồng"} for c in kq["canh"]]}
    d = den_ke_hoach(web, tmp)
    chu = [c for c in d["canh"] if c["cong_cu"] == "code"]
    assert chu and all("Dây" not in c["tieu_de"] and not c.get("canh_bao") for c in chu)


def test_bao_ro_ly_do_tung_canh():
    ds = [{"so": 3, "canh_bao": "Xem lại lời: câu chưa trọn; Xem lại: thiếu chữ lớn"}, {"so": 4, "canh_bao": "Xem lại: thiếu chữ lớn"}, {"so": 5}]
    assert dieu_phoi.kich_ban_chua_dat(ds) == ["Cảnh 3: câu chưa trọn.", "Cảnh 3, 4: thiếu chữ lớn."]
    nhieu = [{"so": i, "canh_bao": f"Xem lại: lỗi {i}"} for i in range(1, 21)]
    assert len(dieu_phoi.kich_ban_chua_dat(nhieu)) == dieu_phoi.BAO_NHIEU + 1


# ------------------------------------------------------------------ chia ý cả bài, sửa câu thấy cả bài, viết lại một câu
@pytest.mark.parametrize("chu, cho, la", [
    ("hơn 113k sao", "113.000 sao", False), ("hơn 113 nghìn sao", "113k", False), ("113.000 sao", "113 nghìn sao", False), ("1,5 triệu người", "1.500.000 người", False),
    ("hơn 113k sao", "nhiều sao", True), ("120k sao", "113k sao", True), ("giá 29.000 đồng", "giá 29k", False), ("bản 3.5", "bản 3.5", False), ("35 món", "bản 3.5", True)])
def test_mot_so_nhieu_cach_viet(chu, cho, la):
    assert ke_hoach.so_la(chu, cho) is la


@pytest.mark.parametrize("loi, dinh", [
    ("Chỉ cần gõ npx skills add heygen-com/hyperframes", True), ("Vào github.com/abc là thấy", True), ("Tải mã ở heygen-com/hyperframes nhé", True), ("Chạy pip install abc", True),
    ("Cài đặt chỉ cần một câu lệnh.", False), ("Hợp với cả nam/nữ, anh/chị đều dùng được.", False), ("Lên GitHub tìm HyperFrames.", False), ("Shop Tiki.vn đang giảm giá.", False)])
def test_khong_doc_cau_lenh(loi, dinh):
    da = bai(1, 3)
    da["chot"]["chu_the"] = "Tiki.vn" if "Tiki" in loi else "HyperFrames"
    assert bool(ke_hoach.doc_lenh(loi, da)) is dinh
    assert any("địa chỉ web" in x for x in ke_hoach.loi_loi(da["cau"][0], loi, da, "")) is dinh


def test_so_tieng_cua_so_co_don_vi():
    assert ke_hoach.so_tieng("hơn 113k sao") == 6 and ke_hoach.so_tieng("2 cách") == 2


def test_chia_y_ca_bai(monkeypatch):
    da, lan = bai(1, 3, 5), []
    y = [["Bạn muốn làm video bằng code không", "HyperFrames biến code thành video", "HyperFrames biến code thành video"],
         ["Bạn muốn làm video bằng code không", "HyperFrames biến code thành video", "Mời người xem thử ngay hôm nay"]]

    def qwen(he, cau, khuon, kiem, dung, **k):
        for x in y:
            lan.append(x)
            d = {"bai": [{"so": i, "y": t} for i, t in enumerate(x, 1)]}
            try:
                kiem(d)
                return d
            except ValueError as exc:
                assert "trùng ý đoạn 2" in str(exc)

    monkeypatch.setattr(may, "viet_qwen", qwen)
    ke_hoach.chia_y(da, None)
    assert len(lan) == 2 and [k["y"] for k in da["cau"]] == y[1]
    cau_doc.dat(da, 5, "Lên GitHub thử nhé.")
    sau = ke_hoach.loi_sau(da, [da["cau"][0]])
    assert "sẽ nói: HyperFrames biến code" in sau and "Lên GitHub thử nhé." in sau


def test_chia_y_hong_thi_van_viet_tiep(monkeypatch):
    da = bai(1, 3, 5)
    monkeypatch.setattr(may, "viet_qwen", lambda *a, **k: (_ for _ in ()).throw(may.QwenHong("hỏng")))
    ke_hoach.chia_y(da, None)
    assert not any(k.get("y") for k in da["cau"])


def test_trung_cau_dung_sau_cung_bi_bat():
    da = bai(1, 3)
    cau_doc.dat(da, 3, "Chưa rành code thì nhờ Claude Code viết giúp bạn nhé.")
    loi = "Chưa rành code thì nhờ Claude Code viết giúp bạn."
    k = da["cau"][0]
    assert any("lặp lại cảnh 3" in x for x in ke_hoach.loi_loi(k, loi, da, ""))
    assert not any("lặp lại" in x for x in ke_hoach.loi_loi(k, loi, da, "", True))  # lúc báo thì chỉ báo câu đứng sau


def test_soat_ra_loi_thi_lay_cau_de_nghi(monkeypatch):
    da, lan = bai(1, 3, doan=[]), []
    loi = {1: "Bạn muốn làm video thật nhanh bằng code không?", 3: "Sẽ sẵn sàng để bạn bắt đầu tạo hình đẹp."}
    monkeypatch.setattr(ke_hoach, "viet_loi", lambda da, nhom, *a: {k["so"]: loi[k["so"]] for k in nhom})

    def soat(da, dung):
        lan.append(1)
        return {3: {"loai": "cut", "ly_do": "câu chưa trọn", "thay": "Cài xong một lần là bạn bắt đầu dựng phim được ngay nhé."}} if len(lan) == 1 else {}

    monkeypatch.setattr(ke_hoach, "soat", soat)
    ke_hoach.viet_bai(da, "", lambda: False, lambda *a: None, 0)
    assert da["cau"][1]["loi"].startswith("Cài xong") and len(lan) == 2 and "canh_bao" not in da["canh"][2]


def test_nguoi_soat_khong_duoc_bao_xoa(monkeypatch):
    da = bai(1, 3)
    for s in (1, 3):
        cau_doc.dat(da, s, f"Câu {s}.")
    monkeypatch.setattr(may, "viet_qwen", lambda *a, **k: {"cau_sai": [{"so": 2, "loai": "lap_y", "sua": "Xóa đoạn này vì lặp", "viet_lai": ""}]})
    assert ke_hoach.soat(da, None)[3]["ly_do"] == ke_hoach.LOAI_LOI["lap_y"]


def test_cau_lenh_van_hien_tren_hinh():
    from studio import chon_mau
    da = bai(1, 3, yeu_cau="Cài bằng npx skills add heygen-com/hyperframes\nChữ rõ nét.")
    cau_doc.dat(da, 1, "Cài đặt chỉ cần một câu lệnh.")
    cau_doc.dat(da, 3, "Chữ luôn rõ nét.")
    assert [chon_mau.cau_lenh(da, c) for c in da["canh"]] == ["", "npx skills add heygen-com/hyperframes", "", ""]


def test_viet_lai_mot_cau(moi_truong):  # noqa: F811
    web, q, _, tmp = moi_truong
    d = den_ke_hoach(web, tmp)
    ma, cu = d["ma"], [c["cau"]["loi"] for c in d["canh"]]
    chu = next(c for c in d["canh"] if c["cong_cu"] == "code")
    q.hoi.clear()
    r = web.post(f"/api/du-an/{ma}/canh/{chu['so']}/viet-lai")
    assert r.status_code == 200, r.text
    moi = r.json()["canh"]
    for c, x in zip(moi, cu):
        assert (c["cau"]["loi"] != x) is (c["cau"]["so"] == chu["cau"]["so"])  # chỉ câu đó đổi
    hoi = [x["messages"][1]["content"] for x in q.hoi if "canh" in x["format"]["properties"]]
    assert hoi and moi[chu["so"] - 1]["cau"]["loi"] in " ".join(hoi).replace('\\"', '"') or chu["cau"]["canh"] != [chu["so"]]
    q.loi = lambda kq, lan, x: {"cau": []}
    r = web.post(f"/api/du-an/{ma}/canh/{chu['so']}/viet-lai")
    assert r.status_code == 409 and "Bấm lại" in r.json()["loi"]
    assert web.get(f"/api/du-an/{ma}").json()["canh"][chu["so"] - 1]["cau"]["loi"] == moi[chu["so"] - 1]["cau"]["loi"]  # hỏng thì giữ nguyên


# ------------------------------------------------------------------ lời vừa giọng thật, liền mạch, có chỗ nghỉ
def test_gioi_han_theo_toc_do_giong_va_nhip():
    k = {"giay": 4.6}
    assert ke_hoach.gioi_han(k, True) == (15, 18)  # chưa đo thì như cũ
    vua, gap, cham = (ke_hoach.gioi_han({**k, "nhip": n}, True, 5.0) for n in ("vua", "gap", "cham"))
    assert vua[0] >= 18 and vua[1] >= 21 and cham[0] < vua[0] < gap[0] and cham[1] < vua[1] <= gap[1] <= 23
    assert 5.0 * 12 - ke_hoach.gioi_han({"giay": 12, "nhip": "cham"}, True, 5.0)[0] <= 5.0 * ke_hoach.NGHI_LAU + 1  # câu dài cũng không im quá lâu
    da = bai(1, 3, toc_do={"giong": "x", "tieng": 5.0})
    assert ke_hoach.toc(da) == 5.0 and ke_hoach.toc({**da, "giong": "khác"}) is None


@pytest.mark.parametrize("loi, chu_the, dinh", [
    ("Nhìn thẳng vào camera, bạn cũng có thể cảm nhận sự dễ chịu này.", "đèn ngủ", True), ("Cận cảnh chiếc đèn nhỏ xinh.", "đèn ngủ", True),
    ("Nhìn vào camera rồi mỉm cười nhé.", "camera an ninh", False), ("Nhìn vào là thấy ấm cúng hẳn.", "đèn ngủ", False), ("Cảnh quê yên bình ghê.", "đèn ngủ", False)])
def test_khong_doc_chi_dan_quay(loi, chu_the, dinh):
    da = bai(1, 3)
    da["chot"]["chu_the"] = chu_the
    assert any("chỉ dẫn quay" in x for x in ke_hoach.loi_loi(da["cau"][0], loi, da, "")) is dinh


def test_nhip_cham_chi_o_giua_va_khong_qua_hai(monkeypatch):
    da = bai(1, 3, 5, 7, 9)
    y = ["mở bài hỏi chuyện", "đèn nhỏ xinh lắm", "tối đọc sách êm", "nằm nghỉ thật lâu", "mời xem thử ngay"]
    monkeypatch.setattr(may, "viet_qwen", lambda *a, **k: {"bai": [{"so": i, "y": t, "nhip": "cham"} for i, t in enumerate(y, 1)]})
    ke_hoach.chia_y(da, None)
    assert [k["nhip"] for k in da["cau"]] == ["vua", "cham", "cham", "vua", "vua"]


def test_viet_ca_bai_mot_luot(monkeypatch):
    da, hoi = bai(*range(1, 17, 2), doan=[]), []  # tám câu: trước đây chia thành hai lần viết
    da["cau"][-1]["loi"] = ""
    chu = [f"{a} {b} {c} {a}{b} {c}{a} {b}{c} x{a} y{b} z{c} t{a} u{b} v{c} m{a} n{b}" for a, b, c in zip("bcdghklm", "nprstvxq", "aeiouyăâ")]

    def qwen(he, cau, khuon, kiem, dung, **k):
        hoi.append((cau, list(khuon["properties"])))
        d = {"ca_bai": "...", "cau": [{"so": i, "loi": x} for i, x in enumerate(chu, 1)]}
        kiem(d)
        return d

    monkeypatch.setattr(may, "viet_qwen", qwen)
    monkeypatch.setattr(ke_hoach, "soat", lambda *a: {})
    ke_hoach.viet_bai(da, "", lambda: False, lambda *a: None, 0)
    assert len(hoi) == 1 and hoi[0][1] == ["ca_bai", "cau"] and "viết trước cả bài" in hoi[0][0] and [k["loi"] for k in da["cau"]] == chu


def test_viet_ca_bai_hong_thi_viet_tung_nhom(monkeypatch):
    da, lan = bai(1, 3, doan=[]), []

    def viet(da, nhom, truoc, dung, sua=None, lien=False):
        lan.append(lien)
        if lien:
            raise may.QwenHong("hỏng")
        return {1: "Tối nào cũng loay hoay tìm công tắc đèn.", 3: "Chạm nhẹ một cái, căn phòng sáng dịu liền."}

    monkeypatch.setattr(ke_hoach, "viet_loi", viet)
    monkeypatch.setattr(ke_hoach, "soat", lambda *a: {})
    ke_hoach.viet_bai(da, "", lambda: False, lambda *a: None, 0)
    assert lan == [True, False] and all(k["loi"] for k in da["cau"])


def test_doc_het_som_thi_viet_them(monkeypatch):
    da, sua = bai(1, 3, doan=[], toc_do={"giong": "x", "tieng": 5.0}), []
    dau = {1: "Khuya rồi mà đèn trần vẫn chói vào mắt, nằm mãi mà chẳng tài nào ngủ nổi.", 3: "Tựa lưng vào gối, thả lỏng."}
    dai = "Tựa lưng vào gối, thả lỏng một chút, bao nhiêu mệt mỏi cả ngày cũng dần vơi đi hết."

    def viet(da, nhom, truoc, dung, cu=None, lien=False):
        if cu:
            sua.append(cu)
        return {k["so"]: dai if cu else dau[k["so"]] for k in nhom}

    monkeypatch.setattr(ke_hoach, "viet_loi", viet)
    monkeypatch.setattr(ke_hoach, "viet_them", lambda *a: (_ for _ in ()).throw(may.QwenHong("hỏng")))
    monkeypatch.setattr(ke_hoach, "soat", lambda *a: {})
    ke_hoach.viet_bai(da, "", lambda: False, lambda *a: None, 0, lambda da: {k["so"]: (ke_hoach.so_tieng(k["loi"]) / 5, 3.85) for k in da["cau"]})
    assert da["cau"][1]["loi"] == dai and len(sua) == 1 and "còn im lâu" in sua[0][3][1][0]
    assert ke_hoach.can_them({"loi": dai, "giay": 4.6, "nhip": "cham"}, 3.3, 4.45) == 0  # nhịp chậm thì nghỉ hơn một giây vẫn ổn


def test_do_toc_do_giong_mot_lan(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_OUT", str(tmp_path))
    monkeypatch.setattr(giong.make_voice, "vieneu_python", lambda: tmp_path)
    monkeypatch.setattr(giong, "_python", lambda: "py")
    monkeypatch.setattr(giong.make_voice, "vieneu_python", lambda: type("P", (), {"is_file": lambda s: True})())
    monkeypatch.setattr(giong.make_voice, "trim_silence", lambda p: p)
    monkeypatch.setattr(giong.make_voice, "duration", lambda p: 3.0)
    lan, ma = [], [0]
    monkeypatch.setattr(giong.may, "chay", lambda lenh, *a, **k: lan.append(lenh) or ma[0])
    so = sum(ke_hoach.so_tieng(c) for c in giong.CAU_DO)
    assert giong.toc_do("Trúc Ly") == giong.toc_do("Trúc Ly") == round(so / 9, 2) and len(lan) == 1
    ma[0] = 1
    assert giong.toc_do("Hải Đăng") is None and giong.toc_do("khong") is None
    assert [p.name for p in (tmp_path / "nghe_thu").iterdir()] == ["toc_do.json"]
