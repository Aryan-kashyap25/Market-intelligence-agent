import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vitejs.dev/config/
export default defineConfig({
  envDir: fileURLToPath(new URL('../', import.meta.url)),
  server: {
    port: 5173
  },
  plugins: [
    react(),
    tailwindcss(),
  ],
})
