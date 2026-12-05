import { Mic, MicOff, SendHorizontal, Volume2, VolumeX } from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useI18n } from '../../i18n'
import RobotAvatar from '../avatar/RobotAvatar'
import { createAvatarController } from '../avatar/avatarController'
import { askAssistant } from './assistantClient'
import { emotionFromText } from './emotion'
import { createListener, isEcho, playAudio, speak, speechSupport, warmUpVoices } from './speech'

const READ_KEY = 'finall.assistant.read'
let nextId = 1

/** Texte d'un message avec liens cliquables (sans HTML injecté). */
function MessageText({ text }) {
  const parts = text.split(/(https?:\/\/[^\s)]+)/g)
  return parts.map((part, i) => (/^https?:\/\//.test(part)
    ? <a key={i} href={part} target="_blank" rel="noreferrer" className="break-all font-medium text-indigo-700 underline">{part}</a>
    : <span key={i}>{part}</span>))
}

/**
 * Conversation avec Salima : texte, voix, et conversation vocale continue.
 * Parle au service chatbot (POST /assistant/chat) et pilote l'avatar par son contrôleur.
 */
export default function ChatPanel() {
  const { t, lang } = useI18n()
  const controller = useMemo(() => createAvatarController(), [])
  const support = useMemo(() => speechSupport(), [])
  const [messages, setMessages] = useState(() => [{ id: nextId++, role: 'assistant', text: t('Salem ! Je suis Salima, votre assistante. Posez-moi une question sur une assurance, à l\'écrit ou à voix haute.') }])
  const [input, setInput] = useState('')
  const [phase, setPhase] = useState('idle') // idle | thinking | speaking | listening
  const [voiceMode, setVoiceMode] = useState(false)
  const [partial, setPartial] = useState('')
  const [notice, setNotice] = useState('')
  const [readAloud, setReadAloud] = useState(() => { try { return localStorage.getItem(READ_KEY) === '1' } catch { return false } })

  const listRef = useRef(null)
  const inputRef = useRef(null)
  const voice = useRef({ listener: null, speech: null, speakingText: '', busy: false, mode: false })
  const abortRef = useRef(null)
  const emotionTimer = useRef(null)

  // Publie l'état de la conversation vers l'avatar.
  const show = useCallback((state, emotion) => controller.set(emotion ? { state, emotion } : { state }), [controller])

  useEffect(() => {
    warmUpVoices()
    show('greeting', 'happy')
    controller.emit('wave')
    const timer = setTimeout(() => show('idle', 'neutral'), 2200)
    return () => clearTimeout(timer)
  }, [controller, show])

  useEffect(() => { listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: 'smooth' }) }, [messages, partial, phase])

  const stopSpeaking = useCallback(() => {
    voice.current.speech?.cancel()
    voice.current.speech = null
    voice.current.speakingText = ''
  }, [])

  const afterTurn = useCallback(() => {
    if (voice.current.mode) { setPhase('listening'); show('listening') } else { setPhase('idle'); show('idle') }
    clearTimeout(emotionTimer.current)
    emotionTimer.current = setTimeout(() => { if (!voice.current.busy) controller.set({ emotion: 'neutral' }) }, 6000)
  }, [controller, show])

  const say = useCallback((text, audio) => {
    const handlers = {
      mouth: controller.mouth,
      onStart: () => { setPhase('speaking'); show('speaking') },
      onEnd: () => { voice.current.speech = null; voice.current.speakingText = ''; afterTurn() },
    }
    voice.current.speakingText = text
    voice.current.speech = audio ? playAudio(audio, handlers) : speak(text, lang, handlers)
  }, [afterTurn, controller, lang, show])

  const send = useCallback(async (raw, mode = 'text') => {
    const text = raw.trim()
    if (!text || voice.current.busy) return
    stopSpeaking()
    voice.current.busy = true
    setMessages((m) => [...m, { id: nextId++, role: 'user', text }])
    setInput('')
    setPartial('')
    setNotice('')
    setPhase('thinking')
    show('thinking')
    abortRef.current?.abort()
    const ctrl = new AbortController()
    abortRef.current = ctrl
    const timeout = setTimeout(() => ctrl.abort(), 25000)
    let reply
    try {
      reply = await askAssistant({ message: text, lang, mode, signal: ctrl.signal })
      if (!reply.text) throw new Error('empty')
    } catch {
      if (ctrl.signal.aborted && abortRef.current !== ctrl) return
      reply = { text: t("Je n'arrive pas à joindre l'assistant pour le moment. Réessayez dans un instant, ou utilisez la page « Trouver mon assurance »."), emotion: 'sad', audio: null, error: true }
    } finally {
      clearTimeout(timeout)
      voice.current.busy = false
    }
    const emotion = reply.emotion || emotionFromText(reply.text, text)
    setMessages((m) => [...m, { id: nextId++, role: 'assistant', text: reply.text, error: reply.error }])
    controller.set({ emotion })
    if (emotion === 'happy' || emotion === 'excited') controller.emit('nod')
    if (emotion === 'confused') controller.emit('shake')
    const wantsVoice = voice.current.mode || readAloud
    if (wantsVoice && (reply.audio || support.speak)) say(reply.text, reply.audio)
    else afterTurn()
  }, [afterTurn, controller, lang, readAloud, say, show, stopSpeaking, support.speak, t])

  // Conversation vocale : écoute continue, tours de parole, interruption de Salima.
  const sendRef = useRef(send)
  useEffect(() => { sendRef.current = send }, [send])
  const startVoice = useCallback(() => {
    const listener = createListener(lang, {
      onPartial: (heard) => {
        const v = voice.current
        if (v.speech && !isEcho(heard, v.speakingText)) { stopSpeaking(); show('listening') }
        if (!v.speech) setPartial(heard)
      },
      onFinal: (heard) => {
        const v = voice.current
        if (!heard) return
        if (v.speech) {
          if (isEcho(heard, v.speakingText)) return
          stopSpeaking()
        }
        if (v.busy) return
        sendRef.current(heard, 'voice')
      },
      onSpeechStart: () => { if (!voice.current.speech && !voice.current.busy) show('listening') },
      onError: (code) => {
        if (code === 'not-allowed' || code === 'service-not-allowed') {
          setNotice(t("Autorisez le micro dans votre navigateur pour parler avec Salima."))
          voice.current.mode = false
          setVoiceMode(false)
          setPhase('idle')
          show('idle', 'sad')
        } else if (code === 'network') {
          setNotice(t('La reconnaissance vocale a besoin d\'une connexion internet.'))
        }
      },
    })
    if (!listener) return
    voice.current.listener = listener
    voice.current.mode = true
    setVoiceMode(true)
    setPhase('listening')
    show('listening')
    listener.start()
  }, [lang, show, stopSpeaking, t])

  const stopVoice = useCallback(() => {
    voice.current.listener?.stop()
    voice.current.listener = null
    voice.current.mode = false
    setVoiceMode(false)
    setPartial('')
    stopSpeaking()
    if (!voice.current.busy) { setPhase('idle'); show('idle') }
  }, [show, stopSpeaking])

  // Changement de langue pendant l'écoute : on relance la reconnaissance dans la bonne langue.
  useEffect(() => {
    if (!voice.current.mode) return undefined
    voice.current.listener?.stop()
    const timer = setTimeout(() => startVoice(), 150)
    return () => clearTimeout(timer)
  }, [lang, startVoice])

  useEffect(() => () => {
    voice.current.listener?.stop()
    voice.current.speech?.cancel()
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

  const status = {
    thinking: t('Salima réfléchit…'),
    speaking: t('Salima parle… parlez pour l\'interrompre'),
    listening: voiceMode ? t('Salima vous écoute…') : '',
    idle: '',
  }[phase]

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="relative shrink-0 bg-gradient-to-b from-indigo-50 to-white pt-3">
        <RobotAvatar controller={controller} className="mx-auto h-40 w-36 cursor-pointer" label={t('Salima, votre assistante')} />
        <p className="h-6 text-center text-xs font-medium text-indigo-800" aria-live="polite">{status}</p>
      </div>

      <ol ref={listRef} className="min-h-0 flex-1 space-y-3 overflow-y-auto px-4 py-3" aria-live="polite" aria-label={t('Conversation')}>
        {messages.map((m) => (
          <li key={m.id} className={m.role === 'user' ? 'flex justify-end' : 'flex justify-start'}>
            <p dir="auto" className={m.role === 'user'
              ? 'max-w-[85%] whitespace-pre-line rounded-2xl rounded-ee-md bg-indigo-800 px-3.5 py-2 text-sm text-white'
              : `max-w-[85%] whitespace-pre-line rounded-2xl rounded-es-md px-3.5 py-2 text-sm ${m.error ? 'bg-brick-50 text-brick-600' : 'bg-canvas text-ink'}`}>
              <MessageText text={m.text} />
            </p>
          </li>
        ))}
        {phase === 'thinking' && (
          <li className="flex justify-start" aria-label={t('Salima réfléchit…')}>
            <span className="typing-dots flex gap-1 rounded-2xl rounded-es-md bg-canvas px-3.5 py-3"><i /><i /><i /></span>
          </li>
        )}
        {partial && <li className="flex justify-end"><p dir="auto" className="max-w-[85%] rounded-2xl border border-dashed border-indigo-300 px-3.5 py-2 text-sm italic text-muted">{partial}</p></li>}
      </ol>

      {notice && <p role="alert" className="mx-4 mb-2 rounded-lg bg-saffron-50 px-3 py-2 text-xs text-ink">{notice}</p>}

      <form className="flex shrink-0 items-center gap-2 border-t border-line p-3" onSubmit={(e) => { e.preventDefault(); send(input) }}>
        <button type="button" onClick={voiceMode ? stopVoice : startVoice} disabled={!support.listen}
          aria-pressed={voiceMode} aria-label={voiceMode ? t('Arrêter la conversation vocale') : t('Parler à voix haute')}
          title={support.listen ? undefined : t('La voix n\'est pas disponible dans ce navigateur. Essayez Chrome ou Edge.')}
          className={`relative flex h-10 w-10 shrink-0 items-center justify-center rounded-full transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${voiceMode ? 'mic-live bg-brick-600 text-white' : 'bg-indigo-50 text-indigo-800 hover:bg-indigo-100'}`}>
          {voiceMode ? <MicOff className="h-5 w-5" aria-hidden /> : <Mic className="h-5 w-5" aria-hidden />}
        </button>
        <label htmlFor="assistant-input" className="sr-only">{t('Votre message')}</label>
        <input id="assistant-input" ref={inputRef} value={input} onChange={(e) => onType(e.target.value)} dir="auto" autoComplete="off"
          placeholder={voiceMode ? t('Parlez, ou écrivez ici') : t('Écrivez votre question')}
          className="h-10 min-w-0 flex-1 rounded-full border border-line bg-white px-4 text-sm focus:border-indigo-600 focus:outline-none focus:ring-3 focus:ring-indigo-100" />
        <button type="button" onClick={toggleRead} disabled={!support.speak} aria-pressed={readAloud}
          aria-label={readAloud ? t('Ne plus lire les réponses') : t('Lire les réponses à voix haute')}
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-muted hover:bg-canvas hover:text-ink disabled:opacity-40">
          {readAloud ? <Volume2 className="h-5 w-5" aria-hidden /> : <VolumeX className="h-5 w-5" aria-hidden />}
        </button>
        <button type="submit" disabled={!input.trim() || phase === 'thinking'} aria-label={t('Envoyer')}
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-indigo-800 text-white hover:bg-indigo-900 disabled:opacity-40">
          <SendHorizontal className="h-5 w-5 rtl:-scale-x-100" aria-hidden />
        </button>
      </form>
    </div>
  )
}
