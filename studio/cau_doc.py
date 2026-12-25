"""Câu đọc của video mới: mỗi câu chạy qua một hoặc vài cảnh liền nhau, ngắt đúng chỗ video mẫu ngắt.

Trước đây mỗi cảnh phải có một câu riêng, nên video cắt nhanh (cảnh 1 đến 2 giây) chỉ đủ chỗ cho 4 đến 6 tiếng: câu cụt, lặp ý.
Số cảnh, thứ tự và độ dài cảnh vẫn y như video mẫu; ở đây chỉ gom cảnh để đọc. Dự án cũ không có da["cau"] thì coi như mỗi cảnh một câu.
"""

from __future__ import annotations

import re

NGAN, DAI = 2.0, 12.0  # giây; câu ngắn hơn thì đọc chung với câu bên cạnh, dài hơn thì tách
TU_GOM = 3.0  # đoạn mẫu không có ai nói: gom cảnh đến khi đủ chừng này giây
IM = 1.5  # mẫu im lâu hơn chừng này giây thì đoạn im thành câu riêng


def tach_loi_goc(loi_goc: list[dict]) -> list[dict]:
    """Một dòng nhận dạng có khi gồm nhiều câu: tách ở dấu hết câu, giờ chia theo độ dài chữ."""
    ra = []
    for l in sorted(loi_goc, key=lambda l: l["start"]):
        cau = [c for c in re.split(r"(?<=[.!?…])\s+", l["text"].strip()) if c] or [""]
        t, don = l["start"], (l["end"] - l["start"]) / max(1, sum(map(len, cau)))
        for c in cau:
            het = t + len(c) * don if c else l["end"]
            ra.append({"start": t, "end": het, "text": c})
            t = het
    return ra


def chia(canh: list[dict], loi_goc: list[dict] = (), dau: set[int] = frozenset()) -> list[dict]:
    """Gom cảnh thành câu. `dau`: số của các cảnh bắt buộc mở câu mới (đầu mỗi mục Level 1, Level 2...)."""
    n, t = len(canh), [0.0]
    for c in canh:
        t.append(t[-1] + c["giay"])
    goc = [l for l in tach_loi_goc(loi_goc) if l["end"] > l["start"] and l["start"] < t[-1]]
    gan = lambda x: min(range(n + 1), key=lambda i: abs(t[i] - x))  # chỗ cắt cảnh gần nhất
    cung = {0, n} | {i for i, c in enumerate(canh) if c["so"] in dau}
    moc, im, het = set(cung), [], 0.0
    for l in goc:
        if l["start"] - het > IM:
            im.append((gan(het), gan(l["start"])))
            moc |= {*im[-1]}
        else:
            moc.add(gan((het + l["start"]) / 2))
        het = max(het, l["end"])
    if t[-1] - het > IM:
        im.append((gan(het), n))
        moc.add(gan(het))
    for a, b in im:
        dai = 0.0
        for i in range(a, b - 1):
            dai += canh[i]["giay"]
            if dai >= TU_GOM:
                moc.add(i + 1)
                dai = 0.0
    doan = [[a, b] for a, b in zip(sorted(moc), sorted(moc)[1:])]
    giay = lambda x: t[x[1]] - t[x[0]]
    i = 0
    while i < len(doan):  # câu dài quá: tách ở chỗ cắt cảnh gần giữa nhất
        a, b = doan[i]
        if giay(doan[i]) > DAI and b - a > 1:
            g = min(range(a + 1, b), key=lambda k: abs(t[k] - (t[a] + t[b]) / 2))
            doan[i:i + 1] = [[a, g], [g, b]]
        else:
            i += 1
    while True:  # câu ngắn quá: đọc chung với câu bên cạnh, trừ khi hai câu thuộc hai mục khác nhau
        ung = [(giay(doan[i]) + giay(doan[i + 1]), i) for i in range(len(doan) - 1)
               if min(giay(doan[i]), giay(doan[i + 1])) < NGAN and doan[i][1] not in cung and giay(doan[i]) + giay(doan[i + 1]) <= DAI]
        if not ung:
            break
        i = min(ung)[1]
        doan[i:i + 2] = [[doan[i][0], doan[i + 1][1]]]
    ra = []
    for a, b in doan:
        trong = [l for l in goc if t[a] <= (l["start"] + l["end"]) / 2 < t[b]]
        ra.append({"so": canh[a]["so"], "canh": [c["so"] for c in canh[a:b]], "giay": round(t[b] - t[a], 2),
                   "so_cau": max(1, len(trong)), "hoi": any(l["text"].endswith("?") for l in trong), "loi": ""})
    return ra


def cua(da: dict) -> list[dict]:
    """Các câu của dự án, đủ mọi cảnh. Dự án cũ: mỗi cảnh một câu."""
    ds = da.get("cau") or []
    if [s for k in ds for s in k["canh"]] == [c["so"] for c in da["canh"]]:
        return ds
    return [{"so": c["so"], "canh": [c["so"]], "giay": c["giay"], "loi": c.get("loi", ""), **({"noi": c["noi"]} if c.get("noi") else {})} for c in da["canh"]]


def tai(da: dict, so: int) -> dict:
    """Câu đang đọc ở cảnh `so`."""
    return next(k for k in cua(da) if so in k["canh"])


def ten(k: dict) -> str:
    a, b = k["canh"][0], k["canh"][-1]
    return f"{a} đến {b}" if b > a else str(a)


def chia_loi(loi: str, giay: list[float]) -> list[str]:
    """Phần lời đang đọc ở từng cảnh, chia theo thời lượng; lệch một chữ mà trúng dấu câu thì cắt ở dấu câu."""
    w = loi.split()
    nang = [sum(len(s) if s.isdigit() else 1 for s in re.findall(r"\w+", x)) for x in w]
    tong, moc, dem = sum(giay) or 1, [0], 0.0
    cong = [0]
    for x in nang:
        cong.append(cong[-1] + x)
    for g in giay[:-1]:
        dem += g
        dich = cong[-1] * dem / tong
        i = min(range(moc[-1], len(w) + 1), key=lambda i: abs(cong[i] - dich))
        moc.append(next((k for k in (i, i - 1, i + 1) if moc[-1] < k < len(w) and w[k - 1][-1] in ".,!?;:…"), i))
    moc.append(len(w))
    return [" ".join(w[a:b]) for a, b in zip(moc, moc[1:])]


def dat(da: dict, so: int, loi: str) -> dict:
    """Đổi câu đọc ở cảnh `so`: ghi vào câu và chia lại cho từng cảnh. Trả câu đã đổi."""
    k, theo = tai(da, so), {c["so"]: c for c in da["canh"]}
    k["loi"] = loi
    k.pop("noi", None)
    canh = [theo[s] for s in k["canh"]]
    for c, x in zip(canh, chia_loi(loi, [c["giay"] for c in canh])):
        c["loi"] = x
        c.pop("noi", None)
    return k


def ghi_noi(da: dict, so: int, noi: float) -> None:
    """Nhớ giọng đọc câu này mất bao nhiêu giây (đo thật, trước khi tăng tốc)."""
    k = next((k for k in da.get("cau") or [] if k["so"] == so), None) or next(c for c in da["canh"] if c["so"] == so)
    k["noi"] = round(noi, 2)


def quen_noi(da: dict) -> None:
    """Đổi giọng thì số đo cũ không còn đúng."""
    for x in [*(da.get("cau") or []), *da["canh"]]:
        x.pop("noi", None)
