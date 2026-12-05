import { Bell, FileText, Inbox, LogOut, Paperclip, PhoneCall, ShieldCheck, Sparkles, UserRound } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useToast } from '../components/Toast'
import { Button, Checkbox, DemoNotice, EmptyState, ErrorState, Field, Input, LinkButton, NotPublished, PageHeader, Panel, Select, Spinner, Tag, Textarea, cx, Rich } from '../components/ui'
import { api, mediaUrl } from '../lib/api'
import { GOVERNORATES, INCOME_FREQUENCIES } from '../lib/labels'
import { load, save } from '../lib/storage'
import { useI18n } from '../i18n'

const TONE = { new: 'saffron', contacted: 'indigo', accepted: 'olive', closed: 'neutral', declared: 'saffron', documents_required: 'brick', under_review: 'indigo', active: 'olive', ended: 'neutral' }

function CreateProfile({ phone, onCreated }) {
  const { t, tApi } = useI18n()
  const toast = useToast()
  const [f, setF] = useState({ phone, full_name: '', region: '', activity: '', income_frequency: '', monthly_income: '', consent_given: false })
  const [state, setState] = useState({ sending: false, error: null })
  const up = (k) => (e) => setF({ ...f, [k]: e.target.type === 'checkbox' ? e.target.checked : e.target.value })
  const err = (k) => { const v = state.error?.data?.[k]; const m = Array.isArray(v) ? v[0] : v; return m ? tApi(m) : undefined }
  const submit = async (e) => {
    e.preventDefault()
    setState({ sending: true, error: null })
    try {
      const res = await api('/clients/', { method: 'POST', body: { ...f, monthly_income: f.monthly_income || null } })
      toast(t('Profil créé.'))
      onCreated(res.phone)
    } catch (error) { setState({ sending: false, error }) }
  }
  return (
    <Panel as="form" onSubmit={submit} className="p-5 sm:p-7">
      <h2 className="text-lg font-semibold">{t('Créer mon profil')}</h2>
      <p className="mt-1 text-sm text-muted">{t('Pas de mot de passe : votre numéro de téléphone suffit pour retrouver votre espace.')}</p>
      <div className="mt-5 grid gap-4 sm:grid-cols-2">
        <Field label={t('Téléphone')} required hint={t('8 chiffres, par exemple 20 123 456')} error={err('phone')}>{(a) => <Input {...a} value={f.phone} onChange={up('phone')} inputMode="tel" autoComplete="tel" dir="ltr" />}</Field>
        <Field label={t('Nom complet')} required error={err('full_name')}>{(a) => <Input {...a} value={f.full_name} onChange={up('full_name')} autoComplete="name" />}</Field>
        <Field label={t('Gouvernorat')} required error={err('region')}>{(a) => <Select {...a} value={f.region} onChange={up('region')} placeholder={t('Choisir')} options={GOVERNORATES.map((g) => ({ value: g, label: t(g) }))} />}</Field>
        <Field label={t('Activité')} required hint={t('Ex. artisan, agricultrice')} error={err('activity')}>{(a) => <Input {...a} value={f.activity} onChange={up('activity')} />}</Field>
        <Field label={t('Vos revenus arrivent')} required error={err('income_frequency')}>{(a) => <Select {...a} value={f.income_frequency} onChange={up('income_frequency')} placeholder={t('Choisir')} options={INCOME_FREQUENCIES.map((x) => ({ value: x.code, label: t(x.label) }))} />}</Field>
        <Field label={t('Revenu mensuel moyen (DT)')} hint={t('Facultatif')} error={err('monthly_income')}>{(a) => <Input {...a} type="number" min="0" inputMode="decimal" value={f.monthly_income} onChange={up('monthly_income')} />}</Field>
      </div>
      <Checkbox className="mt-5" required checked={f.consent_given} onChange={up('consent_given')} label={t("J'accepte que FinAll conserve ces informations pour me proposer des assurances et me recontacter.")} />
      {state.error && !Object.keys(state.error.data || {}).some((k) => ['phone', 'full_name', 'region', 'activity', 'income_frequency', 'monthly_income'].includes(k)) && <ErrorState error={state.error} />}
      <div className="mt-6 flex justify-end border-t border-line pt-5"><Button type="submit" loading={state.sending}>{t('Créer mon profil')}</Button></div>
    </Panel>
  )
}

function ClaimForm({ phone, contract, onDone, onCancel }) {
  const { t } = useI18n()
  const toast = useToast()
  const [f, setF] = useState({ claim_type: '', incident_date: '', description: '' })
  const [photo, setPhoto] = useState(null)
  const [state, setState] = useState({ sending: false, error: null })
  const submit = async (e) => {
    e.preventDefault()
    setState({ sending: true, error: null })
    const form = new FormData()
    form.append('phone', phone)
    form.append('contract_id', contract.id)
    Object.entries(f).forEach(([k, v]) => form.append(k, v))
    if (photo) form.append('photo', photo)
    try { await api('/demo-claims/', { method: 'POST', form }); toast(t('Sinistre déclaré (démonstration).')); onDone() } catch (error) { setState({ sending: false, error }) }
  }
  return (
    <form onSubmit={submit} className="mt-4 space-y-4 rounded-[var(--radius-control)] border border-line bg-canvas p-4">
      <p className="font-semibold">{t('Déclarer un sinistre')}</p>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t('Type de sinistre')} required>{(a) => <Input {...a} value={f.claim_type} onChange={(e) => setF({ ...f, claim_type: e.target.value })} placeholder={t('Ex. dégât des eaux')} className="bg-white" />}</Field>
        <Field label={t('Date du sinistre')} required>{(a) => <Input {...a} type="date" max={new Date().toISOString().slice(0, 10)} value={f.incident_date} onChange={(e) => setF({ ...f, incident_date: e.target.value })} className="bg-white" />}</Field>
      </div>
      <Field label={t("Que s'est-il passé ?")} required>{(a) => <Textarea {...a} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} className="bg-white" />}</Field>
      <Field label={t('Photo ou document')} hint={t('JPG, PNG, WEBP ou PDF. Facultatif.')}>{(a) => <input {...a} type="file" accept="image/jpeg,image/png,image/webp,application/pdf" onChange={(e) => setPhoto(e.target.files[0] || null)} className="block text-sm file:me-3 file:rounded-lg file:border-0 file:bg-indigo-50 file:px-3 file:py-2 file:font-semibold file:text-indigo-800" />}</Field>
      <ErrorState error={state.error} />
      <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onCancel}>{t('Annuler')}</Button><Button type="submit" loading={state.sending}>{t('Déclarer le sinistre')}</Button></div>
    </form>
  )
}

export default function ClientSpace() {
  const { t, tApi, formatDate } = useI18n()
  const fmt = (d) => formatDate(d, true)
  const [params, setParams] = useSearchParams()
  const toast = useToast()
  const [input, setInput] = useState(() => load('finall.phone', ''))
  const [phone, setPhone] = useState(() => (params.get('creer') ? '' : load('finall.phone', '')))
  const [state, setState] = useState(() => ({ loading: !!phone, error: null, data: null, notFound: false }))
  const [tab, setTab] = useState('notifications')
  const [claimFor, setClaimFor] = useState(null)

  const fetchSpace = async (p, quiet) => {
    if (!p) { setState({ loading: false, error: null, data: null, notFound: false }); return }
    if (!quiet) setState({ loading: true, error: null, data: null, notFound: false })
    try {
      const data = await api(`/clients/${encodeURIComponent(p)}/space/`)
      save('finall.phone', data.profile.phone)
      setState({ loading: false, error: null, data, notFound: false })
    } catch (error) {
      setState({ loading: false, error: error.status === 404 ? null : error, data: null, notFound: error.status === 404 })
    }
  }
  useEffect(() => { fetchSpace(phone) }, [phone]) // eslint-disable-line react-hooks/exhaustive-deps

  const markRead = async () => {
    await api(`/clients/${encodeURIComponent(state.data.profile.phone)}/notifications/read/`, { method: 'POST' })
    toast(t('Notifications marquées comme lues.'))
    fetchSpace(phone, true)
  }
  const signOut = () => { save('finall.phone', ''); setInput(''); setPhone(''); setParams({}) }
  const d = state.data
  const creating = !d && !state.loading && (state.notFound || params.get('creer'))

  if (!d && state.loading && phone) return <Spinner label={t('Ouverture de votre espace…')} />
  if (!d) {
    return (
      <div className="mx-auto max-w-2xl">
        <PageHeader title={t('Mon espace')} description={<Rich text={t('Vos **demandes**, **contrats** et **notifications**.')} />} />
        <Panel as="form" onSubmit={(e) => { e.preventDefault(); setParams({}); setPhone(input.trim()) }} className="p-5 sm:p-7">
          <Field label={t('Votre numéro de téléphone')} hint={t('Démonstration : essayez 10000001, 10000002 ou 10000003 (profils fictifs).')}>
            {(a) => <div className="flex gap-2"><Input {...a} value={input} onChange={(e) => setInput(e.target.value)} placeholder="20 123 456" inputMode="tel" autoComplete="tel" dir="ltr" /><Button type="submit" loading={state.loading}>{t('Ouvrir')}</Button></div>}
          </Field>
        </Panel>
        <ErrorState error={state.error} />
        {creating && (
          <div className="mt-6">
            {state.notFound && <p className="mb-3 text-sm">{t('Aucun profil pour ce numéro. Créez-le en une minute :')}</p>}
            <CreateProfile phone={phone || input} onCreated={(p) => { setInput(p); setParams({}); setPhone(p) }} />
          </div>
        )}
      </div>
    )
  }

  const tabs = [
    ['notifications', t('Notifications'), Bell, d.unread_notifications],
    ['demandes', t('Demandes de rappel'), PhoneCall, d.contact_requests.length],
    ['contrats', t('Contrats'), ShieldCheck, d.demo_contracts.length],
  ]
  return (
    <div>
      <PageHeader title={t('Mon espace')} actions={<Button variant="ghost" icon={LogOut} onClick={signOut}>{t('Changer de numéro')}</Button>} />
      <div className="grid grid-cols-1 gap-8 lg:grid-cols-[300px_1fr]">
        <aside className="space-y-4">
          <Panel className="p-5">
            <span className="flex h-12 w-12 items-center justify-center rounded-full bg-indigo-50 text-indigo-700"><UserRound className="h-6 w-6" aria-hidden /></span>
            <p className="mt-3 text-lg font-semibold">{d.profile.full_name}</p>
            <dl className="mt-3 space-y-1.5 text-sm">
              <div className="flex justify-between gap-2"><dt className="text-muted">{t('Téléphone')}</dt><dd className="tabular" dir="ltr">{d.profile.phone}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-muted">{t('Gouvernorat')}</dt><dd>{t(d.profile.region)}</dd></div>
              <div className="flex justify-between gap-2"><dt className="text-muted">{t('Activité')}</dt><dd className="text-end" dir="auto">{d.profile.activity}</dd></div>
            </dl>
          </Panel>
          <LinkButton to="/recommandation" variant="accent" icon={Sparkles} className="w-full">{t('Trouver une assurance')}</LinkButton>
        </aside>

        <div className="min-w-0">
          <div role="tablist" aria-label={t('Mon espace')} className="mb-5 flex gap-1 overflow-x-auto border-b border-line">
            {tabs.map(([k, l, Icon, n]) => (
              <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
                className={cx('-mb-px flex items-center gap-2 whitespace-nowrap border-b-2 px-4 py-2.5 text-sm font-semibold', tab === k ? 'border-indigo-800 text-indigo-800' : 'border-transparent text-muted hover:text-ink')}>
                <Icon className="h-4 w-4" aria-hidden />{l}
                {n > 0 && <span className={cx('rounded-full px-1.5 text-xs tabular', k === 'notifications' ? 'bg-brick-600 text-white' : 'bg-indigo-50 text-indigo-800')}>{n}</span>}
              </button>
            ))}
          </div>

          {tab === 'notifications' && (
            <div role="tabpanel">
              {d.notifications.length === 0 ? <EmptyState icon={Bell} title={t('Aucune notification')}>{t('Vous serez prévenu ici quand votre demande ou votre dossier avance.')}</EmptyState> : (
                <Panel>
                  {d.unread_notifications > 0 && <div className="flex justify-end border-b border-line px-5 py-2"><Button variant="ghost" size="sm" onClick={markRead}>{t('Tout marquer comme lu')}</Button></div>}
                  <ul className="divide-y divide-line">
                    {d.notifications.map((n) => (
                      <li key={n.id} className="flex gap-3 px-5 py-3.5 text-sm">
                        <span className={cx('mt-1.5 h-2 w-2 shrink-0 rounded-full', n.is_read ? 'bg-transparent' : 'bg-indigo-700')} aria-label={n.is_read ? t('Lue') : t('Non lue')} />
                        <span className={cx('flex-1', !n.is_read && 'font-medium')}>{tApi(n.message)}</span>
                        <time className="whitespace-nowrap text-xs text-muted" dateTime={n.created_at}>{fmt(n.created_at)}</time>
                      </li>
                    ))}
                  </ul>
                </Panel>
              )}
            </div>
          )}

          {tab === 'demandes' && (
            <div role="tabpanel">
              {d.contact_requests.length === 0 ? <EmptyState icon={Inbox} title={t('Aucune demande de rappel')} action={<LinkButton to="/produits" variant="secondary">{t('Parcourir les produits')}</LinkButton>}>{t('Depuis une fiche produit, cliquez sur « Être rappelé ».')}</EmptyState> : (
                <Panel><ul className="divide-y divide-line">
                  {d.contact_requests.map((r) => (
                    <li key={r.id} className="flex flex-wrap items-start gap-3 px-5 py-4">
                      <div className="min-w-0 flex-1">
                        <Link to={`/produits/${encodeURIComponent(r.product_id)}`} dir="auto" className="font-semibold hover:text-indigo-800 hover:underline">{r.product_name}</Link>
                        <p className="text-sm text-muted"><bdi>{r.company_name}</bdi>{r.agency_name ? <>{t(', agence')} <bdi>{r.agency_name}</bdi></> : ''}</p>
                        <p className="mt-1 text-xs text-muted">{t('Envoyée le {date}', { date: fmt(r.created_at) })}{r.preferred_time ? t(', rappel souhaité {when}', { when: t(r.preferred_time === 'soir' ? 'en fin de journée' : r.preferred_time === 'matin' ? 'le matin' : "l'après-midi") }) : ''}</p>
                      </div>
                      <Tag tone={TONE[r.status]}>{t(r.status_label)}</Tag>
                    </li>
                  ))}
                </ul></Panel>
              )}
            </div>
          )}

          {tab === 'contrats' && (
            <div role="tabpanel" className="space-y-4">
              <DemoNotice>{t('Un contrat apparaît ici quand une agence accepte votre demande dans le back-office.')}</DemoNotice>
              {d.demo_contracts.length === 0 ? <EmptyState icon={FileText} title={t('Aucun contrat')} /> : d.demo_contracts.map((c) => (
                <Panel key={c.id} className="p-5">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <p className="text-xs font-medium text-muted tabular">{c.reference}</p>
                      <p className="font-semibold" dir="auto">{c.product_name}</p>
                      <p className="text-sm text-muted"><bdi>{c.company_name}</bdi>{t(', depuis le {date}', { date: formatDate(c.start_date) })}</p>
                    </div>
                    <Tag tone={TONE[c.status]}>{t(c.status_label)}</Tag>
                  </div>
                  <div className="mt-4 border-t border-line pt-4">
                    <p className="text-sm font-semibold">{t('Sinistres')}</p>
                    {c.claims.length === 0 ? <p className="mt-1 text-sm text-muted">{t('Aucun sinistre déclaré.')}</p> : (
                      <ul className="mt-2 space-y-2">
                        {c.claims.map((s) => (
                          <li key={s.id} className="rounded-[var(--radius-control)] border border-line p-3 text-sm">
                            <div className="flex flex-wrap items-center justify-between gap-2"><span className="font-medium"><bdi>{s.claim_type}</bdi> <bdi className="font-normal text-muted tabular">{s.reference}</bdi></span><Tag tone={TONE[s.status]}>{t(s.status_label)}</Tag></div>
                            <p className="mt-1 text-muted">{formatDate(s.incident_date)} : <bdi>{s.description}</bdi></p>
                            {s.admin_note && <p className="mt-1">{t("Note de l'agence :")} <bdi>{s.admin_note}</bdi></p>}
                            {s.photo && <a href={mediaUrl(s.photo)} target="_blank" rel="noreferrer" className="mt-1 inline-flex items-center gap-1 font-medium text-indigo-700 hover:underline"><Paperclip className="h-3.5 w-3.5" aria-hidden />{t('Pièce jointe')}</a>}
                          </li>
                        ))}
                      </ul>
                    )}
                    {c.claim_steps.length > 0 && (
                      <details className="mt-3 text-sm"><summary className="cursor-pointer font-medium text-indigo-700">{t('Procédure publiée par {company}', { company: c.company_name })}</summary>
                        <ol className="mt-2 list-decimal space-y-1 ps-5" dir="auto">{c.claim_steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
                        {c.claim_documents.length > 0 && <p className="mt-2 text-muted">{t('Documents :')} <bdi>{c.claim_documents.join(' ; ')}</bdi></p>}
                      </details>
                    )}
                    {claimFor === c.id
                      ? <ClaimForm phone={d.profile.phone} contract={c} onCancel={() => setClaimFor(null)} onDone={() => { setClaimFor(null); fetchSpace(phone, true) }} />
                      : <Button variant="secondary" size="sm" className="mt-4" onClick={() => setClaimFor(c.id)}>{t('Déclarer un sinistre')}</Button>}
                  </div>
                </Panel>
              ))}
              {d.demo_contracts.length === 0 && <p className="text-sm"><NotPublished>{t('Astuce : le profil de démonstration 10000003 contient un contrat et un sinistre.')}</NotPublished></p>}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
