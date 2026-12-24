"""Hai bên đặt cạnh nhau, có hoặc không có ảnh thật."""
TEN = "So sánh"
KHI = "cảnh so hai thứ với nhau: trước và sau, loại này và loại kia"
MUC = "đúng hai mục, mỗi mục một bên. chu: tên bên đó, 1 đến 4 chữ. phu: điểm khác của bên đó, 2 đến 8 chữ"
IT, NHIEU, ANH, KIEU, HINH = 2, 2, (0, 2), 2, False


def kiem(muc):
    return "" if all(m["phu"].strip() for m in muc) else "mẫu So sánh: bên nào cũng phải ghi điểm khác ở phu"


def dung(x):
    doc = not x.ngang and len(x.anh) == 2 and all(a["rong"] > a["cao"] * 1.05 for a in x.anh)  # ảnh ngang trong khung dọc: xếp trên dưới thì ảnh to hơn
    rong = x.W if doc else (x.W - x.u * 4) / 2
    ben = []
    for i in range(2):
        m = x.muc[i] if i < len(x.muc) else {"chu": x.anh[i].get("ten", ""), "phu": ""}
        o = ""
        if len(x.anh) == 2:
            from studio.mau_dung import hop_anh

            r, c = hop_anh(rong - x.u * 4, x.H * (.25 if doc else .52), x.anh[i])
            o = f'<div class="anh" style="width:{r:.0f}px;height:{c:.0f}px">{x.media(x.anh[i])}</div>'
        ben.append(f'<div class="b" id="b{i}">{o}<div class="hop chu-ben">' + (f'<p class="lon">{x.e(m["chu"])}</p>' if m["chu"] else "") + (f'<p class="nho">{x.e(m["phu"])}</p>' if m["phu"] else "") + "</div></div>")
    css = f""".ds{{position:relative;display:flex;flex-direction:{'column' if doc else 'row'};gap:{x.u * 4:.0f}px;align-items:stretch}}.b{{flex:1 1 0;min-width:0;display:flex;flex-direction:column;align-items:center;justify-content:{'center' if not x.anh else 'flex-start'};gap:calc(var(--u)*2.4*var(--z));padding:{x.u * 2:.0f}px;border-radius:calc(var(--u)*3.4);background:var(--the);border:4px solid var(--vien);text-align:center;{f'min-height:{x.H * .42:.0f}px' if not x.anh else ''}}}
#b1{{{'background:var(--nhan);color:var(--tn);' if x.kieu else ''}border-color:var(--nhan)}}.chu-ben{{width:100%;padding:0 calc(var(--u)*1) calc(var(--u)*1.4*var(--z));display:grid;gap:calc(var(--u)*1.6*var(--z))}}.chu-ben .lon{{font-size:calc(var(--u)*{5.4 if x.anh else 6.4}*var(--z))}}
.anh{{border-radius:calc(var(--u)*2);overflow:hidden;flex:none}}.anh img,.anh video{{display:block;width:100%;height:100%;object-fit:contain}}
#vs{{position:absolute;left:50%;top:50%;width:{x.u * 13:.0f}px;height:{x.u * 13:.0f}px;margin:{-x.u * 6.5:.0f}px;border-radius:50%;display:grid;place-items:center;background:var(--chu);color:var(--nen);font-size:{x.u * 5:.0f}px;font-weight:800;z-index:2}}"""
    vs = "" if x.anh else '<b id="vs">VS</b>'
    tu = "ANH" if len(x.anh) == 2 else "MUC"
    js = f'const T={tu}.length?{tu}:[.4,1];tl.from("#b0",{{{"y" if doc else "x"}:-{x.W * .6:.0f},opacity:0,duration:.55*k,ease:"power3.out"}},Math.min(T[0],.35));tl.from("#b1",{{{"y" if doc else "x"}:{x.W * .6:.0f},opacity:0,duration:.55*k,ease:"power3.out"}},Math.min(T[1],dai*.4));if($$("#vs").length)tl.from("#vs",{{scale:0,rotation:-180,duration:.5*k,ease:"back.out(1.8)"}},Math.min(T[1],dai*.4)+.3*k);T.forEach((t,i)=>tl.fromTo("#b"+i,{{scale:1}},{{scale:1.03,duration:.22,yoyo:true,repeat:1}},Math.max(t,Math.min(T[1],dai*.4)+.7*k+i*.5)));'
    return f'<div class="ds">{"".join(ben)}{vs}</div>', css, js
