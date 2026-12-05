import { ExternalLink, LocateFixed, Phone } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useI18n } from '../i18n'
import { api } from '../lib/api'
import { GOVERNORATES } from '../lib/labels'
import { load, save } from '../lib/storage'
import AgencyCard from './AgencyCard'
import { EmptyState, ErrorState, Field, Phones, Select, SkeletonList } from './ui'

const GOV_KEY = 'finall.governorate'

/**
 * Appeler directement une agence de la compagnie du produit :
 * par gouvernorat, ou les plus proches de la position du visiteur.
 * Si la compagnie ne publie aucune agence, on propose le numéro du siège.
 */
export default function CallAgency({ company }) {
  const { t } = useI18n()
  const [governorate, setGovernorate] = useState(() => load(GOV_KEY, ''))
  const [position, setPosition] = useState(null)
  const [state, setState] = useState({ loading: true, error: null, agencies: [], total: 0 })
  const [head, setHead] = useState(null)
  const [geoError, setGeoError] = useState('')

  useEffect(() => {
    let alive = true
    api(`/companies/${encodeURIComponent(company.id)}/`).then((c) => alive && setHead(c)).catch(() => {})
    return () => { alive = false }
  }, [company.id])

  useEffect(() => {
    let alive = true
    setState((s) => ({ ...s, loading: true, error: null }))
    const request = position
      ? api('/agencies/nearest/', { params: { lat: position.lat, lng: position.lng, company: company.id, limit: 5 } }).then((rows) => ({ agencies: rows, total: rows.length }))
      : api('/agencies/', { params: { company: company.id, governorate: governorate || undefined, page_size: 20 } }).then((d) => ({ agencies: d.results, total: d.count }))
    request
      .then((r) => alive && setState({ loading: false, error: null, ...r }))
      .catch((error) => alive && setState({ loading: false, error, agencies: [], total: 0 }))
    return () => { alive = false }
  }, [company.id, governorate, position])

  const chooseGovernorate = (value) => {
    setPosition(null)
    setGovernorate(value)
    save(GOV_KEY, value)
  }

  const locate = () => {
    setGeoError('')
    if (!navigator.geolocation) { setGeoError(t('Votre navigateur ne permet pas la géolocalisation. Choisissez votre gouvernorat.')); return }
    navigator.geolocation.getCurrentPosition(
      (p) => setPosition({ lat: p.coords.latitude, lng: p.coords.longitude }),
      () => setGeoError(t('Position refusée ou indisponible. Choisissez votre gouvernorat dans les filtres.')),
      { timeout: 10000, maximumAge: 300000 },
    )
  }

  // Compagnie qui ne publie aucune agence : on donne directement son siège.
  if (head && head.agency_count === 0) {
    return (
      <EmptyState title={t('{company} ne publie pas la liste de ses agences', { company: company.name })}>
        <span className="flex flex-col items-center gap-2">
          {head.phones?.length
            ? <span className="flex flex-wrap items-center justify-center gap-2"><Phone className="h-4 w-4" aria-hidden />{t('Appelez le siège :')} <Phones phones={head.phones} /></span>
            : <span>{t('Aucun numéro publié.')}</span>}
          {head.website && <a href={head.website} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold text-indigo-700 hover:underline">{t('Site officiel')}<ExternalLink className="h-3.5 w-3.5" aria-hidden /></a>}
        </span>
      </EmptyState>
    )
  }

  const noAgency = !state.loading && !state.error && state.total === 0
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-2">
        <Field label={t('Gouvernorat')} className="min-w-0 flex-1">
          {(a) => <Select {...a} value={position ? '' : governorate} onChange={(e) => chooseGovernorate(e.target.value)} placeholder={t('Tous les gouvernorats')} options={GOVERNORATES.map((g) => ({ value: g, label: t(g) }))} />}
        </Field>
        <button type="button" onClick={locate}
          className={`inline-flex h-11 items-center gap-2 rounded-[var(--radius-control)] border px-3 text-sm font-semibold ${position ? 'border-indigo-800 bg-indigo-50 text-indigo-800' : 'border-line bg-white text-ink hover:border-indigo-600'}`}>
          <LocateFixed className="h-4 w-4" aria-hidden />{t('Près de moi')}
        </button>
      </div>
      {geoError && <p role="alert" className="text-sm text-brick-600">{geoError}</p>}

      <ErrorState error={state.error} />
      {state.loading ? <SkeletonList rows={2} /> : noAgency ? (
        <EmptyState title={t('Aucune agence {company} publiée dans ce gouvernorat', { company: company.name })}>
          {t('Essayez un autre gouvernorat ou « Près de moi ».')}
        </EmptyState>
      ) : (
        <>
          <p className="text-sm text-muted" aria-live="polite">
            {position ? t('Les {n} agences les plus proches de vous', { n: state.agencies.length }) : t(state.total > 1 ? '{n} agences' : '{n} agence', { n: state.total })}
          </p>
          <ul className="space-y-3">{state.agencies.map((a) => <li key={a.id}><AgencyCard agency={a} /></li>)}</ul>
        </>
      )}
    </div>
  )
}
