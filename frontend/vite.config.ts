import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const API_URL = process.env.API_URL ?? 'http://localhost:8000'
const POLLING_INTERVAL_MS = 300
const WATCH = process.env.VITE_USE_POLLING === 'true'
  ? { usePolling: true, interval: POLLING_INTERVAL_MS }
  : undefined

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': API_URL,
    },
    watch: WATCH,
  },
  build: {
    chunkSizeWarningLimit: 800,
  },
})
