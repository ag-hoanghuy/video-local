"""Qwen chọn mẫu dựng sẵn cho từng cảnh chữ và điền chữ; code kiểm lại, không đạt thì cảnh đó dùng hình máy vẽ như trước."""

from __future__ import annotations

import json
import re

from studio import cau_doc, mau_dung, may
from studio.ke_hoach import CHUOI, HE_THONG, LENH, SO_NGUYEN, khuon, nguon_canh, so_la, tu, tu_la

MOI_LAN = 5  # số cảnh mỗi lần hỏi
NGHIEM = 2  # hai lần đầu còn mục sai thì bắt sửa, lần thứ ba thì bỏ mẫu của cảnh sai
CHU_DAI, PHU_DAI = 90, 90
LENH_YC = re.compile(r"\b(?:npx|npm|pip|git|brew|yarn|pnpm|docker|curl|apt) +(?:install|i|add|clone|run|pull|skills|create|-)(?: +[!-~]+(?=\s|$))+", re.I)  # câu lệnh trong yêu cầu
MUC = {"type": "array", "items": khuon(chu=CHUOI, phu=CHUOI)}


def ds_mau() -> dict:
    """Các mẫu điền bằng chữ (mẫu chỉ dành cho ảnh thật thì code tự chọn)."""
    return {t: m for t, m in mau_dung.doc().items() if 0 in m.ANH}


def nguon(da: dict) -> str:
    chot = da.get("chot") or {}
    return " . ".join([da.get("yeu_cau", ""), chot.get("chu_the", ""), *chot.get("phai_co", []), *chot.get("thong_tin", [])])


def loi(ten: str, muc: list[dict], c: dict, da: dict) -> str:
    """Vì sao mẫu và chữ vừa điền không dùng được; rỗng là đạt."""
    sai = mau_dung.sai(ten, muc)
    if sai:
        return sai
    biet, chu = nguon(da), " ".join(f"{x['chu']} {x['phu']}" for x in muc)
    if any(len(x["chu"]) > CHU_DAI or len(x["phu"]) > PHU_DAI for x in muc):
        return "chữ dài quá"
    if ten == "lenh":
        la = next((x["chu"] for x in muc if " ".join(x["chu"].split()) not in " ".join(biet.split())), "")
        return f"lệnh \"{la[:40]}\" không có trong yêu cầu" if la else ""
    if so_la(chu, f"{biet} . {c.get('loi', '')}"):
        return "có số không nằm trong lời đọc"
    la = tu_la(chu, f"{c.get('loi', '')} {c.get('tieu_de', '')} {' '.join(c.get('dong') or [])} {nguon_canh(da, c, biet) if any(x is c or x.get('so') == c.get('so') for x in da.get('canh', [])) else biet}")
    return f"chữ không có trong lời đọc: {', '.join(la[:5])}" if len(la) > len(tu(chu)) / 5 else ""


def lam_gon(muc: list[dict]) -> list[dict]:
    ra = [{"chu": " ".join(x["chu"].split()).rstrip(".,;:"), "phu": " ".join(x["phu"].split()).rstrip(".,;:")} for x in muc]
    return [{**x, "phu": "" if x["phu"].lower() == x["chu"].lower() else x["phu"]} for x in ra if x["chu"]]


def bang_mau(ten=None) -> str:
    return "\n".join(f"- {t}: {m.KHI}. {m.IT if m.IT == m.NHIEU else f'{m.IT} đến {m.NHIEU}'} mục, {m.MUC}." for t, m in ds_mau().items() if ten in (None, t))


def can_chon(da: dict) -> list[dict]:
    from studio.cong_cu.code import bang_so

    return [c for c in da["canh"] if c["cong_cu"] == "code" and not c.get("so_that") and not c.get("can_tai")
            and not (c.get("dung") or {}).get("tay") and not bang_so(c)]


def chon(da: dict, dung=lambda: False, tien=lambda x, n: None, ghi=lambda cau: None, chi: set[int] = frozenset()) -> None:
    """Điền c["dung"] cho các cảnh chữ. Cảnh người dùng tự chọn mẫu thì giữ mẫu, chữ sẽ điền lại theo lời mới."""
    for c in da["canh"]:
        if chi and c["so"] not in chi:
            continue
        if (c.get("dung") or {}).get("tay"):
            c["dung"].update(muc=[], can_dien=c["dung"]["mau"] in ds_mau())
        else:
            c.pop("dung", None)
    ds = [c for c in can_chon(da) if not chi or c["so"] in chi]
    for i in range(0, len(ds), MOI_LAN):
        tien(i, len(ds))
        nhom = {c["so"]: c for c in ds[i:i + MOI_LAN]}
        try:
            kq = _hoi(da, nhom, dung)
        except may.QwenHong as exc:
            ghi(f"chọn mẫu cho cảnh {', '.join(map(str, nhom))}: {exc}")
            continue
        for so, x in kq.items():
            c, muc = nhom[so], lam_gon(x["muc"])
            sai = loi(x["mau"], muc, c, da) if x["mau"] != "khong" else ""
            c["dung"] = {"mau": "khong", "muc": []} if x["mau"] == "khong" or sai else {"mau": x["mau"], "muc": muc}
            if sai:
                ghi(f"cảnh {so}: bỏ mẫu {x['mau']} ({sai})")
            elif x["mau"] == "khong" and x["thieu_mau"].strip():
                ghi(f"cảnh {so}: chưa có mẫu cho: {x['thieu_mau'].strip()[:100]}")


def cau_lenh(da: dict, c: dict) -> str:
    """Lời chỉ nói "một câu lệnh", còn chữ của lệnh phải hiện trên hình: trả lệnh đó cho một cảnh của câu đang nhắc tới nó."""
    k = cau_doc.tai(da, c["so"])
    if not re.search(r"\blệnh\b", k["loi"], re.I) or not (m := LENH_YC.search(da.get("yeu_cau", ""))):
        return ""
    chu = [x for x in da["canh"] if x["so"] in k["canh"] and x["cong_cu"] == "code"]
    hien = next((x for x in chu if LENH.search(x.get("y", ""))), chu[-1] if chu else c)
    return m[0].strip().rstrip(".,;:") if hien["so"] == c["so"] else ""


def _hoi(da: dict, nhom: dict[int, dict], dung) -> dict[int, dict]:
    kieu, lan = ["khong", *ds_mau()], []

    def kiem(d):
        co = {int(x["so"]): x for x in d["canh"]}
        if not set(nhom) <= set(co):
            raise ValueError(f"thiếu cảnh {sorted(set(nhom) - set(co))}")
        lan.append(1)
        if len(lan) <= NGHIEM:
            sai = [f"cảnh {s}: {l}" for s, c in nhom.items() if co[s]["mau"] != "khong" and (l := loi(co[s]["mau"], lam_gon(co[s]["muc"]), c, da))]
            if sai:
                raise ValueError("; ".join(sai) + ". Sửa lại, hoặc ghi khong")

    canh = [{"so": c["so"], "giay": c["giay"], "chu_lon": c.get("tieu_de", ""), "loi_doc": c.get("loi", ""), "dong_phu": c.get("dong") or [], **({"cau_lenh": l} if (l := cau_lenh(da, c)) else {})} for c in nhom.values()]
    d = may.viet_qwen(HE_THONG, f"""Yêu cầu của người dùng: {da['yeu_cau']}

Mỗi cảnh chữ dưới đây được dựng bằng một mẫu có sẵn, hoặc bằng hình minh họa do máy vẽ (khong). Chọn cho từng cảnh:
{json.dumps(canh, ensure_ascii=False)}

Các mẫu:
{bang_mau()}
- khong: vẽ hình minh họa. Dùng cho cảnh kể chuyện, tả tình huống, cảm xúc, hoặc khi không mẫu nào hợp.

Chỉ chọn mẫu khi lời đọc của cảnh thật sự có đủ dữ liệu cho mẫu đó; lưỡng lự thì chọn khong. Cảnh có cau_lenh thì chọn mẫu lenh, chu chép y nguyên câu lệnh đó. Trả đủ {len(nhom)} cảnh:
- mau: tên mẫu.
- muc: các mục theo đúng thứ tự lời đọc nhắc tới. Chữ lấy từ loi_doc, không bịa thêm ý, không thêm số. khong thì để [].
- thieu_mau: khi chọn khong mà cảnh cần một kiểu dựng chưa có ở trên thì ghi kiểu đó, tối đa 8 chữ. Còn lại để rỗng.""",
                      khuon(canh={"type": "array", "items": khuon(so=SO_NGUYEN, mau={"type": "string", "enum": kieu}, muc=MUC, thieu_mau=CHUOI)}), kiem, dung, nong=0.2)
    return {int(x["so"]): x for x in d["canh"] if int(x["so"]) in nhom}


def dien(c: dict, da: dict, dung=lambda: False) -> str:
    """Điền chữ cho mẫu người dùng tự chọn. Trả lý do nếu cảnh không đủ dữ liệu."""
    ten, sai = c["dung"]["mau"], []

    def kiem(d):
        muc = lam_gon(d["muc"])
        l = loi(ten, muc, c, da) if muc else ""
        sai[:] = [l or ("" if muc else "lời đọc không đủ dữ liệu")]
        if l:
            raise ValueError(l)

    try:
        d = may.viet_qwen(HE_THONG, f"""Yêu cầu của người dùng: {da['yeu_cau']}
Cảnh: {json.dumps({"chu_lon": c.get("tieu_de", ""), "loi_doc": c.get("loi", ""), "dong_phu": c.get("dong") or []}, ensure_ascii=False)}

Cảnh này dựng bằng mẫu:
{bang_mau(ten)}

muc: các mục theo đúng thứ tự lời đọc nhắc tới, chữ lấy từ loi_doc, không bịa thêm ý, không thêm số. Lời đọc không đủ dữ liệu cho mẫu này thì để [].""",
                          khuon(muc=MUC), kiem, dung, nong=0.2)
    except may.QwenHong:
        return sai[0] if sai and sai[0] else "Qwen chưa điền được"
    if not sai[0]:
        c["dung"].update(muc=lam_gon(d["muc"]), can_dien=False)
    return sai[0]


def viet_can(da: dict, dung=lambda: False, ghi=lambda cau: None) -> None:
    """Sau khi có kịch bản mới biết cảnh cần ảnh gì: ghi một câu cho người dùng dễ chuẩn bị."""
    ds = [c for c in da["canh"] if c.get("can_tai") and c["cong_cu"] == "code"]
    for c in ds:
        c["can_gi"] = ""
    for i in range(0, len(ds), 8):
        nhom = {c["so"]: c for c in ds[i:i + 8]}

        def kiem(d):
            co = {int(x["so"]) for x in d["canh"] if x["can"].strip()}
            if not set(nhom) <= co:
                raise ValueError(f"thiếu cảnh {sorted(set(nhom) - co)}")

        canh = [{"so": c["so"], "loi_doc": c.get("loi", ""), "trong_video_mau": (c.get("that") or {}).get("ta", ""),
                 "loai": (c.get("that") or {}).get("loai", "")} for c in nhom.values()]
        try:
            d = may.viet_qwen(HE_THONG, f"""Video mới nói về: {(da.get('chot') or {}).get('chu_the', '') or da['yeu_cau']}
Các cảnh sau trong video mẫu có ảnh chụp màn hình, ảnh thật hoặc clip thật. Video mới cần người dùng tự chụp, tự quay thứ tương ứng:
{json.dumps(canh, ensure_ascii=False)}

can: với từng cảnh, viết một câu ngắn (tối đa 16 chữ) bảo người dùng cần chụp hoặc quay cái gì cho hợp loi_doc của video MỚI, ví dụ "Ảnh chụp trang GitHub của dự án", "Clip quay lúc xay cà phê". Không nhắc nội dung của video mẫu.""",
                              khuon(canh={"type": "array", "items": khuon(so=SO_NGUYEN, can=CHUOI)}), kiem, dung, nong=0.2)
        except may.QwenHong as exc:
            ghi(f"chưa viết được cảnh cần ảnh gì: {exc}")
            continue
        for x in d["canh"]:
            if int(x["so"]) in nhom:
                nhom[int(x["so"])]["can_gi"] = x["can"].strip().rstrip(".")[:120]
