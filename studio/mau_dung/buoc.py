"""Các bước làm việc theo thứ tự, có số to."""
TEN = "Các bước"
KHI = "cảnh kể các bước, công đoạn, thứ tự làm việc"
MUC = "mỗi mục là một bước. chu: tên bước, 2 đến 7 chữ. phu: để rỗng hoặc một chi tiết ngắn"
IT, NHIEU, ANH, KIEU, HINH = 2, 5, (0,), 2, False


def dung(x):
    ngang = x.ngang and x.kieu == 0
    than = "".join(f'<div class="b" id="b{i}" style="{f"margin-left:{i * (22 / len(x.muc)):.1f}%" if x.kieu else ""}"><b class="so">{i + 1}</b><div class="hop"><p class="lon">{x.e(m["chu"])}</p>'
                   + (f'<p class="nho">{x.e(m["phu"])}</p>' if m["phu"] else "") + "</div></div>" for i, m in enumerate(x.muc))
    css = f""".ds{{display:flex;flex-direction:{'row' if ngang else 'column'};gap:calc(var(--u)*2.6*var(--z));align-items:stretch}}
.b{{flex:1;display:flex;flex-direction:{'column' if ngang else 'row'};gap:calc(var(--u)*3*var(--z));align-items:{'flex-start' if ngang else 'center'};padding:calc(var(--u)*2.6*var(--z));border-radius:calc(var(--u)*3);background:var(--the);border:3px solid var(--vien)}}
.b .hop{{flex:1;min-width:0}}.so{{flex:none;display:grid;place-items:center;width:calc(var(--u)*11*var(--z));height:calc(var(--u)*11*var(--z));border-radius:{'50%' if x.kieu == 0 else '24%'};background:var(--nhan);color:var(--tn);font-size:calc(var(--u)*6.4*var(--z));font-weight:800;line-height:1}}"""
    return f'<div class="ds">{than}</div>', css, 'MUC.forEach((t,i)=>{sang("#b"+i,i);tl.fromTo("#b"+i+" .so",{scale:1},{scale:1.25,duration:.2,yoyo:true,repeat:1,ease:"sine.inOut"},Math.max(t,.8*k+i*.1))});'
