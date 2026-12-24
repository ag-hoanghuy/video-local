"""Một câu hỏi rồi câu trả lời hiện ra."""
TEN = "Hỏi đáp"
KHI = "lời đọc nêu một câu hỏi rồi tự trả lời"
MUC = "đúng hai mục. Mục 1 chu: câu hỏi ngắn, có dấu hỏi. Mục 2 chu: câu trả lời ngắn. phu để rỗng"
IT, NHIEU, ANH, KIEU, HINH, KHONG_TIEU = 2, 2, (0,), 2, True, True


def kiem(muc):
    return "" if muc[0]["chu"].strip().endswith("?") else "mẫu Hỏi đáp: mục 1 phải là câu hỏi"


def dung(x):
    hoi, dap = x.muc
    ve = f'<div id="lac"><img class="ve" src="{x.e(x.hinh)}" alt=""></div>' if x.hinh else ""
    than = f'{ve}<div id="hoi" class="hop bong"><p class="lon">{x.e(hoi["chu"])}</p></div><div id="dap" class="hop bong"><p class="lon">{x.e(dap["chu"])}</p></div>' if x.kieu == 0 else \
        f'<b id="dau-hoi">?</b><div id="hoi" class="hop"><p class="lon">{x.e(hoi["chu"])}</p></div>{ve}<div id="dap" class="hop bong"><p class="lon">{x.e(dap["chu"])}</p></div>'
    css = f"""#hoi .lon{{font-size:calc(var(--u)*7.4*var(--z))}}#dap .lon{{font-size:calc(var(--u)*6.4*var(--z))}}.bong{{max-width:88%;padding:calc(var(--u)*4*var(--z)) calc(var(--u)*5*var(--z));border-radius:calc(var(--u)*5)}}
#hoi.bong{{align-self:flex-start;background:var(--the);border:4px solid var(--vien);border-bottom-left-radius:0}}#dap{{align-self:flex-end;background:var(--nhan);color:var(--tn);border-bottom-right-radius:0}}
.ve{{height:{x.H * .3:.0f}px;max-width:70%}}#dau-hoi{{position:absolute;right:2%;top:0;font-size:{x.u * 62:.0f}px;line-height:1;font-weight:800;color:var(--nhan);opacity:.12}}"""
    js = """const t1=Math.min(MUC[0],.5),t2=Math.max(MUC[1],t1+1.1*k);tl.from("#hoi",{x:-120,opacity:0,scale:.8,transformOrigin:"left bottom",duration:.5*k,ease:"back.out(1.5)"},t1);
if($$("#dau-hoi").length)tl.fromTo("#dau-hoi",{rotation:-9},{rotation:9,duration:dai,ease:"sine.inOut"},0);
tl.from("#dap",{x:120,opacity:0,scale:.8,transformOrigin:"right bottom",duration:.5*k,ease:"back.out(1.5)"},t2);tl.fromTo("#dap",{scale:1},{scale:1.03,duration:.2,yoyo:true,repeat:1},t2+.6*k);"""
    return than, css, js
