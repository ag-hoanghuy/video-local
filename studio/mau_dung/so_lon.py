"""Một con số thật to, đếm từ 0 lên."""
import json
import re

TEN = "Số lớn"
KHI = "cảnh xoay quanh đúng một con số đáng nhớ (giá, số lượng, phần trăm)"
MUC = "đúng một mục. chu: con số kèm đơn vị, ví dụ \"29.000 đồng\", \"70%\". phu: con số đó nói về cái gì, 2 đến 9 chữ"
IT, NHIEU, ANH, KIEU, HINH, KHONG_TIEU = 1, 1, (0,), 2, True, True
SO = re.compile(r"\d+(?:[.,]\d+)*")


def kiem(muc):
    if not SO.search(muc[0]["chu"]) or len(muc[0]["chu"]) > 22:
        return "mẫu Số lớn: chu phải là con số kèm đơn vị, thật ngắn"
    return "" if muc[0]["phu"].strip() else "mẫu Số lớn: phu phải nói con số đó về cái gì"


def dung(x):
    m = x.muc[0]
    s = SO.search(m["chu"])
    truoc, so, sau = m["chu"][:s.start()], s[0], m["chu"][s.end():]
    ngan = re.search(r"[.,](?=\d{3}(?:\D|$))", so)
    so_that, le = float(re.sub(r"[.,](?=\d{3}(?:\D|$))", "", so).replace(",", ".")), re.search(r"[.,](\d{1,2})$", so)
    ve = f'<div class="khung-ve"><div id="lac"><img class="ve" src="{x.e(x.hinh)}" alt=""></div></div>' if x.hinh else ""
    than = f'<div class="o">{ve}<div class="so-hop"><p id="so">{x.e(truoc)}<span id="dem">{x.e(so)}</span><small>{x.e(sau)}</small></p><i id="gach"></i><p class="lon" id="nghia">{x.e(m["phu"])}</p></div></div>'
    rong = x.W / x.u * (.5 if x.ngang and x.hinh else 1) - (14 if x.kieu else 2)
    co = min(26, rong / 1.25 / max(1.5, .66 * len(truoc + so) + .36 * len(sau)))  # 1.25: nấc phóng to nhất của trang
    css = f""".o{{display:flex;flex-direction:{'row' if x.ngang and x.hinh else 'column'};gap:calc(var(--u)*5);align-items:center;text-align:center}}
.so-hop{{flex:1;min-width:0;width:100%;display:flex;flex-direction:column;align-items:center;gap:calc(var(--u)*3*var(--z));{'background:var(--nhan);color:var(--tn);border-radius:calc(var(--u)*5);padding:calc(var(--u)*6*var(--z))' if x.kieu else ''}}}
#so{{font-weight:800;line-height:1.05;letter-spacing:-.04em;white-space:nowrap;font-size:calc(var(--u)*{co:.1f}*var(--z));color:{'var(--tn)' if x.kieu else 'var(--nhan)'};font-variant-numeric:tabular-nums;max-width:100%}}#so small{{font-size:.5em;letter-spacing:-.02em}}
#gach{{width:40%;height:calc(var(--u)*1.2);border-radius:9px;background:{'var(--tn)' if x.kieu else 'var(--chu)'}}}#nghia{{font-size:calc(var(--u)*6.4*var(--z));text-wrap:balance}}
.khung-ve{{{'flex:1;' if x.ngang else ''}min-width:0}}.ve{{max-width:100%;height:{x.H * (.7 if x.ngang else .36):.0f}px}}"""
    dau = ngan[0] if ngan else ""
    js = f"""const dem=$$("#dem")[0],o={{v:0}},viet=()=>{{let s=o.v.toFixed({len(le[1]) if le else 0}).replace(".",{json.dumps(le[0][0] if le else ',')});if({json.dumps(dau)})s=s.replace(/\\B(?=(\\d{{3}})+(?!\\d))/g,{json.dumps(dau)});dem.textContent=s}};
const t0=Math.min(MUC[0],.8);tl.from("#so",{{scale:.5,opacity:0,duration:.5*k,ease:"back.out(1.6)"}},t0);tl.fromTo(o,{{v:0}},{{v:{so_that},duration:Math.min(1.4,dai*.35),ease:"power2.out",onUpdate:viet}},t0);
tl.fromTo("#so",{{scale:1}},{{scale:1.07,duration:.2,yoyo:true,repeat:1,ease:"sine.inOut"}},t0+Math.min(1.4,dai*.35)+.55*k);tl.from("#gach",{{scaleX:0,duration:.5*k,ease:"power3.out"}},t0+.3*k);tl.from("#nghia",{{y:60,opacity:0,duration:.5*k,ease:"power3.out"}},t0+.45*k);"""
    return than, css, js
