import { AlertTriangle, ChevronLeft, ChevronRight, ExternalLink, FlaskConical, Inbox, LoaderCircle, MapPin } from 'lucide-react'
import { forwardRef, useId } from 'react'
import { Link } from 'react-router-dom'
import { useI18n } from '../i18n'
import { NOT_PUBLISHED, STATUS } from '../lib/labels'

const cx = (...c) => c.filter(Boolean).join(' ')
export { cx }

/* ---------- Boutons ---------- */
const BTN = {
  base: 'inline-flex items-center justify-center gap-2 rounded-[var(--radius-control)] font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-50 whitespace-nowrap',
  size: { sm: 'h-8 px-3 text-[13px]', md: 'h-10 px-4 text-sm', lg: 'h-12 px-5 text-[15px]' },
  variant: {
    primary: 'bg-indigo-800 text-white hover:bg-indigo-900 active:bg-indigo-950',
    accent: 'bg-saffron-500 text-indigo-950 hover:bg-saffron-600 hover:text-white',
    secondary: 'border border-line bg-white text-ink hover:border-indigo-600 hover:text-indigo-800',
    ghost: 'text-indigo-800 hover:bg-indigo-50',
    danger: 'bg-brick-600 text-white hover:brightness-95',
  },
}
export const buttonClass = ({ variant = 'primary', size = 'md', className } = {}) =>
  cx(BTN.base, BTN.size[size], BTN.variant[variant], className)

export const Button = forwardRef(function Button({ variant, size, className, loading, children, icon: Icon, ...props }, ref) {
  return (
    <button ref={ref} className={buttonClass({ variant, size, className })} disabled={loading || props.disabled} {...props}>
      {loading ? <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden /> : Icon && <Icon className="h-4 w-4" aria-hidden />}
      {children}
    </button>
  )
})

export function LinkButton({ to, href, variant, size, className, icon: Icon, children, ...props }) {
  const cls = buttonClass({ variant, size, className })
  const inner = <>{Icon && <Icon className="h-4 w-4" aria-hidden />}{children}</>
  if (href) return <a href={href} className={cls} target="_blank" rel="noreferrer" {...props}>{inner}<ExternalLink className="h-3.5 w-3.5 opacity-70" aria-hidden /></a>
  return <Link to={to} className={cls} {...props}>{inner}</Link>
}

/* ---------- Badges ---------- */
const TONES = {
  olive: 'bg-olive-50 text-olive-700 ring-olive-600/25',
  saffron: 'bg-saffron-50 text-[#8a5410] ring-saffron-600/30',
  neutral: 'bg-slate-100 text-slate-600 ring-slate-400/30',
  indigo: 'bg-indigo-50 text-indigo-800 ring-indigo-600/20',
  brick: 'bg-brick-50 text-brick-600 ring-brick-600/25',
}
export function Tag({ tone = 'indigo', children, className }) {
  return <span className={cx('inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium ring-1 ring-inset', TONES[tone], className)}>{children}</span>
}
export function StatusBadge({ status, className }) {
  const { t } = useI18n()
  const s = STATUS[status] || { label: status || 'Inconnu', tone: 'neutral', tip: '' }
  return (
    <span title={t(s.tip)} className={cx('inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset', TONES[s.tone], className)}>
      <span className={cx('h-1.5 w-1.5 rounded-full', s.tone === 'olive' ? 'bg-olive-600' : s.tone === 'saffron' ? 'bg-saffron-600' : 'bg-slate-400')} aria-hidden />
      {t(s.label)}
    </span>
  )
}

/* ---------- Surfaces ---------- */
export function Panel({ as: As = 'section', className, children, ...props }) {
  return <As className={cx('rounded-[var(--radius-panel)] border border-line bg-white shadow-[var(--shadow-panel)]', className)} {...props}>{children}</As>
}
export function PanelHeader({ title, description, action, className }) {
  return (
    <div className={cx('flex flex-wrap items-start justify-between gap-3 border-b border-line px-5 py-4', className)}>
      <div>
        <h2 className="text-base font-semibold">{title}</h2>
        {description && <p className="mt-0.5 text-sm text-muted">{description}</p>}
      </div>
      {action}
    </div>
  )
}

export function PageHeader({ title, description, crumbs, actions }) {
  const { t } = useI18n()
  return (
    <header className="mb-8">
      {crumbs && (
        <nav aria-label={t("Fil d'Ariane")} className="mb-3 flex flex-wrap items-center gap-1 text-sm text-muted">
          {crumbs.map((c, i) => (
            <span key={i} className="flex items-center gap-1">
              {i > 0 && <ChevronRight className="h-3.5 w-3.5 rtl:-scale-x-100" aria-hidden />}
              {c.to ? <Link to={c.to} className="hover:text-indigo-800 hover:underline">{c.label}</Link> : <span aria-current="page" className="text-ink">{c.label}</span>}
            </span>
          ))}
        </nav>
      )}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="max-w-3xl">
          <h1 className="text-[28px] font-semibold leading-tight sm:text-[34px]">{title}</h1>
          {description && <p className="mt-2 text-[16px] text-muted">{description}</p>}
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </div>
    </header>
  )
}

/* ---------- États ---------- */
/** Texte traduit avec des passages en gras : « **important** » devient <strong>. */
export function Rich({ text }) {
  return <span>{String(text ?? '').split(/\*\*(.+?)\*\*/g).map((part, i) => (i % 2 ? <strong key={i} className="rich-strong font-semibold">{part}</strong> : part))}</span>
}

export function Spinner({ label }) {
  const { t } = useI18n()
  return (
    <div role="status" className="flex items-center gap-3 py-12 text-muted">
      <LoaderCircle className="h-5 w-5 animate-spin text-indigo-700" aria-hidden /> {label || t('Chargement…')}
    </div>
  )
}
export function Skeleton({ className }) { return <div className={cx('skeleton', className)} aria-hidden /> }
export function SkeletonList({ rows = 4 }) {
  const { t } = useI18n()
  return (
    <div role="status" aria-label={t('Chargement…')} className="space-y-3">
      {Array.from({ length: rows }).map((_, i) => <Skeleton key={i} className="h-24 w-full" />)}
    </div>
  )
}

export function ErrorState({ error, onRetry }) {
  const { t, tApi } = useI18n()
  if (!error) return null
  return (
    <div role="alert" className="my-4 flex gap-3 rounded-[var(--radius-control)] border border-brick-600/30 bg-brick-50 p-4 text-sm">
      <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-brick-600" aria-hidden />
      <div className="flex-1">
        <p className="font-semibold text-brick-600">{error.status === 404 ? t('Élément introuvable') : t('Le chargement a échoué')}</p>
        <p className="text-ink">{tApi(error.message || String(error))}</p>
      </div>
      {onRetry && error.status !== 404 && <Button variant="secondary" size="sm" onClick={onRetry}>{t('Réessayer')}</Button>}
    </div>
  )
}

export function EmptyState({ icon: Icon = Inbox, title, children, action }) {
  return (
    <div className="flex flex-col items-center rounded-[var(--radius-panel)] border border-dashed border-line bg-white px-6 py-12 text-center">
      <span className="flex h-12 w-12 items-center justify-center rounded-full bg-indigo-50 text-indigo-700"><Icon className="h-6 w-6" aria-hidden /></span>
      <p className="mt-4 font-semibold">{title}</p>
      {children && <div className="mt-1 max-w-md text-sm text-muted">{children}</div>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

export function NotPublished({ children }) {
  const { t } = useI18n()
  return <span className="text-muted italic">{children ?? t(NOT_PUBLISHED)}</span>
}
export function Value({ value, children }) {
  const empty = value === null || value === undefined || value === '' || (Array.isArray(value) && !value.length)
  return empty ? <NotPublished /> : <>{children ?? value}</>
}

export function DemoNotice({ children }) {
  const { t } = useI18n()
  return (
    <div className="flex gap-3 rounded-[var(--radius-control)] border border-saffron-500/50 bg-saffron-50 px-4 py-3 text-sm">
      <FlaskConical className="mt-0.5 h-4 w-4 shrink-0 text-saffron-600" aria-hidden />
      <p><span className="font-semibold">{t('Démonstration – aucun contrat réel.')}</span>{children && <> {children}</>}</p>
    </div>
  )
}

/* ---------- Formulaires ---------- */
const CONTROL = 'block w-full rounded-[var(--radius-control)] border border-line bg-white px-3 text-[15px] text-ink shadow-[inset_0_1px_1px_rgba(22,27,46,.04)] placeholder:text-slate-400 hover:border-slate-300 focus:border-indigo-600 focus:outline-none focus:ring-3 focus:ring-indigo-100 disabled:bg-slate-50 disabled:text-muted'

export function Field({ label, hint, error, children, className, required }) {
  const id = useId()
  const describedBy = [hint && `${id}-hint`, error && `${id}-err`].filter(Boolean).join(' ') || undefined
  return (
    <div className={cx('flex flex-col gap-1.5', className)}>
      <label htmlFor={id} className="text-sm font-medium text-ink">{label}{required && <span className="text-brick-600" aria-hidden> *</span>}</label>
      {children({ id, 'aria-describedby': describedBy, 'aria-invalid': error ? true : undefined, required })}
      {hint && !error && <p id={`${id}-hint`} className="text-xs text-muted">{hint}</p>}
      {error && <p id={`${id}-err`} className="text-xs font-medium text-brick-600">{error}</p>}
    </div>
  )
}
export const Input = forwardRef(function Input({ className, ...p }, ref) { return <input ref={ref} className={cx(CONTROL, 'h-11', className)} {...p} /> })
export function Textarea({ className, ...p }) { return <textarea className={cx(CONTROL, 'py-2.5', className)} rows={3} {...p} /> }
export function Select({ options, placeholder, className, ...p }) {
  const { t } = useI18n()
  return (
    <select className={cx(CONTROL, 'h-11 cursor-pointer appearance-none bg-[url("data:image/svg+xml,%3Csvg xmlns=%27http://www.w3.org/2000/svg%27 viewBox=%270 0 24 24%27 fill=%27none%27 stroke=%27%235b6475%27 stroke-width=%272%27%3E%3Cpath d=%27m6 9 6 6 6-6%27/%3E%3C/svg%3E")] bg-[length:18px] bg-[right_10px_center] bg-no-repeat pr-9 rtl:bg-[left_10px_center] rtl:pr-3 rtl:pl-9', className)} {...p}>
      {placeholder !== null && <option value="">{placeholder ?? t('Tous')}</option>}
      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  )
}
export function Checkbox({ label, className, ...p }) {
  return (
    <label className={cx('flex cursor-pointer items-start gap-2.5 text-sm', className)}>
      <input type="checkbox" className="mt-0.5 h-4 w-4 shrink-0 cursor-pointer rounded accent-indigo-800" {...p} />
      <span>{label}</span>
    </label>
  )
}

/* ---------- Divers ---------- */
export function Pagination({ page, count, pageSize = 20, onPage }) {
  const { t } = useI18n()
  const pages = Math.max(1, Math.ceil((count || 0) / pageSize))
  if (pages <= 1) return null
  const from = (page - 1) * pageSize + 1
  const to = Math.min(count, page * pageSize)
  return (
    <nav className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-line pt-4" aria-label={t('Pagination')}>
      <p className="text-sm text-muted tabular">{t('{from}–{to} sur {count}', { from, to, count })}</p>
      <div className="flex items-center gap-2">
        <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => onPage(page - 1)}><ChevronLeft className="h-4 w-4 rtl:-scale-x-100" aria-hidden />{t('Précédent')}</Button>
        <span className="px-2 text-sm tabular">{t('Page {page} / {pages}', { page, pages })}</span>
        <Button variant="secondary" size="sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>{t('Suivant')}<ChevronRight className="h-4 w-4 rtl:-scale-x-100" aria-hidden /></Button>
      </div>
    </nav>
  )
}

export function SourceLine({ url, date }) {
  const { t, formatDate } = useI18n()
  if (!url) return <NotPublished>{t('Source non indiquée')}</NotPublished>
  let host = url
  try { host = new URL(url).hostname.replace(/^www\./, '') } catch { /* url brute */ }
  return (
    <span className="inline-flex flex-wrap items-center gap-x-1 text-xs text-muted">
      {t('Source :')} <a href={url} target="_blank" rel="noreferrer" className="font-medium text-indigo-700 underline decoration-indigo-200 underline-offset-2 hover:decoration-indigo-700">{host}</a>
      {date && <span>{t(', consultée le {date}', { date: formatDate(date) })}</span>}
    </span>
  )
}

export function Phones({ phones, className }) {
  if (!phones?.length) return <NotPublished />
  return (
    <span className={cx('flex flex-wrap gap-x-3 gap-y-1', className)}>
      {phones.map((p, i) => {
        const n = p.normalized || p.published || p
        return <a key={i} href={`tel:${n}`} dir="ltr" className="font-medium text-indigo-700 tabular hover:underline">{p.published || n}</a>
      })}
    </span>
  )
}

export function MapLink({ agencyId, className }) {
  const { t } = useI18n()
  return (
    <Link to={`/agences?focus=${encodeURIComponent(agencyId)}`} className={cx('inline-flex items-center gap-1.5 text-sm font-semibold text-indigo-700 hover:underline', className)}>
      <MapPin className="h-4 w-4" aria-hidden />{t('Voir sur la carte')}
    </Link>
  )
}

export function Stat({ value, label, sub }) {
  return (
    <div>
      <p className="text-[28px] font-semibold leading-none text-indigo-800 tabular">{value}</p>
      <p className="mt-1.5 text-sm text-muted">{label}</p>
      {sub && <p className="text-xs text-muted">{sub}</p>}
    </div>
  )
}
