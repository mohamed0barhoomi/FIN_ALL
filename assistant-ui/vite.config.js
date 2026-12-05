import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Dev server on 5174 (the platform site uses 5173); the FastAPI backend runs on 8765 in the integrated repo.
const API = 'http://127.0.0.1:8765';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    proxy: {
      '/assistant': API,
      '/api': API,
      '/health': API,
      '/catalogue': API,
    },
  },
});
