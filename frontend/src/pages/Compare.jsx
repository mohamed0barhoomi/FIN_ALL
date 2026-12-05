import { ArrowLeftRight, Check, Minus, X } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { useCompare } from '../components/CompareContext'
import { EmptyState, ErrorState, LinkButton, NotPublished, PageHeader, Spinner, StatusBadge, cx, Rich } from '../components/ui'
import { segmentLabel } from '../lib/labels'
import { useApi } from '../lib/useApi'
import { useI18n } from '../i18n'

function Cell({ v, field }) {
  const { t } = useI18n()
  if (v === true) return <span className="inline-flex items-center gap-1.5 font-medium text-olive-700"><Check className="h-4 w-4" aria-hidden />{t('Oui')}</span>
  if (v === false) return <span className="inline-flex items-center gap-1.5 text-muted"><Minus className="h-4 w-4" aria-hidden />{t('Non')}</span>
  if (v === null || v === undefined || v === '') return <NotPublished />
  if (field === 'segments') return <span>{String(v).split(', ').map((c) => t(segmentLabel(c))).join(t(', '))}</span>
  if (field === 'category' || field === 'status') return <span>{t(String(v))}</span>
  return <span dir="auto">{String(v)}</span>
}

export default function Compare() {
  const { t } = useI18n()
  const [params] = useSearchParams()
  const compare = useCompare()
  const ids = params.get('ids') || compare.items.map((x) => x.id).join(',')
  const n = ids ? ids.split(',').length : 0
  const { data, loading, error } = useApi(n >= 2 ? '/products/compare/' : null, { ids })
  const diffOnly = params.get('diff') === '1'
  return (
    <div>
      <PageHeader title={t('Comparer des produits')} crumbs={[{ to: '/produits', label: t('Produits') }, { label: t('Comparaison') }]}
        description={<Rich text={t('Les **différences** sont surlignées.')} />} />
      {n < 2 && (
        <EmptyState icon={ArrowLeftRight} title={t('Choisissez 2 ou 3 produits')} action={<LinkButton to="/produits">{t('Parcourir les produits')}</LinkButton>}>
          {t('Cliquez sur « Comparer » dans la liste des produits ou sur une fiche produit.')}
        </EmptyState>
      )}
      <ErrorState error={error} />
      {loading && n >= 2 && <Spinner />}
      {data && (
        <>
          <div className="mb-3 flex justify-end">
            <Link to={`/comparer?ids=${encodeURIComponent(ids)}${diffOnly ? '' : '&diff=1'}`} replace className="text-sm font-medium text-indigo-700 hover:underline">
              {diffOnly ? t('Afficher toutes les lignes') : t('Afficher seulement les différences')}
            </Link>
          </div>
          <div className="overflow-x-auto rounded-[var(--radius-panel)] border border-line bg-white">
            <table className="w-full min-w-[680px] text-sm">
              <caption className="sr-only">{t('Comparaison de {n} produits', { n: data.products.length })}</caption>
              <thead>
                <tr className="border-b border-line">
                  <th scope="col" className="w-52 p-4 text-start align-bottom text-xs font-medium text-muted">{t('Critère')}</th>
                  {data.products.map((p) => (
                    <th key={p.id} scope="col" className="p-4 text-start align-top" dir="auto">
                      <p className="text-xs font-normal text-muted">{p.company.name}</p>
                      <Link to={`/produits/${encodeURIComponent(p.id)}`} className="text-[15px] font-semibold hover:text-indigo-800 hover:underline">{p.name}</Link>
                      <div className="mt-2 flex items-center gap-2"><StatusBadge status={p.status} />
                        {compare.has(p.id) && <button onClick={() => compare.toggle(p)} className="inline-flex items-center gap-1 text-xs text-muted hover:text-brick-600"><X className="h-3 w-3" aria-hidden />{t('Retirer')}</button>}
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.differences.filter((d) => !diffOnly || d.differs).map((d) => (
                  <tr key={d.field} className={cx('border-b border-line', d.differs && 'bg-saffron-50/60')}>
                    <th scope="row" className="p-4 text-start font-medium text-muted">{t(d.label)}</th>
                    {data.products.map((p) => <td key={p.id} className="p-4 align-top"><Cell v={d.values_by_product[p.id]} field={d.field} /></td>)}
                  </tr>
                ))}
                <tr>
                  <th scope="row" className="p-4 text-start align-top font-medium text-muted">{t('Garanties publiées')}</th>
                  {data.products.map((p) => (
                    <td key={p.id} className="p-4 align-top">
                      {p.coverages.length ? (
                        <ul className="space-y-1">{p.coverages.slice(0, 10).map((c, i) => <li key={i} className="flex gap-1.5" dir="auto"><Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-olive-600" aria-hidden />{c.label || String(c)}</li>)}
                          {p.coverages.length > 10 && <li className="text-muted">{t('et {n} autres', { n: p.coverages.length - 10 })}</li>}</ul>
                      ) : <NotPublished>{p.variants.length ? t('Voir les formules') : t('Non publié')}</NotPublished>}
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}
