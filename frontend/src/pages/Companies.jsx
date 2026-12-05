import { Building2, ExternalLink } from 'lucide-react'
import { Link } from 'react-router-dom'
import { ErrorState, PageHeader, SkeletonList, StatusBadge, Tag, Rich } from '../components/ui'
import { useApi } from '../lib/useApi'
import { useI18n } from '../i18n'

const PROVIDER_TYPES = { microfinance: 'Microfinance', mutual: 'Mutuelle', bank: 'Banque', postal: 'Poste', public_programme: 'Programme public', insurtech: 'Insurtech' }

function CompanyCard({ c }) {
  const { t } = useI18n()
  return (
    <Link to={`/compagnies/${c.id}`} className="flex h-full flex-col rounded-[var(--radius-panel)] border border-line bg-white p-5 hover:border-indigo-600/50">
                    <div className="flex items-start gap-3">
                      <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700"><Building2 className="h-5 w-5" aria-hidden /></span>
                      <div className="min-w-0 flex-1"><p className="font-semibold leading-snug" dir="auto">{c.name}</p><p className="text-xs text-muted">{c.governorate ? t(c.governorate) : t('Siège non publié')}</p></div>
                      {PROVIDER_TYPES[c.provider_type] ? <Tag tone="olive">{t(PROVIDER_TYPES[c.provider_type])}</Tag> : <StatusBadge status={c.status} />}
                    </div>
                    <dl className="mt-4 grid grid-cols-2 gap-3 border-t border-line pt-4">
                      <div><dt className="text-xs text-muted">{t('Produits')}</dt><dd className="text-lg font-semibold tabular">{c.product_count}</dd></div>
                      <div><dt className="text-xs text-muted">{t('Agences')}</dt><dd className="text-lg font-semibold tabular">{c.agency_count}</dd></div>
                    </dl>
                  </Link>
  )
}

export default function Companies() {
  const { t, tApi } = useI18n()
  const { data, loading, error, reload } = useApi('/companies/', { page_size: 50 })
  const ftusa = data?.results.filter((c) => c.ftusa_order != null) || []
  const listed = ftusa.filter((c) => c.products_status === 'listed')
  const other = ftusa.filter((c) => c.products_status !== 'listed')
  const partners = data?.results.filter((c) => c.ftusa_order == null) || []
  return (
    <div>
      <PageHeader title={t("Compagnies d'assurance")} description={<Rich text={t("Les **24 compagnies** d'assurance de Tunisie (FTUSA), plus **{n} organismes** de microfinance et mutuelles.", { n: partners.length })} />} />
      <ErrorState error={error} onRetry={reload} />
      {loading ? <SkeletonList rows={6} /> : data && (
        <div className="space-y-10">
          <section aria-labelledby="h-listed">
            <h2 id="h-listed" className="mb-4 text-lg font-semibold">{t('Produits référencés')} <span className="font-normal text-muted tabular">({listed.length})</span></h2>
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {listed.map((c) => <li key={c.id}><CompanyCard c={c} /></li>)}
            </ul>
          </section>
          {partners.length > 0 && (
            <section aria-labelledby="h-partners">
              <h2 id="h-partners" className="text-lg font-semibold">{t('Microfinance et mutuelles')} <span className="font-normal text-muted tabular">({partners.length})</span></h2>
              <p className="mb-4 mt-1 text-sm text-muted"><Rich text={t("Ils distribuent de la **micro-assurance**, souvent avec un assureur partenaire.")} /></p>
              <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{partners.map((c) => <li key={c.id}><CompanyCard c={c} /></li>)}</ul>
            </section>
          )}
          <section aria-labelledby="h-other">
            <h2 id="h-other" className="text-lg font-semibold">{t('Produits non référencés')} <span className="font-normal text-muted tabular">({other.length})</span></h2>
            <p className="mb-4 mt-1 text-sm text-muted">{<Rich text={t('Produits non repris ici : voir leur **site officiel**.')} />}</p>
            <ul className="divide-y divide-line overflow-hidden rounded-[var(--radius-panel)] border border-line bg-white">
              {other.map((c) => (
                <li key={c.id} className="flex flex-wrap items-center gap-3 px-5 py-4">
                  <div className="min-w-0 flex-1">
                    <Link to={`/compagnies/${c.id}`} className="font-semibold hover:text-indigo-800 hover:underline">{c.name}</Link>
                    <p className="text-sm text-muted">{tApi(c.not_listed_reason)}</p>
                  </div>
                  <Tag tone="neutral">{t('Non référencée')}</Tag>
                  {c.website && <a href={c.website} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-sm font-semibold text-indigo-700 hover:underline">{t('Site officiel')}<ExternalLink className="h-3.5 w-3.5" aria-hidden /></a>}
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}
    </div>
  )
}
