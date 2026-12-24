import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  base: './',
  build: { rollupOptions: { output: { manualChunks: { motion: ['framer-motion'], react: ['react', 'react-dom/client'] } } } },
  plugins: [react(), tailwindcss()],
  server: { host: 'localhost', port: 5173, strictPort: true },
})
