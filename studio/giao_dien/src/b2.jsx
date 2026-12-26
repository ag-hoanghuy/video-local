// Bước 2: đọc lại lời trước khi làm video.
import { useRef, useState } from 'react'
import { Alert, Button, Checkbox, Collapse, Flex, Form, Segmented, Select, Space, Typography } from 'antd'
import { EditOutlined, PauseOutlined, RedoOutlined, SearchOutlined, SoundOutlined } from '@ant-design/icons'
import { layTieng, phatLoa, tatLoa, tep, useKho, useLoa } from './kho'
import { cacCau, canhCua, clipCanh, doDai, LOAI, loiSai, so1 } from './canh'
import { BaoDung, CanTai, ChuPhu, ChuY, Dai, DoiAnh, Giong, HangAnh, Hinh, NhacAnh, OChu, Phim, taiClip, That, VietLai } from './chung'

const { Title, Text, Paragraph } = Typography
const HIEU = [['chu_the', 'Video nói về'], ['the_loai', 'Thể loại'], ['nguoi_xem', 'Người xem'], ['giong_van', 'Giọng văn'], ['ket', 'Cuối video kêu gọi'],
  ['phai_co', 'Phải có, mỗi dòng một ý'], ['khong_co', 'Không được có, mỗi dòng một ý'], ['thong_tin', 'Thông tin được nói, mỗi dòng một ý']]

/** Câu báo lời dài hay ngắn so với thời gian của cảnh */
export function DoDai({ d, k, v }) {
  const { cau, muc } = doDai(d, k, v.trim().replace(/\s+/g, ' '))
  return <Text type={muc === 'do' ? 'danger' : muc ? undefined : 'secondary'} className={muc === 'vang' ? 'vang' : ''} aria-live="polite">{cau}</Text>
}
/** Nút nghe một câu, dùng ở bước 2 và 3 */
export function NgheCau({ d, k, size }) {
  const { bao, k: { da, xepHang } } = useKho(), { khoa, dangTai } = useLoa(), key = 'cau:' + k.so, dang = khoa === key
  return <Button size={size} disabled={!k.loi || d.giong === 'khong' || d.dang_chay} loading={dang && dangTai} icon={dang ? <PauseOutlined /> : <SoundOutlined />} aria-label={(dang ? 'Dừng câu ' : 'Nghe câu ') + k.so}
    onClick={() => phatLoa(key, async () => { await xepHang.current; const u = await layTieng(`du-an/${d.ma}/canh/${k.so}/nghe`); da('', 'GET'); return u }).catch(e => bao(e.message))}>{dang && !dangTai ? 'Dừng' : 'Nghe'}</Button>
}

/** Sửa kỹ một cảnh: hình, chuyển động, chữ, ảnh thật */
function ChiTiet({ d, c }) {
  const { k: { da } } = useKho(), dat = x => da('/canh/' + c.so, 'PATCH', x), o = (ten, f) => <label className="o1"><span>{ten}</span><OChu dong giaTri={c[f] || ''} luu={v => dat({ [f]: v })} /></label>
  return <Flex vertical gap={12} className="chitiet">
    {c.cong_cu === 'tai_len' && <Space wrap><Button onClick={() => taiClip(da, c)}>{c.co_clip_rieng ? 'Đổi clip' : 'Chọn clip'}</Button>{c.ngan && <Text type="secondary">Clip ngắn hơn cảnh, sẽ lặp lại.</Text>}</Space>}
    {c.cong_cu === 'wan' && d.chung.ten_vat && <Checkbox checked={!!c.co_san_pham} onChange={e => dat({ co_san_pham: e.target.checked })}>Cảnh này có sản phẩm</Checkbox>}
    {c.cong_cu === 'wan' && <>{o('Hình', 'anh')}{o('Chuyển động', 'chuyen_dong')}</>}
    {c.cong_cu === 'code' && <>{o('Chữ lớn', 'tieu_de')}<ChuPhu c={c} /></>}
    {c.cong_cu !== 'tai_len' && <That d={d} c={c} />}
  </Flex>
}

function CacCanh({ d, so, chon }) {
  const { k: { da }, may } = useKho(), [mo, sm] = useState(0)
  return <>{d.canh.map(c => {
    const hop = c.nen_dung !== c.cong_cu && may?.cong_cu.find(t => t.id === c.nen_dung && !t.co)
    return <div className={'hangc' + (c.so === so ? ' day' : '')} key={c.so}><button className="t" onClick={() => chon(c.so)} aria-label={'Xem cảnh ' + c.so}><Hinh d={d} c={c} mau /></button>
      <div><Text strong>Cảnh {c.so}{c.ten && `: ${c.ten}`}</Text><br /><Text type="secondary">{[so1(c.giay) + ' giây', c.vai].filter(Boolean).join(', ')}{hop && `. Hợp nhất là ${hop.ten}, máy chưa cài.`}</Text>
        {c.canh_bao && <><br /><Text type="danger">{c.canh_bao}</Text></>}</div>
      <Space.Compact><Select aria-label={'Cách làm cảnh ' + c.so} value={c.cong_cu} style={{ width: 160 }} onChange={v => da('/canh/' + c.so, 'PATCH', { cong_cu: v })}
        options={(may?.cong_cu || []).map(t => ({ value: t.id, label: LOAI[t.id] || t.ten, disabled: !t.co }))} /><Button icon={<EditOutlined />} aria-expanded={mo === c.so} aria-label={'Sửa kỹ cảnh ' + c.so} onClick={() => { sm(mo === c.so ? 0 : c.so); chon(c.so) }} /></Space.Compact>
      {mo === c.so && <ChiTiet d={d} c={c} />}</div>
  })}
  {!d.da_tim && <Button icon={<SearchOutlined />} style={{ marginTop: 12 }} onClick={() => da('/tim-anh')}>Tìm cảnh cần ảnh thật</Button>}</>
}

export function B2() {
  const { k: { d, da }, bao, cd } = useKho(), { khoa, dangTai } = useLoa(), [so, ss] = useState(d.canh[0].so), [lenh, sl] = useState(0), [moi, sm] = useState(false), [hoi, sh] = useState(''), [doi, sd] = useState(false), [viet, sv] = useState(0)
  const c = d.canh.find(x => x.so === so) || d.canh[0], cau = cacCau(d), tat = d.giong === 'khong', sai = cau.filter(k => loiSai(d, k)).length, chay = d.dang_chay, clip = moi && clipCanh(d, c)
  const chon = s => { ss(s); sl(l => l + 1) }, bai = khoa.startsWith('bai:'), dl = useRef(d); dl.current = d
  const du = d.co_video && !d.chua_xuat && d.canh.every(x => x.co_clip)
  /** Đọc lần lượt từng câu, câu sau lấy theo lời mới nhất */
  const ngheBai = i => {
    const ds = cacCau(dl.current).filter(k => k.loi), k = ds[i]
    if (!k) return
    ss(k.canh[0])
    phatLoa('bai:' + k.so, async () => { const u = await layTieng(`du-an/${d.ma}/canh/${k.so}/nghe`); da('', 'GET'); return u }, { xong: () => ngheBai(i + 1) }).catch(e => bao(e.message))
  }
  const vietLai = async k => { tatLoa(); sv(k.so); await da(`/canh/${k.so}/viet-lai`); sv(0) }
  return <>
    <BaoDung d={d} chon={chon} an={d.viec === 'tao'} /><NhacAnh d={d} moDoi={() => sd(true)} /><CanTai d={d} /><ChuY d={d} chon={chon} />
    <div className="haicot"><div className="dinh"><div className="dt"><Phim u={clip || (d.mau ? tep(d, d.mau) : undefined)} doan={clip ? undefined : [c.tu, c.tu + c.giay]} lenh={lenh} ten={'Cảnh ' + c.so} /></div>
      <Paragraph type="secondary" className="duoi">Cảnh {c.so} {clip ? 'bản mới, chưa ghép lời' : 'trong video mẫu'}</Paragraph>
      {c.co_clip && <Flex justify="center"><Segmented value={moi} onChange={sm} options={[{ value: false, label: 'Video mẫu' }, { value: true, label: 'Bản mới' }]} /></Flex>}</div>
      <div><Flex justify="space-between" align="center" gap={12} wrap style={{ marginBottom: 16 }}><div><Title level={2} style={{ margin: 0 }}>Đọc lại lời trước khi làm video</Title>
        <Text type="secondary">Sửa thẳng vào ô, máy tự lưu.</Text>{sai > 0 && <Text type="danger"> {sai} câu cần xem lại.</Text>}</div>
        <Button icon={bai ? <PauseOutlined /> : <SoundOutlined />} loading={bai && dangTai} disabled={tat || chay || !cau.some(k => k.loi)} onClick={() => bai ? tatLoa() : ngheBai(0)}>{bai && !dangTai ? 'Dừng nghe' : 'Nghe cả bài'}</Button></Flex>
        <Dai d={d} so={so} chon={chon} mau />
        <Flex gap="12px 32px" wrap align="center" style={{ margin: '20px 0 24px' }}><div className="gi"><Giong value={d.giong} disabled={chay} onChange={g => da('/giong', 'PATCH', { giong: g })} /></div><HangAnh d={d} moDoi={() => sd(true)} /></Flex>
        {cau.map(k => { const s = loiSai(d, k); return <div className={'cau' + (khoa === 'bai:' + k.so || khoa === 'cau:' + k.so ? ' doc' : '')} key={k.so}><button className="t" aria-label={`Xem cảnh của câu ${k.so}`} onClick={() => chon(k.canh[0])}><Hinh d={d} c={d.canh.find(x => x.so === k.canh[0])} mau /></button>
          <div><Text type="secondary">{canhCua(k)}</Text>
            <OChu dong size="large" aria-label={'Lời đọc, ' + canhCua(k).toLowerCase()} giaTri={k.loi} status={s || doDai(d, k, k.loi).muc === 'do' ? 'error' : undefined} disabled={chay || viet === k.so} onFocus={() => { if (!k.canh.includes(so)) ss(k.canh[0]) }}
              luu={v => da('/canh/' + k.so, 'PATCH', { loi: v })} phu={v => <DoDai d={d} k={k} v={v} />} />{s && <div><Text type="danger">{s}</Text></div>}</div>
          <Flex vertical gap={6}>{!tat && <NgheCau d={d} k={k} />}<Button icon={<EditOutlined />} loading={viet === k.so} disabled={chay || !!viet} onClick={() => vietLai(k)}>Viết câu khác</Button></Flex></div> })}
        <Collapse ghost style={{ marginTop: 12 }} items={[
          { key: 'canh', label: 'Cách làm từng cảnh', children: <CacCanh d={d} so={so} chon={chon} /> },
          ...(d.chot ? [{ key: 'hieu', label: 'Máy hiểu yêu cầu thế nào', children: <Form layout="vertical" style={{ maxWidth: 560 }}>
            {HIEU.map(([f, t]) => { const ds = Array.isArray(d.chot[f]); return <Form.Item key={f} label={t}><OChu dong={ds} aria-label={t} giaTri={ds ? d.chot[f].join('\n') : d.chot[f] || ''} luu={v => da('/chot', 'PATCH', { [f]: ds ? v.split('\n') : v })} /></Form.Item> })}
            {d.chung.san_pham && <Paragraph type="secondary">Máy sẽ vẽ: {d.chung.san_pham}</Paragraph>}
            <Button icon={<RedoOutlined />} onClick={() => sh('hieu')}>Viết lại lời theo đây</Button></Form> }] : []),
          { key: 'lai', label: 'Chưa ưng cả bài?', children: <Button icon={<RedoOutlined />} onClick={() => sh('bai')}>Viết lại toàn bộ lời</Button> }]} /></div></div>
    <div className="chan"><Text type="secondary">{du ? 'Video đã làm đúng theo lời này.' : d.co_video && d.chua_xuat !== 'kich_ban' ? 'Máy chỉ làm lại những cảnh đã đổi.' : cd.tu_dong ? `Máy sẽ làm ${d.canh.length} cảnh và tự làm tới khi ra video.` : `Máy sẽ làm ${d.canh.length} cảnh, đọc lời và ghép thành video.`}</Text>
      <Button type="primary" size="large" disabled={chay || !!viet || du} onClick={() => { tatLoa(); da('/tao') }}>{d.co_video && d.chua_xuat !== 'kich_ban' ? 'Cập nhật video' : 'Duyệt lời, làm video'}</Button></div>
    <VietLai mo={!!hoi} giuHieu dong={() => sh('')} /><DoiAnh mo={doi} dong={() => sd(false)} />
  </>
}
