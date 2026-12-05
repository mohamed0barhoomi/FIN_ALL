import KashyBadge from '../components/KashyBadge'
import { ArrowLeft, Check, ChevronDown, CircleAlert, MapPin, PhoneCall, RotateCcw, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { Button, ErrorState, Field, Input, LinkButton, PageHeader, Panel, Select, StatusBadge, Tag, cx, Rich } from '../components/ui'
import { api } from '../lib/api'
import { CategoryIcon } from '../lib/icons'
import { CATEGORIES, GOVERNORATES, INCOME_FREQUENCIES, SEGMENTS, categoryShort, segmentLabel } from '../lib/labels'
import { load } from '../lib/storage'
import { useApi } from '../lib/useApi'
import { useI18n } from '../i18n'

const CRITERIA = {
  category: "Type d'assurance demandé", segment: 'Adapté à votre profil', open_to_individuals: 'Ouvert aux particuliers', local_agency: 'Agence dans votre gouvernorat',
  microinsurance: 'Micro-assurance', age: 'Âge compatible', coverages_published: 'Garanties publiées', documents_published: 'Pièces publiées', claims_published: 'Procédure sinistre publiée',
}
const STEPS = ['Votre besoin', 'Votre situation', 'Propositions']

function Stepper({ step }) {
  const { t } = useI18n()
  return (
    <ol className="mb-8 flex items-center gap-2 sm:gap-4" aria-label={t('Étapes')}>
      {STEPS.map((s, i) => (
        <li key={s} className="flex flex-1 items-center gap-2 sm:gap-3" aria-current={i === step ? 'step' : undefined}>
          <span className={cx('flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-semibold',
            i < step ? 'bg-olive-600 text-white' : i === step ? 'bg-indigo-800 text-white' : 'bg-white text-muted ring-1 ring-line')}>
            {i < step ? <Check className="h-4 w-4" aria-hidden /> : i + 1}
          </span>
          <span className={cx('hidden text-sm font-medium sm:block', i === step ? 'text-ink' : 'text-muted')}>{t(s)}</span>
          {i < STEPS.length - 1 && <span className={cx('h-px flex-1', i < step ? 'bg-olive-600' : 'bg-line')} aria-hidden />}
        </li>
      ))}
    </ol>
  )
}

function Result({ r, rank, governorate }) {
  const { t, tApi } = useI18n()
  const [open, setOpen] = useState(rank === 1)
  const max = 15
  return (
    <Panel as="article" className="overflow-hidden">
      <div className="flex flex-wrap items-start gap-4 p-5">
        <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700"><CategoryIcon code={r.category} /></span>
        <div className="min-w-0 flex-1">
          <p className="text-sm text-muted" dir="auto">{r.company_name}</p>
          <h3 className="text-[17px] font-semibold leading-snug" dir="auto"><Link to={`/produits/${encodeURIComponent(r.product_id)}`} className="hover:text-indigo-800 hover:underline">{r.name}</Link></h3>
          <div className="mt-2 flex flex-wrap gap-1.5"><Tag>{t(categoryShort(r.category))}</Tag>{r.is_microinsurance && <Tag tone="saffron">{t('Micro-assurance')}</Tag>}{r.kashy_compatible && <KashyBadge />}<StatusBadge status={r.status} /></div>
        </div>
        <div className="w-28 text-end">
          <p className="text-2xl font-semibold tabular text-indigo-800">{r.score}<span className="text-sm font-normal text-muted"> {t('pts')}</span></p>
          <div className="mt-1.5 h-1.5 rounded-full bg-indigo-50" aria-hidden><div className="h-1.5 rounded-full bg-indigo-800" style={{ width: `${Math.min(100, (100 * r.score) / max)}%` }} /></div>
          {rank === 1 && <p className="mt-1.5 text-xs font-semibold text-olive-700">{t('Meilleure correspondance')}</p>}
        </div>
      </div>
      <div className="grid gap-5 border-t border-line bg-canvas/60 p-5 md:grid-cols-2">
        <div>
          <p className="text-sm font-semibold text-olive-700">{t('Pourquoi ce produit')}</p>
          <ul className="mt-2 space-y-1.5 text-sm">{r.reasons.map((x, j) => <li key={j} className="flex gap-2"><Check className="mt-0.5 h-4 w-4 shrink-0 text-olive-600" aria-hidden /><span>{tApi(x)}</span></li>)}</ul>
        </div>
        <div>
          <p className="text-sm font-semibold text-[#8a5410]">{t("À vérifier avec l'agence")}</p>
          {r.to_verify.length ? (
            <ul className="mt-2 space-y-1.5 text-sm">
              {(open ? r.to_verify : r.to_verify.slice(0, 2)).map((x, j) => <li key={j} className="flex gap-2"><CircleAlert className="mt-0.5 h-4 w-4 shrink-0 text-saffron-600" aria-hidden /><span>{tApi(x)}</span></li>)}
            </ul>
          ) : <p className="mt-2 text-sm text-muted">{t('Rien de particulier.')}</p>}
          {r.to_verify.length > 2 && <button onClick={() => setOpen(!open)} className="mt-2 inline-flex items-center gap-1 text-sm font-medium text-indigo-700"><ChevronDown className={cx('h-4 w-4 transition-transform', open && 'rotate-180')} aria-hidden />{open ? t('Moins') : t('{n} de plus', { n: r.to_verify.length - 2 })}</button>}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2 border-t border-line px-5 py-3">
        <details className="me-auto text-xs text-muted">
          <summary className="cursor-pointer font-medium">{t('Détail du score')}</summary>
          <ul className="mt-2 flex flex-wrap gap-1.5">{r.score_breakdown.map((b) => <li key={b.criterion}><Tag tone="neutral">{t(CRITERIA[b.criterion] || b.criterion)} <bdi>+{b.points}</bdi></Tag></li>)}</ul>
        </details>
        <LinkButton to={`/agences?company=${r.company_id}${governorate ? `&governorate=${encodeURIComponent(governorate)}` : ''}`} variant="ghost" size="sm" icon={MapPin}>
          {r.local_agencies ? t(r.local_agencies > 1 ? '{n} agences près de vous' : '{n} agence près de vous', { n: r.local_agencies }) : t('Agences')}
        </LinkButton>
        <LinkButton to={`/produits/${encodeURIComponent(r.product_id)}`} size="sm">{t('Voir le produit')}</LinkButton>
      </div>
    </Panel>
  )
}

export default function Recommendation() {
  const { t, tApi } = useI18n()
  const [params] = useSearchParams()
  const [step, setStep] = useState(0)
  const [form, setForm] = useState({ category: params.get('category') || '', need: '', governorate: '', activity: '', segment: '', income_frequency: '', age: '' })
  const [phone, setPhone] = useState(() => load('finall.phone', ''))
  const [state, setState] = useState({ loading: false, error: null, data: null })
  const scoring = useApi('/recommendations/scoring/')
  const up = (k) => (e) => setForm({ ...form, [k]: e.target.value })

  const run = async (usePhone) => {
    setState({ loading: true, error: null, data: null })
    const body = Object.fromEntries(Object.entries(form).filter(([, v]) => v !== ''))
    if (body.age) body.age = Number(body.age)
    if (usePhone) body.phone = phone
    body.limit = 8
    try {
      const data = await api('/recommendations/', { method: 'POST', body })
      setState({ loading: false, error: null, data })
      setStep(2)
      window.scrollTo({ top: 0, behavior: 'smooth' })
    } catch (error) { setState({ loading: false, error, data: null }) }
  }
  const d = state.data

  return (
    <div>
      <PageHeader title={t('Trouver mon assurance')} description={<Rich text={t("**Quelques questions**, puis des propositions expliquées. **Rien n'est enregistré** sans votre accord.")} />} />
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-[1fr_300px]">
        <div className="min-w-0">
          <Stepper step={step} />

          {step === 0 && (
            <Panel className="p-5 sm:p-7">
              <fieldset>
                <legend className="text-lg font-semibold">{t('Que voulez-vous protéger ?')}</legend>
                <p className="mt-1 text-sm text-muted">{t('Choisissez un type, ou passez si vous ne savez pas encore.')}</p>
                <div className="mt-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {CATEGORIES.map((c) => {
                    const on = form.category === c.code
                    return (
                      <label key={c.code} className={cx('flex cursor-pointer flex-col rounded-[var(--radius-control)] border p-4 transition-colors has-[:focus-visible]:ring-3 has-[:focus-visible]:ring-saffron-500',
                        on ? 'border-indigo-800 bg-indigo-50' : 'border-line bg-white hover:border-indigo-600/50')}>
                        <input type="radio" name="category" value={c.code} checked={on} onChange={() => setForm({ ...form, category: on ? '' : c.code })} onClick={() => on && setForm({ ...form, category: '' })} className="sr-only" />
                        <span className={cx('flex h-9 w-9 items-center justify-center rounded-lg', on ? 'bg-indigo-800 text-white' : 'bg-indigo-50 text-indigo-700')}><CategoryIcon code={c.code} /></span>
                        <span className="mt-3 text-sm font-semibold">{t(c.label)}</span>
                        <span className="mt-0.5 text-xs leading-snug text-muted">{t(c.hint)}</span>
                      </label>
                    )
                  })}
                </div>
              </fieldset>
              <Field label={t('Votre besoin en quelques mots')} hint={t('Facultatif. Ex. protéger ma récolte contre la grêle')} className="mt-6">
                {(a) => <Input {...a} value={form.need} onChange={up('need')} />}
              </Field>
              <div className="mt-6 flex justify-end gap-2 border-t border-line pt-5">
                <Button onClick={() => setStep(1)}>{form.category ? t('Continuer') : t('Passer cette étape')}</Button>
              </div>
            </Panel>
          )}

          {step === 1 && (
            <Panel className="p-5 sm:p-7">
              <h2 className="text-lg font-semibold">{t('Votre situation')}</h2>
              <p className="mt-1 text-sm text-muted">{<Rich text={t('Tout est **facultatif**.')} />}</p>
              <div className="mt-5 grid gap-4 sm:grid-cols-2">
                <Field label={t('Gouvernorat')} hint={t('Pour trouver les agences proches')}>{(a) => <Select {...a} value={form.governorate} onChange={up('governorate')} placeholder={t('Choisir')} options={GOVERNORATES.map((g) => ({ value: g, label: t(g) }))} />}</Field>
                <Field label={t('Activité')} hint={t('Ex. agriculteur, commerçante, chauffeur de taxi')}>{(a) => <Input {...a} value={form.activity} onChange={up('activity')} />}</Field>
                <Field label={t('Vous êtes plutôt')} hint={t('Sinon, déduit de votre activité')}>{(a) => <Select {...a} value={form.segment} onChange={up('segment')} placeholder={t('Déduire de mon activité')} options={SEGMENTS.map((s) => ({ value: s.code, label: t(s.label) }))} />}</Field>
                <Field label={t('Vos revenus arrivent')}>{(a) => <Select {...a} value={form.income_frequency} onChange={up('income_frequency')} placeholder={t('Choisir')} options={INCOME_FREQUENCIES.map((f) => ({ value: f.code, label: t(f.label) }))} />}</Field>
                <Field label={t('Âge')} hint={t("Certaines assurances ont une limite d'âge")}>{(a) => <Input {...a} type="number" min="0" max="120" inputMode="numeric" value={form.age} onChange={up('age')} />}</Field>
              </div>
              <ErrorState error={state.error} />
              <div className="mt-6 flex flex-col-reverse gap-2 border-t border-line pt-5 sm:flex-row sm:items-center">
                <Button variant="ghost" onClick={() => setStep(0)}><ArrowLeft className="h-4 w-4 rtl:-scale-x-100" aria-hidden />{t('Retour')}</Button>
                <span className="sm:ms-auto" />
                <Button size="lg" icon={Sparkles} loading={state.loading} onClick={() => run(false)}>{t('Voir mes propositions')}</Button>
              </div>
              <div className="mt-5 rounded-[var(--radius-control)] bg-canvas p-4">
                <p className="text-sm font-medium">{t('Vous avez déjà un profil FinAll ?')}</p>
                <div className="mt-2 flex flex-wrap gap-2">
                  <Input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder={t('Votre téléphone')} inputMode="tel" dir="ltr" aria-label={t('Téléphone du profil')} className="max-w-[14rem] bg-white" />
                  <Button variant="secondary" disabled={!phone} loading={state.loading} onClick={() => run(true)}>{t('Utiliser mon profil')}</Button>
                </div>
              </div>
            </Panel>
          )}

          {step === 2 && d && (
            <section aria-labelledby="h-res" aria-live="polite">
              <div className="mb-5 flex flex-wrap items-center gap-3">
                <div className="me-auto">
                  <h2 id="h-res" className="text-xl font-semibold">{d.recommendations.length ? t('{n} propositions pour vous', { n: d.recommendations.length }) : t('Aucune proposition')}</h2>
                  <p className="text-sm text-muted tabular">{t('{a} produits possibles, {b} écartés', { a: d.eligible_count, b: d.excluded_count })}</p>
                </div>
                <Button variant="secondary" size="sm" onClick={() => setStep(1)}><ArrowLeft className="h-4 w-4 rtl:-scale-x-100" aria-hidden />{t('Modifier mes réponses')}</Button>
                <Button variant="ghost" size="sm" icon={RotateCcw} onClick={() => { setForm({ category: '', need: '', governorate: '', activity: '', segment: '', income_frequency: '', age: '' }); setStep(0) }}>{t('Recommencer')}</Button>
              </div>
              {d.client.segment && (
                <p className="mb-5 rounded-[var(--radius-control)] border border-line bg-white px-4 py-3 text-sm">
                  {t('Profil retenu :')} <strong>{t(segmentLabel(d.client.segment))}</strong>{d.client.segment_derived_from_activity && <span className="text-muted"> {t('(déduit de votre activité, modifiable avec « Vous êtes plutôt »)')}</span>}
                  {d.client.governorate && <>{t(', gouvernorat de')} <strong>{t(d.client.governorate)}</strong></>}.
                </p>
              )}
              <div className="space-y-4">{d.recommendations.map((r, i) => <Result key={r.product_id} r={r} rank={i + 1} governorate={d.client.governorate} />)}</div>
              {d.recommendations.length > 0 && (
                <Panel className="mt-6 flex flex-wrap items-center gap-4 p-5">
                  <PhoneCall className="h-6 w-6 text-indigo-700" aria-hidden />
                  <p className="flex-1 text-sm"><span className="font-semibold">{t('Un produit vous intéresse ?')}</span> {t('Ouvrez sa fiche et cliquez sur « Être rappelé » pour obtenir un devis.')}</p>
                </Panel>
              )}
              {d.excluded_reasons.length > 0 && (
                <details className="mt-6 rounded-[var(--radius-panel)] border border-line bg-white p-5 text-sm">
                  <summary className="cursor-pointer font-semibold">{t('Pourquoi {n} produits ont été écartés', { n: d.excluded_count })}</summary>
                  <ul className="mt-3 space-y-1.5 text-muted">{d.excluded_reasons.map((e) => <li key={e.reason}><span className="font-semibold text-ink tabular">{e.count}</span> : {tApi(e.reason)}</li>)}</ul>
                </details>
              )}
            </section>
          )}
        </div>

        <aside className="lg:sticky lg:top-24 lg:self-start">
          <Panel className="p-5">
            <h2 className="font-semibold">{t('Comment les produits sont classés')}</h2>
            <p className="mt-1 text-sm text-muted">{<Rich text={t('Mêmes règles pour tous. **Aucun produit payé** pour être mis en avant.')} />}</p>
            <ul className="mt-4 space-y-2 text-sm">
              {scoring.data?.scoring.map((r) => <li key={r.criterion} className="flex justify-between gap-3"><span>{t(CRITERIA[r.criterion] || r.criterion)}</span><bdi className="font-semibold tabular text-indigo-800">+{r.points}</bdi></li>)}
            </ul>
            <p className="mt-4 border-t border-line pt-4 text-xs text-muted">{<Rich text={t("Un produit est écarté **seulement** s'il ne correspond pas au type, au public ou à l'âge. Une information manquante **n'écarte jamais** un produit.")} />}</p>
          </Panel>
        </aside>
      </div>
    </div>
  )
}
