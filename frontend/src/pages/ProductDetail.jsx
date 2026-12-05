import { AlertTriangle, Check, CircleDashed, FileText, Info, MapPin, Minus, Phone, PhoneCall, Plus } from 'lucide-react'
import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { useCompare } from '../components/CompareContext'
import KashyBadge from '../components/KashyBadge'
import CallAgency from '../components/CallAgency'
import ContactForm from '../components/ContactForm'
import Modal from '../components/Modal'
import { Button, ErrorState, LinkButton, NotPublished, PageHeader, Panel, Phones, SourceLine, Spinner, StatusBadge, Tag, Rich } from '../components/ui'
import { CategoryIcon } from '../lib/icons'
import { categoryLabel, categoryShort, fieldsFr, segmentLabel } from '../lib/labels'
import { useApi } from '../lib/useApi'
import { useI18n } from '../i18n'

const label = (c) => (typeof c === 'string' ? c : c?.label || '')

function Bullets({ items, empty }) {
  if (!items || (Array.isArray(items) && !items.length)) return <NotPublished>{empty}</NotPublished>
  if (!Array.isArray(items)) return <p>{String(items)}</p>
  return (
    <ul className="space-y-2">
      {items.map((x, i) => <li key={i} className="flex gap-2.5"><Check className="mt-1 h-4 w-4 shrink-0 text-olive-600" aria-hidden /><span dir="auto">{label(x)}</span></li>)}
    </ul>
  )
}

function Section({ id, title, children }) {
  return (
    <section id={id} aria-labelledby={`${id}-t`} className="scroll-mt-24 border-t border-line py-7 first:border-t-0 first:pt-0">
      <h2 id={`${id}-t`} className="mb-4 text-lg font-semibold">{title}</h2>
      <div className="text-[15px]">{children}</div>
    </section>
  )
}

function Mark({ c }) {
  const { t } = useI18n()
  if (!c) return <Minus className="mx-auto h-4 w-4 text-slate-300" aria-label={t('Non mentionnée')} />
  if (c.included === false) return <CircleDashed className="mx-auto h-4 w-4 text-slate-400" aria-label={t('Non incluse')} />
  if (c.included === 'optional' || /option/i.test(c.marker || '')) return <span className="text-xs font-semibold text-saffron-600">{t('Option')}</span>
  return <Check className="mx-auto h-5 w-5 text-olive-600" aria-label={t('Incluse')} />
}

function Variants({ variants }) {
  const { t } = useI18n()
  const table = variants.filter((v) => Array.isArray(v.coverages) && v.coverages.length)
  const rows = [...new Set(table.flatMap((v) => v.coverages.map((c) => c.label)))]
  const other = variants.filter((v) => !table.includes(v))
  return (
    <div className="space-y-5">
      {table.length > 0 && (
        <div className="overflow-x-auto rounded-[var(--radius-control)] border border-line">
          <table className="w-full min-w-[520px] text-sm">
            <caption className="sr-only">{t('Garanties incluses par formule')}</caption>
            <thead className="bg-canvas">
              <tr>
                <th scope="col" className="px-4 py-3 text-start font-medium text-muted">{t('Garantie')}</th>
                {table.map((v) => <th key={v.name} scope="col" className="px-3 py-3 text-center font-semibold" dir="auto">{v.name}</th>)}
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r} className="border-t border-line">
                  <th scope="row" className="px-4 py-2.5 text-start font-normal" dir="auto">{r}</th>
                  {table.map((v) => <td key={v.name} className="px-3 py-2.5 text-center"><Mark c={v.coverages.find((x) => x.label === r)} /></td>)}
                </tr>
              ))}
            </tbody>
          </table>
          <p className="flex flex-wrap gap-x-5 gap-y-1 border-t border-line bg-canvas px-4 py-2.5 text-xs text-muted">
            <span className="inline-flex items-center gap-1.5"><Check className="h-3.5 w-3.5 text-olive-600" aria-hidden />{t('Incluse')}</span>
            <span className="inline-flex items-center gap-1.5"><CircleDashed className="h-3.5 w-3.5 text-slate-400" aria-hidden />{t('Non incluse dans cette formule')}</span>
            <span className="inline-flex items-center gap-1.5"><Minus className="h-3.5 w-3.5 text-slate-300" aria-hidden />{t('Non mentionnée')}</span>
          </p>
        </div>
      )}
      {other.length > 0 && (
        <div className="grid gap-3 sm:grid-cols-2">
          {other.map((v) => (
            <div key={v.name} className="rounded-[var(--radius-control)] border border-line p-4">
              <p className="font-semibold" dir="auto">{v.name}</p>
              <p className="mt-1 text-sm" dir="auto">{v.coverages_published || <NotPublished>{t('Garanties non détaillées')}</NotPublished>}</p>
              {[['optional_coverages_published', 'En option'], ['ceiling_published', 'Plafond'], ['territory_published', 'Territoire'], ['payout', 'Versement']].map(([k, l]) => v.raw?.[k] && (
                <p key={k} className="mt-1.5 text-sm"><span className="text-muted">{t(l)} : </span><bdi>{label(v.raw[k]) || String(v.raw[k])}</bdi></p>
              ))}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default function ProductDetail() {
  const { t, lang } = useI18n()
  const { id } = useParams()
  const { data: p, loading, error, reload } = useApi(`/products/${encodeURIComponent(id)}/`)
  const [contact, setContact] = useState(false)
  const [calling, setCalling] = useState(false)
  const compare = useCompare()
  if (loading) return <Spinner />
  if (error) return <><PageHeader title={t('Produit')} crumbs={[{ to: '/produits', label: t('Produits') }, { label: t('Introuvable') }]} /><ErrorState error={error} onRetry={reload} /></>
  const claims = p.claims || {}
  const claimDocs = Object.entries(claims).filter(([k, v]) => k.startsWith('documents') && Array.isArray(v)).flatMap(([, v]) => v)
  const inCompare = compare.has(p.id)
  const nav = [
    ['garanties', t('Garanties')], p.variants.length && ['formules', t('Formules')], ['exclusions', t('Exclusions')],
    ['eligibilite', t('Éligibilité')], ['souscrire', t('Souscrire')], ['sinistre', t('Sinistre')], ['sources', t('Sources')],
  ].filter(Boolean)

  return (
    <div>
      <PageHeader crumbs={[{ to: '/produits', label: t('Produits') }, { to: `/produits?category=${p.category}`, label: t(categoryShort(p.category)) }, { label: <bdi>{p.name}</bdi> }]}
        title={<bdi>{p.name}</bdi>}
        description={<span className="flex flex-wrap items-center gap-2"><bdi>{p.company.name}</bdi><StatusBadge status={p.status} /></span>} />

      <div className="grid grid-cols-1 gap-8 lg:grid-cols-[1fr_340px]">
        <div className="min-w-0">
          <div className="mb-6 flex flex-wrap gap-1.5">
            <Tag><CategoryIcon code={p.category} className="h-3.5 w-3.5" />{t(categoryLabel(p.category))}</Tag>
            {p.subcategory_published && <Tag tone="neutral"><bdi>{p.subcategory_published}</bdi></Tag>}
            {p.segments.map((s) => <Tag key={s} tone="neutral">{t(segmentLabel(s))}</Tag>)}
            {p.is_microinsurance && <Tag tone="saffron">{t('Micro-assurance')}</Tag>}
            {p.is_takaful && <Tag tone="olive">{t('Takaful')}</Tag>}
            {p.kashy_compatible && <KashyBadge />}
          </div>
          <p className="max-w-3xl text-[16px] leading-relaxed" dir="auto">{p.description || <NotPublished>{t('La compagnie ne publie pas de description pour ce produit.')}</NotPublished>}</p>
          {lang !== 'fr' && <p className="mt-2 text-xs text-muted">{t('Les informations des compagnies sont affichées telles qu\'elles sont publiées, en français.')}</p>}

          <dl aria-label={t("L'essentiel")} className="mt-6 grid grid-cols-2 gap-px overflow-hidden rounded-[var(--radius-panel)] border border-line bg-line sm:grid-cols-4">
            {[
              [t('Pour qui'), p.segments.length ? p.segments.map((s) => t(segmentLabel(s))).join(', ') : t('Non publié')],
              [t('Formules'), p.variants.length ? t(p.variants.length > 1 ? '{n} formules' : '{n} formule', { n: p.variants.length }) : t('Non publié')],
              [t('Prix'), t('Sur devis en agence')],
              [t('Déclarer un sinistre'), claims.deadline_published ? <bdi>{claims.deadline_published}</bdi> : t('Non publié')],
            ].map(([k, v]) => (
              <div key={k} className="bg-white px-4 py-3">
                <dt className="text-xs text-muted">{k}</dt>
                <dd className="mt-0.5 text-[15px] font-semibold leading-snug text-ink">{v}</dd>
              </div>
            ))}
          </dl>

          <nav aria-label={t('Sections du produit')} className="sticky top-16 z-10 -mx-4 mt-8 overflow-x-auto border-b border-line bg-canvas/95 px-4 backdrop-blur sm:mx-0 sm:px-0">
            <ul className="flex gap-5 text-sm font-medium text-muted">
              {nav.map(([a, l]) => <li key={a}><a href={`#${a}`} className="block whitespace-nowrap py-3 hover:text-indigo-800">{l}</a></li>)}
            </ul>
          </nav>

          <Panel className="mt-6 p-5 sm:p-7">
            <Section id="garanties" title={t('Ce qui est couvert')}>
              <Bullets items={p.coverages} empty={p.variants.length ? t('Les garanties sont détaillées par formule, ci-dessous.') : t('Garanties non détaillées par la compagnie.')} />
              {p.optional_coverages?.length > 0 && <><h3 className="mb-2 mt-5 text-sm font-semibold text-muted">{t('En option')}</h3><Bullets items={p.optional_coverages} /></>}
              {p.advantages_published?.length > 0 && <><h3 className="mb-2 mt-5 text-sm font-semibold text-muted">{t('Avantages annoncés par la compagnie')}</h3><Bullets items={p.advantages_published} /></>}
            </Section>
            {p.variants.length > 0 && <Section id="formules" title={t('Formules disponibles ({n})', { n: p.variants.length })}><Variants variants={p.variants} /></Section>}
            <Section id="exclusions" title={t('Exclusions et limites')}>
              {p.exclusions?.length ? <ul className="space-y-2">{p.exclusions.map((x, i) => <li key={i} className="flex gap-2.5"><Minus className="mt-1 h-4 w-4 shrink-0 text-brick-600" aria-hidden /><span dir="auto">{label(x)}</span></li>)}</ul>
                : <NotPublished>{<Rich text={t('**Exclusions non publiées** : demandez-les en agence.')} />}</NotPublished>}
            </Section>
            <Section id="eligibilite" title={t('Qui peut souscrire')}>
              {p.eligibility ? <p dir="auto">{p.eligibility}</p> : <NotPublished>{t("Conditions d'éligibilité non publiées.")}</NotPublished>}
              {p.segment_published && <p className="mt-2 text-sm text-muted">{t('Public visé selon la compagnie :')} <bdi>{p.segment_published}</bdi></p>}
            </Section>
            <Section id="souscrire" title={t('Comment souscrire')}>
              <div className="grid gap-6 sm:grid-cols-2">
                <div><h3 className="mb-2 text-sm font-semibold text-muted">{t('Pièces à fournir')}</h3><Bullets items={p.subscription_documents} empty={t('Non publiées.')} /></div>
                <div><h3 className="mb-2 text-sm font-semibold text-muted">{t('Où souscrire')}</h3><Bullets items={p.subscription?.channels} empty={t('Non précisé.')} /></div>
              </div>
              {p.subscription?.general_conditions_pdf && <LinkButton href={p.subscription.general_conditions_pdf} variant="secondary" size="sm" icon={FileText} className="mt-4">{t('Conditions générales (PDF)')}</LinkButton>}
            </Section>
            <Section id="sinistre" title={t('En cas de sinistre')}>
              {p.claims ? (
                <div className="space-y-4">
                  {claims.steps?.length > 0 && (
                    <ol className="space-y-3">
                      {claims.steps.map((s, i) => (
                        <li key={i} className="flex gap-3"><span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-indigo-50 text-xs font-semibold text-indigo-800">{i + 1}</span><span dir="auto">{s}</span></li>
                      ))}
                    </ol>
                  )}
                  {claims.published && !claims.steps && <Bullets items={claims.published} />}
                  <dl className="grid gap-3 text-sm sm:grid-cols-2">
                    {claims.deadline_published && <div><dt className="text-muted">{t('Délai de déclaration')}</dt><dd className="font-semibold" dir="auto">{claims.deadline_published}</dd></div>}
                    {claims.assistance_phone && <div><dt className="text-muted">{t('Assistance')}</dt><dd><Phones phones={[claims.assistance_phone]} /></dd></div>}
                  </dl>
                  {claimDocs.length > 0 && <div><h3 className="mb-2 text-sm font-semibold text-muted">{t('Documents à fournir')}</h3><Bullets items={claimDocs} /></div>}
                </div>
              ) : <NotPublished>{t("Procédure non publiée : renseignez-vous auprès de l'agence.")}</NotPublished>}
            </Section>
            {p.other_sections_published?.length > 0 && (
              <details className="border-t border-line py-6">
                <summary className="cursor-pointer font-semibold text-indigo-800">{t('Autres informations publiées sur la page de la compagnie')}</summary>
                <div className="mt-4 space-y-4 text-sm" dir="auto">{p.other_sections_published.map((s, i) => <div key={i}>{s.title && <p className="mb-1 font-semibold">{s.title}</p>}<ul className="list-disc space-y-1 ps-5 text-muted">{(s.lines || []).map((l, j) => <li key={j}>{l}</li>)}</ul></div>)}</div>
              </details>
            )}
            <Section id="sources" title={t('Sources et fiabilité')}>
              <ul className="space-y-1.5">{p.sources.map((s, i) => <li key={i}><SourceLine url={s.url} date={s.consulted_on} /></li>)}</ul>
              {p.documents_pdf?.length > 0 && <p className="mt-3 flex flex-wrap gap-3 text-sm">{p.documents_pdf.map((d, i) => <a key={i} href={d} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-indigo-700 hover:underline"><FileText className="h-4 w-4" aria-hidden />{t('Document {n}', { n: i + 1 })}</a>)}</p>}
              {p.missing_fields?.length > 0 && <p className="mt-3 text-sm text-muted">{t('Non publié par la compagnie : {x}.', { x: fieldsFr(p.missing_fields, t) })}</p>}
              {p.conflicts?.length > 0 && <p className="mt-3 flex gap-2 text-sm text-[#8a5410]"><AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />{t('{n} incohérence(s) relevée(s) entre les pages de la compagnie : à confirmer en agence.', { n: p.conflicts.length })}</p>}
            </Section>
          </Panel>
        </div>

        <aside className="lg:sticky lg:top-24 lg:self-start" aria-label={t('Actions')}>
          <Panel className="p-5">
            <p className="font-semibold">{t('Intéressé par ce produit ?')}</p>
            <p className="mt-1 text-sm text-muted"><Rich text={t('**Appelez une agence** {company} pour un devis, ou laissez votre numéro.', { company: p.company.name })} /></p>
            <Button className="mt-4 w-full" size="lg" icon={Phone} onClick={() => setCalling(true)}>{t('Appeler une agence')}</Button>
            <Button variant="secondary" className="mt-2 w-full" icon={PhoneCall} onClick={() => setContact(true)}>{t('Être rappelé')}</Button>
            <Button variant="secondary" className="mt-2 w-full" icon={inCompare ? Check : Plus} disabled={!inCompare && compare.full} onClick={() => compare.toggle(p)}>
              {inCompare ? t('Dans la comparaison') : t('Ajouter à la comparaison')}
            </Button>
            <LinkButton to={`/agences?company=${p.company.id}`} variant="ghost" icon={MapPin} className="mt-2 w-full">{t('Agences {company}', { company: p.company.name })}</LinkButton>
            <div className="mt-5 flex gap-2.5 rounded-[var(--radius-control)] bg-saffron-50 p-3 text-sm">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-saffron-600" aria-hidden />
              <p>{p.pricing?.published ? t('Tarif publié par la compagnie.') : <Rich text={t('**Prix non publié** : il est calculé en agence.')} />}</p>
            </div>
          </Panel>
          <LinkButton to={`/compagnies/${p.company.id}`} variant="ghost" size="sm" className="mt-3">{t('Voir la fiche {company}', { company: p.company.name })}</LinkButton>
        </aside>
      </div>

      {calling && <Modal title={t('Appeler une agence {company}', { company: p.company.name })} description={t('Choisissez votre gouvernorat, puis appelez directement l\'agence.')} onClose={() => setCalling(false)}><CallAgency company={p.company} /></Modal>}
      {contact && <Modal title={t('Être rappelé')} description={`${p.name}, ${p.company.name}`} onClose={() => setContact(false)}><ContactForm product={p} onClose={() => setContact(false)} /></Modal>}
    </div>
  )
}
