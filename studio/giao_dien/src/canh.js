// Những câu hỏi về cảnh và câu đọc: có gì để xem, đang ra sao, lời dài hay ngắn.
import { tep, thuMuc } from './kho'

const soTieng = t => (t.match(/[\p{L}\p{N}_]+/gu) || []).reduce((a, w) => a + (/^\d/.test(w) ? w.replace(/\D/g, '').length + (/\D/.test(w) ? 1 : 0) : 1), 0)
export const so1 = x => String(Math.round(x * 10) / 10).replace('.', ',')
const cho = k => k.giay - Math.min(0.15, k.giay / 10)

/** Lời so với thời gian của cảnh. muc: '' ổn, 'vang' nên xem lại, 'do' phải sửa; dai: có rút gọn được không */
export function doDai(d, k, chu) {
  if (d.giong === 'khong') return { cau: 'Đang tắt lời đọc.', muc: '' }
  const n = soTieng(chu)
  if (!n) return { cau: 'Để trống thì không đọc gì.', muc: '' }
  let ti, ngan, dau
  if (k.noi && chu === k.loi) {
    ti = k.noi / cho(k); ngan = ti < 0.7 && cho(k) - k.noi > 1.2; dau = `Đọc ${so1(k.noi)} giây, có ${so1(cho(k))} giây`
    if (ti > 1.35) return { cau: dau + ': dài quá, sẽ lấn sang câu sau.', muc: 'do', dai: true }
    if (ti > 1.05) return { cau: dau + ': sẽ phải đọc nhanh hơn.', muc: 'vang', dai: true }
  } else {
    ngan = n < k.it * 0.9; dau = `${n}/${k.nhieu} tiếng`
    if (n > k.nhieu * 1.15) return { cau: dau + ': dài quá, sẽ bị đọc vội.', muc: 'do', dai: true }
    if (n > k.nhieu) return { cau: dau + ': hơi dài.', muc: 'vang', dai: true }
  }
  return ngan ? { cau: dau + ': hơi ngắn, cảnh sẽ im một lúc.', muc: 'vang' } : { cau: dau + ': vừa.', muc: '' }
}

export const cacCau = d => [...new Map(d.canh.map(c => [c.cau.so, c.cau])).values()]
export const loiSai = (d, k) => (d.canh.find(c => c.so === k.so)?.canh_bao || '').match(/^Xem lại lời: (.*?)(?:; Xem lại: |$)/)?.[1] || ''
export const canhCua = k => k.canh.length > 1 ? `Cảnh ${k.canh[0]} đến ${k.canh.at(-1)}` : `Cảnh ${k.canh[0]}`

export const chuaDat = c => !!c.chua_dat && !c.xong && !c.chap_nhan
export const daSua = c => (c.sua || []).length > 0
export const seLamLai = c => !!c.cho_lam || (c.sua || []).some(s => s !== 'loi')
// dừng giữa chừng hoặc chưa bật ComfyUI thì cảnh chỉ là chưa làm, không phải lỗi
export const loiDung = (d, c) => !chuaDat(c) && !c.thieu && !!(c.hong || !c.co_clip && d.trang_thai === 'loi' && (d.loi.match(/^Cảnh ([\d, ]+) chưa làm được/)?.[1] || '').split(', ').includes(String(c.so)))
export const canhLoi = d => d.dang_chay ? [] : d.canh.filter(c => chuaDat(c) || loiDung(d, c))

/** Nhãn trên dải cảnh: [chữ, kiểu] */
export function nhan(d, c) {
  if (d.dang_chay) return d.viec !== 'tao' ? ['', ''] : c.xong ? ['Xong', 'xong'] : d.dang_lam === c.so && /cảnh/i.test(d.buoc) ? ['Đang làm', 'sua'] : ['', 'cho']
  if (c.thieu) return ['Chờ ảnh', 'loi']
  if (chuaDat(c)) return ['Chưa đạt', 'loi']
  if (loiDung(d, c)) return ['Lỗi', 'loi']
  if (doDai(d, c.cau, c.cau.loi).muc === 'do') return ['Lời dài', 'loi']
  if (daSua(c)) return [seLamLai(c) ? 'Làm lại' : 'Sửa lời', 'sua']
  if (c.tu_nhan || c.hinh_xau || c.du_phong || c.canh_bao || c.chua_kiem) return ['Xem lại', 'nhac']
  return ['', '']
}
export const lyDo = c => [c.hong && 'Dựng bị lỗi: ' + c.hong, (chuaDat(c) || c.tu_nhan) && c.chua_dat && 'Máy chấm chưa đạt: ' + c.chua_dat,
  c.hinh_xau && 'Hình vẽ mấy lần vẫn còn lỗi.', c.du_phong && 'Chưa vẽ được hình nên chỉ có chữ.',
  c.chua_kiem && 'Máy chưa kiểm được hình, bạn xem lại giúp.', c.canh_bao].filter(Boolean)

export const hinhCanh = (d, c) => c.co_anh ? tep(d, thuMuc(c) + '/anh.png', '&c=' + c.clip_luc) : ''
export const clipCanh = (d, c) => c.co_clip ? tep(d, thuMuc(c) + '/clip.mp4', '&c=' + c.clip_luc) : ''
export const mauCanh = (d, c) => c.anh_mau ? tep(d, 'phan_tich/' + c.anh_mau) : ''

/** Cảnh này có gì để xem ở bước 3: đoạn trong bản đã xuất (có tiếng), hoặc clip vừa làm mà bản đó chưa có */
export function nguon(d, c, ban, u) {
  if (ban && !(c.clip_moi && ban === d.ban_xuat.at(-1))) return { u: u || tep(d, 'xuat/' + ban), doan: [c.tu, c.tu + c.giay] }
  if (c.co_clip) return { u: clipCanh(d, c), ghi: ban ? 'Hình mới, chưa có trong video. Chưa ghép lời.' : 'Chưa ghép lời.' }
  return c.co_anh ? { anh: hinhCanh(d, c) } : {}
}
export const LOAI = { wan: 'AI vẽ', code: 'Chữ và đồ họa', tai_len: 'Clip của bạn' }
export const GON = { wan: 'AI vẽ', code: 'Đồ họa', tai_len: 'Clip' } // bản ngắn cho ô nhỏ trên dải cảnh
