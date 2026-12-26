// Cài đặt chung cho mọi dự án.
import { Fragment, useEffect, useState } from 'react'
import { Alert, Button, Collapse, Drawer, Flex, Form, Select, Switch, Typography } from 'antd'
import { goi, tatLoa, useKho } from './kho'
import { Giong } from './chung'

const { Text } = Typography
const VIEC = [['codex_xem', 'Xem hình'], ['codex_viet', 'Viết kịch bản'], ['codex_ve', 'Viết code 2D']]
const MUC_NGHI = [['low', 'Thấp'], ['medium', 'Vừa'], ['high', 'Cao'], ['xhigh', 'Rất cao']]
const MUC = [['qwen_viet', 'Qwen viết kịch bản', [['35b', 'Qwen 35B'], ['8b', 'Qwen 8B']], 'Bản 35B hiểu ý tốt hơn nhưng chạy chậm hơn. Máy chưa tải thì tự dùng 8B.'], ['qwen_xem', 'Qwen xem hình', [['8b', 'Qwen 8B'], ['35b', 'Qwen 35B']], 'Bản 35B chậm hơn nhiều. Máy chưa tải thì tự dùng 8B.'],
  ['wan', 'Làm clip', [['14b', 'Wan 14B'], ['5b', 'Wan 5B']], '14B chuyển động đẹp hơn. Máy chưa tải thì tự dùng 5B.'], ['ve', 'Vẽ nhân vật, sản phẩm', [['qwen', 'Qwen Edit'], ['flux', 'FLUX']], 'Qwen Edit giữ giống ảnh mẫu hơn. Máy chưa tải thì tự dùng FLUX.'],
  ['so_anh', 'Số ảnh vẽ thử mỗi cảnh', [[1, '1 ảnh'], [3, '3 ảnh'], [5, '5 ảnh']], 'Máy tự chọn ảnh tốt nhất. Nhiều hơn thì đẹp hơn nhưng lâu hơn.'], ['sua_kich_ban', 'Sửa kịch bản tối đa', [[3, '3 lần'], [5, '5 lần'], [8, '8 lần']], '']]

function Codex({ x, sx, mo }) {
  const [t, st] = useState(null)
  const xem = moi => { st(null); goi('codex' + (moi ? '?moi=1' : '')).then(st, () => st({ co: false, dang_nhap: false, models: [] })) }
  useEffect(() => { if (mo) xem(false) }, [mo]) // eslint-disable-line
  const ds = (t?.models || []).map(m => ({ value: m.id, label: m.ten })), chon = k => ds.some(m => m.value === x[k]) ? ds : [{ value: x[k], label: x[k] }, ...ds]
  return <div className="the"><Form.Item label="Viết lời, xem hình, dựng 2D" style={{ marginBottom: 12 }}><Select aria-label="Viết lời, xem hình, dựng 2D" value={x.bo_nao} onChange={bo_nao => sx({ ...x, bo_nao })} options={[{ value: 'codex', label: 'Codex (nên dùng)' }, { value: 'qwen', label: 'Qwen trên máy' }]} /></Form.Item>
    {x.bo_nao === 'codex' && <>
      <Flex justify="space-between" align="center" gap={8} style={{ marginBottom: 8 }}><Text strong>Codex</Text>
        {!t ? <Text type="secondary">Đang kiểm tra…</Text> : t.dang_nhap ? <Text type="success">Đã đăng nhập</Text> : <Flex align="center" gap={4}><Text type="warning">{t.co ? 'Chưa đăng nhập' : 'Chưa cài'}</Text><Button size="small" type="link" onClick={() => xem(true)}>Kiểm tra lại</Button></Flex>}</Flex>
      {t && !t.dang_nhap && <Text type="secondary" className="codex-nhac">{t.co ? <>Mở PowerShell, chạy <Text code>codex login</Text> rồi bấm Kiểm tra lại.</> : <>Cài bằng <Text code>npm i -g @openai/codex</Text>, chạy <Text code>codex login</Text> rồi bấm Kiểm tra lại.</>}</Text>}
      <div className="codex-bang"><span /><Text type="secondary">Model</Text><Text type="secondary">Effort</Text>
        {VIEC.map(([k, ten]) => <Fragment key={k}><Text>{ten}</Text><Select aria-label={`Model ${ten}`} value={x[k]} onChange={v => sx({ ...x, [k]: v })} options={chon(k)} popupMatchSelectWidth={false} />
          <Select aria-label={`Effort ${ten}`} value={x[k + '_muc']} onChange={v => sx({ ...x, [k + '_muc']: v })} options={MUC_NGHI.map(([value, label]) => ({ value, label }))} popupMatchSelectWidth={false} /></Fragment>)}</div>
      <Text type="secondary">Hết lượt hoặc lỗi thì Qwen làm tiếp. Khung hình video mẫu, ảnh bạn tải lên và nội dung được gửi tới OpenAI.</Text></>}
  </div>
}

export function CaiDat({ mo, dong, toi, datToi }) {
  const { cd, datCd } = useKho(), [x, sx] = useState(cd), [loi, sl] = useState(''), [luu, slu] = useState(false)
  useEffect(() => { if (mo) { sx(cd); sl('') } else tatLoa() }, [mo]) // eslint-disable-line
  const ok = async () => {
    slu(true); sl('')
    try {
      datCd(await goi('cai-dat', 'PATCH', x))
      dong()
    } catch (e) { sl(e.message) }
    slu(false)
  }
  return <Drawer open={mo} onClose={dong} title="Cài đặt" size={480} className="caidat" footer={<Flex justify="end" gap={8}><Button onClick={dong}>Hủy</Button><Button type="primary" loading={luu} onClick={ok}>Lưu</Button></Flex>}><Form layout="vertical" className="cot">
    {loi && <Alert className="bao" type="error" showIcon title={loi} />}
    <div className="the"><Flex justify="space-between" align="center" gap={16} style={{ marginBottom: 16 }}><div><Text strong>Tự làm đến khi ra video</Text><br /><Text type="secondary">Gửi video và nội dung xong máy chạy một mạch, không dừng cho duyệt lời. Chỗ nào chưa ổn máy báo ở cuối.</Text></div>
      <Switch aria-label="Tự làm đến khi ra video" checked={x.tu_dong} onChange={v => sx({ ...x, tu_dong: v })} /></Flex>
    <Flex justify="space-between" align="center"><Text strong>Giao diện tối</Text><Switch aria-label="Giao diện tối" checked={toi} onChange={datToi} /></Flex></div>
    <Form.Item className="the" label="Giọng đọc mặc định" extra="Dùng cho video mới."><Giong value={x.giong} onChange={giong => sx({ ...x, giong })} /></Form.Item>
    <Codex x={x} sx={sx} mo={mo} />
    <Collapse ghost className="the gap" items={[{ key: 'model', label: 'Model và chất lượng', children: MUC.map(([k, ten, ds, ta]) => <Form.Item key={k} label={ten} extra={ta}><Select aria-label={ten} value={x[k]} onChange={v => sx({ ...x, [k]: v })} options={ds.map(([value, label]) => ({ value, label }))} /></Form.Item>) }]} />
  </Form></Drawer>
}
