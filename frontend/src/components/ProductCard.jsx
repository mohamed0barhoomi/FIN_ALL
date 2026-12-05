import { Check, Layers, Plus } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useI18n } from '../i18n'
import { CategoryIcon } from '../lib/icons'
import { categoryShort, segmentLabel } from '../lib/labels'
import { useCompare } from './CompareContext'
import KashyBadge from './KashyBadge'
import { StatusBadge, Tag, cx } from './ui'

function CompareToggle({ product }) {
  const { t } = useI18n()
  const compare = useCompare()
  const on = compare.has(product.id)
  const disabled = !on && compare.full
  return (
    <button type="button" onClick={() => compare.toggle(product)} disabled={disabled} aria-pressed={on}
      aria-label={on ? t('Retirer {name} de la comparaison', { name: product.name }) : t('Ajouter {name} à la comparaison', { name: product.name })}
      title={disabled ? t('Vous comparez déjà 3 produits') : undefined}
      className={cx('inline-flex h-8 items-center gap-1.5 rounded-[var(--radius-control)] border px-2.5 text-[13px] font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-40',
        on ? 'border-indigo-800 bg-indigo-800 text-white' : 'border-line bg-white text-ink hover:border-indigo-600')}>
      {on ? <Check className="h-3.5 w-3.5" aria-hidden /> : <Plus className="h-3.5 w-3.5" aria-hidden />}
      {on ? t('Ajouté') : t('Comparer')}
    </button>
  )
}

/** Ligne de produit pour les listes (catalogue, compagnie). */
export default function ProductCard({ product: p, hideCompany = false }) {
  const { t } = useI18n()
  const href = `/produits/${encodeURIComponent(p.id)}`
  return (
    <article className="group relative flex gap-4 rounded-[var(--radius-panel)] border border-line bg-white p-4 transition-colors hover:border-indigo-600/50 sm:p-5">
      <span className="hidden h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700 sm:flex"><CategoryIcon code={p.category} /></span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
          <div className="min-w-0">
            {!hideCompany && <p className="text-sm text-muted" dir="auto">{p.company?.name}</p>}
            <h3 className="text-[16px] font-semibold leading-snug" dir="auto">
              <Link to={href} className="after:absolute after:inset-0 after:content-[''] hover:text-indigo-800 focus-visible:outline-none">{p.name}</Link>
            </h3>
          </div>
          <StatusBadge status={p.status} />
        </div>
        {p.short_description && <p className="mt-1.5 line-clamp-2 text-sm text-muted" dir="auto">{p.short_description}</p>}
        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          <Tag>{t(categoryShort(p.category))}</Tag>
          {p.segments?.map((s) => <Tag key={s} tone="neutral">{t(segmentLabel(s))}</Tag>)}
          {p.is_microinsurance && <Tag tone="saffron">{t('Micro-assurance')}</Tag>}
          {p.is_takaful && <Tag tone="olive">{t('Takaful')}</Tag>}
          {p.variant_count > 0 && <span className="inline-flex items-center gap-1 text-xs text-muted"><Layers className="h-3.5 w-3.5" aria-hidden />{t(p.variant_count > 1 ? '{n} formules' : '{n} formule', { n: p.variant_count })}</span>}
          <span className="relative z-10 ms-auto flex items-center gap-2">{p.kashy_compatible && <KashyBadge />}<CompareToggle product={p} /></span>
        </div>
      </div>
    </article>
  )
}

export { CompareToggle }
