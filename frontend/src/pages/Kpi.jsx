import { DemoNotice, ErrorState, PageHeader, Panel, PanelHeader, Spinner, cx, Rich } from '../components/ui'
import { STATUS } from '../lib/labels'
import { useApi } from '../lib/useApi'
import { useI18n } from '../i18n'

function Bars({ rows, highlight, unit }) {
  const { t } = useI18n()
  const top = Math.max(1, ...rows.map((r) => r.value))
  return (
    <ul className="space-y-2">
      {rows.map((r) => (
        <li key={r.label} className="grid grid-cols-[minmax(7rem,10rem)_1fr_3rem] items-center gap-3 text-sm">
          <span className="truncate" title={t(r.label)}>{t(r.label)}</span>
          <span className="h-2.5 rounded-full bg-canvas" aria-hidden>
            <span className={cx('block h-2.5 rounded-full', highlight?.(r) ? 'bg-saffron-500' : 'bg-indigo-700')} style={{ width: `${Math.max(2, (100 * r.value) / top)}%` }} />
          </span>
          <span className="text-end font-semibold tabular">{r.value}<span className="sr-only"> {unit && t(unit)}</span></span>
        </li>
      ))}
    </ul>
  )
}

function Tile({ value, label }) {
  const { t } = useI18n()
  return <div className="bg-white px-5 py-5"><p className="text-[28px] font-semibold leading-none tabular text-indigo-800" dir="ltr">{value}</p><p className="mt-2 text-sm text-muted">{t(label)}</p></div>
}

export default function Kpi() {
  const { t, tApi } = useI18n()
  const { data: k, loading, error, reload } = useApi('/kpi/')
  if (loading) return <Spinner />
  if (error) return <ErrorState error={error} onRetry={reload} />
  const threshold = Math.max(...k.coverage.least_covered_governorates.map((g) => g.agencies))
  const pos = Object.fromEntries(k.coverage.agencies_by_position.map((p) => [p.code, p.count]))
  const gov = [...k.coverage.agencies_per_governorate].sort((a, b) => b.agencies - a.agencies)
  return (
    <div>
      <PageHeader title={t("Indicateurs d'inclusion")} description={<Rich text={t("Où l'assurance est présente en Tunisie : **chiffres réels** de la base.")} />} />

      <div className="mb-8 grid gap-px overflow-hidden rounded-[var(--radius-panel)] border border-line bg-line sm:grid-cols-2 lg:grid-cols-4">
        <Tile value={k.catalogue.products_total} label="produits référencés" />
        <Tile value={k.coverage.agencies_total} label="agences et points de vente" />
        <Tile value={`${k.catalogue.companies_listed} / ${k.catalogue.companies_listed + k.catalogue.companies_not_listed.length}`} label="organismes avec produits référencés" />
        <Tile value={`${k.catalogue.microinsurance.share_percent} %`} label="de produits de micro-assurance" />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.15fr_1fr]">
        <Panel>
          <PanelHeader title={t('Agences par gouvernorat')} description={t("En safran, les gouvernorats les moins couverts ({x} agences ou moins). {y} agences n'indiquent pas leur gouvernorat.", { x: threshold, y: k.coverage.agencies_without_governorate })} />
          <div className="p-5"><Bars rows={gov.map((g) => ({ label: g.governorate, value: g.agencies }))} highlight={(r) => r.value <= threshold} unit="agences" /></div>
        </Panel>
        <div className="space-y-6">
          <Panel>
            <PanelHeader title={t('Produits par type')} description={t('{n} produits takaful.', { n: k.catalogue.takaful_products })} />
            <div className="p-5"><Bars rows={k.catalogue.products_per_category.map((c) => ({ label: c.label, value: c.count }))} unit="produits" /></div>
          </Panel>
          <Panel>
            <PanelHeader title={t('Localisation des agences')} />
            <div className="p-5"><Bars rows={[{ label: 'Position publiée', value: pos.exact || 0 }, { label: 'Centre de la ville', value: pos.locality || 0 }, { label: 'Non localisée', value: pos.none || 0 }]} unit="agences" /></div>
          </Panel>
        </div>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Panel>
          <PanelHeader title={t('Qualité des données')} description={<Rich text={t('**Incomplet** : source officielle, mais des informations manquent.')} />} />
          <div className="overflow-x-auto p-5">
            <table className="w-full text-sm">
              <thead><tr className="text-start text-muted"><th className="pb-2 text-start font-medium">{t('Données')}</th>{Object.keys(STATUS).map((s) => <th key={s} className="pb-2 text-end font-medium">{t(STATUS[s].label)}</th>)}</tr></thead>
              <tbody>
                {Object.entries(k.data_quality).map(([name, rows]) => {
                  const m = Object.fromEntries(rows.map((r) => [r.code, r.count]))
                  return <tr key={name} className="border-t border-line"><th scope="row" className="py-2.5 text-start font-medium">{t({ companies: 'Compagnies', products: 'Produits', agencies: 'Agences', intermediaries: 'Courtiers' }[name])}</th>{Object.keys(STATUS).map((s) => <td key={s} className="py-2.5 text-end tabular">{m[s] || 0}</td>)}</tr>
                })}
              </tbody>
            </table>
          </div>
        </Panel>
        <Panel>
          <PanelHeader title={t('Utilisation de la plateforme')} />
          <div className="p-5">
            <dl className="grid grid-cols-3 gap-4">
              {[[k.usage.client_profiles, 'profils'], [k.usage.contact_requests, 'demandes de rappel'], [k.usage.recommendation_requests, 'recommandations']].map(([v, l]) => (
                <div key={l}><dt className="text-xs text-muted">{t(l)}</dt><dd className="text-2xl font-semibold tabular text-indigo-800">{v}</dd></div>
              ))}
            </dl>
            {k.usage.recommendation_requests_per_category.length > 0 && <><p className="mb-2 mt-6 text-sm font-medium">{t('Recommandations par type')}</p><Bars rows={k.usage.recommendation_requests_per_category.map((g) => ({ label: g.label, value: g.count }))} /></>}
            {k.usage.client_profiles_per_governorate.length > 0 && <><p className="mb-2 mt-6 text-sm font-medium">{t('Profils par gouvernorat')}</p><Bars rows={k.usage.client_profiles_per_governorate.map((g) => ({ label: g.governorate, value: g.count }))} /></>}
          </div>
        </Panel>
      </div>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Panel>
          <PanelHeader title={t('Compagnies non référencées')} description={t('Leurs produits ne sont pas repris sur la plateforme.')} />
          <ul className="divide-y divide-line">{k.catalogue.companies_not_listed.map((c) => <li key={c.company_id} className="px-5 py-3 text-sm"><p className="font-medium" dir="auto">{c.company}</p><p className="text-muted">{tApi(c.reason)}</p></li>)}</ul>
        </Panel>
        <Panel>
          <PanelHeader title={t('Parcours de démonstration')} />
          <div className="space-y-5 p-5">
            <DemoNotice />
            <div><p className="mb-2 text-sm font-medium">{t('Contrats')}</p>{k.demo.contracts_per_status.length ? <Bars rows={k.demo.contracts_per_status.map((s) => ({ label: s.label, value: s.count }))} /> : <p className="text-sm text-muted">{t('Aucun contrat.')}</p>}</div>
            <div><p className="mb-2 text-sm font-medium">{t('Sinistres')}</p>{k.demo.claims_per_status.length ? <Bars rows={k.demo.claims_per_status.map((s) => ({ label: s.label, value: s.count }))} /> : <p className="text-sm text-muted">{t('Aucun sinistre.')}</p>}</div>
          </div>
        </Panel>
      </div>
    </div>
  )
}
