import { ExternalLink, ShieldCheck } from 'lucide-react'
import { Link } from 'react-router-dom'
import { ErrorState, PageHeader, Panel, PanelHeader, SkeletonList, StatusBadge, Tag, Rich } from '../components/ui'
import { STATUS } from '../lib/labels'
import { useApi } from '../lib/useApi'
import { useI18n } from '../i18n'

const METHOD = [
  ['Liste des compagnies', "Guide officiel de la FTUSA (Fédération tunisienne des sociétés d'assurances) : 24 compagnies."],
  ['Produits et agences', "Sites officiels des compagnies, page par page, consultés le 5 décembre 2026, dans le respect de leurs conditions d'utilisation et de leurs règles d'accès (robots.txt)."],
  ['Rien d\'inventé', "Une information non publiée reste « Non publié ». Aucune compagnie ne publie ses tarifs."],
  ['Gouvernorats', "Quand une agence ne l'indique pas, il est déduit de son code postal avec la table officielle de La Poste Tunisienne."],
  ['Positions sur la carte', "Les coordonnées manifestement fausses (même point pour des villes différentes) sont retirées. Les agences sans coordonnées sont placées au centre de leur ville et signalées comme telles."],
  ['Autorisation', "Lloyd Tunisien : contenu réutilisé avec l'autorisation de la compagnie."],
]

export default function Sources() {
  const { t, tApi } = useI18n()
  const companies = useApi('/companies/', { page_size: 50 })
  const checks = useApi('/source-checks/')
  return (
    <div>
      <PageHeader title={t('Sources des données')} description={<Rich text={t('Comment les données ont été **collectées**.')} />} />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_1.3fr]">
        <div className="space-y-6">
          <Panel>
            <PanelHeader title={t('Méthode')} />
            <dl className="divide-y divide-line">{METHOD.map(([title, d]) => <div key={title} className="px-5 py-4"><dt className="font-medium">{t(title)}</dt><dd className="mt-1 text-sm text-muted">{t(d)}</dd></div>)}</dl>
          </Panel>
          <Panel>
            <PanelHeader title={t('Niveaux de fiabilité')} />
            <ul className="divide-y divide-line">{Object.keys(STATUS).map((s) => <li key={s} className="flex items-start gap-3 px-5 py-3.5 text-sm"><StatusBadge status={s} className="shrink-0" /><span className="text-muted">{t(STATUS[s].tip)}</span></li>)}</ul>
          </Panel>
        </div>
        <Panel>
          <PanelHeader title={t('Couverture par compagnie')} description={t("Dans l'ordre officiel de la FTUSA.")} />
          <ErrorState error={companies.error} onRetry={companies.reload} />
          {companies.loading ? <div className="p-5"><SkeletonList rows={6} /></div> : companies.data && (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[520px] text-sm">
                <thead><tr className="border-b border-line text-start text-muted"><th className="px-5 py-2.5 text-start font-medium">{t('Compagnie')}</th><th className="px-3 py-2.5 text-end font-medium">{t('Produits')}</th><th className="px-3 py-2.5 text-end font-medium">{t('Agences')}</th><th className="px-5 py-2.5 text-start font-medium">{t('État')}</th></tr></thead>
                <tbody>
                  {companies.data.results.map((c) => (
                    <tr key={c.id} className="border-b border-line last:border-0 align-top">
                      <td className="px-5 py-3"><Link to={`/compagnies/${c.id}`} dir="auto" className="font-medium hover:text-indigo-800 hover:underline">{c.name}</Link></td>
                      <td className="px-3 py-3 text-end tabular">{c.product_count}</td>
                      <td className="px-3 py-3 text-end tabular">{c.agency_count}</td>
                      <td className="px-5 py-3">{c.products_status === 'listed' ? <Tag tone="olive">{t('Référencée')}</Tag> : <span className="text-muted">{tApi(c.not_listed_reason)}</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
      </div>
      <Panel className="mt-6">
        <PanelHeader title={t('Journal des vérifications')} description={checks.data ? t('{n} sources consultées, avec le résultat de chaque vérification.', { n: checks.data.length }) : undefined} />
        <ErrorState error={checks.error} onRetry={checks.reload} />
        {checks.data && (
          <ul className="divide-y divide-line">
            {checks.data.map((s, i) => (
              <li key={i} className="px-5 py-3.5 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <a href={s.url} target="_blank" rel="noreferrer" dir="ltr" className="min-w-0 max-w-full break-all font-medium text-indigo-700 hover:underline">{s.url}<ExternalLink className="ms-1 inline h-3.5 w-3.5 align-[-2px]" aria-hidden /></a>
                  <Tag tone={s.result === 'not collected' ? 'brick' : s.result === 'read' ? 'olive' : 'neutral'}>{s.result}</Tag>
                </div>
                <p className="mt-1 text-muted" dir="auto">{s.detail}</p>
                {s.clause_published && <blockquote dir="auto" className="mt-2 border-s-2 border-saffron-500 ps-3 text-xs italic text-muted">« {s.clause_published} »</blockquote>}
                {s.reuse_permission && <p className="mt-1.5 inline-flex items-center gap-1.5 text-xs font-medium text-olive-700"><ShieldCheck className="h-3.5 w-3.5" aria-hidden />{t('Autorisation :')} <bdi>{s.reuse_permission}</bdi></p>}
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  )
}
