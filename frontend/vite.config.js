import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// The Python server hands out the built files under /gui, so nobody needs Node to run the demo.
export default defineConfig({
  base: '/gui/',
  plugins: [react()],
  build: { outDir: '../engine/gui', emptyOutDir: true },
  server: { proxy: { '/demo': 'http://127.0.0.1:8790' } },
})
