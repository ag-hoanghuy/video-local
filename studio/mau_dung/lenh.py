"""Cửa sổ lệnh, chữ gõ ra từng ký tự."""
TEN = "Khung lệnh"
KHI = "cảnh cho người xem thấy câu lệnh hoặc đoạn code có thật trong yêu cầu của người dùng"
MUC = "mỗi mục là một dòng. chu: câu lệnh chép y nguyên từ yêu cầu. phu: để rỗng hoặc dòng đó làm gì"
IT, NHIEU, ANH, KIEU, HINH = 1, 5, (0,), 2, False


def dung(x):
    toi = x.kieu == 0
    dong = "".join((f'<p class="ghi">{x.e(("# " if toi else "// ") + m["phu"])}</p>' if m["phu"] else "")
                   + f'<p class="ma" id="b{i}"><em>{"$" if toi else i + 1}</em><span>{"".join(f"<i>{x.e(c)}</i>" for c in m["chu"])}</span></p>' for i, m in enumerate(x.muc))
    nen, chu, mo = ("#12141a", "#f2f4f8", "#8b93a5") if toi else ("#ffffff", "#1b1f2a", "#667085")
    css = f"""#cua{{border-radius:calc(var(--u)*3);overflow:hidden;background:{nen};color:{chu};border:3px solid color-mix(in srgb,{mo} 45%,transparent);box-shadow:0 calc(var(--u)*2) calc(var(--u)*6) #0005}}
#thanh{{display:flex;align-items:center;gap:calc(var(--u)*1.4);padding:calc(var(--u)*2.2) calc(var(--u)*3);background:color-mix(in srgb,{mo} 18%,{nen})}}#thanh i{{width:calc(var(--u)*2.4);height:calc(var(--u)*2.4);border-radius:50%}}
.ma-hop{{padding:calc(var(--u)*4*var(--z));display:flex;flex-direction:column;gap:calc(var(--u)*2*var(--z));font-family:"JetBrains Mono",Consolas,monospace}}.ma,.ghi{{font-size:calc(var(--u)*4.4*var(--z));line-height:1.45;font-weight:600}}.ghi{{color:{mo};font-size:calc(var(--u)*3.6*var(--z))}}
.ma{{display:flex;gap:.7em}}.ma span{{min-width:0;overflow-wrap:anywhere;white-space:pre-wrap}}.ma i{{font-style:normal}}.ma em{{flex:none;font-style:normal;color:{'#4ade80' if toi else mo}}}"""
    js = 'tl.from("#cua",{y:120,opacity:0,duration:.5*k,ease:"power3.out"},.15);MUC.forEach((t,i)=>{const c=$$("#b"+i+" i"),het=(MUC[i+1]||dai-.6)-t-.1;tl.from("#b"+i+" em",{opacity:0,duration:.05},t);tl.from(c,{opacity:0,duration:.02,stagger:Math.min(.045,het/Math.max(1,c.length))},t+.1)});'
    return f'<div id="cua"><div id="thanh"><i style="background:#ff5f57"></i><i style="background:#febc2e"></i><i style="background:#28c840"></i></div><div class="ma-hop">{dong}</div></div>', css, js
