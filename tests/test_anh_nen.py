"""Ảnh nên có: gợi ý ảnh trước khi viết lời, danh sách theo kịch bản, tải ảnh vào từng ô."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from test_studio import cho, den_ke_hoach, moi_truong, video  # noqa: E402,F401
from test_that_mau import png  # noqa: E402

from studio import anh_nen, server  # noqa: E402


def _goi_y(web, yc="kể chuyện thức 11 ngày", **them):
    return web.post("/api/goi-y-anh", json={"yeu_cau": yc, **them})


def test_goi_y_chi_ke_anh_can(moi_truong):
    web, q, _, _ = moi_truong
    ds = _goi_y(web).json()["anh"]
    assert [m["loai"] for m in ds] == ["nguoi", "boi_canh"] and ds[0]["ten"] == "Nhân vật: cô gái áo trắng"  # không có sản phẩm thì không đòi ảnh
    assert "white shirt" in ds[0]["prompt"] and "plain light background" in ds[0]["prompt"] and "Portrait 9:16" in ds[1]["prompt"]
    assert "Landscape 16:9" in _goi_y(web, ngang=True).json()["anh"][1]["prompt"]
    assert _goi_y(web, "  ").status_code == 409
    q.nen = lambda kq, lan, x: {**kq, "nguoi_ta": "cô gái"}  # tả bằng tiếng Việt thì hỏi lại, vẫn sai thì báo
    assert "Bấm lại" in _goi_y(web).json()["loi"]


def test_goi_y_khong_chen_viec_dang_chay(moi_truong, monkeypatch):
    web, _, _, tmp = moi_truong
    d = server.dp.lay(den_ke_hoach(web, tmp)["ma"])
    monkeypatch.setattr(d, "dang_chay", lambda: True)
    assert "việc khác" in _goi_y(web).json()["loi"]
    monkeypatch.setattr(d, "dang_chay", lambda: False)
    monkeypatch.setenv("STUDIO_OLLAMA_URL", "http://127.0.0.1:9")
    assert "Ollama" in _goi_y(web).json()["loi"]


def test_gui_anh_theo_o_truoc_khi_viet(moi_truong):
    """Ảnh vào ô nào là loại đó dù Qwen nhìn ra thứ khác, và máy khỏi vẽ ảnh nhân vật chuẩn."""
    web, _, cf, tmp = moi_truong
    ma = web.put("/api/du-an?ten=a.mp4&tieng=vi&cho=1", content=video(tmp / "mau.mp4", 9).read_bytes()).json()["ma"]
    g = f"/api/du-an/{ma}"
    assert web.put(g + "/anh?ten=a.png&loai=x", content=png()).status_code == 400
    web.put(g + "/anh?ten=logo.png&loai=nguoi", content=png())
    d = web.put(g + "/anh?ten=b.png&loai=nguoi", content=png()).json()  # đổi ảnh thì ảnh cũ ở ô đó bị thay
    assert len(d["anh_tai_len"]) == 1 and list(d["anh_o"].values()) == ["nguoi"] and not d.get("anh_doi")
    web.put(g + "/anh?ten=c.png&loai=boi_canh", content=png())
    web.patch(g + "/yeu-cau", json={"yeu_cau": "trà sữa", "giong": "khong"})
    web.post(g + "/tiep")
    d = cho(web, ma)
    assert sorted(v["loai"] for v in d["loai_anh"].values()) == ["boi_canh", "nguoi"]
    assert {m["loai"]: bool(m["anh"]) for m in d["anh_nen"]} == {"nguoi": True, "boi_canh": True, "san_pham": False}
    web.post(g + "/tao")
    assert cho(web, ma, 90)["trang_thai"] == "xong" and not (server.dp.lay(ma).goc / "nhan_vat.png").exists()
    ve = [json.dumps(w) for w in cf.prompts.values()]
    assert any("same face" in w for w in ve) and any("same place as in reference" in w for w in ve)


def test_doi_anh_o_khi_da_co_video(moi_truong):
    web, q, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    g = f"/api/du-an/{ma}"
    web.post(g + "/tao")
    cu = cho(web, ma, 90)
    assert cu["trang_thai"] == "xong", cu["loi"]
    d = web.put(g + "/anh?ten=a.png&loai=boi_canh", content=png()).json()
    assert [c.get("cho_lam", "") for c in d["canh"]] == ["", "ve", "ve"] and d["ta_lai"] == {"boi_canh": {"canh": [2, 3]}} and not d.get("anh_doi")
    ten = d["anh_tai_len"][0]
    web.post(g + "/tao")
    d = cho(web, ma, 90)
    assert d["trang_thai"] == "xong" and len(d["ban_xuat"]) == 2, d["loi"]
    assert [c["loi"] for c in d["canh"]] == [c["loi"] for c in cu["canh"]] and d["canh"][0]["clip_luc"] == cu["canh"][0]["clip_luc"]
    assert d["chung"]["boi_canh"] != cu["chung"]["boi_canh"] and d["chung"]["nhan_vat"] == cu["chung"]["nhan_vat"] and not d["ta_lai"]
    d = web.delete(g + f"/anh?ten={ten}").json()
    assert [c.get("cho_lam", "") for c in d["canh"]] == ["", "ve", "ve"] and not d.get("anh_doi") and not d["anh_o"]


def test_bo_anh_vua_tai_thi_khong_ket(moi_truong):
    """Tải ảnh nhân vật rồi bỏ ngay trước khi làm: máy không đòi tả theo ảnh đã bỏ."""
    web, _, _, tmp = moi_truong
    ma = den_ke_hoach(web, tmp)["ma"]
    g = f"/api/du-an/{ma}"
    d = web.put(g + "/anh?ten=a.png&loai=nguoi", content=png()).json()
    assert "nhan_vat" in d["ta_lai"]
    assert not web.delete(g + f"/anh?ten={d['anh_tai_len'][0]}").json()["ta_lai"]
    web.post(g + "/tao")
    assert cho(web, ma, 90)["trang_thai"] == "xong"


@pytest.mark.parametrize("nguoi,vat,ra", [(True, "milk tea", ["nguoi", "boi_canh", "san_pham"]), (False, "", ["boi_canh"])])
def test_chi_ke_mon_co_canh_dung(moi_truong, nguoi, vat, ra):
    web, _, _, tmp = moi_truong
    d = server.dp.lay(den_ke_hoach(web, tmp)["ma"])
    d.da["chung"]["ten_vat"] = vat
    for c in d.da["canh"]:
        c["co_nguoi"] = nguoi
    assert [m["loai"] for m in anh_nen.cua(d)] == ra
    for c in d.da["canh"]:
        c["cong_cu"] = "code"
    assert "boi_canh" not in [m["loai"] for m in anh_nen.cua(d)]
