import { X } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { useI18n } from '../i18n'

export default function Modal({ title, description, onClose, children }) {
  const { t } = useI18n()
  const ref = useRef(null)
  const close = useRef(onClose)
  close.current = onClose
  useEffect(() => {
    const prev = document.activeElement
    ref.current?.querySelector('input, select, textarea, button')?.focus()
    const onKey = (e) => e.key === 'Escape' && close.current()
    document.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => { document.removeEventListener('keydown', onKey); document.body.style.overflow = ''; prev?.focus?.() }
  }, [])
  return (
    <div className="fixed inset-0 z-[2600] flex items-end justify-center bg-indigo-950/45 sm:items-center sm:p-6" onMouseDown={onClose}>
      <div ref={ref} role="dialog" aria-modal="true" aria-labelledby="modal-title" onMouseDown={(e) => e.stopPropagation()}
        className="max-h-[94vh] w-full max-w-xl overflow-y-auto rounded-t-[20px] bg-white shadow-[var(--shadow-float)] sm:rounded-[var(--radius-panel)]">
        <div className="sticky top-0 flex items-start justify-between gap-4 border-b border-line bg-white px-6 py-4">
          <div>
            <h2 id="modal-title" className="text-lg font-semibold">{title}</h2>
            {description && <p className="mt-0.5 text-sm text-muted">{description}</p>}
          </div>
          <button onClick={onClose} aria-label={t('Fermer')} className="rounded-lg p-1.5 text-muted hover:bg-canvas hover:text-ink"><X className="h-5 w-5" /></button>
        </div>
        <div className="px-6 py-5">{children}</div>
      </div>
    </div>
  )
}
