import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { host: '127.0.0.1', port: 5173 },
  test: {
    environment: 'jsdom',
    setupFiles: './src/test/setup.ts',
    environmentOptions: { jsdom: { url: 'http://127.0.0.1/' } },
  },
  build: {
    chunkSizeWarningLimit: 750,
    rollupOptions: {
      output: { manualChunks(id) {
        if (id.includes('/recharts/') || id.includes('/d3-')) return 'charts'
        if (id.includes('/react/') || id.includes('/react-dom/')) return 'react'
        if (id.includes('/lucide-react/')) return 'icons'
      } },
    },
  },
})
