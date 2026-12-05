/**
 * Voix du navigateur (Web Speech API) : reconnaissance continue avec tours de parole
 * naturels, synthèse vocale avec bouche synchronisée, lecture d'un fichier audio
 * renvoyé par le service (bouche pilotée par l'amplitude réelle, Web Audio).
 */
const LOCALES = { fr: 'fr-FR', tn: 'ar-TN' }

const Recognition = () => (typeof window !== 'undefined' ? window.SpeechRecognition || window.webkitSpeechRecognition : null)

export function speechSupport() {
  return {
    listen: Boolean(Recognition()),
    speak: typeof window !== 'undefined' && 'speechSynthesis' in window && 'SpeechSynthesisUtterance' in window,
  }
}

/** Texte lisible à voix haute : sans liens, sans balises de mise en forme. */
export function cleanForSpeech(text) {
  return (text || '')
    .split('\n').filter((line) => !/^\s*(Source\s*:|El masdar\s*:|المصدر\s*:)/.test(line)).join('\n')
    .replace(/\[(exemple fictif|fictitious example|mithel wahmi|مثال وهمي)\]/g, '')
    .replace(/https?:\/\/\S+/g, '')
    .replace(/[*_#`>|[\]]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

// Une réponse longue (liste de produits, raisons, sources) n'est pas lue en entier : 80 s de voix pour une liste,
// mesuré le 5 décembre 2026. Salima lit le début (jusqu'à ~150 caractères, en fin de phrase ou de ligne) puis
// renvoie à l'écran, où tout reste affiché.
const SPOKEN_MAX = 200
const MORE = {
  fr: 'Je vous ai mis les détails à l\'écran.',
  en: 'The details are on your screen.',
  ar: 'التفاصيل الكل قدّامك على الشاشة.',
  arabizi: 'El tafasil lkol 9oddemek 3al écran.',
}
export function spokenVersion(text, lang, script) {
  const full = cleanForSpeech(text)
  if (full.length <= SPOKEN_MAX) return text
  const lines = (text || '').split('\n').filter((l) => !/^\s*(Source\s*:|El masdar\s*:|المصدر\s*:)/.test(l) && l.trim())
  let out = ''
  for (const line of lines) {
    const next = out ? `${out}\n${line}` : line
    if (cleanForSpeech(next).length > 150 && out) break
    out = next
    if (cleanForSpeech(out).length > 150) break
  }
  let cut = cleanForSpeech(out)
  if (cut.length > 170) {
    const end = Math.max(cut.lastIndexOf('. ', 150), cut.lastIndexOf('? ', 150), cut.lastIndexOf('؟ ', 150), cut.lastIndexOf(': ', 150))
    cut = end > 50 ? cut.slice(0, end + 1) : `${cut.slice(0, 150)}…`
  }
  const key = lang === 'en' ? 'en' : lang === 'fr' ? 'fr' : script === 'arabizi' ? 'arabizi' : (lang === 'tn' || lang === 'ar') ? 'ar' : 'fr'
  return `${cut} ${MORE[key]}`
}

export function pickVoice(lang, localOnly = false) {
  if (!speechSupport().speak) return null
  // localOnly (mode sécurisé) : seulement les voix calculées sur cette machine (les voix « Google » sont distantes).
  const voices = window.speechSynthesis.getVoices().filter((v) => !localOnly || v.localService)
  const wanted = lang === 'tn' ? ['ar-tn', 'ar'] : ['fr-fr', 'fr']
  for (const w of wanted) {
    const found = voices.filter((v) => v.lang.toLowerCase().replace('_', '-').startsWith(w))
    const female = found.find((v) => /female|femme|amelie|audrey|marie|julie|denise|hoda|salma|laila|zeina/i.test(v.name))
    if (female || found[0]) return female || found[0]
  }
  return null
}

/** Charge la liste des voix (asynchrone dans Chrome). */
export function warmUpVoices() {
  if (!speechSupport().speak) return
  window.speechSynthesis.getVoices()
  window.speechSynthesis.addEventListener?.('voiceschanged', () => window.speechSynthesis.getVoices(), { once: true })
}

/**
 * Lit `text` avec la synthèse du navigateur. La bouche suit le rythme de la parole :
 * impulsion à chaque mot (événement boundary) et oscillation syllabique entre les mots.
 */
export function speak(text, lang, { mouth, onStart, onEnd, localOnly = false } = {}) {
  const spoken = cleanForSpeech(text)
  if (!speechSupport().speak || !spoken) { onEnd?.(); return { cancel() {} } }
  const synth = window.speechSynthesis
  const u = new SpeechSynthesisUtterance(spoken)
  const voice = pickVoice(lang, localOnly)
  if (localOnly && !voice) { onEnd?.(); return { cancel() {} } }
  if (voice) u.voice = voice
  u.lang = voice?.lang || LOCALES[lang] || 'fr-FR'
  u.rate = 1.02
  u.pitch = 1.1
  let speaking = false
  let done = false
  let pulse = 0
  let raf = 0
  const tick = () => {
    raf = requestAnimationFrame(tick)
    if (!mouth) return
    const t = performance.now() / 1000
    pulse = Math.max(0, pulse - 0.05)
    mouth.level = speaking ? Math.min(1, 0.18 + 0.32 * Math.abs(Math.sin(t * 15)) + 0.18 * Math.abs(Math.sin(t * 6.7)) + 0.35 * pulse) : 0
  }
  const finish = () => {
    if (done) return
    done = true
    speaking = false
    cancelAnimationFrame(raf)
    if (mouth) mouth.level = 0
    onEnd?.()
  }
  u.onstart = () => { speaking = true; onStart?.() }
  u.onboundary = () => { pulse = 1 }
  u.onend = finish
  u.onerror = finish
  synth.cancel()
  synth.speak(u)
  raf = requestAnimationFrame(tick)
  return { cancel() { synth.cancel(); finish() } }
}

/** Joue un audio renvoyé par le service ; la bouche suit l'amplitude mesurée. */
export function playAudio(src, { mouth, onStart, onEnd } = {}) {
  const audio = new Audio(src)
  let ctx = null
  let raf = 0
  let done = false
  const finish = () => {
    if (done) return
    done = true
    cancelAnimationFrame(raf)
    if (mouth) mouth.level = 0
    ctx?.close().catch(() => {})
    onEnd?.()
  }
  try {
    const AC = window.AudioContext || window.webkitAudioContext
    ctx = new AC()
    const source = ctx.createMediaElementSource(audio)
    const analyser = ctx.createAnalyser()
    analyser.fftSize = 512
    source.connect(analyser)
    analyser.connect(ctx.destination)
    const data = new Uint8Array(analyser.fftSize)
    const tick = () => {
      raf = requestAnimationFrame(tick)
      analyser.getByteTimeDomainData(data)
      let sum = 0
      for (let i = 0; i < data.length; i += 1) { const v = (data[i] - 128) / 128; sum += v * v }
      if (mouth) mouth.level = Math.min(1, Math.sqrt(sum / data.length) * 5)
    }
    raf = requestAnimationFrame(tick)
  } catch { /* sans Web Audio : la voix joue, la bouche reste au repos */ }
  audio.onplay = () => onStart?.()
  audio.onended = finish
  audio.onerror = finish
  audio.play().catch(finish)
  return { cancel() { audio.pause(); finish() } }
}

/**
 * Écoute continue. Chrome découpe la parole en phrases (fin de phrase = court silence),
 * ce qui donne les tours de parole. Redémarre seule tant qu'elle est active.
 */
export function createListener(lang, { onPartial, onFinal, onSpeechStart, onError } = {}) {
  const Rec = Recognition()
  if (!Rec) return null
  const rec = new Rec()
  rec.lang = LOCALES[lang] || 'fr-FR'
  rec.interimResults = true
  rec.continuous = true
  rec.maxAlternatives = 1
  let active = false
  rec.onresult = (e) => {
    let interim = ''
    for (let i = e.resultIndex; i < e.results.length; i += 1) {
      const r = e.results[i]
      if (r.isFinal) onFinal?.(r[0].transcript.trim())
      else interim += r[0].transcript
    }
    if (interim.trim()) onPartial?.(interim.trim())
  }
  rec.onspeechstart = () => onSpeechStart?.()
  rec.onerror = (e) => {
    if (e.error === 'no-speech' || e.error === 'aborted') return
    if (e.error === 'not-allowed' || e.error === 'service-not-allowed') active = false
    onError?.(e.error)
  }
  rec.onend = () => { if (active) { try { rec.start() } catch { /* déjà démarrée */ } } }
  return {
    start() { active = true; try { rec.start() } catch { /* déjà démarrée */ } },
    stop() { active = false; try { rec.abort() } catch { /* déjà arrêtée */ } },
    get active() { return active },
  }
}

/** Vrai si ce que le micro entend ressemble à la phrase que Salima est en train de dire (écho). */
export function isEcho(heard, speaking) {
  const words = (s) => (s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').split(/[^\p{L}\p{N}]+/u).filter((w) => w.length > 2)
  const h = words(heard)
  if (!h.length) return true
  const said = new Set(words(speaking))
  return h.filter((w) => said.has(w)).length / h.length >= 0.6
}
