import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    strictPort: true,
    // The browser only talks to Vite, so the backend needs no CORS setup.
    proxy: { '/api': 'http://127.0.0.1:8000' },
  },
  test: { environment: 'jsdom' },
})
