import { useEffect, useMemo, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Alert, App, Button, ConfigProvider, Layout, Space, Steps, theme, Typography } from 'antd'
import { ArrowLeftOutlined, PlusOutlined, SettingOutlined } from '@ant-design/icons'
import viVN from 'antd/locale/vi_VN'
import '@fontsource/be-vietnam-pro/vietnamese-400.css'
import '@fontsource/be-vietnam-pro/latin-400.css'
import '@fontsource/be-vietnam-pro/vietnamese-600.css'
import '@fontsource/be-vietnam-pro/latin-600.css'
import './style.css'
import { coLoi, goi, Kho, tatLoa, useDuAn } from './kho'
import { Nha } from './nha'
import { B1 } from './b1'
import { B2 } from './b2'
import { B3 } from './b3'
import { Chay } from './chay'
import { CaiDat } from './caidat'

const { Title, Text } = Typography

function Dau({ nha, moCd }) {
  const { k: { d, da, buoc, datBuoc }, di } = kho.current
  const mo = [true, d && (coLoi(d) || d.dang_chay && d.viec !== 'tao'), d && (d.viec === 'tao' || d.co_video) && coLoi(d)]
  return <header className={'dau' + (nha ? ' nha' : '')}>{nha ? <Title level={1} style={{ margin: 0, fontSize: 20 }}>Video của bạn</Title>
    : <Space className="ten"><Button type="text" icon={<ArrowLeftOutlined />} onClick={() => di('')} aria-label="Về danh sách" />
      {d ? <Text strong style={{ fontSize: 16 }} className="tenda" editable={{ maxLength: 80, tooltip: 'Đổi tên', text: d.ten, onChange: ten => ten.trim() && ten !== d.ten && da('', 'PATCH', { ten }) }}><span title={d.ten}>{d.ten}</span></Text> : <Text strong style={{ fontSize: 16 }}>Video mới</Text>}</Space>}
    {!nha && <div className="buoc"><Steps size="small" responsive={false} current={d ? buoc : 0} onChange={i => { tatLoa(); datBuoc(i) }} items={['Chuẩn bị', 'Duyệt lời', 'Xem và sửa'].map((title, i) => ({ title, disabled: !mo[i] }))} /></div>}
    <Space>{nha && <Button type="primary" icon={<PlusOutlined />} onClick={() => di('moi')}>Tạo video mới</Button>}<Button type="text" icon={<SettingOutlined />} onClick={moCd} aria-label="Cài đặt">{nha ? 'Cài đặt' : ''}</Button></Space></header>
}

const kho = { current: null }
function Studio({ toi, datToi }) {
  const { notification } = App.useApp(), bao = useMemo(() => t => notification.error({ key: t, title: t, duration: 12, placement: 'top' }), [notification])
  const k = useDuAn(bao), [duong, sd] = useState(location.hash.slice(1)), [san, ss] = useState(false), [hong, sh] = useState(''), [mo, sm] = useState(false)
  const [may, datMay] = useState(null), [cd, datCd] = useState({}), [kh, datKh] = useState({}), [mauDs, datMau] = useState([]), [giong, sg] = useState(null), [loiGiong, slg] = useState(''), dangG = useRef(null)
  const di = x => { if (location.hash.slice(1) !== x) location.hash = x }
  const layGiong = () => giong ? Promise.resolve() : dangG.current ||= goi('giong').then(x => { sg(x); slg('') }, e => slg(e.message)).finally(() => { dangG.current = null })
  const nap = () => Promise.all([goi('may'), goi('cai-dat'), goi('khung'), goi('mau')]).then(([a, b, c, m]) => { datMay(a); datCd(b); datKh(c); datMau(m); sh(''); ss(true) }, e => sh(e.message))
  useEffect(() => { nap(); const doi = () => sd(location.hash.slice(1)); addEventListener('hashchange', doi); return () => removeEventListener('hashchange', doi) }, []) // eslint-disable-line
  useEffect(() => { // #: danh sách, #moi: video mới, #<mã>: mở dự án
    tatLoa(); scrollTo(0, 0)
    if (!duong || duong === 'moi') { k.mo(null); return }
    if (k.d?.ma === duong) return
    k.mo(null)
    let thoi = false
    goi('du-an/' + duong).then(x => { if (!thoi) k.mo(x) }, e => { if (!thoi) { bao(e.message); di('') } })
    return () => { thoi = true }
  }, [duong]) // eslint-disable-line
  const d = k.d, nha = !duong, chay = d?.dang_chay, viecChay = d?.viec === 'tao' ? 2 : 1
  useEffect(() => { document.title = d ? `${d.ten} | AI Video Studio` : 'AI Video Studio' }, [d?.ten])
  useEffect(() => { scrollTo(0, 0) }, [k.buoc, chay])
  kho.current = { k, bao, di, may, cd, datCd, kh, datKh, mauDs, giong, layGiong, loiGiong }
  const noiDung = !san ? hong && <Alert type="error" showIcon title={hong} action={<Button onClick={nap}>Thử lại</Button>} /> : nha ? <Nha /> : duong !== 'moi' && !d ? null
    : !d || k.buoc === 0 ? <B1 /> : chay && k.buoc === viecChay ? <Chay /> : k.buoc === 1 && coLoi(d) ? <B2 /> : k.buoc === 2 && coLoi(d) ? <B3 /> : <B1 />
  return <Kho.Provider value={kho.current}><Layout style={{ minHeight: '100vh' }}><Dau nha={nha} moCd={() => sm(true)} />
    <main className="than" style={d?.rong ? { '--tl': `${d.rong}/${d.cao}`, '--cot': d.rong > d.cao ? '440px' : '300px' } : undefined} key={`${duong}/${k.buoc}/${chay}`}>
      <ConfigProvider componentDisabled={!!chay && k.buoc !== viecChay && k.buoc !== 0}>{noiDung}</ConfigProvider></main></Layout>
    {san && <CaiDat mo={mo} dong={() => sm(false)} toi={toi} datToi={datToi} />}</Kho.Provider>
}

function Goc() {
  const [toi, st] = useState(() => (localStorage.getItem('toi') ?? String(matchMedia('(prefers-color-scheme:dark)').matches)) === 'true')
  useEffect(() => { document.documentElement.style.colorScheme = toi ? 'dark' : 'light' }, [toi])
  const nenO = { colorBgContainer: toi ? '#121817' : '#f7faf9' } // ô nhập khác màu với card chứa nó
  const mau = toi ? '#2f9c8a' : '#0d7667'
  return <ConfigProvider locale={viVN} theme={{ algorithm: toi ? theme.darkAlgorithm : theme.defaultAlgorithm,
    token: { colorPrimary: mau, colorInfo: mau, fontFamily: "'Be Vietnam Pro',system-ui,sans-serif", fontSize: 15, borderRadius: 8, fontSizeHeading2: 24, colorBgLayout: toi ? '#0d1211' : '#e6edeb',
      ...(toi ? { colorBgContainer: '#1a2220', colorBorderSecondary: '#2d3735', colorBorder: '#3c4845' } : { colorTextSecondary: '#55625f', colorTextDescription: '#55625f', colorPrimaryBg: '#e1f2ee', controlItemBgActive: '#e1f2ee', controlItemBgActiveHover: '#d3ebe5', colorInfoBg: '#e9f5f2', colorInfoBorder: '#bfe0d8', colorWarningText: '#96560a', colorErrorText: '#b3261e', colorBorderSecondary: '#d3dedb', colorBorder: '#c6d2cf', colorWarning: '#d48806', colorError: '#cf3a31' }) },
    components: { Typography: { titleMarginTop: 0 }, Form: { labelFontSize: 15 }, Input: nenO, Select: { ...nenO, selectorBg: nenO.colorBgContainer } } }}><App><Studio toi={toi} datToi={v => { localStorage.setItem('toi', v); st(v) }} /></App></ConfigProvider>
}
// thả file trượt ra ngoài ô thì trình duyệt không mở file đó thay trang
for (const t of ['dragover', 'drop']) addEventListener(t, e => e.preventDefault())
createRoot(document.getElementById('root')).render(<Goc />)
