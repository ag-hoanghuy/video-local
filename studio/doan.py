"""Yêu cầu có các mục theo thứ tự ("7 level", "Bước 1: ... Bước 2: ...") thì code tự chia cảnh: mở đầu, từng mục, kết.

Để Qwen tự chia thì video dài hay bị kết sớm, lặp mục và nhảy thứ tự. Ở đây mỗi lần hỏi, Qwen chỉ thấy đúng một đoạn.
"""

from __future__ import annotations

import re

LEVEL = {"level", "levels", "lv", "lvl", "cấp", "mức", "bậc"}  # cùng một nghĩa
TEN = r"level|lvl|lv|cấp độ|cấp|mức|bậc|bước|phần|mẹo|cách|lý do"
DAU_MUC = re.compile(rf"(?<!\w)({TEN})\s*(\d{{1,2}})\s*[:.)–—-]\s*(?=\D)", re.I)
NHAC_MUC = re.compile(rf"(?<!\w)({TEN})\s*(?:độ\s*)?(\d{{1,2}})(?!\w|[.,]\d)", re.I)
SO_MUC = re.compile(r"(?<![\d.,])(\d{1,2})\s*(levels?|cấp độ|bậc)(?!\w)", re.I)
DAU_CUOI = re.compile(r"(?:^|(?<=[\n.!?;]))\s*(mở đầu|mở bài|kết thúc|kết bài|đoạn kết|kết)\s*:\s*", re.I)
MOI_MUC = re.compile(rf"(mỗi (?:{TEN}))( là| có)? (?:một|1) cảnh", re.I)
KET_SOM = re.compile(r"cảm ơn .{0,20}(?:theo dõi|đã xem)|hẹn gặp lại|(?:nhớ|hãy|đừng quên) (?:like|đăng ký|theo dõi)|(?:level|cấp|mức|bậc)(?: độ)? mấy", re.I)


def loai(ten: str) -> str:
    dau = ten.lower().split()[0]
    return "level" if dau in LEVEL else ten.lower()


def nhac(chu: str) -> set[tuple[str, int]]:
    """Các mục được gọi tên trong câu, ví dụ {("level", 3)}."""
    return {(loai(m[1]), int(m[2])) for m in NHAC_MUC.finditer(chu)}


def cau(chu: str) -> list[str]:
    return [c.strip() for c in re.split(r"(?<=[.!?;])\s+|\n+", chu) if c.strip()]


def tach(chu: str) -> dict | None:
    """{ten, muc: [mô tả từng mục], mo, ket, chung} hoặc None nếu yêu cầu không chia mục."""
    dau = list(DAU_MUC.finditer(chu))
    ten = loai(dau[0][1]) if dau else ""
    if len(dau) >= 3 and [(loai(m[1]), int(m[2])) for m in dau] == [(ten, i) for i in range(1, len(dau) + 1)]:
        goi, n = dau[0][1].strip().capitalize(), len(dau)
    else:
        so = [(int(m[1]), m[2]) for m in SO_MUC.finditer(chu) if 3 <= int(m[1]) <= 12]
        if not so:
            return None
        dau, n = [], so[0][0]
        goi = {"levels": "Level"}.get(so[0][1].lower(), so[0][1].capitalize())
        ten = "level"
    # mỗi mốc kéo đến mốc sau; mục cuối, mở đầu và kết thì hết dòng là hết
    moc = sorted([(m.start(), m.end(), ("muc", i)) for i, m in enumerate(dau)]
                 + [(m.start(), m.end(), ("ket" if m[1].lower() not in ("mở đầu", "mở bài") else "mo", 0)) for m in DAU_CUOI.finditer(chu)])
    ra, con, tu = {"mo": "", "ket": ""}, [], 0
    muc = [""] * n
    for k, (a, b, (kieu, i)) in enumerate(moc):
        het = moc[k + 1][0] if k + 1 < len(moc) else len(chu)
        dong = chu[b:het].split("\n", 1)
        noi, du = dong[0], dong[1] if len(dong) > 1 else ""
        if (kieu == "ket" or kieu == "muc" and i == n - 1) and not du:  # viết liền một dòng: mục cuối và kết chỉ lấy câu đầu
            c = cau(noi)
            noi, du = (c[0] if c else ""), " ".join(c[1:])
        con += [chu[tu:a], du]
        tu = het
        if kieu == "muc":
            muc[i] = noi.strip()
        else:
            ra[kieu] = f"{ra[kieu]} {noi.strip()}".strip()
    con.append(chu[tu:])
    chung = []
    for c in cau("\n".join(con)):
        rieng = {k for t, k in nhac(c) if t == ten and 1 <= k <= n}
        if len(rieng) == 1:  # "Level 4 là đoạn căng nhất" chỉ dành cho đoạn đó
            k = rieng.pop() - 1
            muc[k] = f"{muc[k]} {c}".strip()
        else:
            chung.append(MOI_MUC.sub(r"\1 một đoạn", c))
    return {"ten": ten, "goi": goi, "muc": muc, "chung": " ".join(chung), **ra}


def chia(da: dict) -> list[dict]:
    """[{ten, muc, so, loai, ta, canh, chung}] theo thứ tự; rỗng khi yêu cầu không chia mục hoặc video quá ít cảnh."""
    chot, canh = da.get("chot") or {}, da["canh"]
    t = tach(da["yeu_cau"]) or tach("\n".join(chot.get("phai_co", [])))
    if not t:
        return []
    k, n = len(t["muc"]), len(canh)
    if n < k:
        return []
    ket = max(1, round(n * 0.05)) if n > k else 0
    mo = max(1, round(n * 0.1)) if n > k + 1 else 0
    than = n - mo - ket
    moc = [mo + round(i * than / k) for i in range(k + 1)]
    ra = [{"ten": "Mở đầu", "loai": "mo", "ta": t["mo"], "canh": canh[:mo]}] if mo else []
    ra += [{"ten": f"{t['goi']} {i}", "loai": "muc", "ta": t["muc"][i - 1], "canh": canh[a:b]} for i, (a, b) in enumerate(zip(moc, moc[1:]), 1)]
    ra += [{"ten": "Kết", "loai": "ket", "ta": t["ket"] or chot.get("ket", ""), "canh": canh[n - ket:]}] if ket else []
    for i, d in enumerate(ra):
        d["canh"] = [c["so"] for c in d["canh"]]
        d["so"] = i + 1 - bool(mo) if d["loai"] == "muc" else 0
        d["nhom"], d["chung"] = t["ten"], t["chung"]
    return ra


def cua(da: dict, so: int) -> dict | None:
    return next((d for d in da.get("doan", []) if so in d["canh"]), None)


def hop(chu: str, d: dict) -> bool:
    """Câu này có thuộc đoạn d hoặc thuộc cả video không."""
    khac = {k for t, k in nhac(chu) if t == d["nhom"]} - {d["so"]}
    dau = chu.strip().lower()
    return not khac and not (dau.startswith(("mở đầu", "mở bài")) and d["loai"] != "mo") and not (dau.startswith("kết") and d["loai"] != "ket")


def thu_hep(da: dict, d: dict) -> dict:
    """Bản dự án chỉ còn yêu cầu của đoạn d, để Qwen không viết lấn sang đoạn khác."""
    chot = da["chot"]
    chot = {**chot, "ket": chot.get("ket", "") if d["loai"] == "ket" else "",
            **{k: [MOI_MUC.sub(r"\1 một đoạn", x) for x in chot.get(k, []) if hop(x, d)] for k in ("phai_co", "thong_tin")}}
    viec = {"mo": "mở đầu video, gây tò mò, chưa kể mục nào", "ket": "kết video"}.get(d["loai"], "")
    return {**da, "chot": chot, "yeu_cau": f"{d['chung']}\nCHỈ viết đoạn \"{d['ten']}\": {d['ta'] or viec}".strip()}


def gan(da: dict, doc_duoc) -> None:
    """Ghi vào từng cảnh nó thuộc mục nào, và cảnh nào phải đọc tên mục. `doc_duoc(cảnh)`: cảnh đủ dài để đọc thêm tên mục."""
    theo = {c["so"]: c for c in da["canh"]}
    for c in da["canh"]:
        c.pop("muc", None)
        c.pop("muc_dau", None)
    for d in da["doan"]:
        if d["loai"] == "muc":
            for s in d["canh"]:
                theo[s]["muc"] = d["ten"]
            theo[next((s for s in d["canh"][:3] if doc_duoc(theo[s])), d["canh"][0])]["muc_dau"] = True


def them_ten(ten_muc: str, loi: str) -> str:
    return loi if nhac(ten_muc) & nhac(loi) else f"{ten_muc}: {loi}"
