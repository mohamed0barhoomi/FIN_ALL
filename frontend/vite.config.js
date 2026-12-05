import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

// En développement, le frontend appelle /api et /media sur sa propre adresse :
// Vite les transmet au backend Django. Pas de souci de CORS, et le navigateur
// ne voit qu'une seule adresse (http://localhost:5173).
// Le chatbot (service FastAPI de Yassine) est joint de la meme facon : /assistant -> :8001.
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const backend = env.VITE_BACKEND_URL || 'http://localhost:8000'
  const chatbot = env.VITE_CHATBOT_URL || 'http://localhost:8001'
  return {
    plugins: [react(), tailwindcss()],
    server: {
      port: 5173,
      proxy: {
        '/api': { target: backend, changeOrigin: true },
        '/media': { target: backend, changeOrigin: true },
        '/assistant': { target: chatbot, changeOrigin: true },
      },
    },
  }
})
