import { ArrowLeftRight, X } from 'lucide-react'
import { useI18n } from '../i18n'
import { useCompare } from './CompareContext'
import { Button, LinkButton } from './ui'

export default function CompareBar() {
  const { t } = useI18n()
  const { items, toggle, clear } = useCompare()
  if (!items.length) return null
  return (
    <div className="fixed inset-x-0 bottom-0 z-[1000] border-t border-line bg-white/97 shadow-[0_-8px_30px_rgba(18,26,63,.08)] backdrop-blur" role="region" aria-label={t('Produits à comparer')}>
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-3 px-4 py-3 sm:px-6">
        <span className="flex items-center gap-2 text-sm font-semibold"><ArrowLeftRight className="h-4 w-4 text-indigo-700" aria-hidden />{t('Comparer')} <span className="tabular text-muted">{items.length}/3</span></span>
        <ul className="flex flex-1 flex-wrap gap-2">
          {items.map((p) => (
            <li key={p.id} className="flex max-w-[16rem] items-center gap-1 rounded-full border border-line bg-canvas py-1 ps-3 pe-1 text-xs">
              <span className="truncate font-medium" dir="auto">{p.name}</span>
              <button onClick={() => toggle(p)} aria-label={t('Retirer {name}', { name: p.name })} className="rounded-full p-1 text-muted hover:bg-white hover:text-brick-600"><X className="h-3.5 w-3.5" /></button>
            </li>
          ))}
        </ul>
        <div className="flex items-center gap-2">
          <Button variant="ghost" size="sm" onClick={clear}>{t('Vider')}</Button>
          {items.length >= 2
            ? <LinkButton size="sm" to={`/comparer?ids=${items.map((p) => encodeURIComponent(p.id)).join(',')}`}>{t('Voir la comparaison')}</LinkButton>
            : <span className="text-xs text-muted">{t('Ajoutez un 2ᵉ produit')}</span>}
        </div>
      </div>
    </div>
  )
}
