/**
 * Voix par le service de l'assistant (Hadded), comme son interface de test (useVoice.js) :
 * - écoute : micro enregistré (MediaRecorder) jusqu'au silence, puis POST /api/voice/stt
 *   (Groq Whisper, ou faster-whisper local en mode sécurisé ; l'arabe est forcé pour la derja) ;
 * - parole : POST /api/voice/tts (voix neuronales edge-tts). Refusée en mode sécurisé (403),
 *   car le texte partirait chez Microsoft : le navigateur parle alors avec ses voix locales.
 */
export const SILENCE_MS = 1800 // conversation vocale : fin de phrase après ce silence
export const DICTATION_SILENCE_MS = 3000 // dictée (bouton micro) : envoi après 3 s de silence ; parler relance le compte
const START_GRACE_MS = 8000 // avant le premier mot
const MAX_RECORD_MS = 30000
const SPEECH_LEVEL = 0.02 // niveau micro (RMS) compté comme parole

export const canRecord = () => typeof window !== 'undefined' && typeof MediaRecorder !== 'undefined' && Boolean(navigator.mediaDevices?.getUserMedia)

const rms = (analyser, buf) => {
  analyser.getFloatTimeDomainData(buf)
  let sum = 0
  for (let i = 0; i < buf.length; i += 1) sum += buf[i] * buf[i]
  return Math.sqrt(sum / buf.length)
}

/**
 * Enregistre une phrase. Se termine après `silenceMs` de silence une fois que la personne a parlé (chaque son
 * relance le compte), ou après START_GRACE_MS sans parole (renvoie null), ou au bout de 30 s.
 * `onTick({ spoke, silentMs, level, elapsedMs })` toutes les 100 ms (indicateurs).
 * `handle.abort()` annule (renvoie null) ; `handle.finish()` envoie tout de suite. Renvoie { blob, ms } ou null.
 */
export function recordUtterance({ onSpeech, onLevel, onTick, silenceMs = SILENCE_MS } = {}) {
  let abort = () => {}
  let finish = () => {}
  const promise = (async () => {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
    const AC = window.AudioContext || window.webkitAudioContext
    const ctx = new AC()
    const analyser = ctx.createAnalyser()
    analyser.fftSize = 2048
    ctx.createMediaStreamSource(stream).connect(analyser)
    const buf = new Float32Array(analyser.fftSize)
    const chunks = []
    const rec = new MediaRecorder(stream)
    const started = Date.now()
    let spoke = false
    let lastSound = started
    let aborted = false
    rec.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data) }
    const done = new Promise((resolve) => { rec.onstop = resolve })
    const stop = () => { if (rec.state === 'recording') rec.stop() }
    const timer = setInterval(() => {
      const level = rms(analyser, buf)
      onLevel?.(level)
      const now = Date.now()
      if (level > SPEECH_LEVEL) {
        if (!spoke) onSpeech?.()
        spoke = true
        lastSound = now
      }
      onTick?.({ spoke, silentMs: spoke ? now - lastSound : 0, level, elapsedMs: now - started })
      if ((spoke ? now - lastSound >= silenceMs : now - started >= START_GRACE_MS) || now - started >= MAX_RECORD_MS) stop()
    }, 100)
    abort = () => { aborted = true; stop() }
    finish = () => { spoke = spoke || chunks.length > 0 || Date.now() - started > 300; stop() }
    rec.start(250) // morceaux de 250 ms : rien n'est perdu si l'arrêt tombe en plein mot
    await done
    clearInterval(timer)
    stream.getTracks().forEach((tr) => tr.stop())
    ctx.close().catch(() => {})
    if (aborted || !spoke || !chunks.length) return null
    return { blob: new Blob(chunks, { type: rec.mimeType || 'audio/webm' }), ms: Date.now() - started }
  })()
  return { promise, abort: () => abort(), finish: () => finish() }
}

/** Langue imposée à la reconnaissance : arabe pour la derja, détection automatique sinon (règle de Hadded). */
export const sttLang = (uiLang) => (uiLang === 'tn' || uiLang === 'ar' ? uiLang : 'auto')

export async function transcribe(blob, uiLang, secure) {
  const form = new FormData()
  form.append('audio', blob, 'question.webm')
  form.append('lang', sttLang(uiLang))
  form.append('secure', secure ? 'true' : 'false')
  const res = await fetch('/api/voice/stt', { method: 'POST', body: form, signal: AbortSignal.timeout(40000) })
  const data = await res.json().catch(() => ({}))
  if (!res.ok || !data.ok) throw Object.assign(new Error(data.error_code || `HTTP ${res.status}`), { status: res.status, code: data.error_code })
  return data
}

/** Audio MP3 de la réponse. Lève une erreur { status, code } : 403 TTS_REFUSED_SECURE_MODE, 502, réseau. */
export async function synthesize({ text, lang, script, secure }) {
  let res
  try {
    res = await fetch('/api/voice/tts', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: text.slice(0, 4000), lang: ['tn', 'ar', 'fr', 'en'].includes(lang) ? lang : 'fr', script: script || null, secure: Boolean(secure) }),
      signal: AbortSignal.timeout(20000),
    })
  } catch {
    throw Object.assign(new Error('network'), { status: 0, code: 'network' })
  }
  if (!res.ok) {
    const data = await res.json().catch(() => ({}))
    throw Object.assign(new Error(data.error_code || `HTTP ${res.status}`), { status: res.status, code: data.error_code })
  }
  if (!(res.headers.get('content-type') || '').includes('audio')) throw Object.assign(new Error('not audio'), { status: 502, code: 'not_audio' })
  return URL.createObjectURL(await res.blob())
}

/**
 * Pendant que Salima parle : écoute le micro et appelle onBargeIn si l'utilisateur parle
 * (niveau élevé pendant 350 ms ; l'annulation d'écho du navigateur retire la voix de Salima).
 */
export function watchBargeIn(onBargeIn) {
  let stop = () => {}
  ;(async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } })
      const AC = window.AudioContext || window.webkitAudioContext
      const ctx = new AC()
      const analyser = ctx.createAnalyser()
      analyser.fftSize = 2048
      ctx.createMediaStreamSource(stream).connect(analyser)
      const buf = new Float32Array(analyser.fftSize)
      let loud = 0
      const timer = setInterval(() => {
        loud = rms(analyser, buf) > 0.06 ? loud + 100 : 0
        if (loud >= 350) { stop(); onBargeIn() }
      }, 100)
      stop = () => { clearInterval(timer); stream.getTracks().forEach((tr) => tr.stop()); ctx.close().catch(() => {}) }
    } catch { /* micro indisponible : pas d'interruption à la voix */ }
  })()
  return () => stop()
}
