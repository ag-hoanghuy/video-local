import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Đóng gói ra studio/web, commit luôn để máy khác chỉ cần kéo code về là chạy. Tên file cố định cho lịch sử git gọn.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: '../web',
    emptyOutDir: true,
    chunkSizeWarningLimit: 2000,
    rollupOptions: { output: { entryFileNames: 'assets/studio.js', assetFileNames: 'assets/[name][extname]' } },
  },
})
