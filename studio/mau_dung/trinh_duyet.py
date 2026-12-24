"""Một ảnh hoặc clip chụp màn hình trong cửa sổ trình duyệt, phóng nhẹ vào chỗ đang nói."""
TEN = "Khung trình duyệt"
KHI = "có đúng một ảnh hoặc clip chụp màn hình"
MUC = ""
IT, NHIEU, ANH, KIEU, HINH = 0, 0, (1,), 2, False


def dung(x):
    a = x.anh[0]
    thanh = x.u * 6.5
    rong, cao = x.W, x.H * .7 - thanh
    r, c = rong, rong * a["rong"] ** -1 * a["cao"]
    dai = 0.0
    if c > cao:  # ảnh cao hơn khung: ảnh rất dài thì cho cuộn, còn lại thì thu cả cửa sổ
        if a["cao"] > a["rong"] * 2.4:
            r = min(rong, max(rong * .8, cao * .75))
            dai, c = r * a["cao"] / a["rong"] - cao, cao
        else:
            r, c = cao * a["rong"] / a["cao"], cao
    o = a.get("o")  # vùng khoanh đỏ, theo phần của ảnh
    cao_anh = c + dai
    khoanh, gocx, gocy, cuon = "", 50, 45, 0.0
    if o:
        gocx, gocy = (o[0] + o[2]) * 50, (o[1] + o[3]) * 50
        khoanh = f'<i id="khoanh" style="left:{o[0] * 100:.2f}%;top:{o[1] * 100:.2f}%;width:{(o[2] - o[0]) * 100:.2f}%;height:{(o[3] - o[1]) * 100:.2f}%"></i>'
        cuon = min(dai, max(0, (o[1] + o[3]) / 2 * cao_anh - c / 2))
    elif dai:
        cuon = min(dai, c * 1.2)
    than = f'<div id="cua" style="width:{r:.0f}px"><div id="thanh"><i style="background:#ff5f57"></i><i style="background:#febc2e"></i><i style="background:#28c840"></i><span></span></div><div id="man" style="height:{c:.0f}px"><div id="phong" style="height:{cao_anh:.0f}px;transform-origin:{gocx:.1f}% {gocy:.1f}%">{x.media(a)}{khoanh}</div></div></div>'
    css = f"""#cua{{align-self:center;border-radius:{x.u * 2.4:.0f}px;overflow:hidden;background:#fff;border:3px solid var(--vien);box-shadow:0 {x.u * 2:.0f}px {x.u * 7:.0f}px #0006}}#gon{{perspective:{x.W * 2:.0f}px}}
#thanh{{height:{thanh:.0f}px;display:flex;align-items:center;gap:{x.u * 1.3:.0f}px;padding:0 {x.u * 2.4:.0f}px;background:#e9ebf0}}#thanh i{{flex:none;width:{x.u * 2:.0f}px;height:{x.u * 2:.0f}px;border-radius:50%}}#thanh span{{flex:1;height:{x.u * 3.4:.0f}px;margin-left:{x.u * 1.5:.0f}px;border-radius:99px;background:#fff}}
#man{{position:relative;overflow:hidden}}#phong{{position:relative;width:100%}}#phong img,#phong video{{display:block;width:100%;height:100%;object-fit:cover}}#khoanh{{position:absolute;border:{max(5, x.u * .7):.0f}px solid #ef2b2d;border-radius:{x.u * 1.2:.0f}px;box-shadow:0 0 0 {x.u * .5:.0f}px #ef2b2d40}}"""
    vao = 'tl.from("#cua",{y:160,scale:.86,opacity:0,duration:.6*k,ease:"power3.out"},.2);' if x.kieu == 0 else \
        'tl.fromTo("#cua",{rotationY:-26,rotationX:9,x:-120,opacity:0},{rotationY:-7,rotationX:2,x:0,opacity:1,duration:.7*k,ease:"power3.out"},.2);tl.to("#cua",{rotationY:0,rotationX:0,duration:Math.max(.6,dai-1.2),ease:"sine.inOut"},.2+.7*k);'
    js = vao + f"""const t1=Math.min(1.1*k,dai*.35);{f'tl.to("#phong",{{y:-{cuon:.0f},duration:Math.max(1,Math.min(3.2,dai*.5)),ease:"power2.inOut"}},t1);' if cuon else ''}
tl.fromTo("#phong",{{scale:1}},{{scale:{1.12 if o else 1.06},duration:Math.max(1,dai-t1),ease:"sine.inOut"}},t1);if($$("#khoanh").length)tl.from("#khoanh",{{opacity:0,scale:1.5,duration:.4,ease:"back.out(1.6)"}},t1+{'Math.min(3.2,dai*.5)' if cuon else '.4*k'});"""
    return than, css, js
