import { Clock, Mail, MapPin, Navigation, Phone } from 'lucide-react'
import { useI18n } from '../i18n'
import { PRECISION } from '../lib/labels'
import { MapLink, NotPublished, Phones, SourceLine, StatusBadge, Tag, cx } from './ui'

export const agencyTypeLabel = (a) => a.agency_type_label || a.agency_type

export default function AgencyCard({ agency: a, compact = false, onShowOnMap, selected }) {
  const { t } = useI18n()
  const placed = a.location_precision !== 'none'
  const lat = a.map_latitude ?? a.latitude ?? a.approx_latitude
  const lng = a.map_longitude ?? a.longitude ?? a.approx_longitude
  return (
    <article className={cx('rounded-[var(--radius-panel)] border bg-white p-4 transition-colors', selected ? 'border-indigo-800 ring-3 ring-indigo-100' : 'border-line')}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="truncate font-semibold" title={a.name} dir="auto">{a.name}</h3>
          <p className="text-sm text-muted"><bdi>{a.company?.name}</bdi> · {t(agencyTypeLabel(a))}</p>
        </div>
        <StatusBadge status={a.status} />
      </div>
      <dl className="mt-3 space-y-1.5 text-sm">
        <div className="flex gap-2">
          <dt className="pt-0.5"><MapPin className="h-4 w-4 text-muted" aria-label={t('Adresse')} /></dt>
          <dd className="min-w-0">
            {a.address ? <bdi>{a.address}</bdi> : <NotPublished>{t('Adresse non publiée')}</NotPublished>}
            {a.governorate ? <span className="text-muted"> ({t(a.governorate)})</span> : <Tag tone="saffron" className="ms-1">{t('Gouvernorat non publié')}</Tag>}
          </dd>
        </div>
        <div className="flex gap-2"><dt className="pt-0.5"><Phone className="h-4 w-4 text-muted" aria-label={t('Téléphone')} /></dt><dd><Phones phones={a.phones} /></dd></div>
        {!compact && a.email && <div className="flex gap-2"><dt className="pt-0.5"><Mail className="h-4 w-4 text-muted" aria-label={t('E-mail')} /></dt><dd className="min-w-0 truncate"><a className="text-indigo-700 hover:underline" href={`mailto:${a.email}`} dir="ltr">{a.email}</a></dd></div>}
        {!compact && a.opening_hours_published && <div className="flex gap-2"><dt className="pt-0.5"><Clock className="h-4 w-4 text-muted" aria-label={t('Horaires')} /></dt><dd dir="auto">{a.opening_hours_published}</dd></div>}
      </dl>
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 border-t border-line pt-3">
        {a.distance_km != null && <span className="text-sm font-semibold tabular text-olive-700">{t('{d} km', { d: a.distance_km.toLocaleString('fr-FR') })}</span>}
        {placed ? (
          onShowOnMap
            ? <button onClick={() => onShowOnMap(a.id)} className="inline-flex items-center gap-1.5 text-sm font-semibold text-indigo-700 hover:underline"><MapPin className="h-4 w-4" aria-hidden />{t('Voir sur la carte')}</button>
            : <MapLink agencyId={a.id} />
        ) : <span className="text-xs text-muted">{t(PRECISION.none)}</span>}
        {placed && lat != null && (
          <a href={`https://www.openstreetmap.org/directions?to=${lat}%2C${lng}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1.5 text-sm font-semibold text-indigo-700 hover:underline">
            <Navigation className="h-4 w-4" aria-hidden />{t('Itinéraire')}
          </a>
        )}
        {a.location_precision === 'locality' && <span className="text-xs text-saffron-600">{t(PRECISION.locality)}</span>}
      </div>
      {!compact && <div className="mt-2"><SourceLine url={a.source_url} date={a.consulted_on} /></div>}
    </article>
  )
}
