import { List, LocateFixed, Map as MapIcon, MapPin, X } from 'lucide-react'
import { useCallback, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import AgencyCard from '../components/AgencyCard'
import AgencyMap from '../components/AgencyMap'
import { Button, EmptyState, ErrorState, Field, PageHeader, Pagination, Select, SkeletonList, Spinner, cx, Rich } from '../components/ui'
import { api } from '../lib/api'
import { GOVERNORATES } from '../lib/labels'
import { useApi } from '../lib/useApi'
import { useI18n } from '../i18n'

export default function Agencies() {
  const { t, tApi } = useI18n()
  const [params, setParams] = useSearchParams()
  const get = (k) => params.get(k) || ''
  const set = useCallback((k, v) => {
    setParams((cur) => {
      const next = new URLSearchParams(cur)
      if (v) next.set(k, v); else next.delete(k)
      if (k !== 'page') next.delete('page')
      if (k !== 'focus') next.delete('focus')
      return next
    })
  }, [setParams])
  const filters = { company: get('company'), governorate: get('governorate'), type: get('type') }
  const page = Number(get('page') || 1)
  const focusId = get('focus')
  const [view, setView] = useState('list')
  const ref = useApi('/reference-values/')
  const map = useApi('/agencies/map/', filters)
  const list = useApi('/agencies/', { ...filters, page })
  const focus = useApi(focusId ? `/agencies/${encodeURIComponent(focusId)}/` : null)
  const [near, setNear] = useState({ state: 'idle' })

  const locate = () => {
    if (!navigator.geolocation) { setNear({ state: 'error', error: t('Votre navigateur ne permet pas la géolocalisation. Choisissez votre gouvernorat.') }); return }
    setNear({ state: 'locating' })
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        const me = { lat: pos.coords.latitude, lng: pos.coords.longitude }
        try {
          const results = await api('/agencies/nearest/', { params: { ...me, company: filters.company, type: filters.type, limit: 10 } })
          setNear({ state: 'done', me, results })
        } catch (error) { setNear({ state: 'error', error: tApi(error.message) }) }
      },
      () => setNear({ state: 'error', error: t('Position refusée ou indisponible. Choisissez votre gouvernorat dans les filtres.') }),
      { timeout: 15000 },
    )
  }
  const select = useCallback((id) => { set('focus', id); setView('map') }, [set])

  const companies = (ref.data?.companies || []).filter((c) => c.products_status === 'listed')
  const unplaced = list.data && map.data ? list.data.count - map.data.length : null
  const hasFilters = filters.company || filters.governorate || filters.type

  const listPane = (
    <div>
      {near.state === 'error' && <p role="alert" className="mb-4 rounded-[var(--radius-control)] bg-saffron-50 p-3 text-sm">{near.error}</p>}
      {near.state === 'done' && (
        <section className="mb-6" aria-labelledby="h-near">
          <div className="mb-3 flex items-center justify-between"><h2 id="h-near" className="font-semibold">{t('Les plus proches de vous')}</h2>
            <button onClick={() => setNear({ state: 'idle' })} className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink"><X className="h-4 w-4" aria-hidden />{t('Masquer')}</button></div>
          {near.results.length ? <div className="space-y-3">{near.results.map((a) => <AgencyCard key={a.id} agency={a} compact onShowOnMap={select} selected={a.id === focusId} />)}</div>
            : <EmptyState icon={MapPin} title={t('Aucune agence localisée près de vous')} />}
        </section>
      )}
      <div className="mb-3 flex items-baseline justify-between">
        <h2 className="font-semibold">{hasFilters ? t('Résultats') : t('Toutes les agences')}</h2>
        {list.data && <p className="text-sm text-muted tabular">{t('{n} agences', { n: list.data.count })}</p>}
      </div>
      <ErrorState error={list.error} onRetry={list.reload} />
      {list.loading ? <SkeletonList rows={4} /> : list.data && (list.data.count === 0
        ? <EmptyState icon={MapPin} title={t('Aucune agence avec ces filtres')} action={<Button variant="secondary" onClick={() => setParams({})}>{t('Réinitialiser')}</Button>} />
        : <><div className="space-y-3">{list.data.results.map((a) => <AgencyCard key={a.id} agency={a} compact onShowOnMap={select} selected={a.id === focusId} />)}</div>
          <Pagination page={page} count={list.data.count} onPage={(p) => set('page', String(p))} /></>)}
    </div>
  )

  return (
    <div>
      <PageHeader title={t('Agences et points de vente')} description={<Rich text={t('Où **souscrire** ou **déclarer un sinistre**. Pointillés : position approximative (centre-ville).')} />} />

      <div className="mb-6 grid gap-3 rounded-[var(--radius-panel)] border border-line bg-white p-4 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_1fr_auto] lg:items-end">
        <Field label={t('Gouvernorat')}>{(a) => <Select {...a} value={filters.governorate} onChange={(e) => set('governorate', e.target.value)} placeholder={t('Tous les gouvernorats')} options={GOVERNORATES.map((g) => ({ value: g, label: t(g) }))} />}</Field>
        <Field label={t('Compagnie')}>{(a) => <Select {...a} value={filters.company} onChange={(e) => set('company', e.target.value)} placeholder={t('Toutes les compagnies')} options={companies.map((c) => ({ value: c.code, label: c.label }))} />}</Field>
        <Field label={t('Type')}>{(a) => <Select {...a} value={filters.type} onChange={(e) => set('type', e.target.value)} placeholder={t('Tous les types')} options={(ref.data?.agency_types || []).map((x) => ({ value: x.code, label: t(x.label) }))} />}</Field>
        <Button variant="accent" size="lg" icon={LocateFixed} loading={near.state === 'locating'} onClick={locate} className="sm:col-span-2 lg:col-span-1">{t('Près de moi')}</Button>
        <p className="text-xs text-muted sm:col-span-2 lg:col-span-4">{<Rich text={t("« Près de moi » utilise votre position une fois, **sans l'enregistrer**.")} />}</p>
      </div>

      <div className="mb-4 flex rounded-[var(--radius-control)] border border-line bg-white p-1 lg:hidden" role="tablist" aria-label={t('Affichage')}>
        {[['list', t('Liste'), List], ['map', t('Carte'), MapIcon]].map(([k, l, Icon]) => (
          <button key={k} role="tab" aria-selected={view === k} onClick={() => setView(k)} className={cx('flex flex-1 items-center justify-center gap-2 rounded-lg py-2 text-sm font-semibold', view === k ? 'bg-indigo-800 text-white' : 'text-muted')}>
            <Icon className="h-4 w-4" aria-hidden />{l}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(340px,420px)_1fr]">
        <div className={cx(view === 'map' && 'hidden lg:block')}>{listPane}</div>
        <div className={cx('lg:sticky lg:top-24 lg:self-start', view === 'list' && 'hidden lg:block')}>
          <ErrorState error={map.error} onRetry={map.reload} />
          {map.loading && !map.data ? <Spinner label={t('Chargement de la carte…')} /> : (
            <AgencyMap agencies={map.data || []} focusId={focusId} me={near.me} onSelect={select} height="min(72vh, 680px)" />
          )}
          <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-muted">
            <span className="inline-flex items-center gap-1.5"><span className="agency-pin exact inline-block" aria-hidden />{t('Position publiée')}</span>
            <span className="inline-flex items-center gap-1.5"><span className="agency-pin approx inline-block" aria-hidden />{t('Centre de la ville')}</span>
            {map.data && <span className="tabular">{t('{n} agences sur la carte', { n: map.data.length })}{unplaced > 0 ? t(', {n} sans localisation (liste seulement)', { n: unplaced }) : ''}</span>}
          </div>
          {focusId && focus.data && (
            <div id="fiche" className="mt-4">
              <div className="mb-2 flex items-center justify-between"><h2 className="font-semibold">{t('Agence sélectionnée')}</h2>
                <button onClick={() => set('focus', '')} className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink"><X className="h-4 w-4" aria-hidden />{t('Fermer')}</button></div>
              <AgencyCard agency={focus.data} selected />
            </div>
          )}
          <ErrorState error={focus.error} />
        </div>
      </div>
    </div>
  )
}
