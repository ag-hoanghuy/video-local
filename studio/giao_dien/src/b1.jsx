// Bước 1: gửi video mẫu, nội dung, ảnh, giọng đọc. Gửi đủ rồi máy mới chạy.
import { useEffect, useRef, useState } from 'react'
import { Button, Checkbox, Collapse, Flex, Form, Input, Select, Typography, Upload } from 'antd'
import { InboxOutlined, RedoOutlined } from '@ant-design/icons'
import { coLoi, goi, tep, useKho } from './kho'
import { Anh, AnhDuAn, BaoDung, chonTep, Giong, laAnh, ma, PHIM, VietLai } from './chung'

const { Text } = Typography
const laPhim = t => PHIM.split(',').some(x => t.toLowerCase().endsWith(x))

function Khung({ trai, giong, datGiong, yc, datYc, roiYc, anh, chon, datChon, khung, tieng, chan, nut, khoa }) {
  return <><div className="haicot"><div className="dinh the">{trai}</div>
    <Form layout="vertical" requiredMark={false} size="large" className="cot" disabled={khoa}>
      <Form.Item className="the" label="Bạn muốn làm video về gì?" extra="Ghi rõ tên, giá, điểm nổi bật. Ít thông tin thì lời dễ chung chung.">
        <Input.TextArea aria-label="Nội dung video" value={yc} maxLength={3000} onChange={e => datYc(e.target.value)} onBlur={roiYc} autoSize={{ minRows: 3, maxRows: 10 }} placeholder="Ví dụ: đèn ngủ để bàn, 3 mức sáng, pin sạc, giọng nhẹ nhàng" /></Form.Item>
      <Form.Item className="the" label="Ảnh sản phẩm" extra="Nên có 1 đến 2 ảnh rõ. Không có thì máy tự nghĩ ra hình dáng sản phẩm.">{anh}</Form.Item>
      <Form.Item className="the" label="Giọng đọc"><Giong value={giong} onChange={datGiong} disabled={khoa} /></Form.Item>
      <Collapse ghost size="small" className="the gap" items={[{ key: 1, label: 'Tùy chọn thêm', children: <Flex vertical gap={10}>
        <Checkbox checked={chon.giu_phong_cach} onChange={e => datChon({ giu_phong_cach: e.target.checked })}>Giữ phong cách của video mẫu</Checkbox>
        <Checkbox checked={chon.giu_chuyen_dong} onChange={e => datChon({ giu_chuyen_dong: e.target.checked })}>Giữ chuyển động của video mẫu</Checkbox>
        {khung}{tieng}</Flex> }]} /></Form></div>
    <div className="chan"><Text type="secondary">{chan}</Text>{nut}</div></>
}
const OKhung = ({ value, onChange, disabled }) => {
  const { kh } = useKho(), co = !!(kh.ten || kh.dong_duoi || kh.nguoi)
  return <Checkbox checked={value} disabled={disabled || !co && !value} onChange={e => onChange(e.target.checked)}>Thêm khung kênh{!co && ' (điền tên kênh trong Cài đặt trước)'}</Checkbox>
}

/** Dự án chưa có trên máy chủ: giữ mọi thứ ở trang, bấm Viết lời mới gửi */
function Moi() {
  const { cd, kh, bao, k, di } = useKho(), coKhung = !!(kh.ten || kh.dong_duoi || kh.nguoi)
  const [f, sf] = useState(null), [u, su] = useState(''), [anh, sa] = useState([]), [yc, sy] = useState(''), [giong, sg] = useState(cd.giong), [gui, sgui] = useState(false)
  const [tieng, st] = useState('vi'), [khung, sk] = useState(coKhung), [chon, sc] = useState({ giu_phong_cach: true, giu_chuyen_dong: true })
  const nhan = useRef(null)
  useEffect(() => { if (!f) return su(''); const x = URL.createObjectURL(f); su(x); return () => URL.revokeObjectURL(x) }, [f])
  const themAnh = fs => {
    const ds = [...anh]
    for (const a of fs) {
      if (ds.length >= 5) { bao('Tối đa 5 ảnh.'); break }
      let ten = a.name, i = 2
      while (ds.some(b => b.ten === ten)) ten = a.name.replace(/(\.[^.]*)?$/, m => `-${i++}${m}`).slice(-200)
      ds.push({ ten, f: a, u: URL.createObjectURL(a) })
    }
    sa(ds)
  }
  nhan.current = fs => { if (gui) return; const a = fs.filter(x => laAnh(x.name)), v = fs.find(x => laPhim(x.name)); if (a.length) themAnh(a); if (v) sf(v); else if (!a.length && fs.length) bao('Studio nhận video mp4, mov, webm, mkv, m4v và ảnh png, jpg, webp.') }
  useEffect(() => { // thả file vào đâu trên trang cũng nhận
    const tha = e => { if (!e.target.closest?.('.ant-upload-drag')) nhan.current([...e.dataTransfer.files]) }
    addEventListener('drop', tha)
    return () => removeEventListener('drop', tha)
  }, [])
  const bat = async () => {
    sgui(true)
    let x
    try {
      x = await goi(`du-an?ten=${ma(f.name)}&tieng=${tieng}&cho=1`, 'PUT', f)
      const p = 'du-an/' + x.ma
      await goi(p + '/yeu-cau', 'PATCH', { yeu_cau: yc, giong, ...chon })
      if (coKhung && !khung) await goi(p + '/khung', 'PATCH', { khung: false })
      for (const a of anh) try { await goi(p + '/anh?ten=' + ma(a.ten), 'PUT', a.f) } catch (e) { throw Error(`${a.ten}: ${e.message}`) }
      const d = await goi(p + '/tiep', 'POST')
      k.mo(d)
      di(d.ma)
    } catch (e) {
      bao(e.message)
      if (x) await goi('du-an/' + x.ma, 'DELETE').catch(() => {})
      sgui(false)
    }
  }
  return <Khung khoa={gui} giong={giong} datGiong={sg} yc={yc} datYc={sy} chon={chon} datChon={x => sc({ ...chon, ...x })}
    trai={f ? <><div className="dt tu"><video src={u} controls playsInline aria-label="Video mẫu" /></div><Flex justify="center" style={{ marginTop: 12 }}>
      <Button icon={<RedoOutlined />} disabled={gui} onClick={async () => { const [x] = await chonTep(PHIM); if (x) sf(x) }}>Đổi video mẫu</Button></Flex></>
      : <div className="tha"><Upload.Dragger accept={PHIM} showUploadList={false} beforeUpload={x => { nhan.current([x]); return false }}>
        <p className="ant-upload-drag-icon"><InboxOutlined /></p><Text strong style={{ fontSize: 16 }}>Thả video mẫu vào đây</Text><br /><Text type="secondary">hoặc bấm để chọn file</Text></Upload.Dragger></div>}
    anh={<Anh ds={anh} them={themAnh} khoa={gui} bo={ten => sa(anh.filter(a => a.ten !== ten))} />}
    khung={<OKhung value={khung} onChange={sk} disabled={gui} />}
    tieng={<Flex align="center" gap={10}><span>Tiếng trong video mẫu</span><Select aria-label="Tiếng trong video mẫu" value={tieng} onChange={st} style={{ width: 150 }} options={[{ value: 'vi', label: 'Tiếng Việt' }, { value: 'auto', label: 'Tiếng khác' }]} /></Flex>}
    chan={gui ? 'Đang chép video, đừng đóng tab này.' : !f ? 'Còn thiếu video mẫu.' : !yc.trim() ? 'Còn thiếu nội dung video.' : 'Máy sẽ viết lời rồi dừng cho bạn duyệt.'}
    nut={<Button type="primary" size="large" loading={gui} disabled={!f || !yc.trim()} onClick={bat}>Viết lời</Button>} />
}

/** Dự án đã gửi: sửa nội dung, ảnh, giọng. Đang xem video mẫu cũng sửa được vì máy chưa viết. */
function Cu() {
  const { k: { d, da } } = useKho(), [yc, sy] = useState(d.yeu_cau), [hoi, sh] = useState(false), hen = useRef(0), dang = useRef(d.yeu_cau)
  const xem = d.dang_chay && d.viec === 'phan_tich', khoa = d.dang_chay && !xem, loi = coLoi(d), that = d.canh.filter(c => c.can_tai).map(c => c.so)
  const luu = (x = {}) => { clearTimeout(hen.current); if (!Object.keys(x).length && dang.current === d.yeu_cau) return; return da('/yeu-cau', 'PATCH', { yeu_cau: dang.current, giong: d.giong, ...x }) }
  const luuRef = useRef(luu); luuRef.current = luu
  useEffect(() => () => { clearTimeout(hen.current) }, [])
  const viet = async () => {
    if (loi) return sh(true)
    if (!d.canh.length) { await luu(); return da('/tiep') }
    clearTimeout(hen.current)
    da('/ke-hoach', 'POST', { yeu_cau: yc, giong: d.giong, giu_phong_cach: d.giu_phong_cach, giu_chuyen_dong: d.giu_chuyen_dong })
  }
  return <>
    <BaoDung d={d} an={d.trang_thai !== 'loi'} />
    <Khung khoa={khoa} giong={d.giong} datGiong={g => da(xem ? '/yeu-cau' : '/giong', 'PATCH', xem ? { yeu_cau: yc, giong: g } : { giong: g })}
      yc={yc} datYc={v => { sy(v); dang.current = v; clearTimeout(hen.current); hen.current = setTimeout(() => luuRef.current(), 700) }} roiYc={() => luu()}
      chon={d} datChon={x => luu(x)} anh={<AnhDuAn khoa={khoa} />} trai={<div className="dt tu"><video src={d.mau ? tep(d, d.mau) : undefined} controls playsInline aria-label="Video mẫu" /></div>}
      khung={!xem && <OKhung value={!!d.khung} disabled={khoa} onChange={khung => da('/khung', 'PATCH', { khung })} />}
      chan={khoa ? 'Máy đang làm, dừng lại thì mới sửa được.' : !yc.trim() ? 'Còn thiếu nội dung video.' : xem ? 'Máy đang xem video mẫu, xong là viết lời theo nội dung này.'
        : loi ? 'Đổi nội dung thì phải viết lại lời. Chỉ đổi ảnh hoặc giọng thì không cần.' : that.length ? `Video mẫu có ảnh hoặc clip thật ở cảnh ${that.join(', ')}. Viết lời xong máy sẽ ghi rõ bạn cần tải gì.` : 'Máy sẽ viết lời rồi dừng cho bạn duyệt.'}
      nut={!xem && <Button type={loi ? 'default' : 'primary'} size="large" disabled={khoa || !yc.trim()} onClick={viet}>{loi ? 'Viết lại lời' : 'Viết lời'}</Button>} />
    <VietLai mo={hoi} dong={() => sh(false)} noiDung={yc} />
  </>
}
export const B1 = () => { const { k: { d } } = useKho(); return d ? <Cu key={d.ma} /> : <Moi /> }
