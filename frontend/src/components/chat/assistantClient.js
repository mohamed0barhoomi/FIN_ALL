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
 * Lit la réponse du service de l'assistant (contrat de Hadded : ChatResponse).
 * Texte : reply_text (ou reply | answer | text | message | response | content).
 * En plus : choices (boutons de réponse), products (tels que la plateforme les a renvoyés),
 * data_source / data_snapshot_at (« cache » = copie locale), lang, script, provider, et en option emotion et audio.
 */
export function normalizeReply(payload) {
  const d = payload && typeof payload === 'object' && payload.data && typeof payload.data === 'object' ? payload.data : payload
  if (typeof d === 'string') return { text: d.trim(), emotion: null, audio: null, choices: [], products: [] }
  const text = ['reply_text', 'reply', 'answer', 'text', 'message', 'response', 'content']
    .map((k) => d?.[k]).find((v) => typeof v === 'string' && v.trim())
  let audio = null
  if (typeof d?.audio_url === 'string' && d.audio_url) audio = d.audio_url
  else if (typeof d?.audio_base64 === 'string' && d.audio_base64) audio = `data:${d.audio_mime || 'audio/mpeg'};base64,${d.audio_base64}`
  return {
    text: (text || '').trim(),
    emotion: EMOTIONS.includes(d?.emotion) ? d.emotion : null,
    audio,
    choices: Array.isArray(d?.choices) ? d.choices.filter((c) => typeof c === 'string' && c.trim()).slice(0, 8) : [],
    products: Array.isArray(d?.products) ? d.products.filter((p) => p && typeof p === 'object') : [],
    dataSource: d?.data_source || null,
    snapshotAt: d?.data_snapshot_at || null,
    lang: d?.lang || null,
    script: d?.script || null,
    provider: d?.provider || null,
  }
}

/**
 * POST /assistant/chat (proxy Vite vers le service FastAPI de Hadded, port 8765).
 * lang : « auto » par défaut (le service reconnaît la derja, l'arabizi, le français et l'anglais).
 */
export async function askAssistant({ message, lang = 'auto', mode = 'text', secure = false, stt = null, signal }) {
  const res = await fetch('/assistant/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify({ message: message.slice(0, 2000), lang, session_id: sessionId(), mode, secure, stt }),
    signal,
  })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  const type = res.headers.get('content-type') || ''
  return normalizeReply(type.includes('json') ? await res.json() : await res.text())
}

/** État du service : mode sécurisé, modèle utilisé (GET /health du service de l'assistant). */
export async function assistantHealth() {
  try {
    const res = await fetch('/assistant-health', { signal: AbortSignal.timeout(5000) })
    return res.ok ? await res.json() : null
  } catch {
    return null
  }
}
