"""Ảnh nên có cho một video (nhân vật, bối cảnh, sản phẩm) kèm câu lệnh tạo ảnh để người dùng chép sang công cụ vẽ rồi tải ảnh lên.

Chưa có lời thì hỏi Qwen một lượt theo nội dung người dùng ghi; có lời rồi thì lấy phần tả hình chung của kịch bản, không hỏi thêm.
"""

from __future__ import annotations

from studio import may
from studio.ke_hoach import CHUOI, CO_DAU, HE_THONG, _can, khuon

LOAI = {"nguoi": "Nhân vật", "boi_canh": "Bối cảnh", "san_pham": "Sản phẩm"}
O_CHUNG = {"nguoi": "nhan_vat", "boi_canh": "boi_canh", "san_pham": "san_pham"}  # loại ảnh -> phần tả trong chung
KHUON = khuon(**{f"{k}_{x}": CHUOI for k in LOAI for x in ("ten", "ta")}, net_ve=CHUOI)
SACH = "No text, no letters, no logo, no watermark"


def cau_lenh(loai: str, ta: str, net_ve: str, ngang: bool) -> str:
    """Câu lệnh tạo ảnh, tiếng Anh. Nền nhân vật, sản phẩm để trơn vì ảnh này dùng làm mẫu cho nhiều cảnh khác nhau."""
    y = {"nguoi": ["Full body picture of exactly one person", ta, "Standing, facing the camera, arms relaxed, empty hands, calm friendly expression, whole body in frame, centered, plain light background",
                   net_ve, "No other people", SACH, "Portrait 3:4"],
         "boi_canh": ["Empty place, no people", ta, "Eye-level wide view, open space in the middle", net_ve, SACH, "Landscape 16:9" if ngang else "Portrait 9:16"],
         "san_pham": ["One single product, whole object in frame, centered, plain light background", ta, net_ve, "No people, no hands", SACH, "Square 1:1"]}[loai]
    return ". ".join(x.strip().rstrip(".") for x in y if x.strip()) + "."


def _muc(loai: str, ten: str, ta: str, net_ve: str, ngang: bool) -> dict:
    return {"loai": loai, "ten": f"{LOAI[loai]}: {ten}" if ten else LOAI[loai], "prompt": cau_lenh(loai, ta, net_ve, ngang)}


def goi_y(yeu_cau: str, ngang: bool = False) -> list[dict]:
    """Qwen đọc nội dung người dùng ghi rồi nói video cần ảnh gì. Ô nào video không cần thì bỏ."""
    def kiem(d):
        for k in LOAI:
            _can(bool(d[f"{k}_ten"].strip()) == bool(d[f"{k}_ta"].strip()), f"{k}_ten và {k}_ta phải cùng có hoặc cùng rỗng")
            _can(not CO_DAU.search(d[f"{k}_ta"]), f"{k}_ta phải bằng tiếng Anh")
        _can(not CO_DAU.search(d["net_ve"]), "net_ve phải bằng tiếng Anh")

    d = may.viet_qwen(HE_THONG, f"""Nội dung video người dùng muốn làm: {yeu_cau}

Video có nhiều cảnh. Trả JSON tả các ảnh mẫu để máy vẽ giống nhau ở mọi cảnh:
- nguoi_ten: gọi ngắn nhân vật chính bằng tiếng Việt, tối đa 8 chữ. Video không cần người thì để rỗng.
- nguoi_ta: ngoại hình nhân vật chính lúc bình thường ở đầu video, tiếng Anh, cụ thể: tuổi, tóc, quần áo, tối đa 40 từ. Người dùng không nói quốc tịch thì là người Việt Nam. Người dùng tả hình dáng riêng thì theo đúng vậy.
- boi_canh_ten: gọi ngắn nơi chốn chính, nơi có nhiều cảnh nhất, tiếng Việt, tối đa 8 chữ. Video chỉ có chữ và biểu đồ thì để rỗng.
- boi_canh_ta: tả nơi đó khi không có người, tiếng Anh: đồ đạc, ánh sáng, giờ trong ngày, tối đa 40 từ.
- san_pham_ten: tên sản phẩm được giới thiệu, tiếng Việt, tối đa 8 chữ. Video kiến thức, kể chuyện, dịch vụ thì không có sản phẩm, để rỗng.
- san_pham_ta: hình dáng, màu, chất liệu của sản phẩm, tiếng Anh, tối đa 40 từ.
- net_ve: kiểu hình chung của cả video, tiếng Anh, tối đa 20 từ. Người dùng không nói thì là ảnh chụp thật, ánh sáng tự nhiên. Không nhắc chữ hay phụ đề.""", KHUON, kiem, nong=0.3)
    return [_muc(k, d[f"{k}_ten"].strip()[:60], d[f"{k}_ta"], d["net_ve"], ngang) for k in LOAI if d[f"{k}_ta"].strip()]


def cua(d) -> list[dict]:
    """Ảnh nên có của dự án đã có lời, kèm tên file nếu người dùng đã gửi. Chỉ kể món có cảnh dùng tới."""
    da, chung = d.da, d.da["chung"]
    if not chung:
        return []
    quay = [c for c in da["canh"] if c["cong_cu"] == "wan"]
    can = {"nguoi": any(c.get("co_nguoi") for c in quay), "boi_canh": bool(quay), "san_pham": bool(chung.get("ten_vat")) and any(c.get("co_san_pham") for c in da["canh"])}
    ra = []
    for k, o in O_CHUNG.items():
        if can[k] and chung.get(o):
            co = [p.name for p in d.anh_loai(k) if d.loai_cua(p.name)]
            ten = (da.get("chot") or {}).get("chu_the", "") if k == "san_pham" else ""
            ra.append({**_muc(k, ten, chung[o], chung.get("phong_cach", ""), da["rong"] > da["cao"]), "anh": co[-1] if co else ""})
    return ra
