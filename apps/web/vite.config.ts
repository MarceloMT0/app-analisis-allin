import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '127.0.0.1',
    port: 5174,
    strictPort: true,
    proxy: {
      '/auth': 'http://127.0.0.1:8002',
      '/system': 'http://127.0.0.1:8002',
      '/preventivos': 'http://127.0.0.1:8002',
      '/ficha': 'http://127.0.0.1:8002',
      '/analisis': 'http://127.0.0.1:8002',
      '/proyeccion': 'http://127.0.0.1:8002',
      '/health': 'http://127.0.0.1:8002',
    },
  },
});
