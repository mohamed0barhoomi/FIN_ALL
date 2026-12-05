import { ExternalLink, Info, Mail, MapPin, Phone } from 'lucide-react'
import { useState } from 'react'
import { useParams } from 'react-router-dom'
import AgencyCard from '../components/AgencyCard'
import ProductCard from '../components/ProductCard'
import { EmptyState, ErrorState, Field, LinkButton, NotPublished, PageHeader, Pagination, Panel, Phones, Select, SkeletonList, SourceLine, Spinner, StatusBadge, cx, Rich } from '../components/ui'
import { GOVERNORATES } from '../lib/labels'
import { useApi } from '../lib/useApi'
import { useI18n } from '../i18n'

export default function CompanyDetail() {
  const { t, tApi } = useI18n()
  const { id } = useParams()
  const c = useApi(`/companies/${encodeURIComponent(id)}/`)
  const [tab, setTab] = useState('produits')
  const [gov, setGov] = useState('')
  const [page, setPage] = useState(1)
  const [agPage, setAgPage] = useState(1)
  const listed = c.data?.products_status === 'listed'
  const products = useApi(listed ? '/products/' : null, { company: id, page })
  const agencies = useApi(listed ? '/agencies/' : null, { company: id, governorate: gov, page: agPage })
  if (c.loading) return <Spinner />
  if (c.error) return <><PageHeader title={t('Compagnie')} crumbs={[{ to: '/compagnies', label: t('Compagnies') }, { label: t('Introuvable') }]} /><ErrorState error={c.error} /></>
  const d = c.data
  return (
    <div>
      <PageHeader crumbs={[{ to: '/compagnies', label: t('Compagnies') }, { label: <bdi>{d.name}</bdi> }]} title={<bdi>{d.name}</bdi>}
        description={<span className="flex flex-wrap items-center gap-2">{d.legal_name && d.legal_name !== d.name && <bdi>{d.legal_name}</bdi>}<StatusBadge status={d.status} /></span>}
        actions={d.website && <LinkButton href={d.website} variant="secondary">{t('Site officiel')}</LinkButton>} />

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-[320px_1fr]">
        <aside className="space-y-4 lg:sticky lg:top-24 lg:self-start">
          <Panel className="p-5">
            <h2 className="font-semibold">{t('Coordonnées')}</h2>
            <dl className="mt-4 space-y-3 text-sm">
              <div className="flex gap-2.5"><dt><MapPin className="mt-0.5 h-4 w-4 text-muted" aria-label={t('Siège')} /></dt><dd dir="auto">{d.head_office_address || <NotPublished>{t('Siège non publié')}</NotPublished>}</dd></div>
              <div className="flex gap-2.5"><dt><Phone className="mt-0.5 h-4 w-4 text-muted" aria-label={t('Téléphone')} /></dt><dd><Phones phones={d.phones} /></dd></div>
              <div className="flex gap-2.5"><dt><Mail className="mt-0.5 h-4 w-4 text-muted" aria-label={t('E-mail')} /></dt><dd className="min-w-0 break-all">{d.email ? <a href={`mailto:${d.email}`} dir="ltr" className="text-indigo-700 hover:underline">{d.email}</a> : <NotPublished />}</dd></div>
            </dl>
            {d.activity_published && <p className="mt-4 border-t border-line pt-4 text-sm text-muted" dir="auto">{d.activity_published}</p>}
            <div className="mt-4 space-y-1 border-t border-line pt-4">{d.sources.map((s, i) => <div key={i}><SourceLine url={s.url} date={s.consulted_on} /></div>)}</div>
          </Panel>
          {listed && (
            <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-[var(--radius-panel)] border border-line bg-line">
              <div className="bg-white p-4"><dt className="text-xs text-muted">{t('Produits')}</dt><dd className="text-2xl font-semibold tabular text-indigo-800">{d.product_count}</dd></div>
              <div className="bg-white p-4"><dt className="text-xs text-muted">{t('Agences')}</dt><dd className="text-2xl font-semibold tabular text-indigo-800">{d.agency_count}</dd></div>
            </dl>
          )}
        </aside>

        <div className="min-w-0">
          {!listed ? (
            <Panel className="p-6">
              <div className="flex gap-3">
                <Info className="mt-0.5 h-5 w-5 shrink-0 text-saffron-600" aria-hidden />
                <div>
                  <h2 className="font-semibold">{t('Produits non référencés sur FinAll')}</h2>
                  <p className="mt-1 text-sm text-muted">{tApi(d.not_listed_reason)}</p>
                  {d.website && <a href={d.website} target="_blank" rel="noreferrer" className="mt-4 inline-flex items-center gap-1.5 text-sm font-semibold text-indigo-700 hover:underline">{t('Voir les produits sur le site officiel')} <ExternalLink className="h-4 w-4" aria-hidden /></a>}
                </div>
              </div>
            </Panel>
          ) : (
            <>
              <div role="tablist" aria-label={t('Contenu de la fiche')} className="mb-5 flex gap-1 border-b border-line">
                {[['produits', t('Produits ({n})', { n: d.product_count })], ['agences', t('Agences ({n})', { n: d.agency_count })]].map(([k, l]) => (
                  <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
                    className={cx('-mb-px border-b-2 px-4 py-2.5 text-sm font-semibold', tab === k ? 'border-indigo-800 text-indigo-800' : 'border-transparent text-muted hover:text-ink')}>{l}</button>
                ))}
              </div>
              {tab === 'produits' ? (
                <div role="tabpanel">
                  <ErrorState error={products.error} onRetry={products.reload} />
                  {products.loading ? <SkeletonList /> : products.data && (
                    <><div className="space-y-3">{products.data.results.map((p) => <ProductCard key={p.id} product={p} />)}</div>
                      <Pagination page={page} count={products.data.count} onPage={setPage} /></>
                  )}
                </div>
              ) : (
                <div role="tabpanel">
                  {d.agency_count === 0 ? <EmptyState icon={MapPin} title={t('Aucune agence publiée')}>{<Rich text={t("Produits vendus par d'autres réseaux (ex. **agences bancaires**).")} />}</EmptyState> : (
                    <>
                      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
                        <Field label={t('Gouvernorat')} className="w-60">{(a) => <Select {...a} value={gov} onChange={(e) => { setGov(e.target.value); setAgPage(1) }} placeholder={t('Tous les gouvernorats')} options={GOVERNORATES.map((g) => ({ value: g, label: t(g) }))} />}</Field>
                        <LinkButton to={`/agences?company=${d.id}${gov ? `&governorate=${encodeURIComponent(gov)}` : ''}`} variant="secondary" icon={MapPin}>{t('Voir sur la carte')}</LinkButton>
                      </div>
                      <ErrorState error={agencies.error} onRetry={agencies.reload} />
                      {agencies.loading ? <SkeletonList /> : agencies.data && (agencies.data.count === 0
                        ? <EmptyState icon={MapPin} title={t('Aucune agence dans ce gouvernorat')} />
                        : <><div className="grid gap-3 md:grid-cols-2">{agencies.data.results.map((a) => <AgencyCard key={a.id} agency={a} compact />)}</div>
                          <Pagination page={agPage} count={agencies.data.count} onPage={setAgPage} /></>)}
                    </>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  )
}
