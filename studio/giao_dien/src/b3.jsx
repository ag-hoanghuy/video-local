// Bước 3: bấm cảnh nào xem và sửa ngay cảnh đó; sửa bao nhiêu cảnh cũng được rồi cập nhật một lần.
import { useEffect, useState } from 'react'
import { Alert, Button, Collapse, Dropdown, Flex, Form, Modal, Segmented, Space, Typography } from 'antd'
import { DownloadOutlined, FolderOpenOutlined, HistoryOutlined, MoreOutlined, PictureOutlined, PlayCircleOutlined, RedoOutlined, ScissorOutlined, UndoOutlined } from '@ant-design/icons'
import { goi, tatLoa, tep, useKho } from './kho'
import { canhCua, canhLoi, chuaDat, daSua, doDai, LOAI, lyDo, nguon, seLamLai, so1 } from './canh'
import { BaoDung, CanTai, canhMo, ChuPhu, ChuY, Dai, DoiAnh, HangAnh, NhacAnh, OChu, Phim, taiClip, taiThat, That } from './chung'
import { DoDai, NgheCau } from './b2'
import { Nhac, useNhac } from './nhac'

const { Title, Text, Paragraph } = Typography
const ke = ds => ds.length > 8 ? `${ds.length} cảnh` : 'cảnh ' + ds.join(', ')
const hoa = t => t[0].toUpperCase() + t.slice(1)

function SuaCanh({ d, c, dau }) {
  const { k: { da } } = useKho(), k = c.cau, that = c.that_ds.length > 0, code = c.cong_cu === 'code', ve = c.cong_cu !== 'tai_len' && !that && !c.bang_so, se = c.cho_lam === 've'
  const sua = x => da(`/canh/${c.so}/sua`, 'PATCH', x), [rut, sr] = useState(false), [cu, sc] = useState(null), [dai, sd] = useState(null), xau = lyDo(c)
  const rutGon = async () => { sr(true); const x = await da(`/canh/${c.so}/rut-gon`), moi = x?.canh.find(y => y.so === k.so)?.cau; if (moi && moi.loi !== k.loi) sc({ so: k.so, loi: k.loi }); sr(false) }
  useEffect(() => sd(null), [k.loi, c.so])
  const quaDai = dai ?? !!doDai(d, k, k.loi).dai
  return <Form layout="vertical" size="large" className="cot"><div className="the">{dau}
    {xau.length > 0 && <Alert className="bao" type={chuaDat(c) || c.hong ? 'error' : 'warning'} title={xau.map(t => <div key={t}>{t}</div>)} action={chuaDat(c) && <Button onClick={() => da(`/canh/${c.so}/van-dung`)}>Vẫn dùng</Button>} />}
    <Form.Item label={k.canh.length > 1 ? `Lời đọc, chạy qua ${canhCua(k).toLowerCase()}` : 'Lời đọc'}>
      <OChu key={k.so} dong aria-label="Lời đọc" giaTri={k.loi} luu={loi => sua({ loi })} khiGo={v => sd(!!doDai(d, k, v.trim().replace(/\s+/g, ' ')).dai)}
        phu={v => <Flex justify="space-between" align="start" gap={12} wrap style={{ marginTop: 6 }}><span style={{ flex: '1 1 200px' }}><DoDai d={d} k={k} v={v} /></span>
          <Space wrap>{d.giong !== 'khong' && <NgheCau d={d} k={k} size="middle" />}{(quaDai || rut) && <Button size="middle" icon={<ScissorOutlined />} loading={rut} onClick={rutGon}>Rút gọn giúp</Button>}
            {cu?.so === k.so && cu.loi !== k.loi && <Button size="middle" icon={<UndoOutlined />} onClick={() => { sua({ loi: cu.loi }); sc(null) }}>Lấy lại câu cũ</Button>}</Space></Flex>} /></Form.Item>
    </div><div className="the">{code && !that && <Form.Item label="Chữ trên hình"><OChu aria-label="Chữ trên hình" maxLength={200} giaTri={c.tieu_de || ''} luu={tieu_de => sua({ tieu_de })} /></Form.Item>}
    <Form.Item label={ve ? 'Muốn đổi gì trong hình?' : 'Hình của cảnh'}>
      {ve && <OChu aria-label="Muốn đổi gì trong hình" maxLength={300} giaTri={c.muon || ''} placeholder="Ví dụ: bỏ bàn tay, cho đèn sáng hơn" luu={muon => sua({ muon })} />}
      {that ? <That d={d} c={c} /> : <Space wrap style={{ marginTop: ve ? 10 : 0 }}>
        {ve && (se ? <Button icon={<UndoOutlined />} onClick={() => sua({ ve: false })}>Thôi, giữ hình cũ</Button> : <Button icon={<RedoOutlined />} onClick={() => sua({ ve: true })}>Vẽ lại hình</Button>)}
        <Button icon={<PictureOutlined />} disabled={!canhMo(d, c)} onClick={() => (c.cong_cu === 'tai_len' ? taiClip : taiThat)(da, c)}>{c.cong_cu === 'tai_len' ? 'Đổi clip của tôi' : 'Dùng ảnh, clip của tôi'}</Button></Space>}</Form.Item>
    {code && !that && <Collapse ghost size="small" items={[{ key: 1, label: 'Kiểu dựng và chữ phụ', children: <Flex vertical gap={12}><That d={d} c={c} tai={false} /><ChuPhu c={c} /></Flex> }]} />}</div>
  </Form>
}

const nho = {} // cảnh đang xem của từng dự án: cập nhật video xong vẫn đứng ở cảnh vừa sửa
export function B3() {
  const { k: { d, da, xepHang }, bao } = useKho(), xau = canhLoi(d), [so, ss] = useState(() => (xau[0] || d.canh.find(c => c.so === nho[d.ma]) || d.canh[0]).so), [lenh, sl] = useState(0), [ca, sca] = useState(false), [banXem, sb] = useState(null)
  const [doi, sd] = useState(false), [hoi, sh] = useState(false), [dang, sdang] = useState(null), [thu, st] = useState(null), [ghep, sg] = useState(false), [NH, nhan] = useNhac()
  const c = d.canh.find(x => x.so === so) || d.canh[0], n = d.ban_xuat.length, moiNhat = d.ban_xuat.at(-1), ban = d.ban_xuat.includes(banXem) ? banXem : moiNhat, chay = d.dang_chay
  const chon = s => { nho[d.ma] = s; sca(false); ss(s); sl(l => l + 1) }
  // nhạc đang chọn khác nhạc trong bản đang xem thì phải ghép tạm mới nghe được cả video
  const nh = d.nhac, g = d.nhac_ban?.[ban], khoaThu = JSON.stringify([ban, nh?.bai || '', nh?.to, d.ban])
  const canThu = !!ban && !!nh && !chay && !(nh.bai && !NH?.bai.some(x => x.co && x.id === nh.bai)) && ((nh.bai || '') !== (g?.bai || '') || !!nh.bai && nh.to !== g.to)
  const uThu = canThu && thu?.khoa === khoaThu ? thu.u : ''
  const ngheThu = async () => {
    tatLoa(); sg(true); await xepHang.current
    try { const x = await goi(`du-an/${d.ma}/nhac/thu`, 'POST', { ban }); st({ khoa: khoaThu, u: tep(d, x.tep) }); sca(true); sl(l => l + 1) } catch (e) { bao(e.message) }
    sg(false)
  }
  const x = ca ? { u: uThu || ban && tep(d, 'xuat/' + ban) } : nguon(d, c, ban, uThu), choGhep = ca && canThu && !uThu
  const sua = d.canh.filter(daSua), veLai = sua.filter(seLamLai).map(c => c.so), doiLoi = sua.filter(c => !seLamLai(c)).map(c => c.so)
  const can = !!d.chua_xuat || !d.co_video || d.canh.some(c => !c.co_clip), loi = xau.map(c => c.so), chuaLam = d.canh.filter(c => !c.co_clip && !xau.includes(c) && !c.thieu).length
  const tom = hoa([veLai.length && 'làm lại ' + ke(veLai), doiLoi.length && 'đổi lời ở ' + ke(doiLoi)].filter(Boolean).join(', ')
    || (d.chua_xuat === 'kich_ban' ? 'lời mới chưa có trong video' : chuaLam ? `còn ${chuaLam} cảnh chưa làm` : can ? 'video chưa có thay đổi mới nhất' : 'chưa ưng cảnh nào thì bấm vào cảnh đó để sửa')) + (!sua.length ? '.' : sua.length < d.canh.length ? '. Các cảnh khác giữ nguyên.' : doiLoi.length ? '.' : '. Lời đọc giữ nguyên.')
  const nutLai = loi.length > 3 ? `Làm lại ${loi.length} cảnh lỗi` : 'Làm lại cảnh ' + loi.join(', ')
  // máy chủ báo lỗi của từng cảnh thì nói gọn lại kèm nút; lỗi khác (chưa bật ComfyUI...) để nguyên câu
  const rieng = loi.length > 0 && !d.canh.some(c => c.thieu) && (!d.loi || /^(cảnh \d|còn \d+ cảnh)/i.test(d.loi))
  const dungLai = !chay && (rieng || ['loi', 'dung', 'cho_tai'].includes(d.trang_thai)) // nút làm tiếp đã nằm trong khung báo ở trên
  return <>
    {rieng ? <Alert className="bao" type="error" showIcon title={`${hoa(ke(loi))} ${xau.every(chuaDat) ? 'chưa đúng yêu cầu' : 'chưa làm được'}${loi.length + chuaLam < d.canh.length ? `, ${d.canh.length - loi.length - chuaLam} cảnh kia đã xong` : ''}`}
      description={xau.every(chuaDat) ? 'Ghi chỗ muốn đổi rồi làm lại, hoặc bấm Vẫn dùng nếu thấy ổn.' : 'Cho máy thử lại, hoặc dùng ảnh của bạn cho cảnh này.'}
      action={<Button type="primary" danger disabled={chay} onClick={() => { tatLoa(); da('/tao') }}>{nutLai}</Button>} /> : <BaoDung d={d} chon={chon} />}
    <NhacAnh d={d} moDoi={() => sd(true)} /><CanTai d={d} /><ChuY d={d} chon={chon} />
    <div className="haicot b3"><div className="the"><div className="dt">{choGhep ? <div className="chua"><Button size="large" icon={<PlayCircleOutlined />} loading={ghep} onClick={ngheThu}>{nh.bai ? 'Ghép nhạc để nghe thử' : 'Nghe thử khi không có nhạc'}</Button></div>
      : x.u ? <Phim u={x.u} doan={x.doan} lenh={lenh} onGiay={ca ? t => sdang(t === null ? null : d.canh.findLast(c => c.tu <= t + 0.02)?.so) : undefined} ten={ca ? 'Cả video' : 'Cảnh ' + c.so} />
        : x.anh ? <img src={x.anh} alt={'Ảnh cảnh ' + c.so} /> : <div className="chua">Chưa có hình</div>}</div>
      {!ca && x.ghi && <Paragraph type="secondary" className="duoi">{x.ghi}</Paragraph>}
      {ban !== moiNhat && <Paragraph className="duoi">Đang xem bản {d.ban_xuat.indexOf(ban) + 1}. <a role="button" tabIndex={0} onClick={() => sb(null)} onKeyDown={e => e.key === 'Enter' && sb(null)}>Về bản mới nhất</a></Paragraph>}
      <Flex justify="center" style={{ marginTop: 14 }}><Segmented value={ca} disabled={!ban} onChange={v => { sca(v); sdang(null); if (!v || !canThu || uThu) sl(l => l + 1) }} options={[{ value: false, label: 'Cảnh này' }, { value: true, label: 'Cả video' }]} /></Flex></div>
      <SuaCanh key={c.so} d={d} c={c} dau={<Flex justify="space-between" align="start" gap={12} wrap style={{ marginBottom: 16 }}><div><Title level={2} style={{ margin: 0 }}>Cảnh {c.so}</Title><Text type="secondary">{so1(c.giay)} giây, {LOAI[c.cong_cu] || c.ten_nhan}</Text></div>
        <Space wrap><Dropdown trigger={['click']} menu={{ onClick: e => e.key === 'tat' ? sh(true) : e.key === 'cc' ? da('/capcut') : e.key.startsWith('ban_') && sb(e.key), items: [
          { key: 'ban', icon: <HistoryOutlined />, label: 'Xem bản cũ', disabled: n < 2, children: n > 1 ? d.ban_xuat.map((b, i) => ({ key: b, label: `Bản ${i + 1}${b === moiNhat ? ' (mới nhất)' : ''}` })) : undefined },
          { key: 'cc', icon: <FolderOpenOutlined />, label: 'Mở thư mục cho CapCut', disabled: !d.co_video }, { type: 'divider' }, { key: 'tat', icon: <RedoOutlined />, label: 'Làm lại tất cả cảnh', disabled: chay }] }}>
          <Button icon={<MoreOutlined />}>Thêm</Button></Dropdown>
          <Button icon={<DownloadOutlined />} disabled={!ban} href={ban ? tep(d, 'xuat/' + ban, '&tai=1') : undefined}>{n > 1 ? `Tải bản ${d.ban_xuat.indexOf(ban) + 1}` : 'Tải video'}</Button></Space></Flex>} /></div>
    <div className="the"><Dai d={d} so={c.so} chon={chon} dang={dang} /></div>
    <div className="cot cuoi"><div className="the"><HangAnh d={d} moDoi={() => sd(true)} /></div><Nhac NH={NH} nhan={nhan} ban={ban} khoa={chay} /></div>
    <div className="chan"><Text type={can ? undefined : 'secondary'}>{!dungLai ? tom : sua.length ? tom : rieng ? 'Xong cảnh lỗi thì máy tự ghép video.' : 'Bấm Tiếp tục ở trên để máy làm nốt.'}</Text>
      {!dungLai && <Button type="primary" size="large" disabled={chay || !can} onClick={() => { tatLoa(); da('/tao') }}>{n ? 'Cập nhật video' : 'Làm tiếp video'}</Button>}</div>
    <DoiAnh mo={doi} dong={() => sd(false)} />
    <Modal open={hoi} title={`Làm lại cả ${d.canh.length} cảnh?`} okText="Làm lại tất cả" cancelText="Hủy" onCancel={() => sh(false)} onOk={() => { sh(false); tatLoa(); da('/lam-lai', 'POST', { so: d.canh.map(c => c.so) }) }}>
      <Paragraph><Text strong>Sẽ mất:</Text> hình của các cảnh đang có.</Paragraph><Paragraph style={{ marginBottom: 0 }}><Text strong>Vẫn giữ:</Text> lời đọc, nhạc và các bản video đã có.</Paragraph></Modal>
  </>
}
