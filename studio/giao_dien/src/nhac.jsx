// Nhạc nền: chọn bài, nghe thử, độ to, tải kho nhạc, thêm nhạc riêng.
import { useEffect, useRef, useState } from 'react'
import { Alert, App, Button, Flex, Progress, Select, Space, Typography } from 'antd'
import { CopyOutlined, CustomerServiceOutlined, DeleteOutlined, DownloadOutlined, PauseOutlined, PlusOutlined, SoundOutlined } from '@ant-design/icons'
import { goi, phatLoa, tatLoa, tim, useKho, useLoa } from './kho'
import { chonTep, ma, NHAC } from './chung'

const { Text } = Typography
/** Danh sách nhạc trên máy; đang tải kho nhạc thì tự hỏi lại */
export function useNhac() {
  const { bao } = useKho(), [NH, s] = useState(null), hen = useRef(0), con = useRef(true)
  const nhan = x => { if (!con.current) return; s(x); clearTimeout(hen.current); if (x.dang_tai) hen.current = setTimeout(lay, 1500) }
  const lay = () => goi('nhac').then(nhan, e => bao(e.message))
  useEffect(() => { con.current = true; lay(); return () => { con.current = false; clearTimeout(hen.current) } }, []) // eslint-disable-line
  return [NH, nhan]
}

export function Nhac({ NH, nhan, ban, khoa }) {
  const { k: { d, da }, cd, bao } = useKho(), { modal, message } = App.useApp(), loa = useLoa()
  if (!NH) return null
  const n = d.nhac || {}, co = NH.bai.filter(b => b.co), thieu = NH.bai.filter(b => !b.co), b = co.find(b => b.id === n.bai), gy = (d.nhac_goi_y || []).map(i => co.find(b => b.id === i)).filter(Boolean)
  const o = b => ({ value: b.id, label: b.ten, title: b.ta }), nguon = d.nhac_ban?.[ban]?.nguon, k = b && 'nhac:' + b.id, dang = k && loa.khoa === k
  const nhom = [...new Set(co.map(b => b.kieu))].map(t => ({ label: t, options: co.filter(b => b.kieu === t && !gy.includes(b)).map(o) })).filter(x => x.options.length)
  const chon = x => da('/nhac', 'PATCH', x)
  const them = async () => { const [f] = await chonTep(NHAC); if (!f) return; try { const x = await goi('nhac?ten=' + ma(f.name), 'PUT', f); nhan(x); chon({ bai: x.moi }) } catch (e) { bao(e.message) } }
  const xoa = () => modal.confirm({ title: `Xóa "${b.ten}" khỏi máy?`, content: 'Dự án khác đang dùng bài này sẽ mất nhạc khi cập nhật video.', okText: 'Xóa', okButtonProps: { danger: true }, cancelText: 'Giữ lại',
    onOk: async () => { tatLoa(); await chon({ bai: '' }); await goi('nhac?id=' + ma(b.id), 'DELETE').then(nhan, e => bao(e.message)) } })
  const tai = thieu.length > 0 && !NH.dang_tai && <Button icon={<DownloadOutlined />} onClick={() => goi('nhac/tai', 'POST').then(nhan, e => bao(e.message))}>Tải {thieu.length} bài, khoảng {Math.round(thieu.reduce((s, b) => s + b.mb, 0))} MB</Button>
  return <Flex vertical gap={8} className="the nhac"><Space wrap><Text strong><CustomerServiceOutlined /> Nhạc nền</Text>
    <Select aria-label="Nhạc nền" style={{ width: 220 }} disabled={khoa} value={b ? b.id : ''} onChange={v => { tatLoa(); chon({ bai: v }) }} showSearch={{ filterOption: (q, x) => x.options ? false : tim(x.label, q) }}
      options={[{ value: '', label: 'Không dùng nhạc' }, ...(gy.length ? [{ label: 'Máy gợi ý', options: gy.map(o) }] : []), ...nhom]} />
    {b && <><Select aria-label="Độ to của nhạc" style={{ width: 130 }} disabled={khoa} value={n.to || 'vua'} onChange={to => chon({ to })} options={[['nho', 'Nhạc nhỏ'], ['vua', 'Nhạc vừa'], ['to', 'Nhạc to']].map(([value, label]) => ({ value, label }))} />
      <Button icon={dang ? <PauseOutlined /> : <SoundOutlined />} loading={dang && loa.dangTai} onClick={() => phatLoa(k, '/api/nhac/nghe?id=' + ma(b.id), { to: 0.6 }).catch(() => bao('Không phát được bài này.'))}>{dang && !loa.dangTai ? 'Dừng' : 'Nghe bài này'}</Button>
      {b.rieng && <Button icon={<DeleteOutlined />} disabled={khoa} onClick={xoa} aria-label="Xóa bài này" />}</>}
    <Button icon={<PlusOutlined />} disabled={khoa} onClick={them}>Thêm nhạc của tôi</Button>{tai}</Space>
    {n.bai && !b ? <Text type="danger">Không thấy bài đã chọn trên máy, hãy chọn bài khác.</Text>
      : b ? <Text type="secondary">{b.ta || 'Nhạc của bạn, tự kiểm tra quyền dùng trước khi đăng.'}</Text>
        : !d.nhac && cd.tu_dong && gy.length > 0 && <Text type="secondary">Máy sẽ dùng bài {gy[0].ten} nếu bạn không chọn.</Text>}
    {NH.dang_tai && <div style={{ maxWidth: 360 }}><Text type="secondary">Đang tải nhạc {Math.min(NH.xong + 1, NH.tong || 1)}/{NH.tong || '...'}</Text><Progress percent={NH.tong ? NH.xong / NH.tong * 100 : 0} showInfo={false} size="small" /></div>}
    {NH.loi && <Alert type="error" showIcon title={NH.loi} />}
    {nguon && <Alert type="info" title="Khi đăng video này, dán dòng sau vào phần mô tả:" description={nguon} action={<Button icon={<CopyOutlined />}
      onClick={() => navigator.clipboard.writeText(nguon).then(() => message.success('Đã sao chép'), () => bao('Trình duyệt không cho sao chép, bạn bôi đen dòng đó rồi chép.'))}>Sao chép</Button>} />}
  </Flex>
}
