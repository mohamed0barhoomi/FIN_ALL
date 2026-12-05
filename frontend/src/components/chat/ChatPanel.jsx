import { AudioLines, Lock, MapPin, Mic, MicOff, SendHorizontal, Square, Volume2, VolumeX, X } from 'lucide-react'
import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Link } from 'react-router-dom'
import { useI18n } from '../../i18n'
import { governorateOfConversation } from '../../lib/governorates'
import KashyBadge from '../KashyBadge'
import Modal from '../Modal'
import { SkeletonList } from '../ui'
import RobotAvatar from '../avatar/RobotAvatar'
import { createAvatarController } from '../avatar/avatarController'
import { askAssistant, assistantHealth } from './assistantClient'
import { emotionFromText } from './emotion'
import { createListener, isEcho, playAudio, speak, speechSupport, spokenVersion, warmUpVoices } from './speech'
import { DICTATION_SILENCE_MS, canRecord, recordUtterance, synthesize, transcribe, watchBargeIn } from './voiceServer'

// La carte (Leaflet) n'est chargée qu'au premier clic sur « Voir les agences sur la carte ».
const AgencyFinder = lazy(() => import('../AgencyFinder'))

const READ_KEY = 'finall.assistant.read'
let nextId = 1

/** Texte d'un message avec liens cliquables (sans HTML injecté). */
function MessageText({ text }) {
  const parts = text.split(/(https?:\/\/[^\s)]+)/g)
  return parts.map((part, i) => (/^https?:\/\//.test(part)
    ? <a key={i} href={part} target="_blank" rel="noreferrer" className="break-all font-medium text-indigo-700 underline">{part}</a>
    : <span key={i}>{part}</span>))
}

/** Carte d'un produit renvoyé par la plateforme (jamais construit à partir du texte). */
function ProductMini({ p, onMap }) {
  const { t } = useI18n()
  const id = p.product_id || p.id
  if (!id) return null
  const company = p.company_id || p.company?.id
  return (
    <div className="rounded-xl border border-line bg-white text-sm hover:border-indigo-600/60">
      <Link to={`/produits/${encodeURIComponent(id)}`} className="block px-3 pt-2 pb-1.5">
        <span className="block font-semibold leading-snug text-ink" dir="auto">{p.name}</span>
        <span className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-muted">
          <bdi>{p.company_name || p.company?.name}</bdi>
          {p.category_label && <span>{t(p.category_label)}</span>}
          {p.is_microinsurance && <span className="rounded bg-saffron-50 px-1.5 py-0.5 font-semibold text-saffron-600">{t('Micro-assurance')}</span>}
          {p.kashy_compatible && <KashyBadge className="!h-6 !px-1.5 !text-[11px]" />}
        </span>
      </Link>
      {company && (
        <button type="button" onClick={() => onMap({ id: company, name: p.company_name || p.company?.name || company })}
          className="flex w-full items-center gap-1.5 border-t border-line px-3 py-1.5 text-xs font-semibold text-indigo-700 hover:bg-indigo-50">
          <MapPin className="h-3.5 w-3.5" aria-hidden />{t('Voir les agences sur la carte')}
        </button>
      )}
    </div>
  )
}

/**
 * Conversation avec Salima, branchée sur l'assistant de Hadded (POST /assistant/chat) :
 * texte, boutons de réponse, produits de la plateforme, voix (Whisper côté serveur, voix neuronale),
 * conversation vocale continue avec interruption, mode sécurisé respecté.
 */
export default function ChatPanel() {
  const { t, lang } = useI18n()
  const controller = useMemo(() => createAvatarController(), [])
  const support = useMemo(() => ({ ...speechSupport(), record: canRecord() }), [])
  const [messages, setMessages] = useState(() => [{ id: nextId++, role: 'assistant', text: t('Salem ! Je suis Salima, votre assistante. Posez-moi une question sur une assurance, à l\'écrit ou à voix haute.') }])
  const [mapCompany, setMapCompany] = useState(null)
  // Dictée (bouton micro) : null, ou { stage: waiting | speaking | silence | transcribing | sending, left, level }
  const [dictation, setDictation] = useState(null)
  const dictRef = useRef(null)
  const [input, setInput] = useState('')
  const [phase, setPhase] = useState('idle') // idle | thinking | speaking | listening | transcribing
  const [voiceMode, setVoiceMode] = useState(false)
  const [partial, setPartial] = useState('')
  const [notice, setNotice] = useState('')
  const [secure, setSecure] = useState(false)
  const [readAloud, setReadAloud] = useState(() => { try { return localStorage.getItem(READ_KEY) === '1' } catch { return false } })

  const listRef = useRef(null)
  const v = useRef({ mode: false, busy: false, speech: null, speakingText: '', recording: null, listener: null, stopBarge: null, secure: false })
  const abortRef = useRef(null)
  const emotionTimer = useRef(null)
  const show = useCallback((state, emotion) => controller.set(emotion ? { state, emotion } : { state }), [controller])

  useEffect(() => {
    warmUpVoices()
    show('greeting', 'happy')
    controller.emit('wave')
    const timer = setTimeout(() => show('idle', 'neutral'), 2200)
    assistantHealth().then((h) => { if (h) { v.current.secure = Boolean(h.secure_mode); setSecure(Boolean(h.secure_mode)) } })
    return () => clearTimeout(timer)
  }, [controller, show])

  useEffect(() => { listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' }) }, [messages, partial, phase])

  const addNote = useCallback((id, note) => setMessages((m) => m.map((x) => (x.id === id ? { ...x, note } : x))), [])

  const stopSpeaking = useCallback(() => {
    v.current.stopBarge?.()
    v.current.stopBarge = null
    v.current.speech?.cancel()
    v.current.speech = null
    v.current.speakingText = ''
  }, [])

  const listenRef = useRef(() => {})

  const afterTurn = useCallback(() => {
    clearTimeout(emotionTimer.current)
    emotionTimer.current = setTimeout(() => { if (!v.current.busy) controller.set({ emotion: 'neutral' }) }, 6000)
    if (v.current.mode) listenRef.current()
    else { setPhase('idle'); show('idle') }
  }, [controller, show])

  /** Lit la réponse : voix neuronale du service, sinon voix du navigateur (locale seulement en mode sécurisé). */
  const say = useCallback(async (msgId, reply) => {
    const handlers = {
      mouth: controller.mouth,
      onStart: () => {
        setPhase('speaking')
        show('speaking')
        if (v.current.mode && support.record) v.current.stopBarge = watchBargeIn(() => { stopSpeaking(); listenRef.current() })
      },
      onEnd: () => { v.current.stopBarge?.(); v.current.stopBarge = null; v.current.speech = null; v.current.speakingText = ''; afterTurn() },
    }
    const spoken = spokenVersion(reply.text, reply.lang || (lang === 'tn' ? 'tn' : 'fr'), reply.script)
    v.current.speakingText = spoken
    if (reply.audio) { v.current.speech = playAudio(reply.audio, handlers); return }
    const replyLang = reply.lang || (lang === 'tn' ? 'tn' : 'fr')
    const browserLang = replyLang === 'tn' || replyLang === 'ar' ? 'tn' : 'fr'
    const speakInBrowser = (note) => {
      const localOnly = v.current.secure
      const canSpeak = support.speak && (!localOnly || speechSupport().speak)
      if (note) addNote(msgId, note)
      if (!canSpeak) { afterTurn(); return }
      v.current.speech = speak(spoken, browserLang, { ...handlers, localOnly })
    }
    if (v.current.secure) {
      speakInBrowser(t('Voix du serveur coupée en mode sécurisé : le texte devrait sortir de la machine. La réponse a été produite localement.'))
      return
    }
    try {
      const url = await synthesize({ text: spoken, lang: replyLang, script: reply.script, secure: false })
      v.current.speech = playAudio(url, { ...handlers, onEnd: () => { URL.revokeObjectURL(url); handlers.onEnd() } })
    } catch (e) {
      if (e.code === 'TTS_REFUSED_SECURE_MODE') {
        v.current.secure = true
        setSecure(true)
        speakInBrowser(t('Voix du serveur coupée en mode sécurisé : le texte devrait sortir de la machine. La réponse a été produite localement.'))
      } else {
        speakInBrowser(support.speak ? null : t('Voix indisponible hors ligne. La réponse a été produite localement.'))
      }
    }
  }, [addNote, afterTurn, controller.mouth, lang, show, stopSpeaking, support.record, support.speak, t])

  const send = useCallback(async (raw, { mode = 'text', stt = null } = {}) => {
    const text = raw.trim()
    if (!text || v.current.busy) return
    stopSpeaking()
    v.current.busy = true
    setMessages((m) => [...m, { id: nextId++, role: 'user', text, voice: mode === 'voice' }])
    setInput('')
    setPartial('')
    setNotice('')
    setPhase('thinking')
    show('thinking')
    abortRef.current?.abort()
    const ctrl = new AbortController()
    abortRef.current = ctrl
    const timeout = setTimeout(() => ctrl.abort(), 60000) // au-dessus du délai du modèle local (45 s)
    let reply
    try {
      reply = await askAssistant({ message: text, lang: 'auto', mode, secure: v.current.secure, stt, signal: ctrl.signal })
      if (!reply.text) throw new Error('empty')
    } catch {
      if (ctrl.signal.aborted && abortRef.current !== ctrl) { v.current.busy = false; return }
      reply = { text: t("Je n'arrive pas à joindre l'assistant pour le moment. Réessayez dans un instant, ou utilisez la page « Trouver mon assurance »."), emotion: 'sad', audio: null, choices: [], products: [], error: true }
    } finally {
      clearTimeout(timeout)
      v.current.busy = false
    }
    const emotion = reply.emotion || emotionFromText(reply.text, text)
    const id = nextId++
    setMessages((m) => [...m, { id, role: 'assistant', text: reply.text, error: reply.error, choices: reply.choices, products: reply.products, dataSource: reply.dataSource, snapshotAt: reply.snapshotAt }])
    controller.set({ emotion: reply.products?.length && emotion === 'neutral' ? 'happy' : emotion })
    if (emotion === 'happy' || emotion === 'excited' || reply.products?.length) controller.emit('nod')
    if (emotion === 'confused') controller.emit('shake')
    if ((v.current.mode || readAloud) && !reply.error) say(id, reply)
    else afterTurn()
  }, [afterTurn, controller, readAloud, say, show, stopSpeaking, t])

  // Écoute d'une phrase : enregistrement + Whisper côté serveur ; reconnaissance du navigateur en dernier recours.
  const listenOnce = useCallback(async () => {
    if (!v.current.mode || v.current.busy) return
    setPhase('listening')
    show('listening')
    if (support.record) {
      const handle = recordUtterance({ onSpeech: () => show('listening') })
      v.current.recording = handle
      let result = null
      try {
        result = await handle.promise
      } catch {
        setNotice(t('Autorisez le micro dans votre navigateur pour parler avec Salima.'))
        stopVoiceRef.current()
        show('idle', 'sad')
        return
      }
      v.current.recording = null
      if (!v.current.mode) return
      if (!result) { listenRef.current(); return } // personne n'a parlé : on réécoute
      setPhase('transcribing')
      show('thinking')
      try {
        const r = await transcribe(result.blob, lang, v.current.secure)
        if (!v.current.mode) return
        if (r.text) {
          send(r.text, { mode: 'voice', stt: { path: r.stt_path === 'groq_whisper' ? 'groq_whisper' : 'faster_whisper', lang_sent: r.language_forced || null, raw: (r.raw_text || '').slice(0, 2000), ms: r.latency_ms ?? null } })
        } else listenRef.current()
      } catch (e) {
        setNotice(e.code === 'STT_BUSY' ? t('La reconnaissance vocale est occupée, réessayez.') : t('Je n\'ai pas pu transcrire votre voix. Réessayez ou écrivez votre question.'))
        listenRef.current()
      }
      return
    }
    // Sans enregistreur (vieux navigateur) et hors mode sécurisé : reconnaissance du navigateur.
    if (v.current.secure || !support.listen) { setNotice(t('La voix n\'est pas disponible dans ce navigateur. Essayez Chrome ou Edge.')); stopVoiceRef.current(); return }
    if (v.current.listener) return // l'écoute continue du navigateur reste ouverte d'un tour à l'autre
    const listener = createListener(lang, {
      onPartial: (heard) => {
        if (v.current.speech && !isEcho(heard, v.current.speakingText)) { stopSpeaking(); setPhase('listening'); show('listening') }
        if (!v.current.speech) setPartial(heard)
      },
      onFinal: (heard) => {
        if (!heard || v.current.busy) return
        if (v.current.speech) { if (isEcho(heard, v.current.speakingText)) return; stopSpeaking() }
        send(heard, { mode: 'voice', stt: { path: 'browser', lang_sent: lang === 'tn' ? 'ar-TN' : 'fr-FR', raw: heard, ms: null } })
      },
      onError: (code) => { if (code === 'not-allowed' || code === 'service-not-allowed') { setNotice(t('Autorisez le micro dans votre navigateur pour parler avec Salima.')); stopVoiceRef.current() } },
    })
    v.current.listener = listener
    listener?.start()
  }, [lang, send, show, stopSpeaking, support.listen, support.record, t])
  useEffect(() => { listenRef.current = listenOnce }, [listenOnce])

  // Dictée : un enregistrement, envoyé tout seul après 3 s de silence (parler relance le compte), puis transcrit et
  // envoyé comme un message écrit. La réponse n'est lue à voix haute que si « lire les réponses » est activé.
  const startDictation = useCallback(async () => {
    if (v.current.busy || v.current.mode || dictRef.current) return
    stopSpeaking()
    setNotice('')
    const state = { cancelled: false }
    const handle = recordUtterance({
      silenceMs: DICTATION_SILENCE_MS,
      onSpeech: () => show('listening'),
      onTick: ({ spoke, silentMs, level }) => setDictation({
        stage: !spoke ? 'waiting' : silentMs >= 300 ? 'silence' : 'speaking',
        left: spoke ? Math.max(0, DICTATION_SILENCE_MS - silentMs) : null,
        level,
      }),
    })
    dictRef.current = { ...handle, state }
    setDictation({ stage: 'waiting', left: null, level: 0 })
    setPhase('listening')
    show('listening')
    let result = null
    try {
      result = await handle.promise
    } catch {
      dictRef.current = null
      setDictation(null)
      setPhase('idle')
      setNotice(t('Autorisez le micro dans votre navigateur pour parler avec Salima.'))
      show('idle', 'sad')
      return
    }
    dictRef.current = null
    if (state.cancelled || !result) {
      setDictation(null)
      setPhase('idle')
      show('idle')
      if (!state.cancelled) setNotice(t('Je n\'ai rien entendu. Appuyez sur le micro et parlez.'))
      return
    }
    setDictation({ stage: 'transcribing', left: null, level: 0 })
    setPhase('transcribing')
    show('thinking')
    let r
    try {
      r = await transcribe(result.blob, lang, v.current.secure)
    } catch (e) {
      setDictation(null)
      setPhase('idle')
      show('idle', 'sad')
      setNotice(e.code === 'STT_BUSY' ? t('La reconnaissance vocale est occupée, réessayez.') : t('Je n\'ai pas pu transcrire votre voix. Réessayez ou écrivez votre question.'))
      return
    }
    if (state.cancelled) { setDictation(null); setPhase('idle'); show('idle'); return }
    if (!r.text) {
      setDictation(null)
      setPhase('idle')
      show('idle')
      setNotice(t('Je n\'ai rien entendu. Appuyez sur le micro et parlez.'))
      return
    }
    setDictation({ stage: 'sending', left: null, level: 0 })
    send(r.text, { mode: 'voice', stt: { path: r.stt_path === 'groq_whisper' ? 'groq_whisper' : 'faster_whisper', lang_sent: r.language_forced || null, raw: (r.raw_text || '').slice(0, 2000), ms: r.latency_ms ?? null } })
      .finally(() => setDictation(null))
  }, [lang, send, show, stopSpeaking, t])

  const cancelDictation = useCallback(() => {
    const d = dictRef.current
    if (d) { d.state.cancelled = true; d.abort() }
  }, [])
  const finishDictation = useCallback(() => { dictRef.current?.finish() }, [])

  const startVoice = useCallback(() => {
    v.current.mode = true
    setVoiceMode(true)
    setNotice('')
    listenOnce()
  }, [listenOnce])

  const stopVoice = useCallback(() => {
    v.current.mode = false
    v.current.recording?.abort()
    v.current.recording = null
    v.current.listener?.stop()
    v.current.listener = null
    setVoiceMode(false)
    setPartial('')
    stopSpeaking()
    if (!v.current.busy) { setPhase('idle'); show('idle') }
  }, [show, stopSpeaking])
  const stopVoiceRef = useRef(stopVoice)
  useEffect(() => { stopVoiceRef.current = stopVoice }, [stopVoice])

  useEffect(() => () => {
    if (dictRef.current) { dictRef.current.state.cancelled = true; dictRef.current.abort() }
    v.current.mode = false
    v.current.recording?.abort()
    v.current.listener?.stop()
    v.current.stopBarge?.()
    v.current.speech?.cancel()
    abortRef.current?.abort()
    clearTimeout(emotionTimer.current)
  }, [])

  const toggleRead = () => {
    const next = !readAloud
    setReadAloud(next)
    try { localStorage.setItem(READ_KEY, next ? '1' : '0') } catch { /* stockage indisponible */ }
    if (!next) stopSpeaking()
  }

  const onType = (value) => {
    setInput(value)
    if (phase === 'idle') controller.set({ state: value.trim() ? 'listening' : 'idle' })
  }

  const voiceAvailable = support.record || (support.listen && !secure)
  const status = {
    thinking: t('Salima réfléchit…'),
    transcribing: t('Salima écoute ce que vous avez dit…'),
    speaking: voiceMode ? t('Salima parle… parlez pour l\'interrompre') : t('Salima parle…'),
    listening: voiceMode || dictation ? t('Salima vous écoute…') : '',
    idle: '',
  }[phase]
  const last = messages[messages.length - 1]

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="relative shrink-0 bg-gradient-to-b from-indigo-50 to-white pt-3">
        {secure && <span className="absolute start-3 top-3 inline-flex items-center gap-1 rounded-full bg-olive-50 px-2 py-0.5 text-[11px] font-semibold text-olive-700"><Lock className="h-3 w-3" aria-hidden />{t('Mode sécurisé')}</span>}
        <RobotAvatar controller={controller} className="mx-auto h-40 w-36 cursor-pointer" label={t('Salima, votre assistante')} />
        <p className="h-6 text-center text-xs font-medium text-indigo-800" aria-live="polite">{status}</p>
      </div>

      <ol ref={listRef} className="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-3" aria-live="polite" aria-label={t('Conversation')}>
        {messages.map((m) => (
          <li key={m.id} className={m.role === 'user' ? 'flex justify-end' : 'flex flex-col items-start gap-2'}>
            <p dir="auto" className={m.role === 'user'
              ? 'max-w-[85%] whitespace-pre-line rounded-2xl rounded-ee-md bg-indigo-800 px-3.5 py-2 text-sm text-white'
              : `max-w-[90%] whitespace-pre-line rounded-2xl rounded-es-md px-3.5 py-2 text-sm ${m.error ? 'bg-brick-50 text-brick-600' : 'bg-canvas text-ink'}`}>
              <MessageText text={m.text} />
            </p>
            {m.products?.length > 0 && <div className="w-[90%] space-y-1.5">{m.products.slice(0, 5).map((p) => <ProductMini key={p.product_id || p.id} p={p} onMap={setMapCompany} />)}</div>}
            {m.dataSource === 'cache' && <p className="text-[11px] text-muted">{t('Copie locale de la plateforme')}{m.snapshotAt ? ` (${new Date(m.snapshotAt).toLocaleDateString()})` : ''}</p>}
            {m.note && <p className="max-w-[90%] text-[11px] italic text-muted" role="status">{m.note}</p>}
            {m === last && m.choices?.length > 0 && phase !== 'thinking' && (
              <div className="flex max-w-full flex-wrap gap-1.5" role="group" aria-label={t('Réponses proposées')}>
                {m.choices.map((c) => (
                  <button key={c} type="button" onClick={() => send(c)} dir="auto"
                    className="rounded-full border border-indigo-200 bg-white px-3 py-1 text-[13px] font-medium text-indigo-800 hover:border-indigo-600 hover:bg-indigo-50">{c}</button>
                ))}
              </div>
            )}
          </li>
        ))}
        {(phase === 'thinking' || phase === 'transcribing') && (
          <li className="flex justify-start" aria-label={status}>
            <span className="typing-dots flex gap-1 rounded-2xl rounded-es-md bg-canvas px-3.5 py-3"><i /><i /><i /></span>
          </li>
        )}
        {partial && <li className="flex justify-end"><p dir="auto" className="max-w-[85%] rounded-2xl border border-dashed border-indigo-300 px-3.5 py-2 text-sm italic text-muted">{partial}</p></li>}
      </ol>

      {notice && <p role="alert" className="mx-4 mb-2 rounded-lg bg-saffron-50 px-3 py-2 text-xs text-ink">{notice}</p>}

      {dictation && (
        <div className="mx-3 mb-1 flex items-center gap-2 rounded-xl bg-indigo-50 px-3 py-2 text-xs text-indigo-900" role="status" aria-live="polite" data-dictation={dictation.stage}>
          {['waiting', 'speaking', 'silence'].includes(dictation.stage) ? (
            <>
              <span className="h-2.5 w-2.5 shrink-0 animate-pulse rounded-full bg-brick-600" aria-hidden />
              <span className="font-semibold">
                {dictation.stage === 'waiting' ? t('Parlez, je vous écoute…') : dictation.stage === 'speaking' ? t('Enregistrement…') : t('Envoi dans {n} s… parlez pour continuer', { n: Math.ceil((dictation.left || 0) / 1000) })}
              </span>
              <span className="h-1.5 min-w-8 flex-1 overflow-hidden rounded-full bg-white" aria-hidden>
                <span className="block h-full rounded-full bg-indigo-700 transition-[width] duration-100" style={{ width: `${Math.min(100, Math.round((dictation.level || 0) * 900))}%` }} />
              </span>
              <button type="button" onClick={finishDictation} disabled={dictation.stage === 'waiting'} className="inline-flex items-center gap-1 font-semibold text-indigo-800 hover:underline disabled:opacity-40">
                <Square className="h-3 w-3" aria-hidden />{t('Envoyer')}
              </button>
              <button type="button" onClick={cancelDictation} className="font-semibold text-brick-600 hover:underline">{t('Annuler')}</button>
            </>
          ) : (
            <>
              <span className="typing-dots flex gap-1" aria-hidden><i /><i /><i /></span>
              <span className="font-semibold">{dictation.stage === 'transcribing' ? t('Transcription de votre voix…') : t('Envoi à Salima…')}</span>
            </>
          )}
        </div>
      )}

      <form className="flex shrink-0 items-center gap-2 border-t border-line p-3" onSubmit={(e) => { e.preventDefault(); send(input) }}>
        {dictation && ['waiting', 'speaking', 'silence'].includes(dictation.stage) ? (
          <button type="button" onClick={cancelDictation} aria-label={t('Annuler l\'enregistrement')}
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-brick-50 text-brick-600 hover:bg-brick-100">
            <X className="h-5 w-5" aria-hidden />
          </button>
        ) : (
          <button type="button" onClick={startDictation} disabled={!support.record || voiceMode || Boolean(dictation) || phase === 'thinking'}
            aria-label={t('Dicter un message (envoi après 3 s de silence)')}
            title={support.record ? t('Dicter un message (envoi après 3 s de silence)') : t('La voix n\'est pas disponible dans ce navigateur. Essayez Chrome ou Edge.')}
            className="relative flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-indigo-50 text-indigo-800 hover:bg-indigo-100 disabled:cursor-not-allowed disabled:opacity-40">
            <Mic className="h-5 w-5" aria-hidden />
          </button>
        )}
        <label htmlFor="assistant-input" className="sr-only">{t('Votre message')}</label>
        <input id="assistant-input" value={input} onChange={(e) => onType(e.target.value)} dir="auto" autoComplete="off" maxLength={2000}
          placeholder={voiceMode ? t('Parlez, ou écrivez ici') : t('Écrivez votre question')}
          className="h-10 min-w-0 flex-1 rounded-full border border-line bg-white px-4 text-sm focus:border-indigo-600 focus:outline-none focus:ring-3 focus:ring-indigo-100" />
        <button type="button" onClick={voiceMode ? stopVoice : startVoice} disabled={!voiceAvailable || Boolean(dictation)}
          aria-pressed={voiceMode} aria-label={voiceMode ? t('Arrêter la conversation vocale') : t('Conversation vocale avec Salima')}
          title={voiceAvailable ? (voiceMode ? t('Arrêter la conversation vocale') : t('Conversation vocale avec Salima')) : t('La voix n\'est pas disponible dans ce navigateur. Essayez Chrome ou Edge.')}
          className={`relative flex h-10 w-10 shrink-0 items-center justify-center rounded-full transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${voiceMode ? 'mic-live bg-brick-600 text-white' : 'bg-saffron-50 text-saffron-600 hover:bg-saffron-100'}`}>
          {voiceMode ? <MicOff className="h-5 w-5" aria-hidden /> : <AudioLines className="h-5 w-5" aria-hidden />}
        </button>
        <button type="button" onClick={toggleRead} aria-pressed={readAloud}
          aria-label={readAloud ? t('Ne plus lire les réponses') : t('Lire les réponses à voix haute')}
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-muted hover:bg-canvas hover:text-ink">
          {readAloud ? <Volume2 className="h-5 w-5" aria-hidden /> : <VolumeX className="h-5 w-5" aria-hidden />}
        </button>
        <button type="submit" disabled={!input.trim() || phase === 'thinking'} aria-label={t('Envoyer')}
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-indigo-800 text-white hover:bg-indigo-900 disabled:opacity-40">
          <SendHorizontal className="h-5 w-5 rtl:-scale-x-100" aria-hidden />
        </button>
      </form>

      {/* Rendu dans <body> : le panneau de Salima est animé (transform), un « fixed » à l'intérieur serait rogné. */}
      {mapCompany && createPortal(
        <Modal title={t('Agences {company}', { company: mapCompany.name })} description={t('Sur la carte, et les plus proches de vous.')} onClose={() => setMapCompany(null)}>
          <Suspense fallback={<SkeletonList rows={2} />}>
            <AgencyFinder company={mapCompany} governorate={governorateOfConversation(messages)} />
          </Suspense>
        </Modal>,
        document.body,
      )}
    </div>
  )
}
