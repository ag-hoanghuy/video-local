"""Các ô nối nhau bằng mũi tên: cái này dẫn tới cái kia."""
TEN = "Sơ đồ mũi tên"
KHI = "cảnh giải thích cái này dẫn tới cái kia, nguyên nhân và kết quả, dữ liệu đi qua đâu"
MUC = "mỗi mục là một ô, theo thứ tự mũi tên. chu: 1 đến 5 chữ. phu: để rỗng hoặc giải thích ngắn"
IT, NHIEU, ANH, KIEU, HINH = 2, 5, (0,), 2, False


def dung(x):
    ngang = x.ngang and len(x.muc) <= 4
    ten = '<svg class="mt" id="t{0}" viewBox="0 0 40 24"><path d="M2 12H36M26 3l10 9-10 9" fill="none" stroke="currentColor" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    o = []
    for i, m in enumerate(x.muc):
        if i:
            o.append(ten.format(i))
        lech = "" if ngang or not x.kieu else f"align-self:{'flex-end' if i % 2 else 'flex-start'};width:72%"
        o.append(f'<div class="b" id="b{i}" style="{lech}"><div class="hop"><p class="lon">{x.e(m["chu"])}</p>' + (f'<p class="nho">{x.e(m["phu"])}</p>' if m["phu"] else "") + "</div></div>")
    css = f""".ds{{display:flex;flex-direction:{'row' if ngang else 'column'};align-items:{'stretch' if ngang or x.kieu == 0 else 'center'};gap:calc(var(--u)*1.6*var(--z))}}
.b{{{'flex:1 1 0;display:grid;place-items:center;' if ngang else ''}min-width:0;text-align:center;padding:calc(var(--u)*3.4*var(--z)) calc(var(--u)*3*var(--z));border-radius:calc(var(--u)*{9 if x.kieu and not ngang else 3});background:var(--the);border:4px solid var(--vien)}}.b .hop{{width:100%}}
#b{len(x.muc) - 1}{{background:var(--nhan);color:var(--tn);border-color:var(--nhan)}}.mt{{flex:none;align-self:center;color:var(--nhan);width:calc(var(--u)*9*var(--z));height:calc(var(--u)*6.5*var(--z));{'' if ngang else 'rotate:90deg'}}}"""
    js = 'MUC.forEach((t,i)=>{sang("#b"+i,i);if(i)tl.from("#t"+i,{opacity:0,scale:.2,duration:.35,ease:"back.out(2)"},Math.max(.4,t-.25))});'
    return f'<div class="ds">{"".join(o)}</div>', css, js
