// Danh sách video.
import { useEffect, useRef, useState } from 'react'
import { App, Button, Dropdown, Empty, Flex, Progress, Typography } from 'antd'
import { CopyOutlined, DeleteOutlined, MoreOutlined, PlusOutlined } from '@ant-design/icons'
import { goi, useKho } from './kho'
import { laAnh } from './chung'

const { Text } = Typography
/** [màu, câu trạng thái, chữ trên nút] */
function trangThai(x) {
  const [a, n] = x.tien, canh = x.loi?.match(/^Cảnh ([\d, ]+) chưa/)?.[1]
  if (x.dang_chay) return ['', (x.buoc || 'Đang chạy') + (n ? ` ${Math.min(a + 1, n)}/${n}` : ''), 'Xem tiến độ']
  return { loi: ['danger', canh ? `Cảnh ${canh} bị lỗi` : 'Bị lỗi', canh ? 'Xem cảnh lỗi' : 'Xem lỗi'], cho_tai: ['vang', 'Chờ bạn tải ảnh, clip', 'Tải lên'],
    ke_hoach: ['vang', 'Chờ bạn duyệt lời', 'Duyệt lời'], cho_yeu_cau: ['vang', 'Chờ bạn ghi nội dung', 'Ghi nội dung'], dung: ['', 'Đã dừng', 'Mở để làm tiếp'],
    xong: ['', `Đã xong, ${x.so_ban} bản`, 'Xem video'] }[x.trang_thai] || ['', 'Mới', 'Mở']
}

export function Nha() {
  const { di, bao } = useKho(), { modal } = App.useApp(), [ds, sds] = useState(null), [mat, sm] = useState(false), hen = useRef(0), con = useRef(true)
  const tai = async () => {
    clearTimeout(hen.current)
    let cho = 0
    try { const x = await goi('du-an'); if (!con.current) return; sds(x); sm(false); if (x.some(y => y.dang_chay)) cho = 2500 } catch (e) { if (!con.current) return; if (!mat) bao(e.message); sm(true); cho = 4000 }
    if (cho) hen.current = setTimeout(tai, cho)
  }
  useEffect(() => { con.current = true; tai(); return () => { con.current = false; clearTimeout(hen.current) } }, []) // eslint-disable-line
  const lam = (duong, cach) => goi(duong, cach).catch(e => bao(e.message)).then(tai)
  const xoa = x => modal.confirm({ title: `Xóa hẳn "${x.ten}"?`, content: 'Clip và video của dự án này sẽ mất, không lấy lại được.', okText: 'Xóa', okButtonProps: { danger: true }, cancelText: 'Giữ lại', onOk: () => lam('du-an/' + x.ma, 'DELETE') })
  if (!ds) return null
  if (!ds.length) return <Empty style={{ margin: 'auto' }} description="Chưa có video nào. Gửi một video mẫu để bắt đầu."><Button type="primary" size="large" icon={<PlusOutlined />} onClick={() => di('moi')}>Tạo video mới</Button></Empty>
  return <div className="da">{ds.map(x => {
    const u = x.bia && `/api/du-an/${x.ma}/tep/${encodeURI(x.bia)}?v=${x.ban}`, [mau, cau, nut] = trangThai(x), [a, n] = x.tien, chinh = mau && !x.dang_chay
    return <article key={x.ma} className="the">
      <button className="bia" onClick={() => di(x.ma)} aria-label={'Mở ' + x.ten}>{u && (laAnh(x.bia) ? <img src={u} alt="" loading="lazy" /> : <video src={u + '#t=0.5'} muted preload="metadata" tabIndex={-1} />)}
        {x.dang_chay && <div className="phu"><Progress percent={n ? a / n * 100 : 0} showInfo={false} size="small" strokeColor="#fff" railColor="#fff5" /></div>}</button>
      <Flex justify="space-between" align="center" style={{ marginTop: 10 }}><Text strong ellipsis={{ tooltip: x.ten }} style={{ fontSize: 16 }}>{x.ten}</Text>
        <Dropdown trigger={['click']} menu={{ items: [{ key: 'nb', icon: <CopyOutlined />, label: 'Nhân bản', disabled: x.dang_chay }, { key: 'xoa', icon: <DeleteOutlined />, label: 'Xóa', danger: true, disabled: x.dang_chay }],
          onClick: e => e.key === 'xoa' ? xoa(x) : lam(`du-an/${x.ma}/nhan-ban`, 'POST') }}><Button type="text" size="small" icon={<MoreOutlined />} aria-label={'Thêm cho ' + x.ten} /></Dropdown></Flex>
      <div style={{ margin: '2px 0 10px' }}><Text ellipsis title={x.loi || cau} type={mau === 'danger' ? 'danger' : mau ? undefined : 'secondary'} className={mau === 'vang' ? 'vang' : ''}>{cau}</Text></div>
      <Button block type={chinh ? 'primary' : 'default'} onClick={() => di(x.ma)}>{nut}</Button></article>
  })}</div>
}
