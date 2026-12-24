"""Dãy thẻ, mỗi thẻ một ảnh hoặc clip thật, hiện lần lượt theo lời đọc."""
from studio.mau_dung import hop_anh

TEN = "Dãy thẻ ảnh"
KHI = "có từ một đến sáu ảnh hoặc clip thật"
MUC = ""
IT, NHIEU, ANH, KIEU, HINH = 0, 0, tuple(range(1, 7)), 2, False


def dung(x):
    n, khe, ghi = len(x.anh), x.u * 3, x.u * 9
    cao = x.H * .72
    tot = None
    for cot in range(1, n + 1):  # thử mọi cách chia cột, lấy cách ảnh to nhất
        hang = -(-n // cot)
        rong = (x.W - khe * (cot - 1)) / cot
        c = (cao - khe * (hang - 1)) / hang - ghi - x.u * 3
        if c < x.u * 8:
            continue
        o = [hop_anh(rong - x.u * 3, c, a) for a in x.anh]
        diem = min(r * h for r, h in o)
        if tot is None or diem > tot[0]:
            tot = (diem, cot, o)
    _, cot, o = tot
    nghieng = [-3, 2.4, -2, 3, -2.6, 2]
    the = [f'<div class="the" id="b{i}" style="{f"rotate:{nghieng[i]}deg" if x.kieu and n > 1 else ""}"><div class="anh" style="width:{r:.0f}px;height:{c:.0f}px">{x.media(a)}</div>'
                  + (f'<p class="ghi" style="width:{r:.0f}px">{x.e(a["ten"])}</p>' if a.get("ten") else "") + "</div>" for i, (a, (r, c)) in enumerate(zip(x.anh, o))]
    hang = "".join(f'<div class="hang">{"".join(the[i:i + cot])}</div>' for i in range(0, n, cot))  # hàng cuối thiếu thẻ thì vẫn nằm giữa
    css = f""".ds{{display:flex;flex-direction:column;gap:{khe:.0f}px}}.hang{{display:flex;justify-content:center;align-items:center;gap:{khe:.0f}px}}
.the{{padding:{x.u * 1.5:.0f}px;border-radius:{x.u * 2.4:.0f}px;background:#fff;color:#16181d;box-shadow:0 {x.u * 1.4:.0f}px {x.u * 4.5:.0f}px #0005}}.anh{{overflow:hidden;border-radius:{x.u * 1.5:.0f}px}}.anh img,.anh video{{display:block;width:100%;height:100%;object-fit:contain}}
.ghi{{min-width:100%;padding:{x.u * 1.2:.0f}px {x.u * .5:.0f}px 0;text-align:center;font-weight:800;line-height:1.2;font-size:{min(x.u * 4, max(x.u * 2.4, min(r for r, _ in o) / 11)):.0f}px;display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}}"""
    js = 'ANH.forEach((t,i)=>{tl.from("#b"+i,{y:200,opacity:0,scale:.7,duration:.55*k,ease:"back.out(1.4)"},t);tl.fromTo("#b"+i+" .anh>*",{scale:1},{scale:1.05,duration:Math.max(.5,dai-t),ease:"none"},t)});'
    return f'<div class="ds">{hang}</div>', css, js
