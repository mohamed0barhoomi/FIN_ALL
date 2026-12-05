import { Languages } from 'lucide-react'
import { LANGS, useI18n } from '../i18n'
import { cx } from './ui'

/** Bascule FR / تونسي. Le choix est mémorisé et s'applique immédiatement à tout le site. */
export default function LanguageSwitch({ className }) {
  const { lang, setLang, t } = useI18n()
  return (
    <div role="group" aria-label={t('Langue')} className={cx('flex items-center gap-0.5 rounded-[var(--radius-control)] border border-line bg-white p-0.5', className)}>
      <Languages className="mx-1.5 h-4 w-4 text-muted" aria-hidden />
      {Object.values(LANGS).map((l) => (
        <button key={l.code} type="button" onClick={() => setLang(l.code)} aria-pressed={lang === l.code} lang={l.htmlLang}
          className={cx('rounded-lg px-2.5 py-1 text-sm font-semibold transition-colors', lang === l.code ? 'bg-indigo-800 text-white' : 'text-muted hover:text-ink')}>
          {l.short}
        </button>
      ))}
    </div>
  )
}
