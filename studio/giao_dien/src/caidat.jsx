// Cài đặt chung cho mọi dự án.
import { useEffect, useState } from 'react'
import { Alert, Button, Collapse, ColorPicker, Drawer, Flex, Form, Input, Select, Space, Switch, Typography } from 'antd'
import { PictureOutlined } from '@ant-design/icons'
import { goi, tatLoa, useKho } from './kho'
import { ANH, chonTep, Giong, ma } from './chung'

const { Text } = Typography
const MUC = [['qwen_viet', 'Viết kịch bản', [['35b', 'Qwen 35B'], ['8b', 'Qwen 8B']], 'Bản 35B hiểu ý tốt hơn nhưng chạy chậm hơn. Máy chưa tải thì tự dùng 8B.'], ['qwen_xem', 'Xem hình', [['8b', 'Qwen 8B'], ['35b', 'Qwen 35B']], 'Bản 35B chậm hơn nhiều. Máy chưa tải thì tự dùng 8B.'],
  ['wan', 'Làm clip', [['14b', 'Wan 14B'], ['5b', 'Wan 5B']], '14B chuyển động đẹp hơn. Máy chưa tải thì tự dùng 5B.'], ['ve', 'Vẽ nhân vật, sản phẩm', [['qwen', 'Qwen Edit'], ['flux', 'FLUX']], 'Qwen Edit giữ giống ảnh mẫu hơn. Máy chưa tải thì tự dùng FLUX.'],
  ['so_anh', 'Số ảnh vẽ thử mỗi cảnh', [[1, '1 ảnh'], [3, '3 ảnh'], [5, '5 ảnh']], 'Máy tự chọn ảnh tốt nhất. Nhiều hơn thì đẹp hơn nhưng lâu hơn.'], ['sua_kich_ban', 'Sửa kịch bản tối đa', [[3, '3 lần'], [5, '5 lần'], [8, '8 lần']], '']]

export function CaiDat({ mo, dong, toi, datToi }) {
  const { cd, datCd, kh, datKh } = useKho(), [x, sx] = useState(cd), [y, sy] = useState(kh), [anh, sa] = useState(null), [loi, sl] = useState(''), [luu, slu] = useState(false)
  useEffect(() => { if (mo) { sx(cd); sy(kh); sa(null); sl('') } else tatLoa() }, [mo]) // eslint-disable-line
  const ok = async () => {
    slu(true); sl('')
    try {
      datCd(await goi('cai-dat', 'PATCH', x))
      let k = await goi('khung', 'PATCH', { ten: y.ten || '', dong_duoi: y.dong_duoi || '', mau: y.mau || '#e8622c' })
      if (anh === 'bo') k = await goi('khung/anh', 'DELETE'); else if (anh) k = await goi('khung/anh?ten=' + ma(anh.f.name), 'PUT', anh.f)
      datKh(k); dong()
    } catch (e) { sl(e.message) }
    slu(false)
  }
  const hinh = anh === 'bo' ? '' : anh?.u || (kh.nguoi ? '/api/khung/anh?v=' + kh.nguoi : '')
  return <Drawer open={mo} onClose={dong} title="Cài đặt" size={420} className="caidat" footer={<Flex justify="end" gap={8}><Button onClick={dong}>Hủy</Button><Button type="primary" loading={luu} onClick={ok}>Lưu</Button></Flex>}><Form layout="vertical" className="cot">
    {loi && <Alert className="bao" type="error" showIcon title={loi} />}
    <div className="the"><Flex justify="space-between" align="center" gap={16} style={{ marginBottom: 16 }}><div><Text strong>Tự làm đến khi ra video</Text><br /><Text type="secondary">Cảnh chưa đạt thì dùng bản tốt nhất, không dừng lại hỏi. Viết lời xong vẫn chờ bạn duyệt.</Text></div>
      <Switch aria-label="Tự làm đến khi ra video" checked={x.tu_dong} onChange={v => sx({ ...x, tu_dong: v })} /></Flex>
    <Flex justify="space-between" align="center"><Text strong>Giao diện tối</Text><Switch aria-label="Giao diện tối" checked={toi} onChange={datToi} /></Flex></div>
    <Form.Item className="the" label="Giọng đọc mặc định" extra="Dùng cho video mới."><Giong value={x.giong} onChange={giong => sx({ ...x, giong })} /></Form.Item>
    <Collapse ghost className="the gap" items={[{ key: 'kh', label: 'Khung kênh', children: <><Text type="secondary">Hiện trên mọi cảnh, kèm phụ đề chạy theo giọng. Để trống hết thì không dùng.</Text>
      <Form.Item label="Tên kênh" style={{ marginTop: 12 }}><Input aria-label="Tên kênh" maxLength={40} value={y.ten} onChange={e => sy({ ...y, ten: e.target.value })} /></Form.Item>
      <Form.Item label="Dòng chữ dưới đáy"><Input aria-label="Dòng chữ dưới đáy" maxLength={70} value={y.dong_duoi} onChange={e => sy({ ...y, dong_duoi: e.target.value })} /></Form.Item>
      <Form.Item label="Màu"><ColorPicker disabledAlpha disabledFormat format="hex" value={y.mau || '#e8622c'} onChange={(_, h) => sy({ ...y, mau: h })} /></Form.Item>
      <Form.Item label="Ảnh người dẫn"><Space>{hinh && <img className="anhnho" src={hinh} alt="Ảnh người dẫn" />}<Button icon={<PictureOutlined />} onClick={async () => { const [f] = await chonTep(ANH); if (f) sa({ f, u: URL.createObjectURL(f) }) }}>Chọn ảnh</Button>
        {hinh && <Button onClick={() => sa('bo')}>Bỏ</Button>}</Space></Form.Item></> },
    { key: 'model', label: 'Model và chất lượng', children: MUC.map(([k, ten, ds, ta]) => <Form.Item key={k} label={ten} extra={ta}><Select aria-label={ten} value={x[k]} onChange={v => sx({ ...x, [k]: v })} options={ds.map(([value, label]) => ({ value, label }))} /></Form.Item>) }]} />
  </Form></Drawer>
}
