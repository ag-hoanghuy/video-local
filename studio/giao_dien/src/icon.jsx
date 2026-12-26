// Mọi icon lấy từ Lucide (lucide.dev), mỗi việc một icon. Icon sẵn trong Ant Design cũng đổi theo, xem vite.config.js.
import { ArrowLeft, Check, ChevronDown, ChevronLeft, ChevronRight, ChevronUp, CircleAlert, CircleCheck, CirclePlay, CircleX, Clock, Copy, CornerDownLeft, Download, EllipsisVertical, FolderOpen, History, Image, Info, Music, Pause, Pencil, Plus, RefreshCw, ArrowLeftRight, Scissors, Search, Settings, Sparkles, Trash2, Undo2, Upload, Volume2, X } from 'lucide-react'

/** Bọc như icon của Ant Design để nút, hộp báo, ô chọn canh vị trí và đổi màu như cũ */
const boc = Hinh => ({ className = '', spin, rotate, twoToneColor, rtlFlip, ref, ...con }) => // eslint-disable-line
  <span role="img" aria-hidden={!con['aria-label'] || undefined} {...con} ref={ref} className={'anticon ' + className}><Hinh size="1em" strokeWidth={2} aria-hidden /></span>

export const Nghe = boc(Volume2), Dung = boc(Pause), Phat = boc(CirclePlay), NhacNen = boc(Music)
export const Sua = boc(Pencil), VietKhac = boc(Sparkles), LamLai = boc(RefreshCw), RutGon = boc(Scissors), LayLai = boc(Undo2), Tim = boc(Search)
export const Doi = boc(ArrowLeftRight), TaiLen = boc(Upload), TaiVe = boc(Download), Them = boc(Plus), Xoa = boc(Trash2), Chep = boc(Copy), IconAnh = boc(Image)
export const Dong = boc(X), VeTruoc = boc(ArrowLeft), CaiDatIcon = boc(Settings), Khac = boc(EllipsisVertical), BanCu = boc(History), ThuMuc = boc(FolderOpen)
export const Xong = boc(CircleCheck), Cho = boc(Clock)
/** Tên icon Ant Design dùng bên trong -> icon Lucide */
export const TRONG = {
  CloseOutlined: Dong, CheckOutlined: boc(Check), SearchOutlined: Tim, EditOutlined: Sua, EnterOutlined: boc(CornerDownLeft), CopyOutlined: Chep, DeleteOutlined: Xoa, PlusOutlined: Them,
  DownOutlined: boc(ChevronDown), UpOutlined: boc(ChevronUp), LeftOutlined: boc(ChevronLeft), RightOutlined: boc(ChevronRight),
  CheckCircleFilled: Xong, CloseCircleFilled: boc(CircleX), ExclamationCircleFilled: boc(CircleAlert), InfoCircleFilled: boc(Info),
}
