import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

// Dev: `npm run dev` on :5173, API calls proxied to the Python server on :8000.
// Build: `npm run build` -> dist/, which the Python server serves at http://127.0.0.1:8000
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { proxy: { '/api': 'http://127.0.0.1:8000' } },
  build: { chunkSizeWarningLimit: 1500 },
})
