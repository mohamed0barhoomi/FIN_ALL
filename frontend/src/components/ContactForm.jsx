import { CircleCheck } from 'lucide-react'
import { useState } from 'react'
import { useI18n } from '../i18n'
import { api } from '../lib/api'
import { GOVERNORATES, INCOME_FREQUENCIES } from '../lib/labels'
import { load, save } from '../lib/storage'
import { useApi } from '../lib/useApi'
import { useToast } from './Toast'
import { Button, Checkbox, ErrorState, Field, Input, LinkButton, Select, Textarea, Rich } from './ui'

const NO_PROFILE = "Aucun profil pour ce numéro : créez d'abord le profil client."
const first = (v) => (Array.isArray(v) ? v[0] : v)

/**
 * Demande de rappel. Si le numéro n'a pas encore de profil, les 4 champs du profil
 * apparaissent dans le même formulaire : une seule validation crée le profil puis la demande.
 */
export default function ContactForm({ product, onClose }) {
  const { t, tApi } = useI18n()
  const toast = useToast()
  const [phone, setPhone] = useState(() => load('finall.phone', ''))
  const [governorate, setGovernorate] = useState('')
  const [form, setForm] = useState({ agency_id: '', preferred_time: 'matin', message: '', consent_given: false })
  const [profile, setProfile] = useState(null) // champs du profil à créer, ou null
  const [state, setState] = useState({ sending: false, error: null, done: null })
  const agencies = useApi(governorate ? '/agencies/' : null, { company: product.company.id, governorate, page_size: 100 })

  const submit = async (e) => {
    e.preventDefault()
    setState({ sending: true, error: null, done: null })
    try {
      if (profile) {
        await api('/clients/', { method: 'POST', body: { phone, ...profile, region: profile.region || governorate, consent_given: form.consent_given } })
      }
      const res = await api('/contact-requests/', { method: 'POST', body: { phone, product_id: product.id, ...form, agency_id: form.agency_id || null } })
      save('finall.phone', phone)
      setState({ sending: false, error: null, done: res })
      toast(t('Demande de rappel envoyée.'))
    } catch (error) {
      if (first(error.data?.phone) === NO_PROFILE) {
        setProfile({ full_name: '', region: governorate, activity: '', income_frequency: '' })
        setState({ sending: false, error: null, done: null })
        return
      }
      setState({ sending: false, error, done: null })
    }
  }

  if (state.done) {
    return (
      <div className="text-center" role="status">
        <CircleCheck className="mx-auto h-12 w-12 text-olive-600" aria-hidden />
        <p className="mt-3 text-lg font-semibold">{t('Demande envoyée')}</p>
        <p className="mx-auto mt-1 max-w-sm text-sm text-muted">{<Rich text={t('Demande **enregistrée** : un conseiller de la plateforme **vous rappelle**.')} />}</p>
        <div className="mt-6 flex justify-center gap-2">
          <LinkButton to="/espace-client">{t('Suivre ma demande')}</LinkButton>
          <Button variant="secondary" onClick={onClose}>{t('Fermer')}</Button>
        </div>
      </div>
    )
  }
  const errors = state.error?.data || {}
  const fieldErr = (k) => { const v = first(errors[k]); return v ? tApi(v) : undefined }
  const generalError = state.error && !['phone', 'full_name', 'region', 'activity', 'income_frequency', 'consent_given'].some((k) => errors[k])
  return (
    <form onSubmit={submit} className="space-y-4">
      <p className="rounded-[var(--radius-control)] bg-canvas px-3 py-2 text-sm text-muted">
        {t("Votre demande est enregistrée sur FinAll. Elle n'est pas transmise automatiquement à {company} : un conseiller vous rappelle.", { company: product.company.name })}
      </p>
      <Field label={t('Votre numéro de téléphone')} required hint={t('8 chiffres, par exemple 20 123 456')} error={fieldErr('phone')}>
        {(a) => <Input {...a} value={phone} onChange={(e) => { setPhone(e.target.value); setProfile(null) }} placeholder="20 123 456" inputMode="tel" autoComplete="tel" dir="ltr" />}
      </Field>

      {profile && (
        <fieldset className="space-y-4 rounded-[var(--radius-control)] border border-indigo-100 bg-indigo-50/50 p-4">
          <legend className="px-1 text-sm font-semibold text-indigo-800">{t('Nouveau numéro : complétez votre profil')}</legend>
          <p className="text-sm text-muted">{t('Ces informations servent au conseiller pour vous rappeler. Elles ne sont demandées qu\'une fois.')}</p>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t('Nom complet')} required error={fieldErr('full_name')}>{(a) => <Input {...a} value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} autoComplete="name" className="bg-white" />}</Field>
            <Field label={t('Votre gouvernorat')} required error={fieldErr('region')}>{(a) => <Select {...a} value={profile.region} onChange={(e) => setProfile({ ...profile, region: e.target.value })} placeholder={t('Choisir')} options={GOVERNORATES.map((g) => ({ value: g, label: t(g) }))} className="bg-white" />}</Field>
            <Field label={t('Activité')} required hint={t('Ex. agriculteur, commerçante, chauffeur de taxi')} error={fieldErr('activity')}>{(a) => <Input {...a} value={profile.activity} onChange={(e) => setProfile({ ...profile, activity: e.target.value })} className="bg-white" />}</Field>
            <Field label={t('Vos revenus arrivent')} required error={fieldErr('income_frequency')}>{(a) => <Select {...a} value={profile.income_frequency} onChange={(e) => setProfile({ ...profile, income_frequency: e.target.value })} placeholder={t('Choisir')} options={INCOME_FREQUENCIES.map((x) => ({ value: x.code, label: t(x.label) }))} className="bg-white" />}</Field>
          </div>
        </fieldset>
      )}

      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t("Gouvernorat de l'agence")} hint={t('Facultatif')}>
          {(a) => <Select {...a} value={governorate} onChange={(e) => { setGovernorate(e.target.value); setForm({ ...form, agency_id: '' }) }} placeholder={t('Choisir')} options={GOVERNORATES.map((g) => ({ value: g, label: t(g) }))} />}
        </Field>
        <Field label={t('Agence préférée')} hint={governorate && agencies.data && !agencies.data.count ? t('Aucune agence de cette compagnie ici') : t('Facultatif')}>
          {(a) => <Select {...a} disabled={!governorate || !agencies.data?.count} value={form.agency_id} onChange={(e) => setForm({ ...form, agency_id: e.target.value })}
            placeholder={governorate ? t('Choisir une agence') : t("Choisissez d'abord un gouvernorat")} options={(agencies.data?.results || []).map((x) => ({ value: x.id, label: `${x.name}${x.locality ? ` (${x.locality})` : ''}` }))} />}
        </Field>
      </div>
      <Field label={t('Quand préférez-vous être rappelé ?')}>
        {(a) => <Select {...a} placeholder={null} value={form.preferred_time} onChange={(e) => setForm({ ...form, preferred_time: e.target.value })}
          options={[{ value: 'matin', label: t('Le matin') }, { value: 'après-midi', label: t("L'après-midi") }, { value: 'soir', label: t('En fin de journée') }]} />}
      </Field>
      <Field label={t('Message')} hint={t('Facultatif')}>
        {(a) => <Textarea {...a} value={form.message} onChange={(e) => setForm({ ...form, message: e.target.value })} placeholder={t('Ex. je voudrais un devis pour ma famille')} />}
      </Field>
      <Checkbox required checked={form.consent_given} onChange={(e) => setForm({ ...form, consent_given: e.target.checked })}
        label={t("J'accepte que FinAll conserve ma demande et me rappelle à ce numéro.")} />
      {generalError && <ErrorState error={state.error} />}
      <div className="flex flex-col-reverse gap-2 border-t border-line pt-4 sm:flex-row sm:justify-end">
        <Button type="button" variant="secondary" onClick={onClose}>{t('Annuler')}</Button>
        <Button type="submit" loading={state.sending}>{profile ? t('Créer mon profil et envoyer') : t('Envoyer ma demande')}</Button>
      </div>
    </form>
  )
}
