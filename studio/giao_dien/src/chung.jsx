// Các mảnh dùng ở nhiều màn hình.
import { useEffect, useRef, useState } from 'react'
import { Alert, App, Button, Checkbox, Flex, Input, Modal, Select, Space, Typography } from 'antd'
import { Chep, Doi, Dong, Dung, IconAnh, Nghe, TaiLen, Them } from './icon'
import { coLoi, goi, layTieng, phatLoa, tatLoa, tep, tim, useKho, useLoa } from './kho'
import { clipCanh, GON, hinhCanh, mauCanh, nhan, so1 } from './canh'

const { Text, Paragraph } = Typography
export const ANH = '.png,.jpg,.jpeg,.webp', PHIM = '.mp4,.mov,.webm,.mkv,.m4v', NHAC = '.mp3,.wav,.m4a,.aac,.ogg,.flac'
export const laAnh = t => /\.(png|jpe?g|webp)$/i.test(t)
export const ma = encodeURIComponent

/** Mở hộp chọn file, trả danh sách file đã chọn */
export const chonTep = (accept, multiple = false) => new Promise(xong => {
  const o = Object.assign(document.createElement('input'), { type: 'file', accept, multiple })
  o.onchange = () => xong([...o.files])
  o.click()
})

/** Ô chữ tự lưu khi rời ô. Dữ liệu mới từ máy chủ không đè lên chữ đang gõ. */
export function OChu({ giaTri = '', luu, dong, khiGo, phu, ...them }) {
  const [v, sv] = useState(giaTri), goc = useRef(giaTri), gui = useRef(null), O = dong ? Input.TextArea : Input
  useEffect(() => {
    if (giaTri === goc.current) return
    if (v === goc.current || v === gui.current) sv(giaTri)
    goc.current = giaTri
  }, [giaTri]) // eslint-disable-line
  const rong = O === Input.TextArea ? { autoSize: { minRows: 1, maxRows: 10 } } : { onPressEnter: e => e.target.blur() }
  const o = <O {...rong} {...them} value={v} onChange={e => { sv(e.target.value); khiGo?.(e.target.value) }}
    onBlur={() => { if (v !== goc.current && v !== gui.current) { gui.current = v; Promise.resolve(luu(v)).then(x => { if (x === undefined) gui.current = null }) } }} />
  return phu ? <>{o}{phu(v)}</> : o
}

/** Video của một cảnh (doan = [từ, đến] giây) hoặc cả bài. Tăng `lenh` là phát. */
export function Phim({ u, doan, lenh = 0, onGiay, ten = 'Xem video' }) {
  const r = useRef(null), cu = useRef(lenh), dn = useRef(doan)
  dn.current = doan
  useEffect(() => {
    const v = r.current, phat = lenh !== cu.current
    cu.current = lenh
    v.pause()
    const di = () => { v.onloadedmetadata = null; v.currentTime = doan ? doan[0] + 0.01 : 0; if (phat) v.play().catch(() => {}) }
    if (v.readyState) di(); else v.onloadedmetadata = di
  }, [u, doan?.[0], doan?.[1], lenh]) // eslint-disable-line
  const canh = () => {
    const v = r.current, x = dn.current
    if (!v || v.paused) return
    if (x && v.currentTime >= x[1] - 0.03) { v.pause(); v.currentTime = Math.max(x[0], x[1] - 0.04) } else requestAnimationFrame(canh)
  }
  return <video ref={r} src={u} controls playsInline preload="metadata" aria-label={ten}
    onPlay={e => {
      const v = e.currentTarget, x = dn.current
      tatLoa()
      if (x && (v.currentTime >= x[1] - 0.08 || v.currentTime < x[0] - 0.3)) v.currentTime = x[0]
      requestAnimationFrame(canh)
    }}
    onTimeUpdate={onGiay && (e => onGiay(e.currentTarget.paused ? null : e.currentTarget.currentTime))} onPause={onGiay && (() => onGiay(null))} />
}

/** Hình nhỏ của một cảnh: hình mới nếu có, không thì hình trong video mẫu */
export function Hinh({ d, c, mau }) {
  const anh = mau ? mauCanh(d, c) : hinhCanh(d, c), clip = !mau && clipCanh(d, c)
  return clip ? <video src={clip + '#t=0.5'} muted preload="metadata" tabIndex={-1} aria-hidden /> : anh ? <img src={anh} alt="" loading="lazy" /> : null
}

/** Dải cảnh, câu đọc nằm ngay dưới các cảnh nó chạy qua. Bước 2 (mau): các ô bằng nhau, ghi cách dựng; còn lại rộng theo số giây */
export function Dai({ d, so, chon, mau, dang }) {
  const r = useRef(null), day = d.canh.find(c => c.so === so)
  useEffect(() => { // cuộn ngang tới cảnh đang chọn, không kéo cả trang
    const o = r.current, n = o?.querySelector('[aria-current]')
    if (n && (n.offsetLeft < o.scrollLeft || n.offsetLeft + n.offsetWidth > o.scrollLeft + o.clientWidth)) o.scrollLeft = n.offsetLeft - o.clientWidth / 2
  }, [so])
  const cau = [...new Map(d.canh.map(c => [c.cau.so, c.cau])).values()]
  return <div className="dai" ref={r}><div style={{ gridTemplateColumns: mau ? `repeat(${d.canh.length},minmax(60px,1fr))` : d.canh.map(c => `minmax(52px,${c.giay}fr)`).join(' ') }}>
    {d.canh.map(c => {
      const [t0, kieu] = nhan(d, c), t = t0 || (mau ? GON[c.cong_cu] || '' : '')
      return <button key={c.so} className={`o ${kieu} ${c.so === so ? 'day' : ''} ${c.so === dang ? 'phat' : ''}`} aria-current={c.so === so || undefined}
        aria-label={`Cảnh ${c.so}, ${so1(c.giay)} giây${t && ', ' + t}`} onClick={() => chon(c.so)}>
        <Hinh d={d} c={c} mau={mau} /><span className="so">{c.so}</span>{t && <span className="gh">{t}</span>}</button>
    })}
    {cau.map(k => <button key={'c' + k.so} className={`c ${day?.cau.so === k.so ? 'day' : ''}`} style={{ gridColumn: `span ${k.canh.length}` }}
      title={k.loi || 'Không có lời'} onClick={() => chon(k.canh[0])}>{k.loi || 'Không có lời'}</button>)}
  </div></div>
}

/** Chọn giọng đọc, gõ không dấu cũng tìm được, kèm nút nghe thử */
export function Giong({ value, onChange, disabled }) {
  const { giong, layGiong, loiGiong, bao } = useKho(), { khoa, dangTai } = useLoa(), k = 'giong:' + value
  useEffect(() => { layGiong() }, []) // eslint-disable-line
  const ds = (giong || []).map(g => ({ value: g.ten, label: `${g.ten}, ${g.gioi.toLowerCase()}, miền ${g.vung}`, title: g.kieu }))
  if (value && value !== 'khong' && !ds.some(x => x.value === value)) ds.unshift({ value, label: value })
  return <Space.Compact style={{ width: '100%' }}>
    <Select aria-label="Giọng đọc" style={{ width: '100%' }} value={value} onChange={onChange} disabled={disabled} loading={!giong && !loiGiong} onOpenChange={m => m && layGiong()}
      showSearch={{ filterOption: (q, o) => tim(o.label, q) }} options={[...ds, { value: 'khong', label: 'Tắt lời đọc' }]} notFoundContent={loiGiong || 'Không có giọng này'} />
    <Button disabled={!value || value === 'khong'} loading={khoa === k && dangTai} icon={khoa === k ? <Dung /> : <Nghe />}
      onClick={() => phatLoa(k, () => layTieng('giong/nghe?ten=' + ma(value))).catch(e => bao(e.message))}>{khoa === k && !dangTai ? 'Dừng' : 'Nghe thử'}</Button>
  </Space.Compact>
}

/** Ảnh thật: `ds` = [{ten, u}] */
export function Anh({ ds, them, bo, khoa, toiDa = 5 }) {
  return <div className="anhs">
    {ds.map(a => <div key={a.ten}><img src={a.u} alt={a.ten} title={a.ten} />
      <Button className="bo" size="small" shape="circle" icon={<Dong />} aria-label={'Bỏ ' + a.ten} disabled={khoa} onClick={() => bo(a.ten)} /></div>)}
    {ds.length < toiDa && <Button type="dashed" className="them" disabled={khoa} onClick={async () => them(await chonTep(ANH, true))}>
      <Them /><span>Thêm</span></Button>}
  </div>
}
/** Ảnh thật của dự án đang mở, thêm bỏ là lưu ngay */
export function AnhDuAn({ khoa }) {
  const { k: { d, da } } = useKho()
  return <Anh ds={d.anh_tai_len.map(ten => ({ ten, u: tep(d, 'anh/' + ten) }))} khoa={khoa} bo={ten => da('/anh?ten=' + ma(ten), 'DELETE')}
    them={async fs => { for (const f of fs) if (!await da('/anh?ten=' + ma(f.name), 'PUT', f)) break }} />
}

/** Ảnh nên có của video: mỗi món một câu lệnh tạo ảnh để chép và một ô tải lên. `ds` = [{loai, ten, prompt, u}], `lay` hỏi máy cần ảnh gì */
export function AnhNen({ ds, tai, khoa, lay, choLay }) {
  const { message, modal } = App.useApp(), [dang, sd] = useState(false)
  const chep = m => navigator.clipboard.writeText(m.prompt).then(() => message.success('Đã chép prompt'), () => modal.info({ title: 'Chép prompt này', content: m.prompt, okText: 'Đóng' }))
  return <div className="nen"><Flex justify="space-between" align="center" gap={12}><Text strong>Ảnh nên có</Text>
    {lay && <Button loading={dang} disabled={khoa || !choLay} onClick={async () => { sd(true); await lay(); sd(false) }}>{ds ? 'Gợi ý lại' : 'Gợi ý ảnh'}</Button>}</Flex>
    {ds?.map(m => <div className="mon" key={m.loai}>{m.u ? <img className="anhnho" src={m.u} alt={m.ten} /> : <span className="anhnho trong"><IconAnh /></span>}
      <div><Text>{m.ten}</Text>{m.loai === 'san_pham' && <><br /><Text type="secondary">Nên dùng ảnh chụp thật, ảnh AI dễ sai kiểu dáng.</Text></>}</div>
      <Button icon={<Chep />} onClick={() => chep(m)}>Chép prompt</Button>
      <Button icon={m.u ? <Doi /> : <TaiLen />} disabled={khoa} onClick={async () => { const [f] = await chonTep(ANH); if (f) tai(m.loai, f) }}>{m.u ? 'Đổi ảnh' : 'Tải lên'}</Button></div>)}
    <Text type="secondary">{!ds ? choLay ? 'Máy đọc nội dung rồi nói cần ảnh gì, kèm prompt để tạo ảnh.' : 'Ghi nội dung trước, máy sẽ nói cần ảnh gì.' : ds.length ? 'Không có ảnh thì máy tự vẽ.' : 'Video này không cần ảnh.'}</Text></div>
}
/** Như trên, của dự án đang mở: đã có lời thì lấy theo kịch bản, chưa có thì hỏi máy */
export function AnhNenDuAn({ khoa, yc, truoc }) {
  const { k: { d, da }, bao } = useKho(), [goiY, sg] = useState(null), loi = coLoi(d)
  const anhCua = l => Object.keys(d.anh_o || {}).find(t => d.anh_o[t] === l && d.anh_tai_len.includes(t))
  const ds = loi ? d.anh_nen : goiY?.map(m => ({ ...m, anh: anhCua(m.loai) }))
  if (loi && !ds.length) return null
  return <AnhNen ds={ds?.map(m => ({ ...m, u: m.anh && tep(d, 'anh/' + m.anh) }))} khoa={khoa} choLay={!!yc?.trim()} tai={(l, f) => da(`/anh?loai=${l}&ten=${ma(f.name)}`, 'PUT', f)}
    lay={loi ? undefined : async () => { await truoc?.(); try { sg((await goi('goi-y-anh', 'POST', { yeu_cau: yc, ngang: d.rong > d.cao })).anh) } catch (e) { bao(e.message) } }} />
}

/** Câu báo có số cảnh: bấm vào số là mở cảnh đó */
export function CauBao({ t, chon }) {
  if (!chon) return t
  return t.split(/(cảnh \d+(?:(?:, | đến )\d+)*)/gi).map((x, i) => i % 2 === 0 ? x
    : x.split(/(\d+)/).map((y, j) => j % 2 ? <a key={j} role="button" tabIndex={0} onClick={() => chon(+y)} onKeyDown={e => e.key === 'Enter' && chon(+y)}>{y}</a> : y))
}
export function ChuY({ d, chon }) {
  return d.chu_y?.length > 0 && <Alert type="info" showIcon className="bao" title={d.chu_y.map((t, i) => <div key={i}><CauBao t={t} chon={chon} /></div>)} />
}

/** Việc đang dừng vì lỗi, vì thiếu file, hoặc vì người dùng bấm dừng */
export function BaoDung({ d, chon, an }) {
  const { k: { da } } = useKho()
  if (d.dang_chay || !['loi', 'dung', 'cho_tai'].includes(d.trang_thai) || an) return null
  return <Alert className="bao" showIcon type={d.trang_thai === 'loi' ? 'error' : 'warning'} title={d.loi ? <CauBao t={d.loi} chon={chon} /> : 'Máy đã dừng, phần đã làm vẫn còn.'}
    action={<Button type="primary" onClick={() => da('/tiep')}>Tiếp tục</Button>} />
}

/** Cảnh máy không tự làm được: cần ảnh, clip thật của người dùng */
export const canhMo = (d, c) => !d.dang_chay || d.viec === 'tao' && (d.dang_cho || []).includes(c.so)
export const taiThat = async (da, c) => { for (const f of await chonTep(ANH + ',' + PHIM, true)) if (!await da(`/canh/${c.so}/that?ten=${ma(f.name)}`, 'PUT', f)) break }
export const taiClip = async (da, c) => { const [f] = await chonTep(PHIM); if (f) await da(`/canh/${c.so}/clip?ten=${ma(f.name)}`, 'PUT', f) }
export function CanTai({ d }) {
  const { k: { da } } = useKho(), ds = d.canh.filter(c => c.thieu), con = d.canh.length - ds.length
  if (!ds.length) return null
  return <Alert type="warning" className="bao" title={`Cần bạn tải lên ở ${ds.length} cảnh`} description={<div className="can">
    {ds.map(c => <Flex key={c.so} gap={12} align="center" justify="space-between" wrap>
      <span style={{ flex: '1 1 220px' }}><Text strong>Cảnh {c.so}: </Text>{c.cong_cu === 'tai_len' ? 'clip của bạn' : c.can_gi}</span>
      <Space><Button type="primary" icon={<TaiLen />} disabled={!canhMo(d, c)} onClick={() => (c.cong_cu === 'tai_len' ? taiClip : taiThat)(da, c)}>Tải lên</Button>
        <Button disabled={!canhMo(d, c)} title="Để máy tự vẽ" onClick={() => da(`/canh/${c.so}/can`, 'PATCH', { can: false })}>Không cần</Button></Space></Flex>)}
    {con > 0 && <Text type="secondary">Máy tự làm {con} cảnh còn lại.</Text>}</div>} />
}

/** Hỏi trước khi viết lại toàn bộ lời. giuHieu: giữ phần "Máy hiểu yêu cầu thế nào" */
export function VietLai({ mo, dong, giuHieu, noiDung }) {
  const { cd, k: { d, da } } = useKho()
  return <Modal open={mo} title="Viết lại toàn bộ lời?" okText="Viết lại toàn bộ" cancelText="Giữ lời này" onCancel={dong} onOk={() => {
    dong(); tatLoa()
    da('/ke-hoach', 'POST', { yeu_cau: noiDung ?? d.yeu_cau, giong: d.giong, giu_phong_cach: d.giu_phong_cach, giu_chuyen_dong: d.giu_chuyen_dong, ...(giuHieu && { giu_chot: true }) })
  }}>
    <Paragraph><Text strong>Sẽ mất:</Text> lời đang có, kể cả câu bạn đã sửa, và các cảnh đã làm.</Paragraph>
    <Paragraph style={{ marginBottom: 0 }}><Text strong>Vẫn giữ:</Text> video mẫu, ảnh, giọng đọc và các bản video đã có.</Paragraph>
    {cd.tu_dong && <Paragraph style={{ margin: '14px 0 0' }}>Đang bật tự động nên viết xong máy làm video luôn.</Paragraph>}</Modal>
}

/** Đổi ảnh khi đã có lời: thay ảnh, rồi chọn ảnh mới là món nào. Lời đọc không đổi. */
export function DoiAnh({ mo, dong }) {
  const { k: { d, da } } = useKho(), so = k => d.theo_anh?.[k]?.length || 0, co = d.anh_tai_len.length > 0
  const nut = (kieu, ten, ta, hien) => hien && <button type="button" disabled={!d.anh_doi || (kieu === 'khac' || kieu === 'nguoi') && !co}
    onClick={async () => { if (await da('/doi-anh', 'POST', { kieu })) dong() }}><Text strong>{ten}</Text><br /><Text type="secondary">{ta}</Text></button>
  return <Modal open={mo} title="Đổi ảnh, giữ nguyên lời" footer={null} onCancel={dong}>
    <Paragraph type="secondary">Bỏ ảnh cũ, thêm ảnh mới.</Paragraph>
    <AnhDuAn />
    <Paragraph strong style={{ margin: '20px 0 8px' }}>Ảnh mới là món nào?</Paragraph>
    <div className="chon">
      {nut('cu', 'Vẫn là sản phẩm cũ, ảnh rõ hơn', `Vẽ lại ${so('san_pham')} cảnh có sản phẩm theo ảnh mới.`, so('san_pham'))}
      {nut('khac', 'Khác màu hoặc khác kiểu dáng', `Máy tả lại sản phẩm theo ảnh mới, rồi vẽ lại ${so('san_pham')} cảnh đó.`, so('san_pham'))}
      {nut('nguoi', 'Người khác', `Máy tả lại người theo ảnh mới, rồi vẽ lại ${so('nguoi')} cảnh có người.`, so('nguoi'))}
      {nut('logo', 'Chỉ là logo', `Dựng lại ${so('logo')} cảnh chữ.`, so('logo'))}
    </div>
    <Paragraph type="secondary" style={{ margin: '16px 0 0' }}>{d.anh_doi ? 'Chọn xong máy chỉ đánh dấu, bấm làm video thì mới vẽ.' : 'Đổi ảnh trước rồi mới chọn được.'} Đổi hẳn sang món khác thì nên tạo video mới, vì lời đọc cũng phải đổi.</Paragraph>
  </Modal>
}
/** Hàng ảnh đang dùng kèm nút đổi, và lời nhắc khi đã đổi ảnh mà chưa chọn áp vào đâu */
export function HangAnh({ d, moDoi }) {
  return <Space wrap><Text strong className="muc"><IconAnh />Ảnh thật</Text>{d.anh_tai_len.slice(0, 5).map(t => <img key={t} className="anhnho" src={tep(d, 'anh/' + t)} alt={t} />)}
    {!d.anh_tai_len.length && <Text type="secondary">chưa có</Text>}<Button onClick={moDoi} icon={<Doi />}>Đổi ảnh</Button></Space>
}
export const NhacAnh = ({ d, moDoi }) => d.anh_doi && coLoi(d) && !d.dang_chay && <Alert className="bao" type="warning" showIcon
  title="Bạn đã đổi ảnh nhưng chưa chọn vẽ lại cảnh nào." action={<Button type="primary" onClick={moDoi}>Chọn cảnh vẽ lại</Button>} />

/** Ảnh, clip thật của một cảnh và kiểu dựng cảnh chữ */
const cacMuc = c => (c.dung?.muc || []).map(m => m.chu + (m.phu ? ' | ' + m.phu : '')).join('\n')
export function That({ d, c, tai = true }) {
  const { k: { da }, mauDs } = useKho(), n = c.that_ds.length, x = c.dung || {}, code = c.cong_cu === 'code', dat = t => da('/canh/' + c.so, 'PATCH', t)
  const ten = mauDs.find(m => m.id === x.mau)?.ten, chu = n ? x.mau === 'so_sanh' && n === 2 : mauDs.find(m => m.id === x.mau)?.anh.includes(0)
  return <Flex vertical gap={12}>
    {code && c.can_tai && !n && <Text type="secondary">Cần: {c.can_gi}</Text>}
    {(n > 0 || tai) && <Space wrap>
      {c.that_ds.map(a => <span key={a} className="tepthat">{laAnh(a) ? 'Ảnh' : 'Clip'} {parseInt(a)}<Button type="text" size="small" icon={<Dong />} aria-label={'Bỏ file ' + a}
        disabled={!canhMo(d, c)} onClick={() => da(`/canh/${c.so}/that?ten=${ma(a)}`, 'DELETE')} /></span>)}
      {tai && <Button icon={<TaiLen />} disabled={!canhMo(d, c)} onClick={() => taiThat(da, c)}>{n ? 'Thêm ảnh, clip' : 'Dùng ảnh, clip của tôi'}</Button>}
      {code && c.can_tai && !n && <Button disabled={!canhMo(d, c)} onClick={() => da(`/canh/${c.so}/can`, 'PATCH', { can: false })}>Không cần</Button>}</Space>}
    {n > 0 && <Checkbox checked={c.khoanh !== false} onChange={e => dat({ khoanh: e.target.checked })}>Khoanh chỗ được nhắc tới</Checkbox>}
    {code && mauDs.length > 0 && <label className="o1"><span>Kiểu dựng</span><Select aria-label="Kiểu dựng" value={x.tay ? x.mau : ''} onChange={v => dat({ dung: { mau: v } })}
      options={[{ value: '', label: 'Máy tự chọn' + (!x.tay && ten && !n ? ': ' + ten : '') }, ...(n ? [] : [{ value: 'khong', label: 'Hình máy vẽ' }]),
        ...mauDs.filter(m => m.anh.includes(n)).map(m => ({ value: m.id, label: m.ten }))]} /></label>}
    {code && chu && <label className="o1"><span>Chữ trong mẫu, mỗi dòng một mục, chữ nhỏ ghi sau dấu |</span><OChu dong giaTri={cacMuc(c)} placeholder="Để trống thì máy tự điền"
      luu={v => dat({ dung: { muc: v.split('\n').map(t => { const [a, ...b] = t.split('|'); return { chu: a.trim(), phu: b.join('|').trim() } }).filter(m => m.chu) } })} /></label>}
  </Flex>
}
export const ChuPhu = ({ c }) => {
  const { k: { da } } = useKho()
  return <label className="o1"><span>Chữ phụ, mỗi dòng một ý</span><OChu dong giaTri={(c.dong || []).join('\n')} luu={v => da('/canh/' + c.so, 'PATCH', { dong: v.split('\n') })} /></label>
}
