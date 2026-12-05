import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// Dev server on 5173; the FastAPI backend runs on 8000 (uvicorn assistant.api:app --port 8000).
const API = 'http://127.0.0.1:8000';

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/assistant': API,
      '/api': API,
      '/health': API,
      '/catalogue': API,
    },
  },
});
