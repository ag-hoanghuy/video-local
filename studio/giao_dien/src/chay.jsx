// Máy đang làm: đang ở đâu, xong tới đâu, dừng được.
import { useState } from 'react'
import { Alert, Button, Progress, Space, Spin, Timeline, Typography } from 'antd'
import { LoadingOutlined } from '@ant-design/icons'
import { Cho, Xong } from './icon'
import { tep, useKho } from './kho'
import { clipCanh, hinhCanh, mauCanh } from './canh'
import { CanTai, Dai, Phim } from './chung'

const { Title, Text, Paragraph } = Typography
const VIET = ['Xem video mẫu', 'Hiểu yêu cầu và ảnh', 'Viết lời', 'Soát lời, viết phần hình và chữ']
const LAM = ['Vẽ mẫu người và sản phẩm', 'Làm từng cảnh', 'Đọc lời', 'Ghép video']
/** Tên việc máy chủ báo -> đang ở chặng mấy */
const chang = d => d.viec === 'tao' ? (/ghép|khung kênh|phụ đề/i.test(d.buoc) ? 3 : /^đọc giọng/i.test(d.buoc) ? 2 : /^(vẽ nhân vật, sản phẩm$|xem ảnh|tả lại|sửa hình|kiểm ảnh|đang chờ)/i.test(d.buoc) ? 0 : 1)
  : d.viec === 'phan_tich' ? 0 : /^(xem ảnh|đo tốc độ|hiểu|lập dàn ý|chia ý|tìm cảnh|đang chờ)/i.test(d.buoc) ? 1 : /^(viết lời|sửa lời)/i.test(d.buoc) ? 2 : 3

export function Chay() {
  const { cd, k: { d, da, mat, datBuoc } } = useKho(), lam = d.viec === 'tao', tim = d.viec === 'tim', [so, ss] = useState(0), [lenh, sl] = useState(0), [x, n] = d.tien
  const ds = tim ? ['Tìm cảnh cần ảnh thật'] : lam ? LAM : VIET, o = tim ? 0 : chang(d)
  const c = d.canh.find(c => c.so === (so || d.dang_lam)) || d.canh[0], clip = lam && c && clipCanh(d, c), anh = c && (lam && hinhCanh(d, c) || mauCanh(d, c))
  return <>
    {mat && <Alert className="bao" type="error" showIcon title={mat} />}
    {lam && <CanTai d={d} />}
    <div className="haicot"><div className="the"><div className="dt">{clip ? <Phim u={clip} lenh={lenh} ten={'Cảnh ' + c.so} /> : anh ? <img src={anh} alt="" /> : d.mau && <video src={tep(d, d.mau) + '#t=0.5'} muted preload="metadata" />}</div>
      {c && lam && <Paragraph type="secondary" className="duoi">Cảnh {c.so}{clip || hinhCanh(d, c) ? '' : ' trong video mẫu'}</Paragraph>}</div>
      <div className="the"><Title level={2}>{tim ? 'Máy đang xem lại video mẫu' : lam ? 'Máy đang làm video' : 'Máy đang viết lời'}</Title>
        {n ? <Progress percent={Math.round(x / n * 100)} status="active" aria-label={d.buoc} /> : <Spin size="small" />}
        <Timeline style={{ marginTop: 24 }} items={ds.map((t, i) => ({ icon: i < o ? <Xong /> : i === o ? <LoadingOutlined /> : <Cho />, color: i > o ? 'gray' : undefined,
          content: <><Text strong={i === o} type={i === o ? undefined : 'secondary'}>{t}</Text>{i === o && d.buoc && d.buoc !== t && <div aria-live="polite"><Text type="secondary">{d.buoc}{n ? ` ${Math.min(x + 1, n)}/${n}` : ''}</Text></div>}</> }))} />
        <Paragraph type="secondary">{lam ? 'Đóng tab này máy vẫn làm tiếp' : cd.tu_dong && !tim ? 'Viết xong máy làm video luôn. Đóng tab này máy vẫn làm tiếp' : 'Viết xong máy dừng cho bạn duyệt lời. Đóng tab này máy vẫn làm tiếp'}, chỉ cần để cửa sổ Studio mở.</Paragraph>
        <Space wrap><Button disabled={d.dang_dung} onClick={() => da('/dung')}>{d.dang_dung ? 'Đang dừng' : 'Dừng, giữ phần đã làm'}</Button>
          {d.viec === 'phan_tich' && <Button onClick={() => datBuoc(0)}>Sửa nội dung, ảnh</Button>}</Space></div></div>
    {lam && <div className="the cuoi"><Dai d={d} so={c?.so} chon={s => { ss(s); sl(l => l + 1) }} /></div>}
  </>
}
