"""Danh sách có dấu tích, tích từng dòng theo lời đọc."""
TEN = "Danh sách"
KHI = "cảnh kể nhiều ý ngang hàng: lợi ích, đồ cần có, mẹo, lưu ý"
MUC = "mỗi mục là một ý. chu: 2 đến 7 chữ. phu: để rỗng"
IT, NHIEU, ANH, KIEU, HINH = 2, 6, (0,), 3, True
TICH = '<svg viewBox="0 0 24 24"><path d="M4 12.5l5.2 5.2L20 6.8" fill="none" stroke="currentColor" stroke-width="3.6" stroke-linecap="round" stroke-linejoin="round" pathLength="1"/></svg>'


def dung(x):
    than = "".join(f'<div class="b" id="b{i}"><i class="tich">{TICH}</i><div class="hop"><p class="lon">{x.e(m["chu"])}</p>' + (f'<p class="nho">{x.e(m["phu"])}</p>' if m["phu"] else "") + "</div></div>"
                   for i, m in enumerate(x.muc))
    ve = f'<div class="khung-ve"><div id="lac"><img class="ve" src="{x.e(x.hinh)}" alt=""></div></div>' if x.hinh and len(x.muc) <= (6 if x.ngang else 4) else ""
    css = f""".o{{display:flex;flex-direction:{'row-reverse' if x.ngang else 'column'};gap:calc(var(--u)*4);align-items:center}}.khung-ve{{{'flex:0 0 38%' if x.ngang else 'width:100%'}}}.ve{{max-width:100%;height:{x.H * (.6 if x.ngang else .27):.0f}px}}
.ds{{flex:1;width:100%;min-width:0;display:{'grid;grid-template-columns:1fr 1fr' if x.kieu == 2 and not (x.ngang and ve) else 'flex;flex-direction:column'};gap:calc(var(--u)*{2.4 if x.kieu else 0}*var(--z))}}
.b{{display:flex;{'flex-direction:column;' if x.kieu == 2 and not (x.ngang and ve) else 'align-items:center;'}gap:calc(var(--u)*3*var(--z));padding:calc(var(--u)*2.6*var(--z)) {'calc(var(--u)*3.2*var(--z))' if x.kieu else '0'};{'border-radius:calc(var(--u)*3);background:var(--the);border:3px solid var(--vien)' if x.kieu else 'border-top:4px solid var(--vien)'}}}
.b .hop{{flex:1;min-width:0}}.tich{{flex:none;width:calc(var(--u)*8*var(--z));height:calc(var(--u)*8*var(--z));padding:calc(var(--u)*1.3*var(--z));border-radius:{'50%' if x.kieu == 1 else '26%'};background:var(--nhan);color:var(--tn)}}.tich svg{{display:block;width:100%;height:100%}}.tich path{{stroke-dasharray:1}}"""
    js = 'MUC.forEach((t,i)=>{sang("#b"+i,i);tl.fromTo("#b"+i+" path",{strokeDashoffset:1},{strokeDashoffset:0,duration:.35,ease:"power2.out"},Math.max(t,.3*k+i*.1+.2))});'
    return f'<div class="o">{ve}<div class="ds">{than}</div></div>', css, js
