"""Các mốc nối trên một đường."""
import re

TEN = "Dòng thời gian"
KHI = "cảnh kể nhiều mốc thời gian (năm, ngày, giờ, tuần) nối nhau"
MUC = "mỗi mục là một mốc. phu: mốc thời gian (bắt buộc), ví dụ \"Năm 2020\", \"7 giờ sáng\". chu: việc xảy ra, 2 đến 8 chữ"
IT, NHIEU, ANH, KIEU, HINH = 2, 5, (0,), 2, False


def kiem(muc):
    return "" if all(re.search(r"\w", m["phu"]) for m in muc) else "mẫu Dòng thời gian: mục nào cũng phải có mốc thời gian ở phu"


def dung(x):
    than = "".join(f'<div class="b" id="b{i}"><i class="cham"></i><div class="hop"><p class="lon moc">{x.e(m["phu"])}</p><p class="nho viec">{x.e(m["chu"])}</p></div></div>'
                   for i, m in enumerate(x.muc))
    if x.ngang:
        css = """.ds{position:relative;display:flex;gap:calc(var(--u)*3)}.b{flex:1;min-width:0;padding-top:calc(var(--u)*9*var(--z));position:relative}
#duong{position:absolute;left:0;right:0;top:calc(var(--u)*2.6*var(--z));height:calc(var(--u)*1*var(--z));border-radius:9px;background:var(--nhan);transform-origin:left}.cham{position:absolute;left:0;top:0}"""
        if x.kieu:
            css += ".b:nth-child(odd){margin-top:calc(var(--u)*0)}.b .hop{background:var(--the);border:3px solid var(--vien);border-radius:calc(var(--u)*2.4);padding:calc(var(--u)*2.4*var(--z))}"
    else:
        css = """.ds{position:relative;display:flex;flex-direction:column;gap:calc(var(--u)*4.4*var(--z));padding-left:calc(var(--u)*10*var(--z))}.b{position:relative}
#duong{position:absolute;left:calc(var(--u)*2.6*var(--z));top:0;bottom:0;width:calc(var(--u)*1*var(--z));border-radius:9px;background:var(--nhan);transform-origin:top}.cham{position:absolute;left:calc(var(--u)*-10*var(--z));top:calc(var(--u)*.6*var(--z))}"""
        if x.kieu:
            css += ".b .hop{background:var(--the);border:3px solid var(--vien);border-radius:calc(var(--u)*2.6);padding:calc(var(--u)*2.6*var(--z)) calc(var(--u)*3.4*var(--z))}"
    css += ".cham{width:calc(var(--u)*6.2*var(--z));height:calc(var(--u)*6.2*var(--z));border-radius:50%;background:var(--nen);border:calc(var(--u)*1.4*var(--z)) solid var(--nhan)}.viec{opacity:1}.moc{color:var(--tieu)}.b>.cham{opacity:1!important}"
    js = f'tl.from("#duong",{{scale{"X" if x.ngang else "Y"}:0,duration:Math.max(.8,MUC.at(-1)),ease:"none"}},.2);MUC.forEach((t,i)=>{{sang("#b"+i,i);tl.to("#b"+i+" .cham",{{backgroundColor:"{x.mau["nhan"]}",duration:.25}},t);tl.fromTo("#b"+i+" .cham",{{scale:1}},{{scale:1.4,duration:.2,yoyo:true,repeat:1}},t)}});'
    return f'<div class="ds"><i id="duong"></i>{than}</div>', css, js
