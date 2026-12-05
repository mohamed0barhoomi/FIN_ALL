import { ExternalLink, LocateFixed, MapPin, Navigation, Phone } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useI18n } from '../i18n'
import { api } from '../lib/api'
import { GOV_CENTERS } from '../lib/governorates'
import { GOVERNORATES } from '../lib/labels'
import { load, save } from '../lib/storage'
import AgencyMap from './AgencyMap'
import { EmptyState, ErrorState, Field, Phones, Select, SkeletonList, cx } from './ui'

const GOV_KEY = 'finall.governorate'

/**
 * Localiser les agences de la compagnie d'un produit recommandé par Salima :
 * toutes ses agences sur la carte, et les plus proches du visiteur (sa position, ou à défaut
 * le chef-lieu du gouvernorat dont il a parlé). Une compagnie sans agence publiée : son siège.
 */
export default function AgencyFinder({ company, governorate: initial }) {
  const { t } = useI18n()
  const [governorate, setGovernorate] = useState(() => initial || load(GOV_KEY, ''))
  const [me, setMe] = useState(null)
  const [geoError, setGeoError] = useState('')
  const [head, setHead] = useState(null)
  const [all, setAll] = useState({ loading: true, error: null, rows: [] })
  const [near, setNear] = useState({ key: '', rows: [] })
  const [picked, setPicked] = useState(null)

  useEffect(() => {
    let alive = true
    api(`/companies/${encodeURIComponent(company.id)}/`).then((c) => alive && setHead(c)).catch(() => {})
    api('/agencies/map/', { params: { company: company.id } })
      .then((rows) => alive && setAll({ loading: false, error: null, rows }))
      .catch((error) => alive && setAll({ loading: false, error, rows: [] }))
    return () => { alive = false }
  }, [company.id])

  const origin = me || (GOV_CENTERS[governorate] ? { lat: GOV_CENTERS[governorate][0], lng: GOV_CENTERS[governorate][1] } : null)
  const originKey = origin ? `${origin.lat},${origin.lng}` : ''
  useEffect(() => {
    if (!originKey) return undefined
    let alive = true
    const [lat, lng] = originKey.split(',')
    api('/agencies/nearest/', { params: { lat, lng, company: company.id, limit: 5 } })
      .then((rows) => alive && setNear({ key: originKey, rows }))
      .catch(() => alive && setNear({ key: originKey, rows: [] }))
    return () => { alive = false }
  }, [company.id, originKey])
  // Résultats de l'origine actuelle seulement ; la carte se centre sur la plus proche, sauf choix du visiteur.
  const nearLoading = !!originKey && near.key !== originKey
  const nearRows = originKey && !nearLoading ? near.rows : []
  const focusId = picked || nearRows[0]?.id || null
  const setFocusId = setPicked

  const choose = (value) => { setMe(null); setPicked(null); setGovernorate(value); save(GOV_KEY, value) }
  const locate = () => {
    setGeoError('')
    if (!navigator.geolocation) { setGeoError(t('Votre navigateur ne permet pas la géolocalisation. Choisissez votre gouvernorat.')); return }
    navigator.geolocation.getCurrentPosition(
      (p) => { setPicked(null); setMe({ lat: p.coords.latitude, lng: p.coords.longitude }) },
      () => setGeoError(t('Position refusée ou indisponible. Choisissez votre gouvernorat dans les filtres.')),
      { timeout: 10000, maximumAge: 300000 },
    )
  }

  // Compagnie sans agence publiée : son siège, avec un lien de recherche sur la carte (rien d'inventé).
  if (head && head.agency_count === 0) {
    return (
      <EmptyState icon={MapPin} title={t('{company} ne publie pas la liste de ses agences', { company: company.name })}>
        <span className="flex flex-col items-center gap-2">
          {head.head_office_address && (
            <>
              <span dir="auto">{t('Siège :')} <bdi>{head.head_office_address}</bdi></span>
              <a href={`https://www.openstreetmap.org/search?query=${encodeURIComponent(head.head_office_address)}`} target="_blank" rel="noreferrer"
                className="inline-flex items-center gap-1 font-semibold text-indigo-700 hover:underline"><MapPin className="h-4 w-4" aria-hidden />{t('Voir le siège sur la carte')}</a>
            </>
          )}
          {head.phones?.length
            ? <span className="flex flex-wrap items-center justify-center gap-2"><Phone className="h-4 w-4" aria-hidden />{t('Appelez le siège :')} <Phones phones={head.phones} /></span>
            : <span>{t('Aucun numéro publié.')}</span>}
          {head.website && <a href={head.website} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold text-indigo-700 hover:underline">{t('Site officiel')}<ExternalLink className="h-3.5 w-3.5" aria-hidden /></a>}
        </span>
      </EmptyState>
    )
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-end gap-2">
        <Field label={t('Gouvernorat')} className="min-w-0 flex-1">
          {(a) => <Select {...a} value={me ? '' : governorate} onChange={(e) => choose(e.target.value)} placeholder={t('Tous les gouvernorats')} options={GOVERNORATES.map((g) => ({ value: g, label: t(g) }))} />}
        </Field>
        <button type="button" onClick={locate}
          className={cx('inline-flex h-11 items-center gap-2 rounded-[var(--radius-control)] border px-3 text-sm font-semibold', me ? 'border-indigo-800 bg-indigo-50 text-indigo-800' : 'border-line bg-white text-ink hover:border-indigo-600')}>
          <LocateFixed className="h-4 w-4" aria-hidden />{t('Près de moi')}
        </button>
      </div>
      {geoError && <p role="alert" className="text-sm text-brick-600">{geoError}</p>}
      <ErrorState error={all.error} />

      {all.loading ? <SkeletonList rows={2} /> : (
        <>
          <AgencyMap agencies={all.rows} focusId={focusId} me={me} onSelect={setFocusId} height="300px" />
          <p className="text-xs text-muted">
            {t(all.rows.length > 1 ? '{n} agences sur la carte' : '{n} agence sur la carte', { n: all.rows.length })}
            {!me && governorate && origin && ` · ${t('les plus proches du chef-lieu de {gov}', { gov: t(governorate) })}`}
          </p>
        </>
      )}

      {nearLoading ? <SkeletonList rows={2} /> : nearRows.length > 0 && (
        <ul className="space-y-2" aria-label={t('Agences les plus proches')}>
          {nearRows.map((a) => {
            const lat = a.map_latitude ?? a.latitude ?? a.approx_latitude
            const lng = a.map_longitude ?? a.longitude ?? a.approx_longitude
            return (
              <li key={a.id} className={cx('rounded-xl border bg-white p-3 text-sm', a.id === focusId ? 'border-indigo-800 ring-3 ring-indigo-100' : 'border-line')}>
                <div className="flex items-start justify-between gap-2">
                  <button type="button" onClick={() => setFocusId(a.id)} className="min-w-0 text-start">
                    <span className="block truncate font-semibold" dir="auto">{a.name}</span>
                    <span className="block text-xs text-muted" dir="auto">{a.address || t('Adresse non publiée')}{a.governorate ? ` (${t(a.governorate)})` : ''}</span>
                  </button>
                  {a.distance_km != null && <span className="shrink-0 text-xs font-semibold text-indigo-800">{t('{d} km', { d: Math.round(a.distance_km) })}</span>}
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1">
                  <button type="button" onClick={() => setFocusId(a.id)} className="inline-flex items-center gap-1 font-semibold text-indigo-700 hover:underline"><MapPin className="h-3.5 w-3.5" aria-hidden />{t('Voir sur la carte')}</button>
                  {lat != null && lng != null && <a href={`https://www.openstreetmap.org/directions?to=${lat}%2C${lng}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-semibold text-indigo-700 hover:underline"><Navigation className="h-3.5 w-3.5" aria-hidden />{t('Itinéraire')}</a>}
                  {a.phones?.length > 0 && <Phones phones={a.phones.slice(0, 1)} />}
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
