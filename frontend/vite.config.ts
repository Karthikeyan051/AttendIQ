import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/ws': {
        target: 'ws://localhost:8000',
        ws: true,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    rollupOptions: {
      output: {
        manualChunks(id: string) {
          if (id.includes('three') || id.includes('@react-three'))
            return 'three'
          if (id.includes('framer-motion'))
            return 'motion'
          if (id.includes('recharts') || id.includes('d3-'))
            return 'charts'
          if (id.includes('react-router'))
            return 'router'
          if (id.includes('@tanstack'))
            return 'query'
          if (id.includes('zustand'))
            return 'store'
        },
      },
    },
  },
})
