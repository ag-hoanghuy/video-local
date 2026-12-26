// Gọi máy chủ, giữ trạng thái chung, một loa dùng chung cho mọi nút nghe.
import { createContext, useContext, useEffect, useRef, useState, useSyncExternalStore } from 'react'

export const Kho = createContext(null)
export const useKho = () => useContext(Kho)

export async function goi(duong, cach = 'GET', than) {
  let r
  try {
    r = await fetch('/api/' + duong, { method: cach, body: than instanceof Blob ? than : than && JSON.stringify(than) })
  } catch {
    throw Object.assign(Error('Studio đã tắt. Mở lại start-studio.bat.'), { tat: true })
  }
  const j = await r.json()
  if (!r.ok) throw Error(j.loi || 'Lỗi')
  return j
}

export const tep = (d, p, them = '') => `/api/du-an/${d.ma}/tep/${encodeURI(p)}?v=${d.ban || 0}${them}`
export const thuMuc = c => 'canh/' + String(c.so).padStart(2, '0')
const khongDau = t => t.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd')
export const tim = (o, chu) => khongDau(o).includes(khongDau(chu))

/** Bước nên mở của một dự án: 0 chuẩn bị, 1 duyệt lời, 2 xem và sửa */
export const buocCua = d => !d ? 0 : d.dang_chay ? (d.viec === 'tao' ? 2 : 1)
  : !coLoi(d) ? 0 : d.trang_thai === 'ke_hoach' ? 1 : d.trang_thai === 'xong' || d.viec === 'tao' || d.co_video && d.viec !== 'lap' ? 2 : 1
export const coLoi = d => !!d && Object.keys(d.chung).length > 0

/** Dự án đang mở. Mọi thao tác xếp hàng: sửa chữ xong bấm nút ngay thì chữ vẫn được lưu trước. */
export function useDuAn(bao) {
  const [d, datD] = useState(null), [mat, datMat] = useState(''), [buoc, datBuoc] = useState(0)
  const hang = useRef(Promise.resolve()), luot = useRef(0), dang = useRef(null), nhan = useRef(false), cho = useRef(null)
  const dat = x => {
    // đang nhấn chuột thì chờ thả ra mới vẽ lại, không thì nút đổi ngay dưới con trỏ và cú bấm thành việc khác
    if (nhan.current) { cho.current = x; return }
    const cu = dang.current
    if (cu && x && cu.ma === x.ma && (cu.viec !== x.viec || cu.dang_chay !== x.dang_chay)) datBuoc(buocCua(x))
    dang.current = x
    datD(x)
  }
  useEffect(() => {
    const xuong = () => { nhan.current = true }
    const len = () => { nhan.current = false; if (cho.current) setTimeout(() => { const x = cho.current; cho.current = null; if (x) dat(x) }) }
    addEventListener('pointerdown', xuong, true)
    for (const t of ['pointerup', 'pointercancel', 'blur']) addEventListener(t, len, true)
    return () => { removeEventListener('pointerdown', xuong, true); for (const t of ['pointerup', 'pointercancel', 'blur']) removeEventListener(t, len, true) }
  }, [])
  const mo = x => { luot.current++; cho.current = null; dang.current = x; datD(x); datBuoc(buocCua(x)); datMat('') }
  const lam = (duong, cach = 'POST', than) => {
    const kq = hang.current.then(async () => {
      luot.current++
      try {
        const x = await goi(duong, cach, than)
        if (x.ma && x.ma === dang.current?.ma) dat(x)
        return x
      } catch (e) { bao(e.message) }
    })
    hang.current = kq
    return kq
  }
  const da = (duong, cach, than) => lam(`du-an/${dang.current.ma}${duong}`, cach, than)
  const taiLai = () => da('', 'GET')
  useEffect(() => { // theo dõi khi máy đang làm
    if (!d?.dang_chay) return
    let hen, thoi = false
    const hoi = async () => {
      const l = luot.current
      try {
        const x = await goi('du-an/' + d.ma)
        if (thoi) return
        datMat('')
        if (l === luot.current && dang.current?.ma === x.ma) dat(x)
      } catch (e) { if (!thoi) datMat(e.message) }
      if (!thoi) hen = setTimeout(hoi, 1500)
    }
    hen = setTimeout(hoi, 1500)
    return () => { thoi = true; clearTimeout(hen) }
  }, [d?.ma, d?.dang_chay])
  return { d, mo, lam, da, taiLai, mat, buoc, datBuoc, xepHang: hang }
}

// ---------------------------------------------------------------- loa
let tieng = null, khoa = '', dangTai = false
const nghe = new Set(), doi = () => nghe.forEach(f => f()), chup = () => khoa + (dangTai ? '|tai' : '')
export function tatLoa() { tieng?.pause(); tieng = null; khoa = ''; dangTai = false; doi() }
/** Phát tiếng; `nguon` là địa chỉ hoặc hàm trả về địa chỉ. Bấm lại nút đang phát thì dừng. */
export async function phatLoa(k, nguon, { to = 1, xong } = {}) {
  const cung = khoa === k
  tatLoa()
  if (cung) return
  document.querySelectorAll('video').forEach(v => v.pause())
  khoa = k; dangTai = true; doi()
  try {
    const u = typeof nguon === 'function' ? await nguon() : nguon
    if (khoa !== k) return
    const a = tieng = new Audio(u)
    a.volume = to
    a.onended = () => { if (tieng === a) { tatLoa(); xong?.() } }
    await a.play()
    if (tieng === a) { dangTai = false; doi() }
  } catch (e) {
    if (khoa === k) { tatLoa(); throw e.name === 'NotSupportedError' ? Error('Không phát được tiếng này.') : e }
  }
}
export function useLoa() {
  const [k, tai] = useSyncExternalStore(f => { nghe.add(f); return () => nghe.delete(f) }, chup).split('|')
  return { khoa: k, dangTai: !!tai }
}
export async function layTieng(duong) {
  const r = await fetch('/api/' + duong).catch(() => { throw Error('Studio đã tắt. Mở lại start-studio.bat.') })
  if (!r.ok) throw Error((await r.json()).loi)
  return URL.createObjectURL(await r.blob())
}
