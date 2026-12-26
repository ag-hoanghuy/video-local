import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

import { readFileSync } from 'node:fs'

// Icon nằm sẵn trong Ant Design (mũi tên ô chọn, dấu đóng, hộp báo...) lấy từ src/icon.jsx cho cùng một bộ
const TRONG = readFileSync(new URL('./src/icon.jsx', import.meta.url), 'utf8').split('TRONG = {')[1].match(/\w+(?:Outlined|Filled)(?=:)/g)
const iconTrong = {
  name: 'icon-trong', enforce: 'pre',
  resolveId: id => { const t = id.match(/@ant-design\/icons\/es\/icons\/(\w+)(?:\.js)?$/)?.[1]; return TRONG.includes(t) ? '\0icon-' + t : null },
  load: id => id.startsWith('\0icon-') ? `import { TRONG } from '/src/icon.jsx'; export default TRONG.${id.slice(6)}` : null,
}

// Đóng gói ra studio/web, commit luôn để máy khác chỉ cần kéo code về là chạy. Tên file cố định cho lịch sử git gọn.
export default defineConfig({
  plugins: [react(), iconTrong],
  build: {
    outDir: '../web',
    emptyOutDir: true,
    chunkSizeWarningLimit: 2000,
    rollupOptions: { output: { entryFileNames: 'assets/studio.js', assetFileNames: 'assets/[name][extname]' } },
  },
})
