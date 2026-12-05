import { CircleCheck, CircleX, X } from 'lucide-react'
import { createContext, useCallback, useContext, useState } from 'react'
import { useI18n } from '../i18n'

const Ctx = createContext(() => {})

export function ToastProvider({ children }) {
  const { t } = useI18n()
  const [items, setItems] = useState([])
  const push = useCallback((message, tone = 'success') => {
    const id = Math.random().toString(36).slice(2)
    setItems((cur) => [...cur, { id, message, tone }])
    setTimeout(() => setItems((cur) => cur.filter((t) => t.id !== id)), 4500)
  }, [])
  return (
    <Ctx.Provider value={push}>
      {children}
      <div aria-live="polite" className="pointer-events-none fixed inset-x-0 top-20 z-[3000] flex flex-col items-center gap-2 px-4">
        {items.map((item) => {
          const Icon = item.tone === 'error' ? CircleX : CircleCheck
          return (
            <div key={item.id} role="status" className="animate-toast pointer-events-auto flex max-w-md items-center gap-3 rounded-xl bg-indigo-950 px-4 py-3 text-sm text-white shadow-[var(--shadow-float)]">
              <Icon className={`h-5 w-5 shrink-0 ${item.tone === 'error' ? 'text-[#f3a08c]' : 'text-[#9fd3b4]'}`} aria-hidden />
              <span className="flex-1">{item.message}</span>
              <button onClick={() => setItems((cur) => cur.filter((x) => x.id !== item.id))} aria-label={t('Fermer')} className="rounded p-0.5 text-white/70 hover:text-white"><X className="h-4 w-4" /></button>
            </div>
          )
        })}
      </div>
    </Ctx.Provider>
  )
}

// eslint-disable-next-line react-refresh/only-export-components
export const useToast = () => useContext(Ctx)
