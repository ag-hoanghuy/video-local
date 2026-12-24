"""Các mẫu dựng cảnh chữ. Mỗi mẫu một file trong thư mục này; thêm file là có mẫu mới.

Một mẫu khai báo: TEN, KHI (khi nào dùng), MUC (mỗi mục điền gì), IT/NHIEU (số mục), ANH (nhận được bao nhiêu ảnh thật),
KIEU (số kiểu bày), HINH (có chỗ cho hình vẽ minh họa không) và hàm dung(x) -> (html, css, js).
Qwen chỉ chọn mẫu và điền chữ. Cỡ chữ do trang tự thu lại cho vừa khung, nên chữ dài hay ngắn đều không tràn.
"""

from __future__ import annotations

import html
import importlib
import json
import re
from pathlib import Path
from types import SimpleNamespace

DOC_TIENG = 4.4  # số tiếng VieNeu đọc mỗi giây
THU_TU = ("buoc", "dong_thoi_gian", "so_lon", "hoi_dap", "danh_sach", "so_do", "lenh", "so_sanh", "trinh_duyet", "the_anh")
TIENG = re.compile(r"\w+(?:[.,]\d+)*")


def doc() -> dict:
    ten = [p.stem for p in Path(__file__).parent.glob("[a-z]*.py")]
    ten.sort(key=lambda t: (THU_TU.index(t) if t in THU_TU else 99, t))
    return {t: importlib.import_module(f"studio.mau_dung.{t}") for t in ten}


def sai(ten: str, muc: list[dict], so_anh: int = 0) -> str:
    """Vì sao mẫu này không dùng được với các mục đang có; rỗng là dùng được."""
    m = doc().get(ten)
    if not m:
        return f"không có mẫu {ten}"
    if so_anh not in m.ANH:
        return f"mẫu {m.TEN} cần {' hoặc '.join(map(str, m.ANH)) if len(m.ANH) < 3 else f'{m.ANH[0]} đến {m.ANH[-1]}'} ảnh"
    if so_anh:  # có ảnh thật thì chữ chỉ là chú thích
        return ""
    if not m.IT <= len(muc) <= m.NHIEU:
        return f"mẫu {m.TEN} cần " + (f"đúng {m.IT} mục" if m.IT == m.NHIEU else f"từ {m.IT} đến {m.NHIEU} mục")
    if any(not x["chu"].strip() for x in muc):
        return "có mục bị trống"
    if len({x["chu"].strip().lower() for x in muc}) < len(muc):
        return "có hai mục giống nhau"
    return m.kiem(muc) if hasattr(m, "kiem") else ""


def moc(loi: str, muc: list[str], giay: float) -> list[float]:
    """Giây mà lời đọc nhắc tới từng mục. Mục không thấy trong lời thì chia đều vào khoảng trống."""
    w = [t.lower() for t in TIENG.findall(loi)]
    nhip = max(DOC_TIENG, len(w) / max(giay, 0.1))
    ra, tu = [], 0
    for m in muc:
        t = [x.lower() for x in TIENG.findall(m)]
        tot, cho = 0.0, None
        for i in range(tu, len(w)):
            khop = len(set(t) & set(w[i:i + len(t) + 1])) / len(set(t)) if t and w[i] in t else 0
            if khop > tot + 0.01:
                tot, cho = khop, i
        ra.append(0.15 + cho / nhip if tot >= 0.5 else None)
        tu = cho + 1 if tot >= 0.5 else tu
    cuoi = max(0.6, giay - 1.4)
    if not muc:
        return []
    if ra[0] is None:
        ra[0] = min(0.7, cuoi)
    for i, t in enumerate(ra):
        if t is None:
            j = next((k for k in range(i, len(ra)) if ra[k] is not None), None)
            het, buoc = (ra[j], j - i + 1) if j is not None else (max(ra[i - 1] + 0.5, min(cuoi, len(w) / nhip)), len(ra) - i)
            ra[i] = ra[i - 1] + (het - ra[i - 1]) / buoc
    khe = min(0.5, cuoi / len(ra))
    for i in range(len(ra)):  # không chồng nhau, và mục cuối vẫn kịp đọc
        ra[i] = max(ra[i], ra[i - 1] + khe if i else 0.35)
    for i in range(len(ra) - 1, -1, -1):
        ra[i] = min(ra[i], cuoi - (len(ra) - 1 - i) * khe)
    return [round(max(0.2, t), 2) for t in ra]


def media(a: dict, cls: str = "", style: str = "") -> str:
    """Thẻ ảnh hoặc clip thật, để nguyên không vẽ lại."""
    e = html.escape(a["file"], quote=True)
    if a.get("clip"):
        return f'<video id="{a["id"]}" class="{cls}" style="{style}" src="{e}" muted playsinline data-start="{a["tu"]}" data-duration="{a["dai"]}" data-track-index="{a["lop"]}"></video>'
    return f'<img id="{a["id"]}" class="{cls}" style="{style}" src="{e}" alt="">'


def hop_anh(rong: float, cao: float, a: dict) -> tuple[float, float]:
    """Cỡ lớn nhất của ảnh trong ô, giữ đúng tỉ lệ."""
    k = min(rong / a["rong"], cao / a["cao"])
    return a["rong"] * k, a["cao"] * k


def trang(ten: str, n: dict, da: dict, mau: dict, kieu: int, giay: float, muc: list[dict], anh: list[dict] = (), hinh: str = "",
          logo: str = "", vung: tuple[int, int] = (0, 0)) -> str:
    """HTML của cả trang. `vung`: số điểm ảnh ở trên và dưới đã dành cho khung kênh."""
    m = doc()[ten]
    W, H = da["rong"], da["cao"]
    Hv = H - sum(vung)
    e = lambda s: html.escape(str(s), quote=True)
    tieu = n.get("tieu_de") or n.get("ten") or ""
    lop_moc = moc(n.get("loi", ""), [x["chu"] + (f" {x['phu']}" if ten in ("dong_thoi_gian", "so_lon") else "") for x in muc], giay)
    muc = [{**x, "chu": x["chu"].strip(), "phu": x.get("phu", "").strip(), "luc": t} for x, t in zip(muc, lop_moc)]
    anh = [dict(a) for a in anh]
    for i, (a, t) in enumerate(zip(anh, moc(n.get("loi", ""), [a.get("ten", "") for a in anh], giay))):
        t = 0.35 if i == 0 else t
        a.update(id=f"m{i}", luc=t, lop=i + 1, tu=round(max(0, t - 0.1), 2), dai=round(giay - max(0, t - 0.1), 2))
    le = round(min(W, Hv) * 0.065)
    x = SimpleNamespace(W=W - 2 * le, H=Hv - 2 * le, ngang=W > Hv, muc=muc, anh=anh, hinh=hinh if m.HINH else "", kieu=kieu % m.KIEU, giay=giay,
                        e=e, tieu=tieu, u=min(W, Hv) / 100, media=media, mau=mau)
    than, css, js = m.dung(x)
    dau = "" if getattr(m, "KHONG_TIEU", False) else (
        '<div id="dau">' + (f'<span id="muc">{e(n["muc"])}</span>' if n.get("muc") and not any(vung) else "")
        + "<h1>" + " ".join(f'<span class="tu"><i>{e(t)}</i></span>' for t in tieu.split()) + "</h1></div>")
    return f"""<!doctype html><html lang="vi"><head><meta charset="utf-8"><script src="gsap.min.js"></script><style>
*{{margin:0;padding:0;box-sizing:border-box}}body{{width:{W}px;height:{H}px;overflow:hidden;background:{mau['nen']}}}
#root{{--nen:{mau['nen']};--chu:{mau['chu']};--nhan:{mau['nhan']};--tn:{mau['tren_nhan']};--tieu:{mau.get('tieu', mau['chu'])};--the:color-mix(in srgb,var(--chu) 9%,var(--nen));--vien:color-mix(in srgb,var(--chu) 22%,var(--nen));--u:{min(W, Hv) / 100:.2f}px;--z:1;
position:relative;width:{W}px;height:{H}px;overflow:hidden;color:var(--chu);font-family:"Be Vietnam Pro",sans-serif;font-weight:600;line-height:1.3;background:var(--nen)}}
#luoi{{position:absolute;inset:-90px;opacity:.1;background:linear-gradient(var(--chu) 2px,transparent 2px) 0 0/90px 90px,linear-gradient(90deg,var(--chu) 2px,transparent 2px) 0 0/90px 90px}}
#vung{{position:absolute;left:0;top:{vung[0]}px;width:{W}px;height:{Hv}px;padding:{le}px;display:flex;align-items:center}}
#gon{{width:100%;display:flex;flex-direction:column;gap:calc(var(--u)*5*var(--z))}}
#dau{{display:flex;flex-direction:column;align-items:flex-start;gap:calc(var(--u)*2.4*var(--z))}}
#muc{{font-size:calc(var(--u)*4*var(--z));font-weight:800;line-height:1;padding:.42em .8em .46em;border-radius:99px;background:var(--nhan);color:var(--tn)}}
h1{{font-size:calc(var(--u)*8.4*min(var(--z),1.2));font-weight:800;line-height:1.16;letter-spacing:-.02em;text-wrap:balance;color:var(--tieu)}}
.tu{{display:inline-block;overflow:hidden;vertical-align:top;padding:.06em 0 .1em}}.tu i{{display:inline-block;font-style:normal}}
.lon{{font-size:calc(var(--u)*5.2*var(--z));font-weight:800;line-height:1.22;text-wrap:balance}}.nho{{font-size:calc(var(--u)*3.9*var(--z));line-height:1.35;font-weight:600;opacity:.82}}
.ve{{display:block;object-fit:contain;margin:auto}}#logo{{position:absolute;right:{W * .05:.0f}px;top:{vung[0] + Hv * .03:.0f}px;max-width:{W * .2:.0f}px;max-height:{Hv * .08:.0f}px}}
{css}
</style></head><body>
<div id="root" data-composition-id="main" data-start="0" data-duration="{giay}" data-fps="{da['fps']}" data-width="{W}" data-height="{H}">
<div id="luoi"></div><div id="vung"><div id="gon">{dau}{than}</div></div>{f'<img id="logo" src="{e(logo)}" alt="">' if logo else ''}
</div><script>
const $$=s=>[...document.querySelectorAll(s)],goc=$$("#root")[0],gon=$$("#gon")[0];
// thu cả trang lại từng nấc cho tới khi mọi chữ nằm trong khung; không đo #gon theo chiều ngang vì vật đang bay vào cũng bị tính
const vua=()=>{{for(let z={1.25 if getattr(m, "KHONG_TIEU", False) else 1.6};z>.3;z-=.03){{goc.style.setProperty("--z",z.toFixed(2));if(gon.offsetHeight<={x.H}&&$$(".b,.bong,.so-hop").every(o=>o.offsetWidth<=gon.clientWidth+1)&&$$("h1,.tu,.lon,.nho,.hop,#so").every(o=>o.scrollWidth<=o.clientWidth+2))break}}}};
vua();document.fonts.load('800 40px "Be Vietnam Pro"').then(vua);document.fonts.ready.then(vua);
const tl=gsap.timeline({{paused:true}}),dai={giay},k=Math.min(1,dai/3.5),MUC={json.dumps([v['luc'] for v in muc])},ANH={json.dumps([a['luc'] for a in anh])};
tl.fromTo("#luoi",{{x:-45,y:-45}},{{x:45,y:45,duration:dai,ease:"none"}},0);
if($$(".tu").length)tl.from(".tu i",{{yPercent:115,duration:.5*k,stagger:.05*k,ease:"power3.out"}},.05);
if($$("#muc").length)tl.from("#muc",{{scale:0,duration:.45*k,ease:"back.out(1.8)"}},.05);
if($$(".ve").length){{tl.from(".ve",{{scale:.4,opacity:0,duration:.6*k,ease:"back.out(1.5)"}},.2*k);tl.fromTo("#lac",{{rotation:-2.5}},{{rotation:2.5,duration:1.1,repeat:Math.ceil(dai/1.1),yoyo:true,ease:"sine.inOut"}},0)}}
// mục hiện mờ từ đầu, tới lúc được đọc thì sáng lên
const sang=(s,i,them={{}})=>{{const t=.3*k+i*.1;tl.from(s,{{y:50,opacity:0,duration:.45*k,ease:"power3.out"}},t);tl.fromTo(s+">*",{{opacity:.38}},{{opacity:1,duration:.3,immediateRender:true}},Math.max(MUC[i],t+.1));tl.fromTo(s,{{scale:1}},{{scale:1.035,duration:.18,yoyo:true,repeat:1,ease:"sine.inOut",...them}},Math.max(MUC[i],t+.5*k))}};
{js}
window.__timelines={{main:tl}};
</script></body></html>"""
