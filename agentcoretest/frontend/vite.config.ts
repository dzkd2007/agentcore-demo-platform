import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'https://<API_GATEWAY_ID>.execute-api.us-east-1.amazonaws.com/prod',
        changeOrigin: true,
        headers: {
          'x-origin-verify': 'agentcore-demo-verify-token',
        },
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
})
