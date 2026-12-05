import { ChevronRight, X } from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import { useI18n } from '../i18n'
import { useCompare } from './CompareContext'
import RobotBadge from './avatar/RobotBadge'

// Le chat et l'avatar animé ne sont chargés qu'à l'ouverture : les pages restent légères.
const ChatPanel = lazy(() => import('./chat/ChatPanel'))

const GREETED_KEY = 'finall.salima.greeted'

/**
 * Emplacement du chatbot de l'équipe. Il se branche dans l'élément [data-chatbot-mount]
 * et appelle les endpoints /api/tools/ du backend (voir docs/CHATBOT_API.md).
 * Le widget joint le service chatbot sur la meme adresse que le site : POST /assistant/chat
 * (proxy Vite vers http://localhost:8001).
 * La langue choisie par le visiteur est exposée dans data-lang ("fr" ou "tn")
 * pour que le chatbot réponde dans la même langue.
 */
export default function ChatbotWidget() {
  const { t, lang } = useI18n()
  const [open, setOpen] = useState(false)
  const [greet, setGreet] = useState(false)
  const { items } = useCompare()

  // Salima dit bonjour une fois par visite, quelques secondes après l'arrivée.
  useEffect(() => {
    let seen = false
    try { seen = sessionStorage.getItem(GREETED_KEY) === '1' } catch { /* stockage indisponible */ }
    if (seen) return undefined
    const timer = setTimeout(() => setGreet(true), 2500)
    return () => clearTimeout(timer)
  }, [])
  const hideGreeting = () => {
    setGreet(false)
    try { sessionStorage.setItem(GREETED_KEY, '1') } catch { /* stockage indisponible */ }
  }
  const toggle = () => { hideGreeting(); setOpen((o) => !o) }

  return (
    <div className={`fixed end-4 z-[1050] flex flex-col items-end sm:end-6 ${items.length ? 'bottom-24' : 'bottom-6'}`}>
      {open && (
        <div id="chatbot-panel" role="dialog" aria-label={t('Assistant FinAll')} className="salima-pop mb-3 flex h-[min(40rem,calc(100dvh-7.5rem))] w-[25rem] max-w-[calc(100vw-2rem)] flex-col overflow-hidden rounded-[var(--radius-panel)] border border-line bg-white shadow-[var(--shadow-float)]">
          <div className="flex shrink-0 items-center gap-3 bg-indigo-800 px-4 py-2.5 text-white">
            <span className="relative shrink-0">
              <RobotBadge className="h-9 w-9 rounded-full bg-white p-0.5" />
              <span className="absolute -bottom-0.5 -end-0.5 h-3 w-3 rounded-full border-2 border-indigo-800 bg-olive-600" aria-hidden />
            </span>
            <div className="min-w-0 flex-1">
              <p className="font-semibold leading-tight">{t('Salima, votre assistante')}</p>
              <p className="text-xs text-white/75">{t('Posez vos questions en français ou en derja')}</p>
            </div>
            <button onClick={() => setOpen(false)} aria-label={t("Fermer l'assistant")} className="rounded p-1 hover:bg-white/10"><X className="h-5 w-5" /></button>
          </div>
          <div data-chatbot-mount data-lang={lang} className="min-h-0 flex-1">
            <Suspense fallback={<p className="p-6 text-center text-sm text-muted">{t('Chargement…')}</p>}>
              <ChatPanel />
            </Suspense>
          </div>
        </div>
      )}

      {greet && !open && (
        <div className="salima-pop relative mb-4 me-2 w-64 rounded-2xl border border-line bg-white p-4 shadow-[var(--shadow-float)]" role="status">
          <p className="text-[15px] font-semibold text-ink">{t('Salem ! Je suis Salima.')}</p>
          <p className="mt-1 text-sm leading-snug text-muted">{t('Une question sur une assurance ? Je vous aide.')}</p>
          <button onClick={hideGreeting} aria-label={t('Fermer le message')} className="absolute end-2 top-2 rounded-full p-1 text-muted hover:bg-canvas hover:text-ink"><X className="h-4 w-4" /></button>
          <span className="absolute -bottom-2 end-7 h-4 w-4 rotate-45 border-b border-e border-line bg-white" aria-hidden />
        </div>
      )}

      <button onClick={toggle} aria-expanded={open} aria-controls="chatbot-panel" aria-label={open ? t("Fermer l'assistant") : t("Ouvrir l'assistant")}
        className="salima-button group relative shrink-0 rounded-full">
        <span className={`relative flex items-center ${open ? '' : 'salima-float'}`}>
          {!open && <span className="salima-ring absolute inset-0 rounded-full" aria-hidden />}
          {!open && (
            <span className="relative flex h-16 items-center gap-2 rounded-full bg-saffron-500 ps-5 pe-[4.5rem] text-[15px] font-semibold text-indigo-950 shadow-[0_12px_28px_-8px_rgb(30_41_99/0.5)] transition-colors group-hover:bg-saffron-600 group-hover:text-white">
              <span className="whitespace-nowrap">{t('Parler à Salima')}</span>
              <ChevronRight className="h-4 w-4 transition-transform group-hover:translate-x-0.5 rtl:-scale-x-100 rtl:group-hover:-translate-x-0.5" aria-hidden />
            </span>
          )}
          <span className={`${open ? 'relative' : 'absolute end-1'} block h-16 w-16 overflow-hidden rounded-full border-[3px] border-white bg-white p-1 shadow-[0_10px_25px_-6px_rgb(30_41_99/0.45)]`}>
            <RobotBadge className="h-full w-full" />
          </span>
          {open
            ? <span className="absolute -top-1 -end-1 flex h-6 w-6 items-center justify-center rounded-full bg-indigo-900 text-white shadow" aria-hidden><X className="h-3.5 w-3.5" /></span>
            : <span className="absolute bottom-1 end-1.5 h-3.5 w-3.5 rounded-full border-2 border-white bg-olive-600" aria-hidden />}
        </span>
      </button>
    </div>
  )
}
