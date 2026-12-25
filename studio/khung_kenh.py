"""Khung cố định của kênh: ảnh người dẫn ở góc, tên kênh, tên mục, dòng chữ dưới đáy, phụ đề chạy theo giọng.

Người dùng điền một lần trong Cài đặt, lưu ở out/studio/khung/. Khung dựng thành lớp trong suốt rồi đè lên clip của từng cảnh.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
from pathlib import Path

from studio import may
from studio.du_an import KHOA, DuAn, kho

import dung_code

CHU = {"ten": 40, "dong_duoi": 70}  # tên trường: số chữ cái nhiều nhất
MAU = {"mau": "#e8622c"}
PHIEN = 1  # đổi cách vẽ khung thì tăng, lớp đã dựng sẽ làm lại
CUM = 7  # số tiếng nhiều nhất của một lần hiện phụ đề


def cho() -> Path:
    return kho() / "khung"


def doc() -> dict:
    try:
        d = json.loads((cho() / "khung.json").read_text(encoding="utf-8"))
        ra = {**{k: str(d.get(k, ""))[:n] for k, n in CHU.items()}, "mau": d.get("mau", MAU["mau"])}
        if not re.fullmatch("#[0-9a-fA-F]{6}", str(ra["mau"])):
            ra["mau"] = MAU["mau"]
    except (OSError, ValueError, AttributeError):
        ra = {**{k: "" for k in CHU}, **MAU}
    p = nguoi()
    return {**ra, "nguoi": int(p.stat().st_mtime) if p else 0}


def nguoi() -> Path | None:
    p = cho() / "nguoi.png"
    return p if p.is_file() else None


def co() -> bool:
    d = doc()
    return bool(d["ten"].strip() or d["dong_duoi"].strip() or d["nguoi"])


def luu(doi: dict) -> dict:
    with KHOA:
        d = {k: v for k, v in doc().items() if k != "nguoi"}
        for k, n in CHU.items():
            if k in doi:
                d[k] = " ".join(str(doi[k]).split())[:n]
        if "mau" in doi:
            if not re.fullmatch("#[0-9a-fA-F]{6}", str(doi["mau"])):
                raise ValueError("màu không hợp lệ")
            d["mau"] = doi["mau"]
        cho().mkdir(parents=True, exist_ok=True)
        tam = cho() / "khung.tam"
        tam.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        tam.replace(cho() / "khung.json")
    return doc()


def dat_nguoi(goc: Path) -> None:
    """Nhận ảnh người dẫn. Ảnh đã tách nền (có phần trong suốt) thì cắt sát người, ảnh thường thì để vào khung bo góc."""
    from PIL import Image, ImageOps

    with Image.open(goc) as im:
        im = ImageOps.exif_transpose(im).convert("RGBA")
    if da_tach(im):
        im = im.crop(im.getchannel("A").getbbox())
    im.thumbnail((900, 1200))
    cho().mkdir(parents=True, exist_ok=True)
    tam = cho() / "nguoi.tam.png"
    im.save(tam)
    tam.replace(cho() / "nguoi.png")


def da_tach(im) -> bool:
    a = im.getchannel("A")
    return a.getextrema()[0] < 20 and sum(a.histogram()[:20]) > 0.05 * im.width * im.height


def vung(da: dict) -> tuple[int, int]:
    """Số điểm ảnh trên và dưới mà nội dung cảnh chữ phải chừa ra."""
    if not da.get("khung"):
        return 0, 0
    tren, duoi = (0.12, 0.19) if da["rong"] > da["cao"] else (0.085, 0.25)
    return round(da["cao"] * tren), round(da["cao"] * duoi)


# ------------------------------------------------------------------ phụ đề
def gio_chu(chu: str, dai: float) -> list[tuple[str, float, float]]:
    """[(chữ, từ giây, đến giây)] tính từ đầu lời: chia theo độ dài chữ, sau dấu câu thì nghỉ. Ước lượng, không nghe lại giọng."""
    w = chu.split()
    nang = [sum(max(1, len(s) - 1 if s.isdigit() else 1) for s in re.findall(r"\w+", x)) or .4 for x in w]
    nghi = [0.9 if x[-1] in ".!?…" else 0.45 if x[-1] in ",;:" else 0 for x in w]
    nghi[-1:] = [0]
    don = dai / max(0.1, sum(nang) + sum(nghi))
    ra, t = [], 0.0
    for x, a, b in zip(w, nang, nghi):
        ra.append((x, round(t, 3), round(t + a * don, 3)))
        t += (a + b) * don
    return ra


def cum_phu_de(gio: list[tuple]) -> list[list[tuple]]:
    """Gom thành từng cụm ngắn, ngắt ở dấu câu; không để một tiếng đứng lẻ."""
    ra: list[list[tuple]] = [[]]
    for i, g in enumerate(gio):
        ra[-1].append(g)
        con = len(gio) - i - 1
        het_cau = g[0][-1] in ".!?…,;:" and len(ra[-1]) >= 3
        if con and (het_cau or len(ra[-1]) >= CUM) and not (con == 1 and len(ra[-1]) <= CUM):
            ra.append([])
    return [c for c in ra if c]


# ------------------------------------------------------------------ dựng lớp đè
def ta_canh(d: DuAn, c: dict, cau: dict | None, dau: float) -> dict:
    """Mọi thứ quyết định lớp khung của một cảnh. `cau`: câu đọc của cảnh; `dau`: giây bắt đầu của cảnh."""
    gio = gio_chu(cau["text"], cau["dai"]) if cau else []
    lech = cau["start"] - dau if cau else 0
    giay = dung_code.at(c["khung"], dung_code.fps_value(d.da["fps"]))
    return {"phien": PHIEN, **doc(), "rong": d.da["rong"], "cao": d.da["cao"], "fps": d.da["fps"], "giay": giay, "muc": c.get("muc", ""), "dau_video": c["so"] == 1,
            "tien": [c["so"], len(d.da["canh"])],
            "phu_de": [[(x, round(a + lech, 3), round(b + lech, 3)) for x, a, b in cum] for cum in cum_phu_de(gio)
                       if cum[0][1] + lech < giay and cum[-1][2] + lech > 0]}  # câu chạy qua nhiều cảnh: mỗi cảnh chỉ hiện phần đang đọc


def trang(t: dict, tach: bool) -> str:
    e = lambda s: html.escape(str(s), quote=True)
    W, H, ngang = t["rong"], t["cao"], t["rong"] > t["cao"]
    u, giay = min(W, H) / 100, t["giay"]
    tren, duoi = vung({**t, "khung": True})
    tren_nhan = _tren(t["mau"])
    dong = f'<div id="day">{e(t["dong_duoi"])}</div>' if t["dong_duoi"] else ""
    cao_day = (duoi * (.3 if ngang else .2)) if dong else 0
    nguoi_cao, nguoi_rong = (duoi - cao_day) * (1.12 if tach else .88), W * (.15 if ngang else .27)
    co_nguoi = bool(t["nguoi"])
    trai = (nguoi_rong + 5 * u) if co_nguoi else 4 * u
    cum = "".join(f'<p class="cum" id="c{i}">' + " ".join(f'<span id="c{i}_{j}">{e(x)}</span>' for j, (x, _, _) in enumerate(c)) + "</p>" for i, c in enumerate(t["phu_de"]))
    lenh = []
    for i, c in enumerate(t["phu_de"]):
        a, b = max(0, c[0][1] - .05), t["phu_de"][i + 1][0][1] - .05 if i + 1 < len(t["phu_de"]) else min(giay, c[-1][2] + .5)
        lenh.append([i, round(a, 3), round(b, 3), [[round(p, 3), round(q, 3)] for _, p, q in c]])
    so, tong = t["tien"]
    return f"""<!doctype html><html lang="vi"><head><meta charset="utf-8"><script src="gsap.min.js"></script><style>
*{{margin:0;padding:0;box-sizing:border-box}}html,body{{width:{W}px;height:{H}px;overflow:hidden;background:transparent}}
#root{{position:relative;width:{W}px;height:{H}px;overflow:hidden;font-family:"Be Vietnam Pro",sans-serif;font-weight:800;line-height:1.2;--n:{t['mau']};--tn:{tren_nhan}}}
#ten,#muc{{position:absolute;top:{tren * .3:.0f}px;height:{tren * .52:.0f}px;display:flex;align-items:center;padding:0 {2.4 * u:.0f}px;border-radius:99px;font-size:{min(3.7 * u, tren * .27):.1f}px;white-space:nowrap}}
#ten{{left:{4 * u:.0f}px;background:#101216;color:#fff;gap:{1.4 * u:.0f}px}}#ten i{{width:{1.8 * u:.0f}px;height:{1.8 * u:.0f}px;border-radius:50%;background:var(--n)}}
#muc{{right:{4 * u:.0f}px;background:var(--n);color:var(--tn)}}
#vach{{position:absolute;left:0;top:0;height:{max(6, .9 * u):.0f}px;width:{100 * so / tong:.2f}%;background:var(--n)}}
#day{{position:absolute;left:0;right:0;bottom:0;height:{cao_day:.0f}px;display:flex;align-items:center;justify-content:center;background:var(--n);color:var(--tn);font-size:{min(3.9 * u, cao_day * .46, W * .92 / max(8, len(t['dong_duoi'])) / .58):.1f}px;white-space:nowrap}}
#nguoi{{position:absolute;left:{3 * u:.0f}px;bottom:{cao_day + (0 if tach else duoi * .05):.0f}px;width:{nguoi_rong:.0f}px;height:{nguoi_cao:.0f}px;display:flex;align-items:flex-end;justify-content:center}}
#nguoi img{{{'max-width:100%;max-height:100%;filter:drop-shadow(0 6px 14px #0007)' if tach else f'width:100%;height:100%;object-fit:cover;object-position:50% 20%;border-radius:{4 * u:.0f}px;border:{.8 * u:.0f}px solid #fff;box-shadow:0 6px 18px #0006'}}}
#pd{{position:absolute;left:{trai:.0f}px;right:{4 * u:.0f}px;bottom:{cao_day:.0f}px;height:{duoi - cao_day:.0f}px}}
.cum{{position:absolute;left:0;right:0;top:50%;transform:translateY(-50%);text-align:{'left' if co_nguoi and not ngang else 'center'};text-wrap:balance;font-size:{(4.6 if ngang else 5.2) * u:.1f}px;color:#fff;opacity:0;-webkit-text-stroke:{1.3 * u:.1f}px #101216;paint-order:stroke fill}}
.cum span{{display:inline-block;padding:0 .1em;border-radius:.22em}}
</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{giay}" data-fps="{t['fps']}" data-width="{W}" data-height="{H}">
<div id="vach"></div>{f'<div id="ten"><i></i>{e(t["ten"])}</div>' if t["ten"] else ""}{f'<div id="muc">{e(t["muc"])}</div>' if t["muc"] else ""}
{'<div id="nguoi"><img src="nguoi.png" alt=""></div>' if co_nguoi else ""}<div id="pd">{cum}</div>{dong}
</div><script>
const tl=gsap.timeline({{paused:true}}),dai={giay};
tl.fromTo("#vach",{{width:"{100 * (so - 1) / tong:.2f}%"}},{{width:"{100 * so / tong:.2f}%",duration:dai,ease:"none"}},0);
if(document.querySelector("#nguoi"))tl.fromTo("#nguoi img",{{y:0}},{{y:{-.8 * u:.1f},duration:.9,repeat:Math.ceil(dai/.9),yoyo:true,ease:"sine.inOut"}},0);
{'tl.from("#ten,#muc,#day,#nguoi",{opacity:0,duration:.4,stagger:.06},0);' if t["dau_video"] else ""}
for(const [i,a,b,ds] of {json.dumps(lenh)}){{
  tl.set("#c"+i,{{opacity:1}},a);tl.set("#c"+i,{{opacity:0}},b);
  ds.forEach(([p,q],j)=>{{const s="#c"+i+"_"+j,het=j+1<ds.length?ds[j+1][0]:Math.min(b,q+.15);tl.set(s,{{color:"{tren_nhan}",backgroundColor:"{t['mau']}",webkitTextStrokeWidth:0}},Math.max(a,p));if(het<dai)tl.set(s,{{color:"#fff",backgroundColor:"transparent",webkitTextStrokeWidth:{1.3 * u:.1f}}},Math.max(a,het))}});
}}
window.__timelines={{main:tl}};
</script></body></html>"""


def _tren(mau: str) -> str:
    from studio.cong_cu.code import tuong_phan

    return max(("#ffffff", "#101216"), key=lambda m: tuong_phan(m, mau))


def de(d: DuAn, c: dict, cau: dict | None, dau: float) -> Path:
    """Clip của cảnh đã có khung và phụ đề. Lớp khung không đổi, clip không đổi thì dùng lại bản cũ."""
    from studio.cong_cu.code import GSAP

    if not may.co_hyperframes():
        raise may.LoiStudio("Chưa cài HyperFrames nên không dựng được khung kênh. Chạy lại setup.bat, hoặc tắt khung kênh.")
    t, tm, goc = ta_canh(d, c, cau, dau), d.thu_muc(c) / "khung", d.clip(c)
    s = goc.stat()
    khoa_lop = hashlib.sha256(json.dumps(t, ensure_ascii=False).encode()).hexdigest()[:16]
    ra, lop = tm / f"co_khung_{khoa_lop}_{s.st_size}_{s.st_mtime_ns}.mp4", tm / f"lop_{khoa_lop}.mov"
    if ra.is_file():
        return ra
    if not lop.is_file():
        shutil.rmtree(tm, ignore_errors=True)  # thư mục này chỉ chứa lớp khung do Studio dựng
        (tm / "html").mkdir(parents=True)
        shutil.copyfile(GSAP, tm / "html" / "gsap.min.js")
        tach = False
        if nguoi():
            from PIL import Image

            shutil.copyfile(nguoi(), tm / "html" / "nguoi.png")
            with Image.open(nguoi()) as im:
                tach = da_tach(im.convert("RGBA"))
        (tm / "html" / "hyperframes.json").write_text(json.dumps({"paths": {"blocks": "compositions", "assets": "assets"}}), encoding="utf-8")
        (tm / "html" / "meta.json").write_text(json.dumps({"id": f"khung{c['so']}", "name": f"khung{c['so']}"}), encoding="utf-8")
        (tm / "html" / "index.html").write_text(trang(t, tach), encoding="utf-8")
        tam = tm / "lop.tam.mov"
        ma = may.chay([dung_code.hf_bin(), "render", "--format", "mov", "--quality", "high", "--output", tam], d.nhat_ky, d.dung,
                      cwd=tm / "html", env=dung_code.NO_TELEMETRY)
        if ma != 0 or not tam.is_file():
            raise RuntimeError(f"cảnh {c['so']}: không dựng được khung kênh (xem nhat_ky.txt)")
        tam.replace(lop)
    for p in tm.glob("co_khung_*"):
        p.unlink()
    tam = tm / "co_khung.tam.mp4"
    may.ffmpeg("-i", goc, "-i", lop, "-filter_complex", "[0:v][1:v]overlay=0:0:eof_action=repeat:format=auto,format=yuv420p[v]", "-map", "[v]",
               "-frames:v", c["khung"], "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-video_track_timescale", "90000", tam)
    tam.replace(ra)
    return ra
