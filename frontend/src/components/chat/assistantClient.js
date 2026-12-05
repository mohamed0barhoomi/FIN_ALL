import { EMOTIONS } from '../avatar/avatarController'

const SESSION_KEY = 'finall.assistant.session'

/** Identifiant de conversation, gardé le temps de l'onglet. */
export function sessionId() {
  try {
    let id = sessionStorage.getItem(SESSION_KEY)
    if (!id) {
      id = globalThis.crypto?.randomUUID?.() || `s-${Date.now()}-${Math.random().toString(36).slice(2)}`
      sessionStorage.setItem(SESSION_KEY, id)
    }
    return id
  } catch {
    return 'session-sans-stockage'
  }
}

/**
 * Lit la réponse du service chatbot, quel que soit le nom du champ texte.
 * Champs reconnus : reply | answer | text | message | response | content,
 * et en option emotion (une des 10), audio_url ou audio_base64 (+ audio_mime).
 */
export function normalizeReply(payload) {
  const d = payload && typeof payload === 'object' && payload.data && typeof payload.data === 'object' ? payload.data : payload
  if (typeof d === 'string') return { text: d.trim(), emotion: null, audio: null }
  const text = ['reply', 'answer', 'text', 'message', 'response', 'content']
    .map((k) => d?.[k]).find((v) => typeof v === 'string' && v.trim())
  let audio = null
  if (typeof d?.audio_url === 'string' && d.audio_url) audio = d.audio_url
  else if (typeof d?.audio_base64 === 'string' && d.audio_base64) audio = `data:${d.audio_mime || 'audio/mpeg'};base64,${d.audio_base64}`
  return {
    text: (text || '').trim(),
    emotion: EMOTIONS.includes(d?.emotion) ? d.emotion : null,
    audio,
  }
}

/** POST /assistant/chat (proxy Vite vers le service FastAPI de Yassine, port 8001). */
export async function askAssistant({ message, lang, mode, signal }) {
  const res = await fetch('/assistant/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify({ message, lang, session_id: sessionId(), mode }),
    signal,
  })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  const type = res.headers.get('content-type') || ''
  return normalizeReply(type.includes('json') ? await res.json() : await res.text())
}
